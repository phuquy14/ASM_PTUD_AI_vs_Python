# ============================================================================
# Module: api/app/services/students_service.py
# Mục đích: Tầng Service xử lý nghiệp vụ và chạy câu lệnh raw SQL (psycopg2) cho:
#           1. CRUD bảng students (id, name, student_code, email, phone, class_id, image, status)
#           2. Đảm bảo toàn vẹn khóa ngoại Students.class_id -> Classes.id
#           3. Kiểm tra trùng lặp các trường duy nhất (student_code, email)
#           4. Quản lý hình ảnh sinh viên: Upload, Hiển thị, Cập nhật và Xóa ảnh
# ============================================================================

from pathlib import Path  # Dùng để biểu diễn đường dẫn file ảnh tuyệt đối trên hệ thống
from typing import Any, Dict, List, Optional  # Các kiểu dữ liệu phục vụ chú thích kiểu (type hints)
from fastapi import HTTPException, UploadFile, status  # Đối tượng file upload và công cụ ném lỗi HTTP
import psycopg2  # Dùng để bắt ngoại lệ ràng buộc CSDL (IntegrityError)

# Import các Pydantic schema đầu vào cho thao tác tạo mới và cập nhật sinh viên
from api.app.schemas.students_schema import StudentCreate, StudentUpdate

# Import các hàm tiện ích xử lý lưu, phân giải đường dẫn và xóa file ảnh trên ổ đĩa
from api.app.utils.file_handler import (
    delete_student_image_file,
    resolve_image_path,
    save_student_image,
)


def _attach_image_url(student_dict: Dict[str, Any], base_url: str = "") -> Dict[str, Any]:
    """
    Hàm nội bộ gắn thêm trường 'image_url' vào dictionary thông tin sinh viên.
    Mục đích: Giúp client/Postman biết ngay URL đầy đủ (vd: http://127.0.0.1:8000/uploads/students/abc.png)
    để xem ảnh trực tiếp thay vì chỉ thấy đường dẫn tương đối trong DB.
    """
    # Lấy đường dẫn ảnh tương đối đang lưu ở cột 'image' trong DB (có thể là None nếu chưa upload)
    image_path = student_dict.get("image")
    # Nếu sinh viên đã có ảnh -> ghép base_url với image_path thành URL hoàn chỉnh
    if image_path:
        # Xóa dấu '/' ở cuối base_url để tránh bị lặp dấu '//' khi ghép chuỗi
        clean_base = base_url.rstrip("/")
        # Tạo image_url đầy đủ nếu có base_url, ngược lại dùng đường dẫn bắt đầu bằng '/'
        student_dict["image_url"] = f"{clean_base}/{image_path.lstrip('/')}" if clean_base else f"/{image_path.lstrip('/')}"
    else:
        # Nếu sinh viên chưa có ảnh -> gán image_url = None
        student_dict["image_url"] = None
    # Trả về dictionary sinh viên đã được bổ sung trường image_url
    return student_dict


def _ensure_class_exists(conn, class_id: int) -> None:
    """
    Hàm nội bộ kiểm tra class_id có tồn tại trong bảng classes hay không.
    Nếu không tồn tại -> ném lỗi HTTP 404 Not Found để báo cho client biết mã lớp không hợp lệ.
    """
    # Mở cursor truy vấn bảng classes
    with conn.cursor() as cur:
        # Chỉ lấy cột id để kiểm tra tồn tại cho nhanh
        cur.execute("SELECT id FROM classes WHERE id = %s;", (class_id,))
        # Nếu không có lớp nào mang id = class_id -> trả về lỗi 404
        if not cur.fetchone():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Không tìm thấy lớp học với class_id = {class_id}.",
            )


