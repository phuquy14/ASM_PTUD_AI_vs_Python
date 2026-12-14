# ============================================================================
# Module: api/app/config/database.py
# Mục đích:
#   1. Đọc các biến môi trường kết nối PostgreSQL từ file .env bằng python-dotenv
#   2. Tạo kết nối tới PostgreSQL bằng thư viện psycopg2 kết hợp RealDictCursor
#      (giúp kết quả SQL trả về dạng dict {tên_cột: giá_trị} thay vì tuple)
#   3. Cung cấp hàm dependency get_db() cho FastAPI quản lý vòng đời kết nối mỗi request
#   4. Cung cấp hàm init_tables() để tự động tạo 3 bảng cùng khóa ngoại khi khởi động
# ============================================================================

import os  # Thư viện chuẩn Python dùng để đọc giá trị biến môi trường thông qua os.getenv()
from pathlib import Path  # Lớp Path giúp tính toán và ghép đường dẫn file/thư mục chuẩn xác trên Windows/Linux
from typing import Generator  # Kiểu gợi ý cho hàm generator dùng làm dependency trong FastAPI

import psycopg2  # Thư viện driver giúp Python kết nối và chạy câu lệnh raw SQL tới PostgreSQL
from psycopg2.extras import RealDictCursor  # Cursor đặc biệt trả từng dòng SQL dưới dạng dict (key = tên cột)
from dotenv import load_dotenv  # Hàm nạp các cặp KEY=VALUE từ file .env vào biến môi trường của tiến trình

# Tính đường dẫn tới thư mục gốc của dự án (d:\HỌC TẬP\ASM):
# __file__ là file database.py -> .resolve() lấy đường dẫn tuyệt đối
# -> .parent lần 1: config/ -> lần 2: app/ -> lần 3: api/ -> lần 4: thư mục gốc ASM/
BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent

# Tạo đường dẫn đầy đủ tới file .env nằm ngay tại thư mục gốc dự án
ENV_PATH = BASE_DIR / ".env"

# Đọc file .env tại ENV_PATH để nạp DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD, UPLOAD_DIR vào os.environ
load_dotenv(dotenv_path=ENV_PATH)

# Lấy địa chỉ máy chủ PostgreSQL từ biến môi trường (nếu không có trong .env thì dùng mặc định 'localhost')
DB_HOST = os.getenv("DB_HOST", "localhost")
# Lấy cổng kết nối PostgreSQL từ biến môi trường (mặc định của PostgreSQL là '5432')
DB_PORT = os.getenv("DB_PORT", "5432")
# Lấy tên database cần kết nối từ biến môi trường (mặc định 'asm_student_management')
DB_NAME = os.getenv("DB_NAME", "asm_student_management")
# Lấy tên tài khoản đăng nhập PostgreSQL (mặc định 'postgres')
DB_USER = os.getenv("DB_USER", "postgres")
# Lấy mật khẩu tài khoản PostgreSQL từ .env
DB_PASSWORD = os.getenv("DB_PASSWORD", "postgres")

# Lấy đường dẫn tương đối của thư mục lưu ảnh upload sinh viên từ .env
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "uploads/students")


def get_db_connection():
    """
    Hàm tạo và trả về một kết nối (connection) mới tới PostgreSQL.
    Sử dụng cursor_factory=RealDictCursor để mọi truy vấn SELECT/RETURNING đều trả về
    dạng dictionary (ví dụ: {'id': 1, 'name': 'CNTT'}) giúp chuyển đổi sang JSON cực kỳ thuận tiện.
    """
    # Gọi psycopg2.connect() truyền vào đầy đủ thông số kết nối đọc từ file .env
    conn = psycopg2.connect(
        host=DB_HOST,                    # Địa chỉ server PostgreSQL
        port=DB_PORT,                    # Cổng kết nối PostgreSQL
        dbname=DB_NAME,                  # Tên database muốn thao tác
        user=DB_USER,                    # Tên người dùng đăng nhập DB
        password=DB_PASSWORD,            # Mật khẩu người dùng DB
        cursor_factory=RealDictCursor,   # Cấu hình mặc định mọi cursor mở ra đều trả về RealDictRow (giống dict)
    )
    # Trả đối tượng kết nối vừa mở cho nơi gọi sử dụng
    return conn


