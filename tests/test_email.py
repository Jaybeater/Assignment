"""Giả lập HTTP của Gemini; tác vụ, routing, model và lưu DB đều chạy thật."""

import asyncio  # Nhập asyncio để chạy coroutine tác vụ email trong bài test đồng bộ.
import json  # Nhập json để đọc JSON trong request gửi tới Gemini.
import os  # Nhập os để thiết lập biến môi trường trong bài test.
import unittest  # Nhập unittest để khai báo lớp test và các phép kiểm tra kết quả.
from unittest.mock import patch  # Nhập unittest.mock để thay thế phụ thuộc trong phạm vi kiểm thử.

import httpx  # Nhập httpx để tạo phản hồi giả và HTTP client cho test.
from sqlalchemy import select  # Nhập sqlalchemy để tạo database tạm, bật sự kiện và truy vấn dữ liệu.

import test_orders  # Nhập test_orders để tái sử dụng thiết lập và dữ liệu mẫu của test CRUD.
import main  # Nhập main để truy cập ứng dụng và các hàm cần kiểm thử.


def gemini_response(text, finish_reason="STOP"):  # Tạo JSON phản hồi giả có cấu trúc tương tự Gemini.
    return {"candidates": [{"index": 0, "content": {"role": "model", "parts": [{"text": text}]},  # Tạo phương án trả lời chứa phần văn bản email do test cung cấp.
                            "finishReason": finish_reason}], "usageMetadata": {"promptTokenCount": 20, "candidatesTokenCount": 20, "totalTokenCount": 40}}  # Gắn lý do kết thúc và số token giả lập để phản hồi có cấu trúc gần với Gemini.


