from typing import Literal  # Nhập typing để giới hạn giá trị hợp lệ bằng kiểu Literal.

from pydantic import BaseModel, ConfigDict, Field  # Nhập pydantic để khai báo schema và kiểm tra dữ liệu đầu vào/đầu ra.

Priority = Literal["High", "Medium", "Low"]  # Định nghĩa kiểu dữ liệu chỉ nhận ba nhãn ưu tiên này.
OrderStatus = Literal["Pending", "Processing", "Completed"]  # Định nghĩa kiểu dữ liệu chỉ nhận ba trạng thái này.


class OrderInput(BaseModel):  # Schema chung cho các trường người dùng được nhập.
    # strip trước khi kiểm tra độ dài, chặn chuỗi chỉ chứa khoảng trắng.
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")  # Bỏ khoảng trắng hai đầu chuỗi và từ chối trường ngoài schema.
    customer_name: str = Field(min_length=1, max_length=150)  # Yêu cầu tên khách hàng là chuỗi dài từ 1 đến 150 ký tự.
    product_description: str = Field(min_length=5, max_length=10000)  # Yêu cầu mô tả là chuỗi dài từ 5 đến 10000 ký tự.


class OrderCreate(OrderInput):  # Schema tạo đơn kế thừa thông tin chung và có trạng thái mặc định.
    status: OrderStatus = "Pending"  # Khi tạo đơn mà thiếu status, dùng giá trị mặc định Pending.


class OrderUpdate(OrderInput):  # Schema cập nhật đầy đủ các trường được phép sửa.
    # PUT thay toàn bộ các trường được phép sửa nên status là bắt buộc.
    status: OrderStatus  # Trường trạng thái bắt buộc, phải thuộc các giá trị OrderStatus.


class OrderResponse(BaseModel):  # Schema quy định các trường được trả ra JSON.
    # Cho phép đọc thuộc tính ORM (order.order_id...) để trả JSON.
    model_config = ConfigDict(from_attributes=True)  # Cho phép Pydantic đọc thuộc tính đối tượng ORM để tạo dữ liệu phản hồi.
    order_id: int  # Mã đơn trả về dưới dạng số nguyên.
    customer_name: str  # Tên khách hàng trả về dưới dạng chuỗi.
    product_description: str  # Mô tả đơn hàng trả về dưới dạng chuỗi.
    priority: Priority  # Nhãn ưu tiên trả về phải là High, Medium hoặc Low.
    status: OrderStatus  # Trường trạng thái bắt buộc, phải thuộc các giá trị OrderStatus.
