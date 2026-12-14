# ============================================================================
# Module: api/app/routers/students_router.py
# Mục đích: Tầng Router định nghĩa toàn bộ API endpoint cho tài nguyên Students:
#           1. Nhóm API CRUD Sinh viên (trả về JSON):
#              - GET    /students       : Lấy danh sách sinh viên (hỗ trợ lọc & tìm kiếm)
#              - GET    /students/{id}  : Lấy chi tiết 1 sinh viên
#              - POST   /students       : Tạo mới sinh viên
#              - PUT    /students/{id}  : Cập nhật thông tin sinh viên
#              - DELETE /students/{id}  : Xóa sinh viên (và xóa luôn file ảnh nếu có)
#           2. Nhóm API Quản lý hình ảnh sinh viên:
#              - POST   /students/{id}/image      : Upload ảnh sinh viên (multipart/form-data -> JSON)
#              - GET    /students/{id}/image      : Hiển thị ảnh trực tiếp (hoặc JSON nếu ?as_json=true)
#              - GET    /students/{id}/image/info : Lấy metadata ảnh dạng JSON
#              - PUT    /students/{id}/image      : Cập nhật ảnh mới & xóa ảnh cũ (trả về JSON)
#              - DELETE /students/{id}/image      : Xóa ảnh trên ổ đĩa và đặt image = NULL (JSON)
# ============================================================================

from typing import Optional  # Kiểu dữ liệu tùy chọn cho các query filter
from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status  # Công cụ tạo API & xử lý upload file
from fastapi.responses import FileResponse  # Lớp phản hồi trả về file ảnh trực tiếp cho Postman Preview/trình duyệt

from api.app.config.database import get_db  # Dependency cấp kết nối PostgreSQL cho mỗi request
from api.app.schemas.students_schema import (  # Các Pydantic schema chuẩn hóa request và response JSON
    StudentCreate,
    StudentDeleteResponse,
    StudentImageResponse,
    StudentListResponse,
    StudentSingleResponse,
    StudentUpdate,
)
from api.app.services import students_service  # Import tầng service xử lý nghiệp vụ và SQL cho Students

# Khởi tạo APIRouter với tiền tố '/students' và nhóm phân loại Swagger 'Students'
router = APIRouter(prefix="/students", tags=["Students"])


# Định nghĩa endpoint GET /students (lấy danh sách sinh viên)
@router.get(
    "",  # Ghép với prefix '/students' thành '/students'
    response_model=StudentListResponse,  # Chuẩn hóa JSON trả về danh sách sinh viên
    status_code=status.HTTP_200_OK,  # Mã HTTP 200 OK
    summary="Lấy danh sách tất cả sinh viên",
)
def list_students(
    request: Request,  # Đối tượng Request của FastAPI dùng để lấy domain/port (base_url) tạo image_url
    class_id: Optional[int] = Query(default=None, gt=0, description="Lọc sinh viên theo ID lớp học"),
    status_filter: Optional[str] = Query(default=None, alias="status", description="Lọc theo trạng thái (vd: active)"),
    search: Optional[str] = Query(default=None, description="Tìm kiếm theo tên, mã sinh viên hoặc email"),
    conn=Depends(get_db),  # Inject kết nối PostgreSQL từ get_db()
):
    """
    API GET /students:
    - Trả về danh sách sinh viên dạng JSON (kèm tên lớp, tên khoa và image_url).
    - Hỗ trợ lọc theo class_id, status và tìm kiếm theo từ khóa search.
    """
    # Lấy base_url (ví dụ: 'http://127.0.0.1:8000') và bỏ dấu '/' ở cuối để ghép image_url chuẩn
    base_url = str(request.base_url).rstrip("/")
    # Gọi service truy vấn danh sách sinh viên khớp các điều kiện lọc
    students = students_service.get_all_students(
        conn,
        base_url=base_url,
        class_id=class_id,
        status_filter=status_filter,
        search=search,
    )
    # Trả về JSON kết quả danh sách sinh viên
    return {
        "message": "Lấy danh sách sinh viên thành công.",
        "total": len(students),
        "data": students,
    }


