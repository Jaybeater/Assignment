"""Kiểm tra CRUD thật với SQLite tạm và pipeline ML thật, không dùng DB bài học."""

import os  # Nhập os để thiết lập biến môi trường trong bài test.
import tempfile  # Nhập tempfile để tạo tài nguyên tạm và tránh sửa dữ liệu thật.
import unittest  # Nhập unittest để khai báo lớp test và các phép kiểm tra kết quả.
from pathlib import Path  # Nhập pathlib để xây dựng đường dẫn file tạm bằng Path.
from unittest.mock import patch  # Nhập unittest.mock để thay thế phụ thuộc trong phạm vi kiểm thử.

import httpx  # Nhập httpx để tạo phản hồi giả và HTTP client cho test.
from fastapi.testclient import TestClient  # Nhập fastapi.testclient để gửi request tới ứng dụng ngay trong bài test.
from sqlalchemy import create_engine, event, select  # Nhập sqlalchemy để tạo database tạm, bật sự kiện và truy vấn dữ liệu.
from sqlalchemy.orm import sessionmaker  # Nhập sqlalchemy.orm để tạo bộ sinh session cho database kiểm thử.

# Import cấu hình không tự kết nối DB. Test thay engine trước khi chạy lifespan.
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg2://unused:unused@localhost/unused")  # Đặt URL dự phòng để import cấu hình; engine sẽ được thay bằng SQLite trước khi chạy app.
os.environ["APP_API_KEY"] = "assignment-test-only"  # Dùng API key giả chỉ phục vụ kiểm thử REST API.
import main  # Nhập main để truy cập ứng dụng và các hàm cần kiểm thử.

HIGH = "Giao hỏa tốc 10 laptop cho khách VIP khai trương ngày mai"  # Mô tả mẫu có nhu cầu gấp, dùng để kiểm tra nhãn High.
MEDIUM = "Đặt 5 bàn phím cho văn phòng, giao tiêu chuẩn trong 3 ngày làm việc"  # Mô tả mẫu giao tiêu chuẩn, dùng để kiểm tra nhãn Medium.
LOW = "Mua phụ kiện giá rẻ, không gấp, giao tiết kiệm tuần sau cũng được"  # Mô tả mẫu không gấp, dùng để kiểm tra nhãn Low.


