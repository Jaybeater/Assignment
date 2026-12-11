"""Điểm vào FastAPI cho Vercel, cùng cách tổ chức như Bài 8."""

from main import app  # Xuất lại đúng ứng dụng hiện có; Vercel quản lý server ASGI và vòng đời ứng dụng.