# Định nghĩa endpoint GET /students/{student_id} (xem chi tiết 1 sinh viên)
@router.get(
    "/{student_id}",  # Đường dẫn động nhận student_id kiểu int
    response_model=StudentSingleResponse,
    status_code=status.HTTP_200_OK,
    summary="Lấy thông tin chi tiết một sinh viên theo ID",
)
def get_student(student_id: int, request: Request, conn=Depends(get_db)):
    """
    API GET /students/{student_id}:
    - Trả về JSON chi tiết 1 sinh viên theo ID (200 OK), hoặc 404 nếu không tồn tại.
    """
    # Lấy base_url của server để gắn vào image_url
    base_url = str(request.base_url).rstrip("/")
    # Gọi service tìm sinh viên theo student_id (báo 404 nếu không thấy)
    student = students_service.get_student_by_id(conn, student_id, base_url=base_url)
    # Trả về JSON chi tiết sinh viên
    return {
        "message": "Lấy thông tin sinh viên thành công.",
        "data": student,
    }


# Định nghĩa endpoint POST /students (tạo mới sinh viên)
@router.post(
    "",  # Đường dẫn '/students'
    response_model=StudentSingleResponse,
    status_code=status.HTTP_201_CREATED,  # Mã 201 Created khi tạo mới sinh viên thành công
    summary="Tạo mới một sinh viên",
)
def create_student(payload: StudentCreate, request: Request, conn=Depends(get_db)):
    """
    API POST /students:
    - Nhận JSON thông tin sinh viên, kiểm tra class_id tồn tại và không trùng student_code/email.
    - Trả về mã 201 Created cùng dữ liệu sinh viên vừa tạo.
    """
    # Lấy base_url của server
    base_url = str(request.base_url).rstrip("/")
    # Gọi service kiểm tra khóa ngoại, kiểm tra trùng lặp và INSERT sinh viên mới
    new_student = students_service.create_student(conn, payload=payload, base_url=base_url)
    # Trả về JSON thông tin sinh viên vừa tạo
    return {
        "message": "Tạo mới sinh viên thành công.",
        "data": new_student,
    }


# Định nghĩa endpoint PUT /students/{student_id} (cập nhật thông tin sinh viên)
@router.put(
    "/{student_id}",  # Nhận student_id cần cập nhật từ URL
    response_model=StudentSingleResponse,
    status_code=status.HTTP_200_OK,
    summary="Cập nhật thông tin sinh viên theo ID",
)
def update_student(student_id: int, payload: StudentUpdate, request: Request, conn=Depends(get_db)):
    """
    API PUT /students/{student_id}:
    - Cập nhật thông tin sinh viên (họ tên, mã SV, email, sđt, lớp, trạng thái).
    - Trả về 200 OK kèm thông tin mới nhất sau cập nhật.
    """
    # Lấy base_url hiện tại
    base_url = str(request.base_url).rstrip("/")
    # Gọi service cập nhật các trường hợp lệ được gửi trong JSON payload
    updated_student = students_service.update_student(
        conn,
        student_id=student_id,
        payload=payload,
        base_url=base_url,
    )
    # Trả về JSON thông tin sinh viên sau cập nhật
    return {
        "message": "Cập nhật thông tin sinh viên thành công.",
        "data": updated_student,
    }


