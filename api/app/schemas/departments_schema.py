# ============================================================================
# Module: api/app/schemas/departments_schema.py
# Mục đích: Định nghĩa các Pydantic Schema dùng để kiểm tra tính hợp lệ (validate)
#           dữ liệu đầu vào (request body) và chuẩn hóa dữ liệu JSON đầu ra
#           cho tài nguyên Departments (Khoa).
# ============================================================================

from typing import List, Optional  # Khai báo kiểu danh sách (List) và kiểu tùy chọn (Optional)
from pydantic import BaseModel, Field, field_validator  # Công cụ tạo schema, ràng buộc và validator của Pydantic


class DepartmentBase(BaseModel):
    """
    Schema cơ sở chứa các trường dữ liệu chung của một Khoa (Department).
    """
    # Tên khoa: bắt buộc nhập (...), chuỗi từ 1 đến 100 ký tự, kèm mô tả cho tài liệu API
    name: str = Field(..., min_length=1, max_length=100, description="Tên khoa (ví dụ: Công nghệ thông tin)")

    # Gắn bộ kiểm tra tùy chỉnh cho trường 'name' trước khi đưa vào router xử lý
    @field_validator("name")
    @classmethod
    def validate_name_not_blank(cls, value: str) -> str:
        """
        Hàm kiểm tra bổ sung: loại bỏ khoảng trắng thừa ở 2 đầu và chặn chuỗi chỉ toàn dấu cách.
        """
        # Cắt bỏ khoảng trắng đầu và cuối chuỗi người dùng gửi lên
        cleaned = value.strip()
        # Nếu sau khi cắt mà chuỗi rỗng thì ném ValueError để FastAPI trả mã lỗi 422
        if not cleaned:
            raise ValueError("Tên khoa không được để trống hoặc chỉ chứa khoảng trắng.")
        # Trả về chuỗi đã làm sạch để lưu vào DB
        return cleaned


class DepartmentCreate(DepartmentBase):
    """
    Schema dùng cho API tạo mới Khoa (POST /departments).
    Kế thừa toàn bộ trường và quy tắc kiểm tra từ DepartmentBase.
    """
    # Không cần khai báo thêm trường nào khác ngoài 'name' của lớp cha
    pass


class DepartmentUpdate(BaseModel):
    """
    Schema dùng cho API cập nhật Khoa (PUT /departments/{id}).
    """
    # Tên khoa mới cần cập nhật: bắt buộc nhập và dài từ 1 đến 100 ký tự
    name: str = Field(..., min_length=1, max_length=100, description="Tên khoa mới")

    # Kiểm tra tên khoa mới không được chỉ gồm toàn khoảng trắng
    @field_validator("name")
    @classmethod
    def validate_name_not_blank(cls, value: str) -> str:
        """
        Kiểm tra tên khoa mới không được rỗng hoặc chỉ chứa khoảng trắng.
        """
        # Loại bỏ khoảng trắng thừa hai đầu
        cleaned = value.strip()
        # Báo lỗi nếu chuỗi rỗng sau khi cắt khoảng trắng
        if not cleaned:
            raise ValueError("Tên khoa không được để trống hoặc chỉ chứa khoảng trắng.")
        # Trả về tên khoa hợp lệ
        return cleaned


class DepartmentResponse(BaseModel):
    """
    Schema biểu diễn dữ liệu của một Khoa trả về trong JSON response.
    """
    id: int    # Mã định danh duy nhất của khoa (khóa chính)
    name: str  # Tên khoa


class DepartmentSingleResponse(BaseModel):
    """
    Schema chuẩn hóa JSON trả về cho các thao tác trên 1 Khoa (Tạo, Xem chi tiết, Cập nhật).
    """
    message: str                # Thông báo kết quả thao tác
    data: DepartmentResponse    # Đối tượng dữ liệu khoa


class DepartmentListResponse(BaseModel):
    """
    Schema chuẩn hóa JSON trả về cho API lấy danh sách Khoa (GET /departments).
    """
    message: str                        # Thông báo kết quả
    total: int                          # Tổng số bản ghi khoa trả về
    data: List[DepartmentResponse]      # Danh sách các khoa


class DepartmentDeleteResponse(BaseModel):
    """
    Schema chuẩn hóa JSON trả về khi xóa Khoa thành công (DELETE /departments/{id}).
    """
    message: str                              # Thông báo đã xóa thành công
    deleted_id: int                           # ID của khoa vừa bị xóa
    data: Optional[DepartmentResponse] = None  # Thông tin khoa trước khi xóa (nếu có)