def _check_unique_student_fields(
    conn,
    student_code: Optional[str] = None,
    email: Optional[str] = None,
    exclude_student_id: Optional[int] = None,
) -> None:
    """
    Hàm nội bộ kiểm tra tính duy nhất của 'student_code' và 'email' trong bảng students.
    - Khi tạo mới (POST): exclude_student_id = None -> kiểm tra trên toàn bộ bảng.
    - Khi cập nhật (PUT): exclude_student_id = student_id -> bỏ qua chính sinh viên đang sửa
      để tránh báo lỗi trùng với chính mình.
    """
    with conn.cursor() as cur:
        # 1. Kiểm tra trùng mã sinh viên (student_code) nếu được truyền vào
        if student_code is not None:
            if exclude_student_id is not None:
                # Trường hợp cập nhật: tìm sinh viên KHÁC (id <> exclude_student_id) có cùng mã SV
                cur.execute(
                    """
                    SELECT id FROM students
                    WHERE LOWER(student_code) = LOWER(%s) AND id <> %s;
                    """,
                    (student_code, exclude_student_id),
                )
            else:
                # Trường hợp tạo mới: tìm bất kỳ sinh viên nào đã có mã SV này
                cur.execute(
                    """
                    SELECT id FROM students
                    WHERE LOWER(student_code) = LOWER(%s);
                    """,
                    (student_code,),
                )
            # Nếu tìm thấy bản ghi trùng -> ném lỗi 409 Conflict
            if cur.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Mã sinh viên '{student_code}' đã tồn tại.",
                )

        # 2. Kiểm tra trùng địa chỉ email (không phân biệt hoa/thường) nếu được truyền vào
        if email is not None:
            if exclude_student_id is not None:
                # Trường hợp cập nhật: tìm sinh viên KHÁC có cùng email
                cur.execute(
                    """
                    SELECT id FROM students
                    WHERE LOWER(email) = LOWER(%s) AND id <> %s;
                    """,
                    (email, exclude_student_id),
                )
            else:
                # Trường hợp tạo mới: tìm bất kỳ sinh viên nào đã dùng email này
                cur.execute(
                    """
                    SELECT id FROM students
                    WHERE LOWER(email) = LOWER(%s);
                    """,
                    (email,),
                )
            # Nếu email đã bị sử dụng -> ném lỗi 409 Conflict
            if cur.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Email '{email}' đã được sử dụng bởi sinh viên khác.",
                )