class OrderTests(unittest.TestCase):  # Nhóm bài kiểm thử CRUD, kiểm tra đầu vào và nhật ký đơn hàng.
    def setUp(self):  # Chuẩn bị database tạm, môi trường và TestClient trước mỗi bài kiểm thử.
        if not hasattr(main, "app"):  # Kiểm tra module main đã cung cấp ứng dụng FastAPI.
            self.fail("Chưa triển khai ứng dụng CRUD")  # Đánh dấu test thất bại với thông báo ứng dụng chưa được triển khai.
        self.directory = tempfile.TemporaryDirectory()  # Tạo thư mục riêng cho database của bài test hiện tại.
        self.addCleanup(self.directory.cleanup)  # Đăng ký xóa thư mục tạm sau test, kể cả khi test thất bại.
        self.engine = create_engine("sqlite:///" + str(Path(self.directory.name) / "test.db"),  # Tạo engine SQLite tới file tạm, không dùng database bài làm.
                                    connect_args={"check_same_thread": False})  # Cho phép SQLite được dùng từ các luồng của TestClient.
        self.addCleanup(self.engine.dispose)  # Đăng ký đóng pool kết nối trước khi xóa thư mục tạm.
        event.listen(self.engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))  # Bật ràng buộc khóa ngoại SQLite để kiểm tra xóa dây chuyền thật.
        self.sessions = sessionmaker(bind=self.engine, expire_on_commit=False)  # Tạo session factory riêng cho database test.
        self.patches = [patch.object(main, "engine", self.engine),  # Chuẩn bị thay engine của ứng dụng bằng engine SQLite tạm.
                        patch.object(main, "SessionLocal", self.sessions)]  # Thay cả session factory của tác vụ nền bằng session test.
        for p in self.patches:  # Lần lượt kích hoạt các patch database đã chuẩn bị.
            p.start()  # Bắt đầu thay phụ thuộc thật bằng đối tượng của bài test.
            self.addCleanup(p.stop)  # Đăng ký khôi phục phụ thuộc gốc sau bài test.
        self.env = patch.dict(os.environ, {"APP_API_KEY": "assignment-test-only", "GEMINI_API_KEY": "", "GEMINI_MODEL": "test-model"})  # Cố định cấu hình test; để key Gemini trống để không gọi dịch vụ thật.
        self.env.start()  # Áp dụng cấu hình môi trường tạm thời cho bài test.
        self.addCleanup(self.env.stop)  # Khôi phục biến môi trường ban đầu sau test.
        self.client = self.enterContext(TestClient(main.app))  # Mở TestClient, chạy lifespan và đăng ký đóng client tự động.

        def get_test_db():  # Cấp session SQLite tạm thay cho session PostgreSQL thật.
            with self.sessions() as db:  # Mở session database tạm và tự đóng khi thoát khối with.
                yield db  # Cấp session test cho dependency của route.
        main.app.dependency_overrides[main.get_db] = get_test_db  # Chuyển dependency database của các route sang SQLite tạm.
        self.addCleanup(main.app.dependency_overrides.clear)  # Xóa override sau test để không ảnh hưởng các bài kiểm tra khác.
        self.headers = {"X-API-Key": "assignment-test-only"}  # Chuẩn bị header chứa API key giả hợp lệ cho request test.

    def create(self, description=LOW, **extra):  # Hàm trợ giúp gửi POST tạo đơn với mô tả và các trường tùy chỉnh.
        return self.client.post("/api/orders", headers=self.headers, json={  # Gửi JSON tới route tạo đơn với header xác thực của test.
            "customer_name": "Nguyễn An", "product_description": description, **extra,  # Truyền tên, mô tả và các trường bổ sung để thử nhiều tình huống đầu vào.
        })

    def test_api_crud_reclassifies_and_not_found(self):  # Kiểm tra tạo, đọc, sửa, xóa đơn; phân loại lại và phản hồi 404.
        created = self.create()  # Tạo đơn mẫu qua API và lưu kết quả để dùng ở bước kiểm tra tiếp theo.
        self.assertEqual(created.status_code, 201)  # Kiểm tra mã HTTP 201: tạo đơn thành công.
        order = created.json()  # Đọc phản hồi JSON thành dữ liệu Python để kiểm tra trường của đơn hàng.
        self.assertEqual((order["priority"], order["status"]), ("Low", "Pending"))  # Kiểm tra hai giá trị bằng nhau.
        self.assertEqual(len(self.client.get("/api/orders", headers=self.headers).json()), 1)  # Kiểm tra hai giá trị bằng nhau; kết quả mong đợi là 1.
        updated = self.client.put(f"/api/orders/{order['order_id']}", headers=self.headers, json={  # Gửi request kiểm thử và lưu phản hồi vào updated để kiểm tra kết quả.
            "customer_name": "Nguyễn Bình", "product_description": MEDIUM, "status": "Processing",  # Dữ liệu cập nhật có mô tả Medium và trạng thái Processing.
        })
        self.assertEqual(updated.status_code, 200)  # Kiểm tra mã HTTP 200: xử lý thành công.
        self.assertEqual((updated.json()["priority"], updated.json()["status"]), ("Medium", "Processing"))  # Kiểm tra hai giá trị bằng nhau.
        deleted = self.client.delete(f"/api/orders/{order['order_id']}", headers=self.headers)  # Gửi request kiểm thử và lưu phản hồi vào deleted để kiểm tra kết quả.
        self.assertEqual(deleted.status_code, 204)  # Kiểm tra mã HTTP 204: xóa thành công.
        self.assertEqual(self.client.get("/api/orders", headers=self.headers).json(), [])  # Kiểm tra hai giá trị bằng nhau.
        self.assertEqual(self.client.delete(f"/api/orders/{order['order_id']}", headers=self.headers).status_code, 404)  # Kiểm tra mã HTTP 404: không tìm thấy đơn.
        self.assertEqual(self.client.get("/html/orders/999/edit").status_code, 404)  # Kiểm tra mã HTTP 404: không tìm thấy đơn.

    def test_validation_rejects_blank_status_priority_and_partial_put(self):  # Kiểm tra dữ liệu trống/sai, trường priority tự gán và PUT thiếu dữ liệu bị từ chối.
        for extra in [{"customer_name": "   "}, {"product_description": "   "},  # Duyệt từng bộ dữ liệu để kiểm tra đủ các tình huống không hợp lệ.
                      {"status": "Unknown"}, {"priority": "High"}]:  # Thử thêm trạng thái ngoài danh sách và trường priority không được phép nhập.
            with self.subTest(extra=extra):  # Tách từng bộ dữ liệu thành trường hợp con để báo rõ trường hợp thất bại.
                self.assertEqual(self.create(**extra).status_code, 422)  # Kiểm tra mã HTTP 422: dữ liệu đầu vào bị từ chối.
        order = self.create().json()  # Tạo đơn mẫu qua API và lưu kết quả để dùng ở bước kiểm tra tiếp theo.
        self.assertEqual(self.client.put(f"/api/orders/{order['order_id']}", headers=self.headers,  # Kiểm tra mã HTTP 422: dữ liệu đầu vào bị từ chối.
                                        json={"status": "Completed"}).status_code, 422)  # Chỉ gửi status trong PUT, kỳ vọng 422 vì thiếu tên và mô tả bắt buộc.

    def test_api_key_required_and_bad_keys_rejected(self):  # Kiểm tra API yêu cầu key đúng còn giao diện HTML vẫn mở được.
        self.assertEqual(self.client.get("/api/orders").status_code, 401)  # Kiểm tra mã HTTP 401: thiếu hoặc sai API key.
        self.assertEqual(self.client.get("/api/orders", headers={"X-API-Key": "bad"}).status_code, 401)  # Kiểm tra mã HTTP 401: thiếu hoặc sai API key.
        self.assertEqual(self.client.get("/html/orders").status_code, 200)  # Kiểm tra mã HTTP 200: xử lý thành công.

    def test_html_rejects_empty_status_and_extra_priority(self):  # Kiểm tra form HTML từ chối trạng thái rỗng và trường priority truyền thêm.
        for extra in [{"status": ""}, {"priority": "High"}]:  # Duyệt từng bộ dữ liệu để kiểm tra đủ các tình huống không hợp lệ.
            with self.subTest(extra=extra):  # Tách từng bộ dữ liệu thành trường hợp con để báo rõ trường hợp thất bại.
                response = self.client.post("/html/orders/create", data={  # Gửi request kiểm thử và lưu phản hồi vào response để kiểm tra kết quả.
                    "customer_name": "Nguyễn An", "product_description": LOW, **extra,  # Ghép dữ liệu hợp lệ với trường cố ý sai để kiểm tra validation của form.
                }, follow_redirects=False)  # Không theo chuyển hướng tự động để giữ nguyên mã phản hồi của POST.
                self.assertEqual(response.status_code, 422)  # Kiểm tra mã HTTP 422: dữ liệu đầu vào bị từ chối.
        order = self.create().json()  # Tạo đơn mẫu qua API và lưu kết quả để dùng ở bước kiểm tra tiếp theo.
        response = self.client.post(f"/html/orders/{order['order_id']}/edit", data={  # Gửi request kiểm thử và lưu phản hồi vào response để kiểm tra kết quả.
            "customer_name": "Nguyễn An", "product_description": LOW,  # Chuẩn bị các trường hợp lệ của đơn đang sửa.
            "status": "Pending", "priority": "High",  # Chèn trường priority ngoài schema để xác nhận backend từ chối.
        }, follow_redirects=False)  # Không theo chuyển hướng tự động để kiểm tra phản hồi ngay sau POST.
        self.assertEqual(response.status_code, 422)  # Kiểm tra mã HTTP 422: dữ liệu đầu vào bị từ chối.

    def test_html_crud_validation_redirect_and_escaping(self):  # Kiểm tra CRUD qua form, chuyển hướng 303 và escape nội dung HTML.
        self.assertEqual(self.client.get("/").status_code, 200)  # Kiểm tra mã HTTP 200: xử lý thành công.
        self.assertEqual(self.client.get("/html/orders/create").status_code, 200)  # Kiểm tra mã HTTP 200: xử lý thành công.
        invalid = self.client.post("/html/orders/create", data={"customer_name": "  ", "product_description": LOW})  # Gửi request kiểm thử và lưu phản hồi vào invalid để kiểm tra kết quả.
        self.assertEqual(invalid.status_code, 422)  # Kiểm tra mã HTTP 422: dữ liệu đầu vào bị từ chối.
        result = self.client.post("/html/orders/create", data={"customer_name": "<script>alert(1)</script>",  # Gửi request kiểm thử và lưu phản hồi vào result để kiểm tra kết quả.
                                  "product_description": LOW, "status": "Pending"}, follow_redirects=False)  # Gửi đủ mô tả/trạng thái và giữ phản hồi POST để kiểm tra chuyển hướng.
        self.assertEqual(result.status_code, 303)  # Kiểm tra mã HTTP 303: chuyển hướng sau POST.
        page = self.client.get(result.headers["location"])  # Gửi request kiểm thử và lưu phản hồi vào page để kiểm tra kết quả.
        self.assertNotIn("<script>alert(1)</script>", page.text)  # Kiểm tra giá trị không xuất hiện trong dữ liệu đích.
        self.assertIn("&lt;script&gt;", page.text)  # Kiểm tra giá trị có trong dữ liệu đích.
        order = self.client.get("/api/orders", headers=self.headers).json()[0]  # Gửi request kiểm thử và lưu phản hồi vào order để kiểm tra kết quả.
        edit = f"/html/orders/{order['order_id']}/edit"  # Tạo URL sửa tương ứng với mã đơn vừa thêm trong bài test.
        self.assertIn("alert(1)", self.client.get(edit).text)  # Kiểm tra giá trị có trong dữ liệu đích.
        response = self.client.post(edit, data={"customer_name": "Tên mới", "product_description": MEDIUM,  # Gửi request kiểm thử và lưu phản hồi vào response để kiểm tra kết quả.
                                               "status": "Completed"}, follow_redirects=False)  # Hoàn tất form sửa, không theo chuyển hướng để kiểm tra mã 303.
        self.assertEqual(response.status_code, 303)  # Kiểm tra mã HTTP 303: chuyển hướng sau POST.
        self.assertEqual(self.client.get("/api/orders", headers=self.headers).json()[0]["priority"], "Medium")  # Kiểm tra hai giá trị bằng nhau; kết quả mong đợi là 'Medium'.
        response = self.client.post(f"/html/orders/{order['order_id']}/delete", follow_redirects=False)  # Gửi request kiểm thử và lưu phản hồi vào response để kiểm tra kết quả.
        self.assertEqual(response.status_code, 303)  # Kiểm tra mã HTTP 303: chuyển hướng sau POST.
        self.assertEqual(self.client.get("/api/orders", headers=self.headers).json(), [])  # Kiểm tra hai giá trị bằng nhau.

    def test_only_high_creates_email_log_and_delete_cascades(self):  # Kiểm tra chỉ đơn High tạo nhật ký và xóa đơn sẽ xóa nhật ký liên quan.
        self.create(LOW)  # Tạo đơn theo mô tả mẫu để kiểm tra tác dụng lên nhật ký email.
        self.create(MEDIUM)  # Tạo đơn theo mô tả mẫu để kiểm tra tác dụng lên nhật ký email.
        with self.sessions() as db:  # Mở session database tạm và tự đóng khi thoát khối with.
            self.assertEqual(len(db.scalars(select(main.OrderLog)).all()), 0)  # Kiểm tra hai giá trị bằng nhau; kết quả mong đợi là 0.
        high = self.create(HIGH).json()  # Tạo đơn mẫu qua API và lưu kết quả để dùng ở bước kiểm tra tiếp theo.
        with self.sessions() as db:  # Mở session database tạm và tự đóng khi thoát khối with.
            logs = db.scalars(select(main.OrderLog)).all()  # Truy vấn nhật ký trong database tạm để kiểm tra tác vụ đã ghi dữ liệu.
            self.assertEqual(len(logs), 1)  # Kiểm tra hai giá trị bằng nhau; kết quả mong đợi là 1.
            self.assertEqual(logs[0].order_id, high["order_id"])  # Kiểm tra hai giá trị bằng nhau.
            self.assertIn("GEMINI_API_KEY", logs[0].email_content)  # Kiểm tra giá trị có trong dữ liệu đích.
        self.assertEqual(self.client.delete(f"/api/orders/{high['order_id']}", headers=self.headers).status_code, 204)  # Kiểm tra mã HTTP 204: xóa thành công.
        with self.sessions() as db:  # Mở session database tạm và tự đóng khi thoát khối with.
            self.assertEqual(len(db.scalars(select(main.OrderLog)).all()), 0)  # Kiểm tra hai giá trị bằng nhau; kết quả mong đợi là 0.


if __name__ == "__main__":  # Chỉ chạy test tự động khi thực thi trực tiếp file này.
    unittest.main()  # Khám phá và chạy các test trong file, in báo cáo kết quả.