def get_db() -> Generator:
    """
    Hàm dependency dùng với Depends(get_db) trong các router FastAPI.
    Cơ chế hoạt động cho mỗi HTTP request:
      - Trước khi chạy API: mở một kết nối PostgreSQL mới.
      - Khi chạy API: truyền kết nối 'conn' qua từ khóa 'yield' vào hàm router.
      - Nếu có lỗi xảy ra: tự động rollback các thay đổi chưa lưu để tránh hỏng dữ liệu.
      - Sau khi API trả kết quả xong (dù thành công hay lỗi): luôn đóng kết nối trong khối finally.
    """
    # Mở kết nối tới PostgreSQL khi bắt đầu tiếp nhận HTTP request
    conn = get_db_connection()
    try:
        # Giao kết nối 'conn' cho hàm router xử lý; hàm get_db() tạm dừng tại dòng này cho tới khi request xong
        yield conn
    except Exception:
        # Nếu bên trong router/service xảy ra bất kỳ ngoại lệ nào -> hoàn tác (rollback) các lệnh SQL chưa commit
        conn.rollback()
        # Ném tiếp ngoại lệ ra ngoài để FastAPI xử lý trả về mã lỗi HTTP (404, 409, 500...)
        raise
    finally:
        # Luôn đóng kết nối DB sau khi request kết thúc để tránh tràn/rò rỉ kết nối (connection leak)
        conn.close()


def init_tables() -> None:
    """
    Hàm tự động khởi tạo 3 bảng dữ liệu (departments, classes, students) cùng các ràng buộc
    khóa ngoại (FOREIGN KEY) và khóa duy nhất (UNIQUE) nếu chúng chưa tồn tại trong PostgreSQL.
    """
    # Mở kết nối riêng để chạy các câu lệnh DDL (CREATE TABLE) khi server khởi động
    conn = get_db_connection()
    try:
        # Dùng 'with conn.cursor()' để tự động đóng cursor ngay sau khi thực thi xong khối lệnh
        with conn.cursor() as cur:
            # 1. Tạo bảng departments (lưu danh sách Khoa)
            #    - id SERIAL PRIMARY KEY: Số nguyên tự tăng làm khóa chính
            #    - name VARCHAR(100) NOT NULL UNIQUE: Tên khoa bắt buộc nhập và không được trùng nhau
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS departments (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(100) NOT NULL UNIQUE
                );
                """
            )
            # 2. Tạo bảng classes (lưu danh sách Lớp học)
            #    - department_id: Khóa ngoại liên kết tới cột id của bảng departments
            #    - ON DELETE RESTRICT: Cấm xóa khoa nếu vẫn còn lớp thuộc khoa đó
            #    - ON UPDATE CASCADE: Tự cập nhật department_id ở bảng classes nếu id khoa thay đổi
            #    - uq_class_department: Không cho phép 2 lớp trùng tên nằm trong cùng 1 khoa
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS classes (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(100) NOT NULL,
                    department_id INTEGER NOT NULL,
                    CONSTRAINT fk_classes_department
                        FOREIGN KEY (department_id)
                        REFERENCES departments(id)
                        ON DELETE RESTRICT
                        ON UPDATE CASCADE,
                    CONSTRAINT uq_class_department UNIQUE (name, department_id)
                );
                """
            )
            # 3. Tạo bảng students (lưu danh sách Sinh viên)
            #    - student_code, email: Bắt buộc nhập và duy nhất (UNIQUE)
            #    - class_id: Khóa ngoại liên kết tới cột id của bảng classes
            #    - image: Lưu đường dẫn tương đối file ảnh (mặc định NULL khi chưa upload)
            #    - status: Trạng thái sinh viên (mặc định là 'active')
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS students (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(100) NOT NULL,
                    student_code VARCHAR(50) NOT NULL UNIQUE,
                    email VARCHAR(150) NOT NULL UNIQUE,
                    phone VARCHAR(20) NOT NULL,
                    class_id INTEGER NOT NULL,
                    image VARCHAR(255) DEFAULT NULL,
                    status VARCHAR(50) NOT NULL DEFAULT 'active',
                    CONSTRAINT fk_students_class
                        FOREIGN KEY (class_id)
                        REFERENCES classes(id)
                        ON DELETE RESTRICT
                        ON UPDATE CASCADE
                );
                """
            )
        # Xác nhận lưu cấu trúc 3 bảng vừa tạo vào cơ sở dữ liệu PostgreSQL
        conn.commit()
    except Exception:
        # Nếu có lỗi trong quá trình tạo bảng thì hoàn tác giao dịch
        conn.rollback()
        # Ném lỗi ra ngoài để lập trình viên biết nguyên nhân khi khởi động server
        raise
    finally:
        # Luôn đóng kết nối khởi tạo bảng sau khi hoàn tất
        conn.close()