def get_all_students(
    conn,
    base_url: str = "",
    class_id: Optional[int] = None,
    status_filter: Optional[str] = None,
    search: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Lấy danh sách sinh viên từ PostgreSQL (JOIN với classes và departments để trả đầy đủ tên lớp, tên khoa).
    Hỗ trợ các bộ lọc tùy chọn:
      - class_id: Lọc sinh viên theo lớp cụ thể
      - status_filter: Lọc theo trạng thái học tập (vd: 'active', 'inactive', 'graduated')
      - search: Tìm kiếm gần đúng theo tên, mã sinh viên hoặc email
    """
    # Tạo list chứa các mảnh điều kiện SQL WHERE và list chứa giá trị tham số truyền vào %s
    conditions: List[str] = []
    params: List[Any] = []

    # Nếu người dùng có lọc theo lớp -> thêm điều kiện s.class_id = %s
    if class_id is not None:
        conditions.append("s.class_id = %s")
        params.append(class_id)

    # Nếu người dùng có lọc theo trạng thái -> so sánh không phân biệt hoa/thường bằng LOWER()
    if status_filter and status_filter.strip():
        conditions.append("LOWER(s.status) = LOWER(%s)")
        params.append(status_filter.strip())

    # Nếu có từ khóa tìm kiếm -> tìm gần đúng trên cả 3 cột: name, student_code và email
    if search and search.strip():
        keyword = f"%{search.strip()}%"
        conditions.append("(s.name ILIKE %s OR s.student_code ILIKE %s OR s.email ILIKE %s)")
        # Phải truyền 3 lần giá trị keyword tương ứng với 3 dấu %s ở trên
        params.extend([keyword, keyword, keyword])

    # Nếu có ít nhất 1 điều kiện lọc thì nối thành 'WHERE đk1 AND đk2...', ngược lại để chuỗi rỗng
    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    # Câu lệnh SQL JOIN 3 bảng: students (s) -> classes (c) -> departments (d)
    # Giúp API trả về đầy đủ cả thông tin lớp và khoa mà sinh viên đang theo học
    query = f"""
        SELECT
            s.id,
            s.name,
            s.student_code,
            s.email,
            s.phone,
            s.class_id,
            c.name AS class_name,
            d.id AS department_id,
            d.name AS department_name,
            s.image,
            s.status
        FROM students s
        INNER JOIN classes c ON s.class_id = c.id
        INNER JOIN departments d ON c.department_id = d.id
        {where_clause}
        ORDER BY s.id ASC;
    """

    # Thực thi câu lệnh SQL với tuple tham số (an toàn tuyệt đối trước SQL Injection)
    with conn.cursor() as cur:
        cur.execute(query, tuple(params))
        rows = cur.fetchall()

    # Chuyển từng dòng sang dict và gắn thêm image_url trước khi trả về cho Router
    return [_attach_image_url(dict(row), base_url) for row in rows]


def get_student_by_id(conn, student_id: int, base_url: str = "") -> Dict[str, Any]:
    """
    Lấy thông tin chi tiết của 1 sinh viên theo khóa chính id (kèm tên lớp và tên khoa).
    Nếu không tìm thấy sinh viên -> ném lỗi HTTP 404 Not Found.
    """
    # Mở cursor truy vấn 1 sinh viên theo s.id kèm thông tin lớp và khoa
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                s.id,
                s.name,
                s.student_code,
                s.email,
                s.phone,
                s.class_id,
                c.name AS class_name,
                d.id AS department_id,
                d.name AS department_name,
                s.image,
                s.status
            FROM students s
            INNER JOIN classes c ON s.class_id = c.id
            INNER JOIN departments d ON c.department_id = d.id
            WHERE s.id = %s;
            """,
            (student_id,),
        )
        # Lấy 1 dòng kết quả đầu tiên (hoặc None nếu không tồn tại)
        student_row = cur.fetchone()

    # Nếu không tìm thấy sinh viên -> báo lỗi 404 Not Found
    if not student_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy sinh viên với id = {student_id}.",
        )

    # Chuyển sang dict, gắn image_url và trả về
    return _attach_image_url(dict(student_row), base_url)


def create_student(conn, payload: StudentCreate, base_url: str = "") -> Dict[str, Any]:
    """
    Thêm mới một sinh viên vào bảng students.
    - Kiểm tra khóa ngoại class_id phải tồn tại trong bảng classes (404 nếu sai).
    - Kiểm tra không trùng student_code và email (409 nếu trùng).
    - Mặc định ban đầu cột image = NULL (ảnh sẽ được upload qua API ảnh riêng).
    """
    # Bước 1: Kiểm tra lớp học (class_id) có tồn tại hay không
    _ensure_class_exists(conn, payload.class_id)
    # Bước 2: Kiểm tra mã sinh viên và email chưa bị trùng với sinh viên nào
    _check_unique_student_fields(conn, student_code=payload.student_code, email=str(payload.email))

    try:
        with conn.cursor() as cur:
            # Bước 3: Chèn bản ghi sinh viên mới và trả về id vừa sinh ra từ SERIAL
            cur.execute(
                """
                INSERT INTO students (name, student_code, email, phone, class_id, image, status)
                VALUES (%s, %s, %s, %s, %s, NULL, %s)
                RETURNING id;
                """,
                (
                    payload.name,
                    payload.student_code,
                    str(payload.email),
                    payload.phone,
                    payload.class_id,
                    payload.status,
                ),
            )
            # Đọc khóa chính id của sinh viên vừa tạo
            created_id = cur.fetchone()["id"]

        # Bước 4: Lưu giao dịch vào PostgreSQL
        conn.commit()
        # Truy vấn lại đầy đủ thông tin sinh viên (kèm class_name, department_name, image_url) để trả JSON
        return get_student_by_id(conn, created_id, base_url=base_url)
    except HTTPException:
        # Hoàn tác giao dịch nếu phát sinh lỗi HTTPException
        conn.rollback()
        raise
    except psycopg2.IntegrityError:
        # Hoàn tác nếu vi phạm ràng buộc duy nhất/khóa ngoại ở mức PostgreSQL
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Không thể tạo sinh viên do trùng mã sinh viên, email hoặc sai khóa ngoại.",
        )


