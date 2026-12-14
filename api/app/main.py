# ============================================================================
# Module: api/app/main.py
# Mục đích: Điểm khởi chạy chính (Entry Point) của ứng dụng FastAPI Quản lý Sinh viên.
#           - Tự động kiểm tra/tạo thư mục uploads/students và 3 bảng PostgreSQL khi chạy server
#           - Mount thư mục tĩnh '/uploads' để phục vụ xem trực tiếp ảnh sinh viên qua URL
#           - Đăng ký 3 router CRUD chính: Departments, Classes và Students (+ quản lý ảnh)
#           - Cung cấp route gốc '/' trả về JSON kiểm tra trạng thái hoạt động của server
# ============================================================================

# Import decorator asynccontextmanager từ thư viện chuẩn contextlib để viết hàm quản lý vòng đời (startup/shutdown) của FastAPI
from contextlib import asynccontextmanager

# Import lớp FastAPI (khởi tạo ứng dụng web API) và module status (chứa các hằng số mã trạng thái HTTP như 200, 201, 404...)
from fastapi import FastAPI, status

# Import StaticFiles để biến thư mục vật lý 'uploads/' trên ổ đĩa thành đường dẫn HTTP tĩnh '/uploads'
from fastapi.staticfiles import StaticFiles

# Import BASE_DIR (đường dẫn thư mục gốc dự án) và init_tables (hàm chạy SQL tạo 3 bảng nếu chưa có)
from api.app.config.database import BASE_DIR, init_tables

# Import 3 module router chứa các API endpoint của Classes, Departments và Students
from api.app.routers import classes_router, departments_router, students_router

# Import hàm ensure_upload_dir để đảm bảo thư mục 'uploads/students' luôn tồn tại trước khi nhận upload ảnh
from api.app.utils.file_handler import ensure_upload_dir


# Decorator biến hàm async bên dưới thành context manager dùng cho tham số lifespan của FastAPI
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Hàm quản lý vòng đời ứng dụng (Lifespan Events):
    - Các dòng code TRƯỚC từ khóa 'yield' sẽ chạy tự động 1 lần duy nhất khi server FastAPI khởi động.
    - Các dòng code SAU từ khóa 'yield' (nếu có) sẽ chạy khi server tắt.
    """
    # Bước 1 khi khởi động: Tạo thư mục uploads/students nếu chưa tồn tại trên ổ đĩa
    ensure_upload_dir()
    # Bước 2 khi khởi động: Kết nối PostgreSQL và tạo 3 bảng (departments, classes, students) nếu chưa có
    init_tables()
    # Tạm dừng hàm lifespan tại đây để FastAPI bắt đầu lắng nghe và xử lý các HTTP request từ Postman/client
    yield
    # (Không cần đóng tài nguyên toàn cục ở đây vì mỗi request đã tự mở/đóng kết nối trong get_db)


# Khởi tạo đối tượng ứng dụng FastAPI chính (biến 'app' được uvicorn trỏ tới qua 'api.app.main:app')
app = FastAPI(
    # Tiêu đề hiển thị trên trang tài liệu tự động Swagger UI (/docs)
    title="Student Management API - ASM GD1 ITA203",
    # Mô tả ngắn gọn về công nghệ và phạm vi chức năng của hệ thống API
    description=(
        "Hệ thống REST API Quản lý Sinh viên xây dựng bằng FastAPI + PostgreSQL (psycopg2 RealDictCursor). "
        "Hỗ trợ đầy đủ CRUD cho Departments, Classes, Students và quản lý hình ảnh sinh viên."
    ),
    # Phiên bản hiện tại của bộ API
    version="1.0.0",
    # Gắn hàm lifespan ở trên vào ứng dụng để tự động chạy khi bật server
    lifespan=lifespan,
)

# Xác định đường dẫn tuyệt đối tới thư mục 'uploads' nằm ngay tại thư mục gốc của dự án
uploads_root_dir = BASE_DIR / "uploads"
# Tạo thư mục 'uploads' (và thư mục cha nếu thiếu); exist_ok=True giúp không báo lỗi nếu thư mục đã có sẵn
uploads_root_dir.mkdir(parents=True, exist_ok=True)
# Tạo tiếp thư mục con 'uploads/students' để sẵn sàng chứa ảnh sinh viên
ensure_upload_dir()

# Mount (gắn) đường dẫn URL '/uploads' vào thư mục vật lý 'uploads/'
# Ví dụ: file nằm ở 'uploads/students/abc.png' sẽ xem được qua HTTP tại 'http://127.0.0.1:8000/uploads/students/abc.png'
app.mount("/uploads", StaticFiles(directory=str(uploads_root_dir)), name="uploads")

# Gắn toàn bộ các API endpoint của Khoa (tiền tố /departments) vào ứng dụng FastAPI chính
app.include_router(departments_router.router)

# Gắn toàn bộ các API endpoint của Lớp học (tiền tố /classes) vào ứng dụng FastAPI chính
app.include_router(classes_router.router)

# Gắn toàn bộ các API endpoint của Sinh viên và Hình ảnh (tiền tố /students) vào ứng dụng FastAPI chính
app.include_router(students_router.router)


# Định nghĩa API GET tại đường dẫn gốc '/' để kiểm tra nhanh server đã chạy ổn định chưa
@app.get(
    "/",  # Đường dẫn URL gốc của API
    status_code=status.HTTP_200_OK,  # Mã trạng thái HTTP mặc định trả về là 200 OK
    tags=["Health Check"],  # Nhóm phân loại trên Swagger UI
    summary="Kiểm tra trạng thái hoạt động của API",  # Mô tả ngắn cho endpoint
)
def read_root():
    """
    API GET /:
    - Trả về dữ liệu JSON xác nhận hệ thống API đang hoạt động bình thường
      kèm danh sách các đường dẫn chính để tiện kiểm thử trên Postman.
    """
    # FastAPI tự động chuyển dictionary Python này thành chuỗi JSON và gửi về cho client/Postman
    return {
        "message": "Student Management API is running!",  # Thông báo trạng thái hoạt động
        "status": "ok",  # Cờ báo hiệu hệ thống bình thường
        "endpoints": {  # Liệt kê nhanh các nhóm endpoint chính của bài làm
            "departments": "/departments",
            "classes": "/classes",
            "students": "/students",
            "student_image": "/students/{student_id}/image",
            "docs": "/docs",
        },
    }