# Định nghĩa endpoint DELETE /students/{student_id} (xóa sinh viên)
@router.delete(
    "/{student_id}",  # Nhận student_id cần xóa từ URL
    response_model=StudentDeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Xóa một sinh viên theo ID",
)
def delete_student(student_id: int, request: Request, conn=Depends(get_db)):
    """
    API DELETE /students/{student_id}:
    - Xóa sinh viên khỏi bảng students và xóa file ảnh đính kèm (nếu có).
    - Trả về 200 OK dạng JSON.
    """
    # Lấy base_url hiện tại
    base_url = str(request.base_url).rstrip("/")
    # Gọi service xóa sinh viên khỏi DB và xóa luôn file ảnh trên ổ đĩa (nếu có)
    deleted_student = students_service.delete_student(conn, student_id, base_url=base_url)
    # Trả về JSON xác nhận xóa sinh viên thành công
    return {
        "message": "Xóa sinh viên thành công.",
        "deleted_id": student_id,
        "data": deleted_student,
    }


# ============================================================================
# NHÓM API QUẢN LÝ HÌNH ẢNH SINH VIÊN (Upload, Hiển thị, Cập nhật, Xóa)
# ============================================================================


# Định nghĩa endpoint POST /students/{student_id}/image (Upload ảnh mới cho sinh viên)
@router.post(
    "/{student_id}/image",
    response_model=StudentImageResponse,  # Chuẩn hóa JSON trả về đường dẫn ảnh và image_url
    status_code=status.HTTP_201_CREATED,  # Trả về 201 Created khi upload ảnh thành công
    summary="Upload hình ảnh cho sinh viên",
)
async def upload_student_image(
    student_id: int,  # ID sinh viên cần gắn ảnh
    request: Request,
    # Nhận file upload qua multipart/form-data với tên trường (key) là 'file'
    file: UploadFile = File(..., description="File ảnh sinh viên (.jpg, .jpeg, .png, .gif, .webp)"),
    conn=Depends(get_db),
):
    """
    API POST /students/{student_id}/image:
    - Nhận file ảnh qua form-data (key = 'file'), lưu vào thư mục uploads/students
      và cập nhật đường dẫn vào cột students.image.
    - Trả về 201 Created với JSON thông tin ảnh và image_url.
    """
    # Lấy base_url để tạo image_url đầy đủ cho JSON phản hồi
    base_url = str(request.base_url).rstrip("/")
    # Gọi hàm bất đồng bộ xử lý lưu ảnh và cập nhật cột image trong PostgreSQL
    return await students_service.upload_or_update_student_image(
        conn,
        student_id=student_id,
        file=file,
        base_url=base_url,
        is_update=False,
    )


# Định nghĩa endpoint GET /students/{student_id}/image (Hiển thị hình ảnh sinh viên)
@router.get(
    "/{student_id}/image",
    status_code=status.HTTP_200_OK,
    summary="Hiển thị hình ảnh sinh viên",
)
def view_student_image(
    student_id: int,
    request: Request,
    # Query tùy chọn ?as_json=true: cho phép chọn xem file ảnh trực tiếp hoặc xem metadata JSON
    as_json: bool = Query(
        default=False,
        description="Đặt as_json=true để nhận thông tin ảnh dạng JSON thay vì file ảnh nhị phân",
    ),
    conn=Depends(get_db),
):
    """
    API GET /students/{student_id}/image:
    - Mặc định (as_json=false): Trả về FileResponse để Postman (tab Preview) hoặc trình duyệt
      hiển thị trực tiếp hình ảnh của sinh viên.
    - Nếu truyền ?as_json=true: Trả về JSON gồm đường dẫn image và image_url.
    - Nếu sinh viên không tồn tại hoặc chưa có ảnh: Trả về JSON lỗi 404 Not Found.
    """
    # Lấy base_url hiện tại của server
    base_url = str(request.base_url).rstrip("/")
    # Gọi service kiểm tra sinh viên tồn tại, đã có ảnh và file còn nằm trên ổ đĩa
    image_info = students_service.get_student_image_info(conn, student_id, base_url=base_url)

    # Nếu client yêu cầu trả về dạng JSON (?as_json=true) -> trả về dictionary JSON thông tin ảnh
    if as_json:
        return {
            "message": image_info["message"],
            "student_id": image_info["student_id"],
            "student_name": image_info["student_name"],
            "image": image_info["image"],
            "image_url": image_info["image_url"],
            "file_exists": image_info["file_exists"],
        }

    # Mặc định trả về FileResponse để Postman (tab Preview) hiển thị trực tiếp hình ảnh sinh viên
    return FileResponse(path=str(image_info["absolute_path"]))


