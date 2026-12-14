# ============================================================================
# Module: api/app/services/classes_service.py
# Mục đích: Tầng Service chịu trách nhiệm xử lý nghiệp vụ và chạy raw SQL (psycopg2)
#           cho bảng classes (id, name, department_id), đảm bảo toàn vẹn khóa ngoại
#           Classes.department_id -> Departments.id trong mọi thao tác CRUD.
# ============================================================================

from typing import Any, Dict, List, Optional  # Các kiểu gợi ý giúp code rõ ràng đầu vào/đầu ra
from fastapi import HTTPException, status  # Dùng để trả mã lỗi HTTP (400, 404, 409) dạng JSON
import psycopg2  # Bắt ngoại lệ IntegrityError khi vi phạm ràng buộc khóa ngoại hoặc duy nhất của PostgreSQL


def _ensure_department_exists(conn, department_id: int) -> None:
    """
    Hàm nội bộ kiểm tra department_id có tồn tại trong bảng departments hay không.
    Mục đích: Trước khi thêm mới hoặc đổi khoa cho một lớp học, phải xác minh khoa đó
    có thật trong DB để trả về lỗi 404 rõ ràng thay vì lỗi 500 từ PostgreSQL.
    """
    # Mở cursor để kiểm tra sự tồn tại của bản ghi khoa
    with conn.cursor() as cur:
        # Chỉ cần SELECT cột id để kiểm tra tồn tại cho nhẹ hiệu năng
        cur.execute("SELECT id FROM departments WHERE id = %s;", (department_id,))
        # Nếu fetchone() trả về None -> không tồn tại khoa có id này -> ném lỗi 404 Not Found
        if not cur.fetchone():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Không tìm thấy khoa với department_id = {department_id}.",
            )


def get_all_classes(conn, department_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """
    Lấy danh sách tất cả các lớp học từ bảng classes.
    Kết hợp INNER JOIN với bảng departments để lấy thêm tên khoa (department_name),
    giúp kết quả JSON trả về cho Postman đầy đủ và dễ đọc hơn.
    Hỗ trợ lọc theo department_id nếu người dùng truyền query parameter.
    """
    # Mở cursor thực thi câu truy vấn SELECT
    with conn.cursor() as cur:
        # Nếu có truyền tham số lọc department_id -> chỉ lấy các lớp thuộc khoa đó
        if department_id is not None:
            cur.execute(
                """
                SELECT c.id, c.name, c.department_id, d.name AS department_name
                FROM classes c
                INNER JOIN departments d ON c.department_id = d.id
                WHERE c.department_id = %s
                ORDER BY c.id ASC;
                """,
                (department_id,),
            )
        else:
            # Nếu không lọc -> lấy toàn bộ các lớp học kèm tên khoa, sắp xếp theo id lớp tăng dần
            cur.execute(
                """
                SELECT c.id, c.name, c.department_id, d.name AS department_name
                FROM classes c
                INNER JOIN departments d ON c.department_id = d.id
                ORDER BY c.id ASC;
                """
            )
        # Đọc toàn bộ danh sách các dòng kết quả từ cursor
        rows = cur.fetchall()

    # Chuyển từng RealDictRow sang dict chuẩn Python để trả về tầng router
    return [dict(row) for row in rows]


def get_class_by_id(conn, class_id: int) -> Dict[str, Any]:
    """
    Lấy thông tin chi tiết 1 lớp học theo khóa chính id (có kèm tên khoa).
    Nếu không tồn tại lớp với id tương ứng thì ném lỗi HTTP 404 Not Found.
    """
    # Mở cursor truy vấn đúng 1 lớp học theo c.id kèm INNER JOIN lấy d.name
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT c.id, c.name, c.department_id, d.name AS department_name
            FROM classes c
            INNER JOIN departments d ON c.department_id = d.id
            WHERE c.id = %s;
            """,
            (class_id,),
        )
        # Đọc 1 dòng kết quả đầu tiên (hoặc None nếu không tồn tại)
        class_row = cur.fetchone()

    # Nếu không tìm thấy bản ghi lớp học nào -> báo lỗi 404 Not Found
    if not class_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy lớp học với id = {class_id}.",
        )

    # Chuyển RealDictRow sang dict chuẩn và trả về
    return dict(class_row)


def create_class(conn, name: str, department_id: int) -> Dict[str, Any]:
    """
    Tạo mới một lớp học trong bảng classes.
    - Bước 1: Xác minh khóa ngoại department_id có tồn tại trong bảng departments.
    - Bước 2: Kiểm tra không trùng tên lớp trong cùng một khoa.
    - Bước 3: Chèn bản ghi mới và trả về thông tin chi tiết lớp vừa tạo (kèm department_name).
    """
    # Xác minh khoa tồn tại trước khi chèn bản ghi lớp (nếu không có khoa sẽ báo 404)
    _ensure_department_exists(conn, department_id)

    try:
        with conn.cursor() as cur:
            # Kiểm tra xem trong cùng khoa (department_id) đã có lớp nào trùng tên chưa
            cur.execute(
                """
                SELECT id FROM classes
                WHERE LOWER(name) = LOWER(%s) AND department_id = %s;
                """,
                (name, department_id),
            )
            # Nếu đã tồn tại lớp trùng tên trong cùng khoa -> báo lỗi 409 Conflict
            if cur.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Lớp '{name}' đã tồn tại trong khoa id = {department_id}.",
                )

            # Chèn bản ghi lớp mới vào bảng classes và dùng RETURNING id để lấy khóa chính vừa sinh
            cur.execute(
                """
                INSERT INTO classes (name, department_id)
                VALUES (%s, %s)
                RETURNING id;
                """,
                (name, department_id),
            )
            # Đọc giá trị cột id của lớp vừa thêm
            created_id = cur.fetchone()["id"]

        # Xác nhận lưu bản ghi lớp mới vào PostgreSQL
        conn.commit()
        # Gọi get_class_by_id() để lấy đầy đủ cả department_name trả về trong JSON
        return get_class_by_id(conn, created_id)
    except HTTPException:
        # Hoàn tác giao dịch nếu phát sinh lỗi nghiệp vụ (404/409)
        conn.rollback()
        raise
    except psycopg2.IntegrityError:
        # Hoàn tác nếu vi phạm ràng buộc duy nhất/khóa ngoại ở mức PostgreSQL
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Không thể tạo lớp '{name}' do vi phạm ràng buộc dữ liệu.",
        )


def update_class(
    conn,
    class_id: int,
    name: Optional[str] = None,
    department_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Cập nhật thông tin lớp học theo id.
    Hỗ trợ cập nhật từng phần: nếu chỉ truyền name hoặc chỉ truyền department_id,
    trường còn lại sẽ giữ nguyên giá trị cũ trong cơ sở dữ liệu.
    """
    # Kiểm tra lớp cần sửa có tồn tại không và lấy dữ liệu hiện tại của lớp đó (404 nếu không thấy)
    existing_class = get_class_by_id(conn, class_id)

    # Nếu client gửi JSON rỗng (cả name và department_id đều là None) -> báo lỗi 400 Bad Request
    if name is None and department_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Vui lòng cung cấp ít nhất một thông tin cần cập nhật (name hoặc department_id).",
        )

    # Xác định tên lớp cuối cùng: dùng tên mới nếu có truyền, ngược lại giữ tên cũ
    new_name = name if name is not None else existing_class["name"]
    # Xác định department_id cuối cùng: dùng id mới nếu có truyền, ngược lại giữ id cũ
    new_department_id = department_id if department_id is not None else existing_class["department_id"]

    # Nếu người dùng muốn chuyển lớp sang một khoa khác (có truyền department_id mới) -> kiểm tra khoa mới tồn tại
    if department_id is not None:
        _ensure_department_exists(conn, new_department_id)

    try:
        with conn.cursor() as cur:
            # Kiểm tra xem cặp (new_name, new_department_id) có bị trùng với một lớp khác (id <> class_id) không
            cur.execute(
                """
                SELECT id FROM classes
                WHERE LOWER(name) = LOWER(%s)
                  AND department_id = %s
                  AND id <> %s;
                """,
                (new_name, new_department_id, class_id),
            )
            # Nếu trùng với lớp khác -> báo lỗi 409 Conflict
            if cur.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Lớp '{new_name}' đã tồn tại trong khoa id = {new_department_id}.",
                )

            # Thực thi câu lệnh UPDATE cập nhật tên lớp và mã khoa cho lớp có id = class_id
            cur.execute(
                """
                UPDATE classes
                SET name = %s,
                    department_id = %s
                WHERE id = %s;
                """,
                (new_name, new_department_id, class_id),
            )

        # Lưu thay đổi xuống cơ sở dữ liệu PostgreSQL
        conn.commit()
        # Truy vấn lại bản ghi mới nhất (kèm tên khoa mới nếu có đổi khoa) để trả về JSON
        return get_class_by_id(conn, class_id)
    except HTTPException:
        # Hoàn tác nếu gặp lỗi HTTPException
        conn.rollback()
        raise
    except psycopg2.IntegrityError:
        # Hoàn tác nếu vi phạm ràng buộc duy nhất hoặc khóa ngoại ở mức PostgreSQL
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Không thể cập nhật lớp học do vi phạm ràng buộc dữ liệu.",
        )