def update_student(conn, student_id: int, payload: StudentUpdate, base_url: str = "") -> Dict[str, Any]:
    """
    Cập nhật thông tin sinh viên theo id.
    Chỉ cập nhật những trường mà client thực sự gửi trong body JSON; các trường không gửi
    sẽ giữ nguyên giá trị hiện tại đang lưu trong DB.
    """
    # Bước 1: Lấy thông tin hiện tại của sinh viên (tự động báo 404 nếu id không tồn tại)
    existing_student = get_student_by_id(conn, student_id, base_url=base_url)

    # Bước 2: model_dump(exclude_unset=True) chỉ lấy các trường thực sự được client gửi lên trong JSON
    update_data = payload.model_dump(exclude_unset=True)
    # Nếu client gửi body rỗng '{}' không có trường nào -> báo lỗi 400 Bad Request
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Vui lòng cung cấp ít nhất một trường thông tin cần cập nhật.",
        )

    # Bước 3: Nếu người dùng đổi class_id -> phải kiểm tra lớp mới có tồn tại trong bảng classes không
    new_class_id = update_data.get("class_id", existing_student["class_id"])
    if "class_id" in update_data:
        _ensure_class_exists(conn, new_class_id)

    # Bước 4: Nếu có sửa student_code hoặc email -> kiểm tra không trùng với sinh viên khác
    new_student_code = update_data.get("student_code")
    new_email = str(update_data["email"]) if "email" in update_data and update_data["email"] is not None else None
    _check_unique_student_fields(
        conn,
        student_code=new_student_code,
        email=new_email,
        exclude_student_id=student_id,
    )

    # Bước 5: Trộn giá trị mới (nếu có) với giá trị cũ để tạo bộ giá trị cuối cùng cho câu lệnh UPDATE
    final_name = update_data.get("name", existing_student["name"])
    final_code = new_student_code if new_student_code is not None else existing_student["student_code"]
    final_email = new_email if new_email is not None else existing_student["email"]
    final_phone = update_data.get("phone", existing_student["phone"])
    final_status = update_data.get("status", existing_student["status"])

    try:
        with conn.cursor() as cur:
            # Bước 6: Thực thi câu lệnh UPDATE cập nhật lại bản ghi sinh viên trong PostgreSQL
            cur.execute(
                """
                UPDATE students
                SET name = %s,
                    student_code = %s,
                    email = %s,
                    phone = %s,
                    class_id = %s,
                    status = %s
                WHERE id = %s;
                """,
                (
                    final_name,
                    final_code,
                    final_email,
                    final_phone,
                    new_class_id,
                    final_status,
                    student_id,
                ),
            )

        # Bước 7: Xác nhận lưu thay đổi xuống PostgreSQL
        conn.commit()
        # Trả về bản ghi mới nhất sau cập nhật
        return get_student_by_id(conn, student_id, base_url=base_url)
    except HTTPException:
        # Hoàn tác giao dịch nếu phát sinh lỗi HTTPException
        conn.rollback()
        raise
    except psycopg2.IntegrityError:
        # Hoàn tác nếu vi phạm ràng buộc duy nhất hoặc khóa ngoại ở mức PostgreSQL
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Không thể cập nhật sinh viên do trùng dữ liệu duy nhất hoặc sai khóa ngoại.",
        )