# Định nghĩa endpoint phụ GET /students/{student_id}/image/info (Luôn trả JSON thông tin ảnh)
@router.get(
    "/{student_id}/image/info",
    response_model=StudentImageResponse,
    status_code=status.HTTP_200_OK,
    summary="Lấy thông tin đường dẫn hình ảnh sinh viên dạng JSON",
)
def get_student_image_metadata(student_id: int, request: Request, conn=Depends(get_db)):
    """
    API GET /students/{student_id}/image/info:
    - Trả về thông tin hình ảnh sinh viên dưới dạng JSON (image, image_url, file_exists).
    """
    # Lấy base_url hiện tại của server
    base_url = str(request.base_url).rstrip("/")
    # Lấy thông tin ảnh từ DB và kiểm tra file trên ổ đĩa
    image_info = students_service.get_student_image_info(conn, student_id, base_url=base_url)
    # Trả về JSON chứa đường dẫn và trạng thái tồn tại của file ảnh
    return {
        "message": image_info["message"],
        "student_id": image_info["student_id"],
        "student_name": image_info["student_name"],
        "image": image_info["image"],
        "image_url": image_info["image_url"],
        "file_exists": image_info["file_exists"],
    }


# Định nghĩa endpoint PUT /students/{student_id}/image (Cập nhật ảnh mới thay cho ảnh cũ)
@router.put(
    "/{student_id}/image",
    response_model=StudentImageResponse,
    status_code=status.HTTP_200_OK,
    summary="Cập nhật hình ảnh mới cho sinh viên",
)
async def update_student_image(
    student_id: int,
    request: Request,
    # Nhận file ảnh mới từ form-data (key = 'file')
    file: UploadFile = File(..., description="File ảnh mới thay thế ảnh cũ của sinh viên"),
    conn=Depends(get_db),
):
    """
    API PUT /students/{student_id}/image:
    - Tải lên file ảnh mới qua form-data (key = 'file'), lưu ảnh mới, cập nhật DB
      và tự động xóa file ảnh cũ trên ổ đĩa.
    - Trả về 200 OK dạng JSON.
    """
    # Lấy base_url hiện tại để trả về image_url mới
    base_url = str(request.base_url).rstrip("/")
    # Gọi service với cờ is_update=True để thay ảnh mới, cập nhật DB và xóa ảnh cũ
    return await students_service.upload_or_update_student_image(
        conn,
        student_id=student_id,
        file=file,
        base_url=base_url,
        is_update=True,
    )


# Định nghĩa endpoint DELETE /students/{student_id}/image (Xóa ảnh sinh viên)
@router.delete(
    "/{student_id}/image",
    response_model=StudentImageResponse,
    status_code=status.HTTP_200_OK,
    summary="Xóa hình ảnh của sinh viên",
)
def delete_student_image(student_id: int, request: Request, conn=Depends(get_db)):
    """
    API DELETE /students/{student_id}/image:
    - Xóa file ảnh trên ổ đĩa và cập nhật cột image = NULL trong bảng students.
    - Trả về 200 OK dạng JSON, hoặc 404 nếu sinh viên chưa có ảnh.
    """
    # Lấy base_url hiện tại từ request
    base_url = str(request.base_url).rstrip("/")
    # Gọi service cập nhật DB (image = NULL) và xóa file ảnh vật lý trên ổ đĩa
    return students_service.delete_student_image(conn, student_id, base_url=base_url)
