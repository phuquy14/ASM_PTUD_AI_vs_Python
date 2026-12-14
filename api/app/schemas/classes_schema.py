# ============================================================================
# Module: api/app/schemas/classes_schema.py
# Mục đích: Định nghĩa các Pydantic Schema dùng để kiểm tra dữ liệu đầu vào
#           và chuẩn hóa dữ liệu JSON đầu ra cho tài nguyên Classes (Lớp học).
# ============================================================================

from typing import List, Optional  # Khai báo kiểu danh sách (List) và kiểu tùy chọn (Optional)
from pydantic import BaseModel, Field, field_validator  # Lớp cơ sở, ràng buộc trường và validator của Pydantic


class ClassBase(BaseModel):
    """
    Schema cơ sở chứa các trường chung của một Lớp học (Class).
    """
    # Tên lớp học: bắt buộc nhập, độ dài từ 1 đến 100 ký tự
    name: str = Field(..., min_length=1, max_length=100, description="Tên lớp học (ví dụ: IT203)")
    # Khóa ngoại liên kết tới bảng departments: bắt buộc là số nguyên dương (> 0)
    department_id: int = Field(..., gt=0, description="ID của khoa mà lớp trực thuộc (Departments.id)")

    # Gắn validator kiểm tra trường 'name' không bị rỗng
    @field_validator("name")
    @classmethod
    def validate_name_not_blank(cls, value: str) -> str:
        """
        Loại bỏ khoảng trắng thừa và kiểm tra tên lớp không được để trống.
        """
        # Cắt khoảng trắng ở đầu và cuối tên lớp
        cleaned = value.strip()
        # Nếu chuỗi rỗng sau khi cắt -> ném ValueError (trả HTTP 422)
        if not cleaned:
            raise ValueError("Tên lớp không được để trống hoặc chỉ chứa khoảng trắng.")
        # Trả về tên lớp đã làm sạch
        return cleaned


class ClassCreate(ClassBase):
    """
    Schema dùng cho API tạo mới Lớp học (POST /classes).
    Kế thừa toàn bộ trường (name, department_id) và quy tắc validate từ ClassBase.
    """
    # Không bổ sung thêm trường mới
    pass


class ClassUpdate(BaseModel):
    """
    Schema dùng cho API cập nhật Lớp học (PUT /classes/{id}).
    Cho phép cập nhật tên lớp, khoa trực thuộc hoặc cả hai.
    """
    # Tên lớp mới (tùy chọn, mặc định None nếu không muốn đổi tên lớp)
    name: Optional[str] = Field(default=None, min_length=1, max_length=100, description="Tên lớp mới")
    # ID khoa mới (tùy chọn, nếu truyền vào phải > 0)
    department_id: Optional[int] = Field(default=None, gt=0, description="ID khoa mới mà lớp trực thuộc")

    # Validator kiểm tra 'name' nếu client có gửi trường này trong JSON
    @field_validator("name")
    @classmethod
    def validate_name_not_blank(cls, value: Optional[str]) -> Optional[str]:
        """
        Nếu người dùng truyền trường name thì phải đảm bảo không rỗng sau khi strip.
        """
        # Nếu không truyền trường name (None) thì bỏ qua kiểm tra
        if value is None:
            return None
        # Cắt khoảng trắng hai đầu
        cleaned = value.strip()
        # Chặn trường hợp truyền chuỗi chỉ có khoảng trắng
        if not cleaned:
            raise ValueError("Tên lớp không được để trống hoặc chỉ chứa khoảng trắng.")
        # Trả về tên lớp hợp lệ
        return cleaned


class ClassResponse(BaseModel):
    """
    Schema biểu diễn dữ liệu một Lớp học trả về trong JSON response.
    """
    id: int                                # Khóa chính của lớp
    name: str                              # Tên lớp
    department_id: int                     # Khóa ngoại trỏ tới bảng departments
    department_name: Optional[str] = None  # Tên khoa (lấy qua JOIN để JSON dễ đọc hơn khi test Postman)


class ClassSingleResponse(BaseModel):
    """
    Schema JSON trả về cho các API thao tác trên 1 Lớp học (POST, GET/{id}, PUT).
    """
    message: str          # Thông báo kết quả
    data: ClassResponse   # Thông tin chi tiết lớp học


class ClassListResponse(BaseModel):
    """
    Schema JSON trả về cho API lấy danh sách Lớp học (GET /classes).
    """
    message: str                # Thông báo kết quả
    total: int                  # Tổng số lớp trả về
    data: List[ClassResponse]   # Danh sách các lớp


class ClassDeleteResponse(BaseModel):
    """
    Schema JSON trả về khi xóa Lớp học thành công (DELETE /classes/{id}).
    """
    message: str                         # Thông báo kết quả
    deleted_id: int                      # ID lớp đã xóa
    data: Optional[ClassResponse] = None  # Dữ liệu lớp trước khi xóa
