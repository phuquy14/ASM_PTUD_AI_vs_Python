# ASM GD1 ITA203 - Student Management API (FastAPI + PostgreSQL)

Hệ thống REST API Quản lý Sinh viên sử dụng **FastAPI**, **PostgreSQL (`psycopg2` + `RealDictCursor`)**, **Pydantic** và môi trường ảo Python (`.venv`). Toàn bộ API giao tiếp và trả về **JSON** để kiểm thử trực tiếp trên **Postman**, kết nối trực tiếp tới cơ sở dữ liệu trên **pgAdmin 4**.

## 1. Cấu trúc thư mục dự án

```text
ASM/
├── .venv/                              # Môi trường ảo Python
├── .env                                # Cấu hình kết nối PostgreSQL (pgAdmin 4) & thư mục upload
├── .env.example                        # File mẫu biến môi trường
├── requirements.txt                    # Danh sách thư viện Python cần cài đặt
├── uploads/
│   └── students/                       # Thư mục lưu trữ hình ảnh sinh viên upload
└── api/
    └── app/
        ├── main.py                     # Điểm khởi chạy FastAPI, mount /uploads và gắn routers
        ├── config/
        │   └── database.py             # Đọc .env, kết nối psycopg2 RealDictCursor, init_tables()
        ├── routers/
        │   ├── departments_router.py   # API CRUD bảng Departments
        │   ├── classes_router.py       # API CRUD bảng Classes
        │   └── students_router.py      # API CRUD bảng Students & quản lý ảnh sinh viên
        ├── services/
        │   ├── departments_service.py  # Raw SQL & nghiệp vụ Departments
        │   ├── classes_service.py      # Raw SQL & nghiệp vụ Classes
        │   └── students_service.py     # Raw SQL & nghiệp vụ Students + quản lý ảnh
        ├── schemas/
        │   ├── departments_schema.py   # Pydantic schemas cho Departments
        │   ├── classes_schema.py       # Pydantic schemas cho Classes
        │   └── students_schema.py      # Pydantic schemas cho Students & Image
        └── utils/
            └── file_handler.py         # Kiểm tra, lưu và xóa file ảnh sinh viên
```

## 2. Liên kết với pgAdmin 4 & chạy FastAPI

### Bước 1: Tạo Database trên pgAdmin 4
1. Mở **pgAdmin 4** -> chuột phải **Databases** -> **Create -> Database...**
2. Đặt tên database (ví dụ: `asm_student_management`) -> bấm **Save**.
3. Khi chạy FastAPI, hàm `init_tables()` sẽ tự tạo 3 bảng `departments`, `classes`, `students` (cùng khóa ngoại) nếu chưa tồn tại.

### Bước 2: Điền thông tin PostgreSQL vào file `.env`
```env
DB_HOST=localhost
DB_PORT=5432
DB_NAME=asm_student_management
DB_USER=postgres
DB_PASSWORD=<mat_khau_pgadmin4_cua_ban>
UPLOAD_DIR=uploads/students
```

### Bước 3: Kích hoạt `.venv` và chạy FastAPI server
```powershell
.\.venv\Scripts\Activate.ps1
uvicorn api.app.main:app --reload
```
- Base URL kiểm thử trên Postman: `http://127.0.0.1:8000`