def delete_student(conn, student_id: int, base_url: str = "") -> Dict[str, Any]:
    """
    Xóa một sinh viên theo id.
    Nếu sinh viên đang có ảnh đại diện lưu trên ổ đĩa thì tự động xóa luôn file ảnh đó
    sau khi xóa DB thành công để tránh tồn đọng file rác trên server.
    """
    # Kiểm tra sinh viên tồn tại và giữ lại dữ liệu để trả về trong response (404 nếu không thấy)
    existing_student = get_student_by_id(conn, student_id, base_url=base_url)

    try:
        with conn.cursor() as cur:
            # Thực thi câu lệnh DELETE xóa bản ghi sinh viên khỏi bảng students
            cur.execute(
                """
                DELETE FROM students
                WHERE id = %s;
                """,
                (student_id,),
            )

        # Xác nhận xóa trong PostgreSQL trước khi xóa file ảnh vật lý (đảm bảo tính nhất quán)
        conn.commit()
        # Nếu sinh viên có đường dẫn ảnh thì gọi hàm tiện ích xóa file ảnh khỏi thư mục uploads/students
        if existing_student.get("image"):
            delete_student_image_file(existing_student["image"])

        # Trả về thông tin sinh viên trước khi xóa
        return existing_student
    except Exception:
        # Nếu xóa trong DB gặp lỗi bất ngờ -> rollback để khôi phục lại trạng thái trước đó
        conn.rollback()
        raise


async def upload_or_update_student_image(
    conn,
    student_id: int,
    file: UploadFile,
    base_url: str = "",
    is_update: bool = False,
) -> Dict[str, Any]:
    """
    Hàm dùng chung xử lý cả upload mới (POST) và cập nhật (PUT) hình ảnh sinh viên:
      1. Xác minh sinh viên tồn tại (404 nếu không có) và lấy đường dẫn ảnh cũ (nếu đã có).
      2. Kiểm tra định dạng, dung lượng và lưu file ảnh mới vào thư mục uploads/students.
      3. Cập nhật cột 'image' trong bảng students thành đường dẫn ảnh mới.
      4. Nếu ghi DB lỗi -> xóa ngay file ảnh mới vừa lưu để không bị file rác.
      5. Nếu ghi DB thành công và trước đó sinh viên có ảnh cũ -> xóa file ảnh cũ trên ổ đĩa.
    """
    # Bước 1: Kiểm tra sinh viên tồn tại và lấy đường dẫn ảnh cũ (nếu có)
    existing_student = get_student_by_id(conn, student_id, base_url=base_url)
    old_image_path = existing_student.get("image")

    # Bước 2: Lưu file ảnh mới xuống ổ đĩa (hàm save_student_image tự validate đuôi file & kích thước <= 5MB)
    new_image_path = await save_student_image(file)

    try:
        with conn.cursor() as cur:
            # Bước 3: Cập nhật đường dẫn ảnh mới vào cột image của sinh viên trong PostgreSQL
            cur.execute(
                """
                UPDATE students
                SET image = %s
                WHERE id = %s;
                """,
                (new_image_path, student_id),
            )
        # Xác nhận lưu đường dẫn ảnh mới vào DB
        conn.commit()
    except Exception:
        # Bước 4: Nếu cập nhật DB bị lỗi -> rollback DB và xóa luôn file ảnh mới vừa lưu
        conn.rollback()
        delete_student_image_file(new_image_path)
        raise

    # Bước 5: Khi DB đã lưu thành công ảnh mới, xóa file ảnh cũ trên ổ đĩa (nếu trước đó đã có ảnh)
    if old_image_path and old_image_path != new_image_path:
        delete_student_image_file(old_image_path)

    # Lấy lại thông tin mới nhất của sinh viên (đã gồm image_url mới)
    updated_student = get_student_by_id(conn, student_id, base_url=base_url)
    # Tùy biến thông báo phản hồi theo phương thức gọi là upload mới (POST) hay cập nhật (PUT)
    action_text = "Cập nhật hình ảnh sinh viên thành công." if is_update else "Upload hình ảnh sinh viên thành công."

    # Trả về dictionary khớp schema StudentImageResponse để Router xuất ra JSON
    return {
        "message": action_text,
        "student_id": updated_student["id"],
        "student_name": updated_student["name"],
        "image": updated_student["image"],
        "image_url": updated_student["image_url"],
        "file_exists": True,
    }


