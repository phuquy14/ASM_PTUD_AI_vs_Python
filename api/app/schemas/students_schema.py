# ============================================================================
# Module: api/app/schemas/students_schema.py
# Mục đích: Định nghĩa các Pydantic Schema dùng để kiểm tra dữ liệu đầu vào
#           và chuẩn hóa dữ liệu JSON đầu ra cho tài nguyên Students (Sinh viên)
#           cũng như các API quản lý hình ảnh sinh viên.
# ============================================================================

import re  # Thư viện biểu thức chính quy (Regex) dùng để kiểm tra định dạng số điện thoại
from typing import List, Optional  # Khai báo kiểu danh sách và kiểu tùy chọn
from pydantic import BaseModel, EmailStr, Field, field_validator  # EmailStr kiểm tra chuẩn định dạng email


def _validate_non_empty_text(value: str, field_label: str) -> str:
    """
    Hàm nội bộ dùng chung để loại bỏ khoảng trắng thừa và kiểm tra chuỗi không rỗng.
    """
    # Loại bỏ khoảng trắng ở đầu và cuối chuỗi
    cleaned = value.strip()
    # Nếu chuỗi rỗng sau khi cắt khoảng trắng -> báo lỗi validation
    if not cleaned:
        raise ValueError(f"{field_label} không được để trống hoặc chỉ chứa khoảng trắng.")
    # Trả về chuỗi đã làm sạch
    return cleaned


def _validate_phone_number(value: str) -> str:
    """
    Hàm nội bộ kiểm tra định dạng số điện thoại hợp lệ (9-15 chữ số, cho phép dấu '+' ở đầu).
    """
    # Cắt khoảng trắng thừa ở hai đầu chuỗi số điện thoại
    cleaned = value.strip()
    # Loại bỏ tạm các ký tự phân tách (khoảng trắng, dấu '-', '.') để kiểm đếm phần chữ số
    digits_only = re.sub(r"[\s\-.]", "", cleaned)
    # Kiểm tra khớp mẫu: tùy chọn '+' ở đầu theo sau bởi 9 đến 15 chữ số
    if not re.fullmatch(r"\+?\d{9,15}", digits_only):
        raise ValueError("Số điện thoại không hợp lệ (cần từ 9 đến 15 chữ số).")
    # Trả về số điện thoại hợp lệ
    return cleaned


class StudentCreate(BaseModel):
    """
    Schema dùng cho API tạo mới Sinh viên (POST /students).
    Lưu ý: Trường image sẽ được upload thông qua API hình ảnh riêng (mặc định None khi mới tạo).
    """
    # Họ tên sinh viên: bắt buộc nhập, từ 1 đến 100 ký tự
    name: str = Field(..., min_length=1, max_length=100, description="Họ và tên sinh viên")
    # Mã số sinh viên: bắt buộc nhập, từ 1 đến 50 ký tự, không trùng lặp trong DB
    student_code: str = Field(..., min_length=1, max_length=50, description="Mã số sinh viên (duy nhất)")
    # Email sinh viên: Pydantic EmailStr tự động kiểm tra đúng cấu trúc email hợp lệ
    email: EmailStr = Field(..., description="Email sinh viên (duy nhất, đúng định dạng email)")
    # Số điện thoại liên hệ: từ 9 đến 20 ký tự
    phone: str = Field(..., min_length=9, max_length=20, description="Số điện thoại sinh viên")
    # Khóa ngoại liên kết tới lớp học (Classes.id): phải là số nguyên dương (> 0)
    class_id: int = Field(..., gt=0, description="ID lớp học sinh viên theo học (Classes.id)")
    # Trạng thái sinh viên: mặc định là 'active' nếu không truyền lên
    status: str = Field(default="active", min_length=1, max_length=50, description="Trạng thái sinh viên (vd: active, inactive)")

    # Kiểm tra trường name không rỗng
    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        """Kiểm tra họ tên sinh viên không được rỗng."""
        return _validate_non_empty_text(value, "Tên sinh viên")

    # Kiểm tra trường student_code không rỗng
    @field_validator("student_code")
    @classmethod
    def validate_student_code(cls, value: str) -> str:
        """Kiểm tra mã sinh viên không được rỗng và loại bỏ khoảng trắng thừa."""
        return _validate_non_empty_text(value, "Mã sinh viên")

    # Kiểm tra trường phone đúng định dạng số điện thoại
    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        """Kiểm tra số điện thoại hợp lệ."""
        return _validate_phone_number(value)

    # Kiểm tra trường status không rỗng
    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        """Kiểm tra trạng thái không được rỗng."""
        return _validate_non_empty_text(value, "Trạng thái")


