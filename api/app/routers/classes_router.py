# ============================================================================
# Module: api/app/routers/classes_router.py
# Mục đích: Tầng Router tiếp nhận HTTP Request và trả HTTP Response dạng JSON
#           cho tài nguyên Classes (Lớp học), liên kết khóa ngoại tới Departments.id:
#             - GET    /classes          : Lấy danh sách lớp (hỗ trợ lọc ?department_id=)
#             - GET    /classes/{id}     : Lấy chi tiết 1 lớp
#             - POST   /classes          : Tạo mới lớp
#             - PUT    /classes/{id}     : Cập nhật lớp
#             - DELETE /classes/{id}     : Xóa lớp
# ============================================================================

from typing import Optional  # Kiểu dữ liệu tùy chọn cho tham số lọc
from fastapi import APIRouter, Depends, Query, status  # Công cụ tạo router, dependency và mã HTTP

from api.app.config.database import get_db  # Dependency mở/đóng kết nối PostgreSQL cho mỗi request
from api.app.schemas.classes_schema import (  # Import các schema validate dữ liệu và chuẩn hóa JSON
    ClassCreate,
    ClassDeleteResponse,
    ClassListResponse,
    ClassSingleResponse,
    ClassUpdate,
)
from api.app.services import classes_service  # Import tầng service xử lý nghiệp vụ và SQL cho Classes

# Khởi tạo APIRouter với tiền tố '/classes' và nhóm phân loại Swagger 'Classes'
router = APIRouter(prefix="/classes", tags=["Classes"])


# Định nghĩa endpoint GET /classes (lấy danh sách lớp học)
@router.get(
    "",  # Ghép với prefix '/classes' thành '/classes'
    response_model=ClassListResponse,  # Chuẩn hóa JSON trả về danh sách lớp học
    status_code=status.HTTP_200_OK,  # Mã HTTP thành công 200 OK
    summary="Lấy danh sách tất cả các lớp học",
)
def list_classes(
    # Tham số query ?department_id=... (không bắt buộc, nếu truyền phải > 0) để lọc lớp theo khoa
    department_id: Optional[int] = Query(default=None, gt=0, description="Lọc danh sách lớp theo ID khoa"),
    # Inject kết nối PostgreSQL từ dependency get_db
    conn=Depends(get_db),
):
    """
    API GET /classes:
    - Trả về danh sách lớp học (kèm tên khoa tương ứng) dưới dạng JSON.
    - Hỗ trợ tham số lọc tùy chọn ?department_id=...
    """
    # Gọi tầng service lấy danh sách lớp học (JOIN với bảng departments)
    classes = classes_service.get_all_classes(conn, department_id=department_id)
    # Trả về JSON gồm thông báo, tổng số lượng và danh sách các lớp
    return {
        "message": "Lấy danh sách lớp học thành công.",
        "total": len(classes),
        "data": classes,
    }


# Định nghĩa endpoint GET /classes/{class_id} (xem chi tiết 1 lớp học)
@router.get(
    "/{class_id}",  # Đường dẫn động nhận class_id kiểu số nguyên từ URL
    response_model=ClassSingleResponse,  # Chuẩn hóa JSON chi tiết 1 lớp học
    status_code=status.HTTP_200_OK,
    summary="Lấy thông tin chi tiết một lớp học theo ID",
)
def get_class(class_id: int, conn=Depends(get_db)):
    """
    API GET /classes/{class_id}:
    - Trả về JSON chi tiết 1 lớp học (200 OK), hoặc 404 nếu không tìm thấy.
    """
    # Gọi tầng service truy vấn chi tiết lớp theo class_id (tự ném 404 nếu không thấy)
    class_item = classes_service.get_class_by_id(conn, class_id)
    # Trả về JSON thông tin chi tiết lớp học
    return {
        "message": "Lấy thông tin lớp học thành công.",
        "data": class_item,
    }


# Định nghĩa endpoint POST /classes (tạo mới 1 lớp học)
@router.post(
    "",  # Đường dẫn '/classes'
    response_model=ClassSingleResponse,  # Schema JSON phản hồi lớp vừa tạo
    status_code=status.HTTP_201_CREATED,  # Mã 201 Created khi thêm mới bản ghi thành công
    summary="Tạo mới một lớp học",
)
def create_class(payload: ClassCreate, conn=Depends(get_db)):
    """
    API POST /classes:
    - Nhận JSON {"name": "...", "department_id": ...}.
    - Kiểm tra department_id có tồn tại trong Departments không, sau đó lưu vào bảng Classes.
    - Trả về 201 Created cùng dữ liệu lớp vừa tạo.
    """
    # Gọi tầng service xác minh khoa tồn tại, kiểm tra trùng tên lớp và INSERT vào DB
    new_class = classes_service.create_class(
        conn,
        name=payload.name,
        department_id=payload.department_id,
    )
    # Trả về JSON xác nhận tạo lớp học thành công
    return {
        "message": "Tạo mới lớp học thành công.",
        "data": new_class,
    }


# Định nghĩa endpoint PUT /classes/{class_id} (cập nhật thông tin lớp học)
@router.put(
    "/{class_id}",  # Nhận ID lớp cần sửa từ URL
    response_model=ClassSingleResponse,
    status_code=status.HTTP_200_OK,
    summary="Cập nhật thông tin lớp học theo ID",
)
def update_class(class_id: int, payload: ClassUpdate, conn=Depends(get_db)):
    """
    API PUT /classes/{class_id}:
    - Cập nhật tên lớp và/hoặc department_id cho lớp theo ID.
    - Trả về 200 OK kèm dữ liệu lớp sau cập nhật.
    """
    # Gọi tầng service cập nhật name và/hoặc department_id cho lớp tương ứng
    updated_class = classes_service.update_class(
        conn,
        class_id=class_id,
        name=payload.name,
        department_id=payload.department_id,
    )
    # Trả về JSON dữ liệu lớp sau cập nhật
    return {
        "message": "Cập nhật lớp học thành công.",
        "data": updated_class,
    }


# Định nghĩa endpoint DELETE /classes/{class_id} (xóa 1 lớp học)
@router.delete(
    "/{class_id}",  # Nhận ID lớp cần xóa từ URL
    response_model=ClassDeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Xóa một lớp học theo ID",
)
def delete_class(class_id: int, conn=Depends(get_db)):
    """
    API DELETE /classes/{class_id}:
    - Xóa lớp học theo ID nếu không còn sinh viên nào thuộc lớp này.
    - Trả về 200 OK khi xóa thành công, 404 nếu không thấy lớp, 409 nếu đang có sinh viên liên kết.
    """
    # Gọi tầng service kiểm tra khóa ngoại ở bảng students và xóa lớp khỏi PostgreSQL
    deleted_class = classes_service.delete_class(conn, class_id)
    # Trả về JSON xác nhận ID và thông tin lớp vừa xóa
    return {
        "message": "Xóa lớp học thành công.",
        "deleted_id": class_id,
        "data": deleted_class,
    }
