# ============================================================================
# Module: api/app/utils/file_handler.py
# Mục đích: Cung cấp các hàm tiện ích xử lý file hình ảnh sinh viên trên ổ đĩa:
#           1. Tạo sẵn thư mục lưu trữ ảnh (uploads/students) nếu chưa tồn tại
#           2. Kiểm tra tính hợp lệ của file upload (tên file, đuôi file, MIME type, dung lượng)
#           3. Lưu file ảnh với tên ngẫu nhiên duy nhất (UUID) để tránh trùng/ghi đè
#           4. Chuyển đổi đường dẫn tương đối <-> tuyệt đối và xóa file ảnh cũ khi cập nhật/xóa
# ============================================================================

import os  # Thư viện chuẩn dùng để gọi os.remove() xóa file vật lý khỏi ổ đĩa
import uuid  # Thư viện sinh mã định danh ngẫu nhiên UUID4 giúp đặt tên file ảnh không bao giờ trùng
from pathlib import Path  # Lớp Path xử lý tách đuôi file (.suffix) và ghép đường dẫn đa nền tảng
from fastapi import HTTPException, UploadFile, status  # Đối tượng file upload và công cụ trả lỗi HTTP

# Import thư mục gốc dự án (BASE_DIR) và đường dẫn thư mục upload (UPLOAD_DIR) từ cấu hình
from api.app.config.database import BASE_DIR, UPLOAD_DIR

# Tập hợp các phần mở rộng (đuôi file) hợp lệ được phép upload làm ảnh sinh viên
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}

# Tập hợp các kiểu nội dung MIME (Content-Type) hợp lệ của file ảnh
ALLOWED_CONTENT_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/gif",
    "image/webp",
}

# Quy định dung lượng tối đa cho 1 file ảnh là 5 MB (tính theo byte: 5 * 1024 KB * 1024 bytes)
MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024


def ensure_upload_dir() -> Path:
    """
    Hàm đảm bảo thư mục lưu hình ảnh (ví dụ: d:\\HỌC TẬP\\ASM\\uploads\\students) luôn tồn tại.
    Nếu thư mục chưa tồn tại thì tự động tạo mới để tránh lỗi FileNotFoundError khi ghi file.
    """
    # Ghép đường dẫn gốc dự án với đường dẫn tương đối UPLOAD_DIR trong .env
    upload_path = BASE_DIR / UPLOAD_DIR
    # Tạo thư mục (parents=True: tạo luôn thư mục cha nếu thiếu; exist_ok=True: bỏ qua nếu đã có)
    upload_path.mkdir(parents=True, exist_ok=True)
    # Trả về đối tượng Path trỏ tới thư mục vừa đảm bảo tồn tại
    return upload_path


async def save_student_image(file: UploadFile) -> str:
    """
    Hàm bất đồng bộ kiểm tra tính hợp lệ và lưu file ảnh sinh viên xuống ổ đĩa.
    Trả về chuỗi đường dẫn tương đối chuẩn URL (ví dụ: 'uploads/students/a1b2c3.png')
    để lưu vào cột 'image' trong bảng students.
    """
    # Bước 1: Kiểm tra xem client/Postman có đính kèm file và có tên file hay không
    if not file or not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Vui lòng chọn một file hình ảnh để tải lên.",
        )

    # Bước 2: Lấy phần mở rộng (đuôi file) từ tên file gốc và chuyển về chữ thường (vd: '.PNG' -> '.png')
    file_ext = Path(file.filename).suffix.lower()

    # Bước 3: Kiểm tra đuôi file có nằm trong tập ALLOWED_EXTENSIONS không; nếu sai trả lỗi 400
    if file_ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Định dạng file '{file_ext}' không hợp lệ. Chỉ chấp nhận: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    # Bước 4: Kiểm tra Content-Type trong header của file upload có đúng là kiểu ảnh hay không
    if file.content_type and file.content_type.lower() not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Content-Type '{file.content_type}' không phải định dạng ảnh hợp lệ.",
        )

    # Bước 5: Đọc toàn bộ dữ liệu nhị phân (bytes) của file upload bằng từ khóa 'await'
    file_content = await file.read()

    # Bước 6: Chặn trường hợp upload file rỗng (0 byte)
    if not file_content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File hình ảnh tải lên không được rỗng.",
        )

    # Bước 7: Kiểm tra kích thước file không được vượt quá ngưỡng 5MB
    if len(file_content) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dung lượng hình ảnh vượt quá giới hạn cho phép (tối đa 5MB).",
        )

    # Bước 8: Đảm bảo thư mục lưu ảnh đích đã tồn tại trên ổ đĩa
    upload_dir_path = ensure_upload_dir()

    # Bước 9: Sinh tên file mới ngẫu nhiên 32 ký tự hex (UUID4) + đuôi file gốc để tránh ghi đè file cũ
    unique_filename = f"{uuid.uuid4().hex}{file_ext}"

    # Bước 10: Tạo đường dẫn file đầy đủ trên ổ đĩa nơi sẽ ghi dữ liệu ảnh
    destination_path = upload_dir_path / unique_filename

    # Bước 11: Mở file ở chế độ ghi nhị phân ('wb' = write binary) và ghi toàn bộ bytes ảnh xuống ổ đĩa
    with open(destination_path, "wb") as buffer:
        buffer.write(file_content)

    # Bước 12: Trả về đường dẫn tương đối dùng dấu '/' để lưu vào DB và dễ tạo URL xem ảnh
    relative_path = f"{UPLOAD_DIR.strip('/')}/{unique_filename}"
    return relative_path


def resolve_image_path(relative_path: str) -> Path:
    """
    Chuyển đổi đường dẫn tương đối lưu trong CSDL (vd: 'uploads/students/abc.png')
    thành đường dẫn tuyệt đối đầy đủ trên máy (vd: 'd:\\HỌC TẬP\\ASM\\uploads\\students\\abc.png').
    """
    # Ghép BASE_DIR với đường dẫn tương đối và trả về đối tượng Path
    return BASE_DIR / relative_path


def delete_student_image_file(relative_path: str | None) -> bool:
    """
    Xóa file ảnh vật lý trên ổ đĩa theo đường dẫn tương đối lưu trong DB.
    Trả về True nếu đã xóa được file, False nếu sinh viên chưa có ảnh hoặc file không tồn tại.
    """
    # Nếu đường dẫn là None hoặc chuỗi rỗng thì không có gì để xóa -> trả về False
    if not relative_path:
        return False

    # Chuyển sang đường dẫn tuyệt đối trên ổ đĩa để kiểm tra và xóa
    file_path = resolve_image_path(relative_path)

    # Chỉ xóa khi đường dẫn thực sự tồn tại và đúng là một file (tránh xóa nhầm thư mục)
    if file_path.exists() and file_path.is_file():
        # Gọi os.remove() để xóa vĩnh viễn file ảnh khỏi ổ đĩa
        os.remove(file_path)
        return True

    # Trả về False nếu file không còn tồn tại trên hệ thống
    return False