def delete_class(conn, class_id: int) -> Dict[str, Any]:
    """
    Xóa một lớp học khỏi bảng classes theo id.
    - Kiểm tra lớp tồn tại (404 nếu không thấy).
    - Kiểm tra khóa ngoại Students.class_id: Nếu lớp vẫn còn sinh viên đang theo học
      thì chặn xóa và trả về lỗi 409 Conflict kèm số lượng sinh viên liên quan.
    """
    # Xác minh lớp tồn tại và lưu lại thông tin lớp trước khi xóa để trả về trong response
    existing_class = get_class_by_id(conn, class_id)

    try:
        with conn.cursor() as cur:
            # Đếm số sinh viên trong bảng students đang tham chiếu tới class_id này
            cur.execute(
                """
                SELECT COUNT(*) AS total_students
                FROM students
                WHERE class_id = %s;
                """,
                (class_id,),
            )
            # Đọc kết quả đếm số sinh viên
            count_row = cur.fetchone()
            # Nếu có từ 1 sinh viên trở lên thuộc lớp này -> cấm xóa, trả về lỗi 409 Conflict
            if count_row and count_row["total_students"] > 0:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Không thể xóa lớp id = {class_id} vì đang có "
                        f"{count_row['total_students']} sinh viên thuộc lớp này."
                    ),
                )

            # Khi lớp không còn sinh viên nào -> thực thi câu lệnh DELETE xóa lớp khỏi bảng classes
            cur.execute(
                """
                DELETE FROM classes
                WHERE id = %s;
                """,
                (class_id,),
            )

        # Xác nhận lưu thao tác xóa xuống PostgreSQL
        conn.commit()
        # Trả về thông tin lớp vừa bị xóa
        return existing_class
    except HTTPException:
        # Hoàn tác giao dịch nếu phát sinh HTTPException
        conn.rollback()
        raise
    except psycopg2.IntegrityError:
        # Phòng ngừa trường hợp PostgreSQL chặn xóa do vi phạm khóa ngoại
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Không thể xóa lớp id = {class_id} do đang có sinh viên liên kết.",
        )
