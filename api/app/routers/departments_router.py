# ============================================================================
# Module: api/app/routers/departments_router.py
# Mục đích: Tầng Router tiếp nhận HTTP Request và trả HTTP Response dạng JSON
#           cho tài nguyên Departments (Khoa):
#             - GET    /departments              : Lấy danh sách khoa
#             - GET    /departments/{id}         : Lấy chi tiết 1 khoa
#             - POST   /departments              : Tạo mới khoa
#             - PUT    /departments/{id}         : Cập nhật khoa
#             - DELETE /departments/{id}         : Xóa khoa
# ============================================================================

from typing import Optional  # Kiểu tham số tùy chọn (có thể truyền hoặc bỏ qua)
from fastapi import APIRouter, Depends, Query, status  # Công cụ định nghĩa route, dependency và mã HTTP

from api.app.config.database import get_db  # Dependency tự động mở/đóng kết nối PostgreSQL cho mỗi request
from api.app.schemas.departments_schema import (  # Import các Pydantic schema chuẩn hóa đầu vào và đầu ra
    DepartmentCreate,
    DepartmentDeleteResponse,
    DepartmentListResponse,
    DepartmentSingleResponse,
    DepartmentUpdate,
)
from api.app.services import departments_service  # Import tầng service thực thi logic nghiệp vụ và SQL

# Khởi tạo APIRouter với tiền tố URL '/departments' và nhóm tài liệu Swagger 'Departments'
router = APIRouter(prefix="/departments", tags=["Departments"])


# Định nghĩa endpoint GET /departments (lấy danh sách khoa)
@router.get(
    "",  # Ghép với prefix '/departments' thành đường dẫn '/departments'
    response_model=DepartmentListResponse,  # Chuẩn hóa cấu trúc JSON trả về theo schema DepartmentListResponse
    status_code=status.HTTP_200_OK,  # Mã HTTP trả về khi thành công là 200 OK
    summary="Lấy danh sách tất cả các khoa",  # Tiêu đề ngắn hiển thị trên Swagger
)
def list_departments(
    # Tham số query ?search=... (không bắt buộc, mặc định None) dùng để tìm khoa theo tên
    search: Optional[str] = Query(default=None, description="Từ khóa tìm kiếm theo tên khoa"),
    # FastAPI tự động gọi get_db() để cấp kết nối PostgreSQL 'conn' và đóng lại sau khi hàm chạy xong
    conn=Depends(get_db),
):
    """
    API GET /departments:
    - Trả về danh sách toàn bộ các khoa trong bảng departments dưới dạng JSON.
    - Có thể truyền thêm ?search=... để lọc theo tên khoa.
    """
    # Ủy quyền cho tầng service thực thi câu lệnh SELECT lấy danh sách khoa
    departments = departments_service.get_all_departments(conn, search=search)
    # Trả về dictionary để FastAPI tự động serialize thành JSON
    return {
        "message": "Lấy danh sách khoa thành công.",  # Thông báo trạng thái
        "total": len(departments),  # Đếm tổng số khoa trả về
        "data": departments,  # Danh sách các bản ghi khoa
    }


# Định nghĩa endpoint GET /departments/{department_id} (xem chi tiết 1 khoa)
@router.get(
    "/{department_id}",  # Đường dẫn động nhận tham số nguyên department_id từ URL
    response_model=DepartmentSingleResponse,  # Chuẩn hóa JSON trả về 1 bản ghi khoa
    status_code=status.HTTP_200_OK,  # Mã thành công 200 OK
    summary="Lấy thông tin chi tiết một khoa theo ID",
)
def get_department(department_id: int, conn=Depends(get_db)):
    """
    API GET /departments/{department_id}:
    - Trả về JSON thông tin 1 khoa theo ID (200 OK), hoặc lỗi 404 nếu không tồn tại.
    """
    # Gọi service tìm khoa theo ID; nếu không có thì service tự ném lỗi 404
    department = departments_service.get_department_by_id(conn, department_id)
    # Trả về JSON chứa thông tin chi tiết khoa
    return {
        "message": "Lấy thông tin khoa thành công.",
        "data": department,
    }


# Định nghĩa endpoint POST /departments (tạo mới 1 khoa)
@router.post(
    "",  # Đường dẫn '/departments'
    response_model=DepartmentSingleResponse,  # Schema JSON phản hồi cho 1 khoa vừa tạo
    status_code=status.HTTP_201_CREATED,  # Chuẩn REST API: tạo tài nguyên mới trả về 201 Created
    summary="Tạo mới một khoa",
)
def create_department(payload: DepartmentCreate, conn=Depends(get_db)):
    """
    API POST /departments:
    - Nhận JSON {"name": "..."} -> FastAPI kiểm tra hợp lệ qua DepartmentCreate -> lưu vào PostgreSQL.
    - Trả về mã 201 Created cùng dữ liệu khoa vừa tạo.
    """
    # Gọi service thêm khoa mới vào DB (tự kiểm tra trùng tên và báo 409 nếu trùng)
    new_department = departments_service.create_department(conn, name=payload.name)
    # Trả về JSON xác nhận tạo mới thành công
    return {
        "message": "Tạo mới khoa thành công.",
        "data": new_department,
    }


# Định nghĩa endpoint PUT /departments/{department_id} (cập nhật thông tin khoa)
@router.put(
    "/{department_id}",  # Nhận ID khoa cần sửa từ URL
    response_model=DepartmentSingleResponse,  # Schema JSON trả về bản ghi sau cập nhật
    status_code=status.HTTP_200_OK,  # Mã thành công 200 OK
    summary="Cập nhật thông tin khoa theo ID",
)
def update_department(department_id: int, payload: DepartmentUpdate, conn=Depends(get_db)):
    """
    API PUT /departments/{department_id}:
    - Cập nhật tên khoa theo ID.
    - Trả về 200 OK kèm dữ liệu sau cập nhật, 404 nếu không thấy ID, 409 nếu trùng tên khoa khác.
    """
    # Gọi service kiểm tra tồn tại, kiểm tra trùng tên và UPDATE bản ghi trong PostgreSQL
    updated_department = departments_service.update_department(conn, department_id, name=payload.name)
    # Trả về JSON dữ liệu khoa sau khi cập nhật
    return {
        "message": "Cập nhật khoa thành công.",
        "data": updated_department,
    }


# Định nghĩa endpoint DELETE /departments/{department_id} (xóa 1 khoa)
@router.delete(
    "/{department_id}",  # Nhận ID khoa cần xóa từ URL
    response_model=DepartmentDeleteResponse,  # Schema JSON xác nhận xóa
    status_code=status.HTTP_200_OK,  # Mã thành công 200 OK
    summary="Xóa một khoa theo ID",
)
def delete_department(department_id: int, conn=Depends(get_db)):
    """
    API DELETE /departments/{department_id}:
    - Xóa khoa theo ID nếu không còn lớp học nào trực thuộc.
    - Trả về 200 OK nếu xóa thành công, 404 nếu không thấy, 409 nếu đang có lớp tham chiếu.
    """
    # Gọi service kiểm tra ràng buộc khóa ngoại ở bảng classes và xóa khoa
    deleted_department = departments_service.delete_department(conn, department_id)
    # Trả về JSON xác nhận ID và thông tin khoa vừa bị xóa
    return {
        "message": "Xóa khoa thành công.",
        "deleted_id": department_id,
        "data": deleted_department,
    }