def get_student_image_info(conn, student_id: int, base_url: str = "") -> Dict[str, Any]:
    """
    Lấy thông tin và đường dẫn vật lý của ảnh sinh viên để phục vụ API hiển thị ảnh.
    Kiểm tra đầy đủ 3 điều kiện (trả 404 nếu vi phạm):
      1. Sinh viên có tồn tại trong DB hay không.
      2. Cột image của sinh viên có dữ liệu (khác NULL/rỗng) hay không.
      3. File ảnh vật lý có thực sự tồn tại trên ổ đĩa hay không.
    """
    # Bước 1: Lấy thông tin sinh viên (tự báo 404 nếu không tồn tại sinh viên)
    student = get_student_by_id(conn, student_id, base_url=base_url)
    image_rel_path = student.get("image")

    # Bước 2: Nếu cột image đang là NULL hoặc rỗng -> sinh viên chưa từng upload ảnh
    if not image_rel_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sinh viên id = {student_id} hiện chưa có hình ảnh.",
        )

    # Bước 3: Chuyển đường dẫn tương đối thành đường dẫn tuyệt đối trên ổ đĩa
    abs_path: Path = resolve_image_path(image_rel_path)

    # Kiểm tra file ảnh có thực sự tồn tại trên ổ đĩa và là file thường hay không
    if not abs_path.exists() or not abs_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy file hình ảnh của sinh viên tại '{image_rel_path}'.",
        )

    # Trả về đầy đủ metadata + absolute_path để tầng Router quyết định trả FileResponse hay JSON
    return {
        "message": "Lấy thông tin hình ảnh sinh viên thành công.",
        "student_id": student["id"],
        "student_name": student["name"],
        "image": image_rel_path,
        "image_url": student["image_url"],
        "file_exists": True,
        "absolute_path": abs_path,
    }


def delete_student_image(conn, student_id: int, base_url: str = "") -> Dict[str, Any]:
    """
    Xóa hình ảnh của sinh viên:
      1. Kiểm tra sinh viên tồn tại và hiện đang có ảnh (nếu chưa có ảnh báo 404).
      2. Cập nhật cột image = NULL trong bảng students.
      3. Xóa file ảnh vật lý trên ổ đĩa sau khi DB đã cập nhật thành công.
    """
    # Kiểm tra sinh viên tồn tại (404 nếu không thấy)
    student = get_student_by_id(conn, student_id, base_url=base_url)
    image_rel_path = student.get("image")

    # Nếu sinh viên chưa có ảnh trong DB -> không có ảnh để xóa -> báo 404 Not Found
    if not image_rel_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sinh viên id = {student_id} chưa có hình ảnh để xóa.",
        )

    try:
        with conn.cursor() as cur:
            # Xóa liên kết ảnh trong DB bằng cách đặt cột image về NULL
            cur.execute(
                """
                UPDATE students
                SET image = NULL
                WHERE id = %s;
                """,
                (student_id,),
            )
        # Xác nhận lưu thay đổi xuống PostgreSQL
        conn.commit()
    except Exception:
        # Hoàn tác giao dịch nếu câu lệnh UPDATE bị lỗi
        conn.rollback()
        raise

    # Sau khi DB đã đặt image = NULL thành công, tiến hành xóa file ảnh vật lý trên ổ đĩa
    delete_student_image_file(image_rel_path)

    # Trả về JSON xác nhận đã xóa ảnh thành công
    return {
        "message": "Xóa hình ảnh sinh viên thành công.",
        "student_id": student["id"],
        "student_name": student["name"],
        "image": None,
        "image_url": None,
        "file_exists": False,
    }
