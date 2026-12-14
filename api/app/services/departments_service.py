# ============================================================================
# Module: api/app/services/departments_service.py
# Mục đích: Tầng Service chịu trách nhiệm xử lý toàn bộ nghiệp vụ và thực thi
#           các câu lệnh raw SQL (psycopg2) cho bảng departments (id, name).
#           Tách biệt logic CSDL khỏi tầng Router để code sạch, đúng kiến trúc lớp.
# ============================================================================

from typing import Any, Dict, List, Optional  # Các kiểu dữ liệu phục vụ chú thích kiểu (type hints)
from fastapi import HTTPException, status  # Dùng để ném ngoại lệ HTTP (404, 409...) trả về JSON lỗi chuẩn
import psycopg2  # Dùng để bắt lớp ngoại lệ IntegrityError khi vi phạm ràng buộc ở tầng PostgreSQL


def get_all_departments(conn, search: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Lấy danh sách tất cả các khoa từ bảng departments, sắp xếp theo id tăng dần.
    Nếu có truyền tham số 'search', lọc gần đúng theo tên khoa (không phân biệt hoa/thường).
    """
    # Mở cursor từ kết nối PostgreSQL; khối 'with' đảm bảo cursor được đóng tự động sau khi dùng
    with conn.cursor() as cur:
        # Kiểm tra xem người dùng có nhập từ khóa tìm kiếm khác rỗng hay không
        if search and search.strip():
            # Bọc từ khóa bằng '%' ở 2 đầu để dùng với toán tử ILIKE (tìm kiếm chứa chuỗi con)
            keyword = f"%{search.strip()}%"
            # Thực thi câu lệnh SQL SELECT có điều kiện WHERE và truyền tham số dạng tuple (keyword,)
            # Lưu ý: Dùng placeholder %s để psycopg2 escape an toàn, chống lỗ hổng SQL Injection
            cur.execute(
                """
                SELECT id, name
                FROM departments
                WHERE name ILIKE %s
                ORDER BY id ASC;
                """,
                (keyword,),
            )
        else:
            # Nếu không có từ khóa tìm kiếm -> lấy toàn bộ bản ghi trong bảng departments
            cur.execute(
                """
                SELECT id, name
                FROM departments
                ORDER BY id ASC;
                """
            )
        # Lấy toàn bộ các dòng kết quả (mỗi dòng là một RealDictRow có key là tên cột)
        rows = cur.fetchall()
    # Ép kiểu từng RealDictRow sang dict chuẩn Python để tầng Router trả về JSON
    return [dict(row) for row in rows]


def get_department_by_id(conn, department_id: int) -> Dict[str, Any]:
    """
    Tìm và trả về thông tin chi tiết của 1 khoa theo khóa chính id.
    Nếu không tìm thấy bản ghi nào thì ném lỗi HTTP 404 Not Found.
    """
    # Mở cursor thực thi truy vấn tìm đúng 1 khoa theo id
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, name
            FROM departments
            WHERE id = %s;
            """,
            (department_id,),
        )
        # fetchone() trả về dòng đầu tiên tìm được, hoặc None nếu không có khoa nào mang id này
        department = cur.fetchone()

    # Nếu kết quả là None (không tìm thấy) -> ném lỗi HTTP 404 kèm thông báo chi tiết dạng JSON
    if not department:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy khoa với id = {department_id}.",
        )

    # Chuyển đối tượng RealDictRow sang dict chuẩn và trả về
    return dict(department)


def create_department(conn, name: str) -> Dict[str, Any]:
    """
    Thêm mới một khoa vào bảng departments.
    - Kiểm tra tên khoa không được trùng với khoa đã có (409 Conflict).
    - Dùng RETURNING id, name để lấy ngay dữ liệu bản ghi vừa tạo mà không cần SELECT lại.
    """
    try:
        with conn.cursor() as cur:
            # Bước 1: Kiểm tra xem đã có khoa nào trùng tên (dùng LOWER để so sánh không phân biệt hoa/thường)
            cur.execute(
                """
                SELECT id FROM departments WHERE LOWER(name) = LOWER(%s);
                """,
                (name,),
            )
            # Nếu cur.fetchone() khác None nghĩa là tên khoa đã tồn tại -> ném lỗi 409 Conflict
            if cur.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Khoa '{name}' đã tồn tại trong hệ thống.",
                )

            # Bước 2: Chèn bản ghi mới vào bảng departments; RETURNING trả về ngay id tự tăng và name
            cur.execute(
                """
                INSERT INTO departments (name)
                VALUES (%s)
                RETURNING id, name;
                """,
                (name,),
            )
            # Đọc dữ liệu dòng vừa được INSERT từ mệnh đề RETURNING
            new_department = cur.fetchone()

        # Bước 3: Xác nhận (commit) giao dịch để lưu vĩnh viễn dữ liệu mới vào PostgreSQL
        conn.commit()
        # Trả về dict thông tin khoa vừa tạo
        return dict(new_department)
    except HTTPException:
        # Nếu là lỗi nghiệp vụ do ta chủ động raise -> rollback giao dịch và ném tiếp cho FastAPI trả JSON lỗi
        conn.rollback()
        raise
    except psycopg2.IntegrityError:
        # Phòng ngừa trường hợp 2 request gửi đồng thời gây vi phạm ràng buộc UNIQUE ở mức DB
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Khoa '{name}' đã tồn tại.",
        )