class StudentUpdate(BaseModel):
    """
    Schema dùng cho API cập nhật thông tin Sinh viên (PUT /students/{id}).
    Mọi trường đều là tùy chọn để hỗ trợ cập nhật từng phần hoặc toàn bộ thông tin.
    """
    # Các trường tùy chọn cho phép cập nhật linh hoạt từng thông tin của sinh viên
    name: Optional[str] = Field(default=None, min_length=1, max_length=100, description="Họ tên mới")
    student_code: Optional[str] = Field(default=None, min_length=1, max_length=50, description="Mã sinh viên mới")
    email: Optional[EmailStr] = Field(default=None, description="Email mới")
    phone: Optional[str] = Field(default=None, min_length=9, max_length=20, description="Số điện thoại mới")
    class_id: Optional[int] = Field(default=None, gt=0, description="ID lớp học mới")
    status: Optional[str] = Field(default=None, min_length=1, max_length=50, description="Trạng thái mới")

    # Chỉ validate khi người dùng có gửi trường name lên (khác None)
    @field_validator("name")
    @classmethod
    def validate_name(cls, value: Optional[str]) -> Optional[str]:
        """Kiểm tra họ tên nếu được cung cấp."""
        return None if value is None else _validate_non_empty_text(value, "Tên sinh viên")

    # Chỉ validate khi người dùng có gửi trường student_code lên
    @field_validator("student_code")
    @classmethod
    def validate_student_code(cls, value: Optional[str]) -> Optional[str]:
        """Kiểm tra mã sinh viên nếu được cung cấp."""
        return None if value is None else _validate_non_empty_text(value, "Mã sinh viên")

    # Chỉ validate khi người dùng có gửi trường phone lên
    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: Optional[str]) -> Optional[str]:
        """Kiểm tra số điện thoại nếu được cung cấp."""
        return None if value is None else _validate_phone_number(value)

    # Chỉ validate khi người dùng có gửi trường status lên
    @field_validator("status")
    @classmethod
    def validate_status(cls, value: Optional[str]) -> Optional[str]:
        """Kiểm tra trạng thái nếu được cung cấp."""
        return None if value is None else _validate_non_empty_text(value, "Trạng thái")


class StudentResponse(BaseModel):
    """
    Schema biểu diễn dữ liệu đầy đủ của một Sinh viên trả về trong JSON response.
    """
    id: int                                 # Khóa chính của sinh viên
    name: str                               # Họ và tên sinh viên
    student_code: str                       # Mã số sinh viên
    email: str                              # Địa chỉ email
    phone: str                              # Số điện thoại
    class_id: int                           # Khóa ngoại trỏ tới bảng classes
    class_name: Optional[str] = None        # Tên lớp (lấy từ bảng classes)
    department_id: Optional[int] = None     # ID khoa (lấy từ bảng classes/departments)
    department_name: Optional[str] = None   # Tên khoa (lấy từ bảng departments)
    image: Optional[str] = None             # Đường dẫn file ảnh lưu trong CSDL
    image_url: Optional[str] = None         # URL đầy đủ để xem trực tiếp ảnh qua API/Static
    status: str                             # Trạng thái sinh viên


class StudentSingleResponse(BaseModel):
    """
    Schema JSON trả về cho các thao tác trên 1 Sinh viên (POST, GET/{id}, PUT).
    """
    message: str            # Thông báo kết quả
    data: StudentResponse   # Dữ liệu sinh viên


class StudentListResponse(BaseModel):
    """
    Schema JSON trả về cho API lấy danh sách Sinh viên (GET /students).
    """
    message: str                  # Thông báo kết quả
    total: int                    # Tổng số sinh viên trả về
    data: List[StudentResponse]   # Danh sách sinh viên


class StudentDeleteResponse(BaseModel):
    """
    Schema JSON trả về khi xóa Sinh viên thành công (DELETE /students/{id}).
    """
    message: str                          # Thông báo kết quả
    deleted_id: int                       # ID sinh viên đã xóa
    data: Optional[StudentResponse] = None  # Thông tin sinh viên trước khi xóa


class StudentImageResponse(BaseModel):
    """
    Schema JSON trả về cho các API upload, cập nhật, xóa hoặc xem thông tin ảnh sinh viên.
    """
    message: str                        # Thông báo kết quả thao tác với hình ảnh
    student_id: int                     # ID của sinh viên sở hữu ảnh
    student_name: str                   # Tên sinh viên
    image: Optional[str] = None         # Đường dẫn tương đối lưu trong cột image
    image_url: Optional[str] = None     # Đường dẫn URL truy cập ảnh trực tiếp
    file_exists: Optional[bool] = None  # Cho biết file vật lý có tồn tại trên ổ đĩa hay không
