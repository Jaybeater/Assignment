from sqlalchemy import CheckConstraint, Column, ForeignKey, Integer, String, Text  # Nhập sqlalchemy để khai báo bảng hoặc truy vấn database.
from sqlalchemy.orm import relationship  # Nhập sqlalchemy.orm để quản lý session, model ORM và quan hệ giữa các bảng.

from database import Base  # Nhập database để dùng cấu hình engine, session và lớp Base của dự án.


class Order(Base):  # Ánh xạ đối tượng đơn hàng tới bảng orders.
    __tablename__ = "orders"  # Đặt tên bảng lưu đơn hàng trong database.
    __table_args__ = (  # Khai báo các ràng buộc dữ liệu áp dụng trực tiếp tại database.
        CheckConstraint("priority IN ('High', 'Medium', 'Low')", name="ck_orders_priority"),  # Chỉ chấp nhận ba mức ưu tiên High, Medium và Low.
        CheckConstraint("status IN ('Pending', 'Processing', 'Completed')", name="ck_orders_status"),  # Giới hạn trạng thái đơn hàng trong ba giá trị cho phép.
    )

    order_id = Column(Integer, primary_key=True, autoincrement=True)  # Mã đơn là khóa chính kiểu số nguyên, tự tăng khi thêm bản ghi.
    customer_name = Column(String(150), nullable=False)  # Tên khách hàng tối đa 150 ký tự và không được NULL.
    product_description = Column(Text, nullable=False)  # Lưu mô tả dài của đơn hàng, bắt buộc có giá trị.
    priority = Column(String(10), nullable=False)  # Lưu nhãn ưu tiên do mô hình ML dự đoán.
    status = Column(String(20), nullable=False, default="Pending")  # Lưu trạng thái; ORM dùng Pending nếu chưa truyền giá trị.

    # Đây là thuộc tính ORM, không tạo thêm cột trong bảng orders.
    logs = relationship("OrderLog", back_populates="order", cascade="all, delete-orphan", passive_deletes=True)  # Liên kết đơn với nhật ký; phối hợp ORM và FK CASCADE để xóa nhật ký theo đơn.


class OrderLog(Base):  # Ánh xạ nhật ký soạn email tới bảng order_logs.
    __tablename__ = "order_logs"  # Đặt tên bảng lưu nội dung email hoặc lỗi khi soạn email.

    id = Column(Integer, primary_key=True, autoincrement=True)  # Mã nhật ký là khóa chính tự tăng.
    order_id = Column(Integer, ForeignKey("orders.order_id", ondelete="CASCADE"), nullable=False, index=True)  # Khóa ngoại trỏ tới đơn hàng; có chỉ mục và tự xóa nhật ký khi đơn bị xóa.
    email_content = Column(Text, nullable=False)  # Lưu nội dung email được soạn hoặc thông báo lỗi của tác vụ nền.
    order = relationship("Order", back_populates="logs")  # Cho phép truy cập đơn hàng từ một đối tượng nhật ký.