def update_department(conn, department_id: int, name: str) -> Dict[str, Any]:
    """
    Cập nhật tên khoa theo id.
    - Bước 1: Kiểm tra khoa cần cập nhật có tồn tại không (nếu không báo 404).
    - Bước 2: Kiểm tra tên mới có trùng với khoa khác hay không (nếu trùng báo 409).
    - Bước 3: Thực thi câu lệnh UPDATE và trả về dữ liệu mới nhất.
    """
    # Gọi hàm get_department_by_id để xác minh khoa có tồn tại (hàm này tự ném 404 nếu không thấy)
    get_department_by_id(conn, department_id)

    try:
        with conn.cursor() as cur:
            # Kiểm tra tên khoa mới có đang thuộc về một bản ghi khoa khác (id <> department_id) không
            cur.execute(
                """
                SELECT id FROM departments
                WHERE LOWER(name) = LOWER(%s) AND id <> %s;
                """,
                (name, department_id),
            )
            # Nếu có bản ghi khác trùng tên -> báo lỗi 409 Conflict
            if cur.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Tên khoa '{name}' đã được sử dụng bởi khoa khác.",
                )

            # Cập nhật cột name cho đúng bản ghi có id = department_id và trả về bản ghi sau cập nhật
            cur.execute(
                """
                UPDATE departments
                SET name = %s
                WHERE id = %s
                RETURNING id, name;
                """,
                (name, department_id),
            )
            # Đọc dòng dữ liệu đã được cập nhật
            updated_department = cur.fetchone()

        # Lưu thay đổi xuống PostgreSQL
        conn.commit()
        # Trả về dict thông tin khoa sau khi cập nhật
        return dict(updated_department)
    except HTTPException:
        # Hoàn tác giao dịch nếu phát sinh HTTPException
        conn.rollback()
        raise
    except psycopg2.IntegrityError:
        # Hoàn tác nếu vi phạm ràng buộc duy nhất từ PostgreSQL
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Tên khoa '{name}' đã tồn tại.",
        )


def delete_department(conn, department_id: int) -> Dict[str, Any]:
    """
    Xóa một khoa khỏi bảng departments theo id.
    - Kiểm tra khoa tồn tại (404 nếu không thấy).
    - Kiểm tra khóa ngoại: Nếu đang có lớp học thuộc khoa này thì chặn xóa và báo 409 Conflict.
    """
    # Kiểm tra khoa tồn tại và lưu lại dữ liệu khoa để trả về trong response sau khi xóa
    existing_department = get_department_by_id(conn, department_id)

    try:
        with conn.cursor() as cur:
            # Đếm số lượng lớp học trong bảng classes đang có department_id trỏ tới khoa này
            cur.execute(
                """
                SELECT COUNT(*) AS total_classes
                FROM classes
                WHERE department_id = %s;
                """,
                (department_id,),
            )
            # Đọc kết quả đếm (key 'total_classes' do đặt alias AS total_classes)
            count_row = cur.fetchone()
            # Nếu vẫn còn lớp học trực thuộc -> không cho xóa để bảo vệ ràng buộc khóa ngoại
            if count_row and count_row["total_classes"] > 0:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Không thể xóa khoa id = {department_id} vì đang có "
                        f"{count_row['total_classes']} lớp học trực thuộc khoa này."
                    ),
                )

            # Khi không còn lớp nào tham chiếu -> thực thi câu lệnh DELETE xóa khoa theo id
            cur.execute(
                """
                DELETE FROM departments
                WHERE id = %s;
                """,
                (department_id,),
            )

        # Xác nhận lưu thao tác xóa xuống PostgreSQL
        conn.commit()
        # Trả về thông tin khoa vừa bị xóa
        return existing_department
    except HTTPException:
        # Hoàn tác giao dịch nếu gặp lỗi HTTPException
        conn.rollback()
        raise
    except psycopg2.IntegrityError:
        # Phòng ngừa trường hợp PostgreSQL ném lỗi vi phạm khóa ngoại (ON DELETE RESTRICT)
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Không thể xóa khoa id = {department_id} do đang có dữ liệu lớp học liên kết.",
        )