class EmailTests(unittest.TestCase):  # Nhóm bài kiểm thử tác vụ email với HTTP Gemini được giả lập.
    setUp = test_orders.OrderTests.setUp  # Tái sử dụng thiết lập database và TestClient của nhóm test CRUD.
    create = test_orders.OrderTests.create  # Tái sử dụng hàm trợ giúp tạo đơn hàng của nhóm test CRUD.

    def transport_patch(self, handler):  # Thay HTTP client của Gemini bằng client dùng MockTransport.
        client_class = httpx.AsyncClient  # Giữ tham chiếu client thật trước khi patch để tránh gọi lặp vào mock.
        transport = httpx.MockTransport(handler)  # Chuyển request HTTP qua hàm giả lập, không gửi tới Gemini thật.
        return patch.object(main.httpx, "AsyncClient", side_effect=lambda **kw: client_class(transport=transport, **kw))  # Tạo patch để mọi client Gemini mới đều dùng transport giả lập.

    def log_contents(self):  # Đọc nội dung tất cả nhật ký email trong database tạm.
        with self.sessions() as db:  # Mở session database tạm và tự đóng khi thoát khối with.
            return [log.email_content for log in db.scalars(select(main.OrderLog)).all()]  # Trả danh sách nội dung nhật ký để so sánh kết quả trong test.

    def test_email_success_via_api_and_html_and_no_email_on_update(self):  # Kiểm tra API và form đều soạn email cho đơn High mới; sửa đơn không soạn thêm.
        def handle(request):  # Giả lập phản hồi của Gemini hoặc kiểm tra request ứng dụng gửi đi.
            payload = json.loads(request.content)  # Giải mã phần thân request ứng dụng gửi tới Gemini để kiểm tra payload.
            self.assertEqual(str(request.url), "https://generativelanguage.googleapis.com/v1beta/models/test-model:generateContent")  # Kiểm tra hai giá trị bằng nhau; kết quả mong đợi là 'https://generativelanguage.googleapis.com/v1beta/models/test-model:generateContent'.
            self.assertEqual(request.headers["x-goog-api-key"], "test-key-not-real")  # Kiểm tra hai giá trị bằng nhau; kết quả mong đợi là 'test-key-not-real'.
            self.assertIn("Nguyễn An", payload["contents"][0]["parts"][0]["text"])  # Kiểm tra giá trị có trong dữ liệu đích.
            self.assertIn("order_id", payload["contents"][0]["parts"][0]["text"])  # Kiểm tra giá trị có trong dữ liệu đích.
            self.assertNotIn("key=", str(request.url))  # Kiểm tra giá trị không xuất hiện trong dữ liệu đích.
            self.assertIn("systemInstruction", payload)  # Kiểm tra giá trị có trong dữ liệu đích.
            return httpx.Response(200, json=gemini_response("Kính gửi Nguyễn An, chúng tôi đã nhận đơn ưu tiên cao."))  # Trả HTTP 200 cùng nội dung Gemini giả lập để kiểm tra nhánh thành công.
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key-not-real"}), self.transport_patch(handle):  # Tạm đặt key giả và chặn HTTP bằng transport giả trong phạm vi bài kiểm thử.
            order = self.create(test_orders.HIGH)  # Tạo đơn mẫu qua API và lưu kết quả để dùng ở bước kiểm tra tiếp theo.
            self.assertEqual(order.status_code, 201)  # Kiểm tra mã HTTP 201: tạo đơn thành công.
            response = self.client.post("/html/orders/create", data={"customer_name": "Nguyễn An",  # Gửi request kiểm thử và lưu phản hồi vào response để kiểm tra kết quả.
                                        "product_description": test_orders.HIGH}, follow_redirects=False)  # Gửi mô tả High qua form; tắt tự theo chuyển hướng để kiểm tra mã 303.
            self.assertEqual(response.status_code, 303)  # Kiểm tra mã HTTP 303: chuyển hướng sau POST.
            self.assertEqual(len(self.log_contents()), 2)  # Kiểm tra hai giá trị bằng nhau; kết quả mong đợi là 2.
            self.assertTrue(all(content.startswith("Kính gửi") for content in self.log_contents()))  # Kiểm tra điều kiện đúng.
            self.assertIn("Kính gửi Nguyễn An", self.client.get("/html/orders").text)  # Kiểm tra giá trị có trong dữ liệu đích.
            self.client.put(f"/api/orders/{order.json()['order_id']}", headers=self.headers,  # Gửi request kiểm thử để thực hiện thao tác đơn hàng qua route thật.
                            json={"customer_name": "Nguyễn An", "product_description": test_orders.HIGH, "status": "Completed"})  # Sửa đơn High sang Completed để kiểm tra cập nhật không tạo thêm email.
            self.assertEqual(len(self.log_contents()), 2)  # Kiểm tra hai giá trị bằng nhau; kết quả mong đợi là 2.

    def test_transient_503_retries_then_saves_email(self):  # Kiểm tra lỗi 503 được thử lại và email thành công được lưu.
        attempts = []  # Khởi tạo danh sách đếm số lần API giả được gọi.
        def handle(request):  # Giả lập phản hồi của Gemini hoặc kiểm tra request ứng dụng gửi đi.
            attempts.append(1)  # Ghi nhận thêm một lần gọi để kiểm tra cơ chế thử lại.
            if len(attempts) == 1:  # Chỉ cho lần gọi đầu thất bại, các lần sau trả thành công.
                return httpx.Response(503, json={"error": {"message": "Busy"}})  # Trả HTTP 503 giả lập dịch vụ tạm không sẵn sàng.
            return httpx.Response(200, json=gemini_response("Email sau khi thử lại"))  # Trả HTTP 200 cùng nội dung Gemini giả lập để kiểm tra nhánh thành công.
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), self.transport_patch(handle):  # Tạm đặt key giả và chặn HTTP bằng transport giả trong phạm vi bài kiểm thử.
            self.assertEqual(self.create(test_orders.HIGH).status_code, 201)  # Kiểm tra mã HTTP 201: tạo đơn thành công.
        self.assertEqual(self.log_contents(), ["Email sau khi thử lại"])  # Kiểm tra hai giá trị bằng nhau.

    def test_401_does_not_lose_order_or_crash_request(self):  # Kiểm tra Gemini báo 401 vẫn giữ đơn và không lưu nội dung lỗi riêng tư.
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), self.transport_patch(  # Tạm đặt key giả và chặn HTTP bằng transport giả trong phạm vi bài kiểm thử.
            lambda request: httpx.Response(401, json={"error": {"message": "private-response"}})  # Giả lập HTTP 401 có nội dung riêng tư; ứng dụng chỉ nên ghi mã lỗi.
        ):
            self.assertEqual(self.create(test_orders.HIGH).status_code, 201)  # Kiểm tra mã HTTP 201: tạo đơn thành công.
        self.assertEqual(len(self.client.get("/api/orders", headers=self.headers).json()), 1)  # Kiểm tra hai giá trị bằng nhau; kết quả mong đợi là 1.
        self.assertIn("401", self.log_contents()[0])  # Kiểm tra giá trị có trong dữ liệu đích.
        self.assertNotIn("private-response", self.log_contents()[0])  # Kiểm tra giá trị không xuất hiện trong dữ liệu đích.

    def test_timeout_does_not_crash_request(self):  # Kiểm tra timeout Gemini được ghi thành lỗi mà không làm mất đơn.
        def handle(request):  # Giả lập phản hồi của Gemini hoặc kiểm tra request ứng dụng gửi đi.
            raise httpx.ReadTimeout("timeout", request=request)  # Giả lập timeout khi đang đọc phản hồi từ Gemini.
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), self.transport_patch(handle):  # Tạm đặt key giả và chặn HTTP bằng transport giả trong phạm vi bài kiểm thử.
            self.assertEqual(self.create(test_orders.HIGH).status_code, 201)  # Kiểm tra mã HTTP 201: tạo đơn thành công.
        self.assertIn("[LỖI]", self.log_contents()[0])  # Kiểm tra giá trị có trong dữ liệu đích.

    def test_empty_or_malformed_responses_are_not_saved_as_success(self):  # Kiểm tra phản hồi rỗng, bị cắt, bị chặn hoặc chỉ có thought đều bị từ chối.
        for payload in [{}, {"candidates": []}, gemini_response("  "),  # Duyệt từng bộ dữ liệu để kiểm tra đủ các tình huống không hợp lệ.
                        gemini_response("Bị cắt", "MAX_TOKENS"),  # Giả lập nội dung bị cắt do đạt giới hạn token.
                        {"promptFeedback": {"blockReason": "SAFETY"}},  # Giả lập yêu cầu bị Gemini chặn bởi bộ lọc an toàn.
                        {"candidates": [{"content": {"parts": [{"text": "Thinking only", "thought": True}]}, "finishReason": "STOP"}]}]:  # Giả lập chỉ có phần thought, không có văn bản email trả lời hợp lệ.
            with self.subTest(payload=payload), patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), self.transport_patch(  # Tách từng bộ dữ liệu thành trường hợp con để báo rõ trường hợp thất bại.
                lambda request: httpx.Response(200, json=payload)  # Trả HTTP 200 nhưng kèm từng payload lỗi để kiểm tra xác thực nội dung.
            ):
                self.assertEqual(self.create(test_orders.HIGH).status_code, 201)  # Kiểm tra mã HTTP 201: tạo đơn thành công.
                self.assertTrue(self.log_contents()[-1].startswith("[LỖI]"))  # Kiểm tra điều kiện đúng.

    def test_deleted_order_cannot_receive_orphan_log(self):  # Kiểm tra đơn bị xóa lúc chờ Gemini không tạo nhật ký mồ côi.
        order = self.create().json()  # Tạo đơn mẫu qua API và lưu kết quả để dùng ở bước kiểm tra tiếp theo.
        def handle(request):  # Giả lập phản hồi của Gemini hoặc kiểm tra request ứng dụng gửi đi.
            with self.sessions() as db:  # Mở session database tạm và tự đóng khi thoát khối with.
                db.delete(db.get(main.Order, order["order_id"]))  # Xóa đơn trong lúc giả lập Gemini đang xử lý yêu cầu.
                db.commit()  # Lưu thay đổi vào database tạm để kiểm tra nhìn thấy trạng thái mới.
            return httpx.Response(200, json=gemini_response("Email đã soạn"))  # Trả HTTP 200 cùng nội dung Gemini giả lập để kiểm tra nhánh thành công.
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), self.transport_patch(handle):  # Tạm đặt key giả và chặn HTTP bằng transport giả trong phạm vi bài kiểm thử.
            asyncio.run(main.draft_email_task(order["order_id"], "Nguyễn An", test_orders.HIGH))  # Chạy tác vụ async để xác minh không ghi nhật ký cho đơn đã xóa.
        self.assertEqual(self.log_contents(), [])  # Kiểm tra hai giá trị bằng nhau.


if __name__ == "__main__":  # Chỉ chạy test tự động khi thực thi trực tiếp file này.
    unittest.main()  # Khám phá và chạy các test trong file, in báo cáo kết quả.
