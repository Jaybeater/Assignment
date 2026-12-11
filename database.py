import os  # Nhập os để đọc biến môi trường cấu hình ứng dụng.
from pathlib import Path  # Nhập pathlib để xử lý đường dẫn file bằng Path.

from dotenv import load_dotenv  # Nhập dotenv để nạp cấu hình từ file .env.
from sqlalchemy import create_engine  # Nhập sqlalchemy để khai báo bảng hoặc truy vấn database.
from sqlalchemy.engine import make_url  # Nhập sqlalchemy.engine để phân tích và chuẩn hóa chuỗi kết nối database.
from sqlalchemy.orm import declarative_base, sessionmaker  # Nhập sqlalchemy.orm để quản lý session, model ORM và quan hệ giữa các bảng.

BASE_DIR = Path(__file__).resolve().parent  # Lấy đường dẫn tuyệt đối tới thư mục chứa file hiện tại.
# Đọc đúng .env của ASM ngay cả khi chạy lệnh từ thư mục khác.
load_dotenv(BASE_DIR / ".env")  # Nạp cấu hình trong file .env vào biến môi trường của chương trình.
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()  # Đọc chuỗi kết nối database; bỏ khoảng trắng ở hai đầu.
if not DATABASE_URL:  # Dừng khởi tạo khi chưa có cấu hình kết nối database.
    raise RuntimeError("Chưa có DATABASE_URL. Hãy tạo ASM/.env theo .env.example.")  # Phát sinh lỗi với thông báo cụ thể để dừng xử lý dữ liệu không hợp lệ.

url = make_url(DATABASE_URL)  # Phân tích chuỗi kết nối thành đối tượng URL của SQLAlchemy.
if url.drivername in {"postgres", "postgresql"}:  # Nhận biết URL PostgreSQL chưa chỉ định driver.
    url = url.set(drivername="postgresql+psycopg2")  # Chọn psycopg2 làm driver kết nối PostgreSQL.

# pool_pre_ping kiểm tra kết nối cũ trước khi tái sử dụng.
engine = create_engine(url, pool_pre_ping=True)  # Tạo engine quản lý kết nối và kiểm tra kết nối trước khi sử dụng.
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)  # Tạo bộ sinh session: commit/flush chủ động, giữ thuộc tính đã nạp sau commit.
Base = declarative_base()  # Tạo lớp cha để các model ORM khai báo bảng database.


def get_db():  # Cấp session database cho request và bảo đảm đóng session sau khi dùng.
    db = SessionLocal()  # Mở một session riêng để thực hiện các thao tác database.
    try:  # Bắt đầu khối thao tác cần xử lý lỗi hoặc bảo đảm dọn tài nguyên.
        yield db  # Cấp session cho route; khi route xong sẽ tiếp tục chạy phần finally.
    finally:  # Luôn thực hiện phần dọn tài nguyên, dù thành công hay thất bại.
        db.close()  # Luôn trả kết nối về pool, kể cả khi route phát sinh lỗi.
