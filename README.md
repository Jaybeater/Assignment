# Assignment: quản lý và phân loại đơn hàng

Ứng dụng thực hiện chặng 1–3 của `ASM_Huong_Dan_Va_Thang_Diem.pdf`.
Đã chuẩn bị các file cho chặng 4 (Bài 8: GitHub, Supabase và Vercel).
Xem [DEPLOY_VERCEL.md](DEPLOY_VERCEL.md) để đưa code lên repo
[Jaybeater/Assignment](https://github.com/Jaybeater/Assignment) và cấu hình Vercel.
Hiện mới chuẩn bị file; chưa kết nối Supabase hay thực hiện deployment.

## 1. Chạy trên máy của bạn

Mở terminal trong thư mục `ASM` chứa `main.py`. Môi trường `.venv` hiện đã
được tạo và cài đủ thư viện; chỉ cần kích hoạt rồi chạy ứng dụng. Khi cài lại
trên máy khác, dùng các lệnh sau:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Đã kiểm tra bằng Python 3.13 và scikit-learn 1.9.0. Giữ đúng phiên bản
scikit-learn trong `requirements.txt` khi nạp file pickle đã có.

File `.env` local đã được tạo cho database PostgreSQL riêng `asm_orders`,
dùng kết nối PostgreSQL local đã hoạt động ở bài thực hành trước.
Không đưa file này vào Git hoặc file ZIP nộp bài.
Trên máy khác, sao chép `.env.example` thành `.env`, điền thông tin riêng
và tạo database bằng pgAdmin/SQL:

```sql
CREATE DATABASE asm_orders;
```

Chuỗi kết nối nằm trong `DATABASE_URL`, ví dụ dùng placeholder:

```dotenv
DATABASE_URL=postgresql+psycopg2://postgres:YOUR_PASSWORD@localhost:5432/asm_orders
```

Mật khẩu có ký tự đặc biệt cần percent-encode khi ghép vào URL, chẳng hạn
`@` thành `%40`. Ứng dụng tự tạo hai bảng `orders`, `order_logs` khi khởi động;
không tự thay đổi cấu trúc bảng đã có hoặc nhập CSV vào database.
CSV dành cho training; dữ liệu người dùng được lưu qua CRUD.

```powershell
python train_model.py
python -m uvicorn main:app --reload
```

Hoặc chạy bằng FastAPI CLI như các bài thực hành (chọn một trong hai cách):

```powershell
fastapi dev main.py
```

`requirements.txt` dùng `fastapi[standard]` để cài cả thành phần CLI cần cho lệnh này.

Mở giao diện: <http://127.0.0.1:8000/html/orders>.
Swagger: <http://127.0.0.1:8000/docs>.

## 2. Mỗi file làm gì?

| File | Trách nhiệm |
| --- | --- |
| `data/orders_dataset.csv` | Dataset có sẵn: 900 đơn, đủ 5 cột, mỗi nhãn 300 dòng |
| `train_model.py` | Kiểm tra CSV, chia train/test, fit pipeline và xuất model/metrics |
| `model/priority_model.pkl` | Cả TF-IDF và Logistic Regression trong một pipeline |
| `model/priority_model.metrics.json` | Accuracy, precision/recall/F1, confusion matrix, phiên bản sklearn và hash CSV |
| `database.py` | Đọc `.env`, tạo engine và session của mỗi request |
| `models.py` | ORM hai bảng, ràng buộc priority/status và FK có cascade |
| `schemas.py` | Kiểm tra dữ liệu Pydantic; client không được tự đặt priority |
| `main.py` | Web, REST API, nghiệp vụ CRUD dùng chung và email nền |
| `templates/base.html`, `components.html`, `icons.html` | Layout dashboard, macro và icon SVG dùng chung |
| `static/css/app.css`, `static/js/app.js` | Màu sắc, responsive, tìm kiếm/lọc, menu mobile, xác nhận xóa và sao chép email |
| `templates/orders_list.html` | Thống kê thật, bảng đơn hàng và nhật ký email thu gọn |
| `templates/order_create.html` | Form dùng chung cho thêm và sửa |
| `templates/order_edit.html` | Kế thừa form tạo, truyền dữ liệu/URL cập nhật |
| `tests/` | Kiểm tra ML, CRUD, xử lý lỗi Gemini; không gọi API mất phí |

## 3. Luồng phân loại ML

`product_description` → TF-IDF → Logistic Regression → High/Medium/Low.

Chỉ dùng mô tả làm X và priority làm y. Dataset CSV được giữ nguyên; tên
khách hàng, mã đơn và trạng thái không được đưa vào mô hình. Sau khi loại
18 mô tả tương đương đặc trưng, còn 882 mẫu từ 900 dòng hợp lệ.

Trước khi chia train/test, HashingVectorizer tạo dấu vân tay từ đơn/cặp từ
mà không cần fit vocabulary hoặc IDF. Các câu có cosine similarity từ 0,85
được gom thành nhóm liên thông, không dựa vào nhãn. StratifiedGroupKFold
với 5 phần và seed 42 chọn cố định phần đầu làm holdout: 705 mẫu train
(585 nhóm), 177 mẫu test (145 nhóm). Kích thước test trên CSV khác có thể
lệch nhẹ 20% vì một nhóm không được tách đôi. Nếu thiếu nhóm độc lập, script
báo lỗi thay vì quay lại chia ngẫu nhiên làm lọt câu gần trùng sang test.

GridSearchCV chỉ chạy trên tập train, dùng 5 fold chia theo nhóm. Pipeline
TF-IDF được fit riêng trong từng fold, không học vocabulary/IDF từ validation
hoặc holdout. Tham số tìm kiếm: `C ∈ [0.1, 0.3, 1.0]` và `min_df ∈ [2, 3]`;
TF-IDF giới hạn 5.000 đặc trưng. C nhỏ làm regularization L2 mạnh hơn, còn
min_df bỏ từ xuất hiện ở quá ít mẫu. Chọn bằng F1 macro để các lớp có vai
trò ngang nhau; khi hòa điểm, thứ tự grid ưu tiên C nhỏ.

Kết quả hiện tại: train accuracy **100%**, holdout accuracy **100%**,
CV F1 macro **1,0000 ± 0,0000**; chọn `C=0.1`, `min_df=2`. Chưa thấy chênh
lệch train/test trên bộ dữ liệu này, nên chưa đủ bằng chứng để kết luận
mô hình đang overfitting hoặc đã hết overfitting. Nhiều câu trong CSV cùng
dạng nên vẫn cần tập đánh giá bên ngoài gồm mô tả thực tế và nhãn được kiểm
chứng. Gom nhóm trên từ/ngram chỉ xử lý câu gần trùng về bề mặt, không bảo
đảm nhận diện hết câu cùng mẫu hoặc cùng nghĩa. Không thêm dữ liệu tổng hợp,
không cố tình làm giảm điểm số để tạo cảm giác mô hình tổng quát tốt hơn.

`model/priority_model.metrics.json` lưu train/test accuracy, F1, chênh lệch
train/test, điểm CV từng fold, tham số được chọn, số nhóm, confusion matrix,
phiên bản sklearn và hash dataset. Pipeline xuất ra chỉ fit trên tập train,
không refit bằng holdout sau khi đánh giá. Backend vẫn nạp một file pickle.

Sau khi huấn luyện lại, dừng và khởi động lại backend để dùng model mới.
Chỉ nạp pickle do dự án tự tạo. Nguồn gốc dataset chưa được xác định trong
CSV; khi nộp bài, ghi đúng nguồn/phương pháp tạo dữ liệu đã sử dụng.

Tham khảo phương pháp: [Cross-validation theo nhóm của scikit-learn](https://scikit-learn.org/stable/modules/cross_validation.html#cross-validation-iterators-for-grouped-data).

## 4. Thử các chức năng

Mô tả ví dụ:

| Kỳ vọng | Mô tả |
| --- | --- |
| High | Giao hỏa tốc 10 laptop cho khách VIP khai trương ngày mai |
| Medium | Đặt 5 bàn phím cho văn phòng, giao tiêu chuẩn trong 3 ngày làm việc |
| Low | Mua phụ kiện giá rẻ, không gấp, giao tiết kiệm tuần sau cũng được |

Trên web, tạo đơn rồi kiểm tra badge ưu tiên. Sửa mô tả để xem priority thay
đổi; cập nhật trạng thái Pending/Processing/Completed. Xóa yêu cầu xác nhận
và xóa cả log liên quan. POST thành công redirect 303 nên F5 không gửi lại form.

REST API được bảo vệ bằng header `X-API-Key` (theo tiêu chí API Key trong DOCX).
Trong `/docs`, bấm **Authorize**, nhập giá trị `APP_API_KEY` ở file `.env` local.
Key cho API của ứng dụng và `GEMINI_API_KEY` là hai khóa khác nhau.
Web local chưa có đăng nhập; không xem API Key của REST là bảo vệ cho toàn bộ web.

| Phương thức | URL | Chức năng |
| --- | --- | --- |
| GET | `/api/orders` | Danh sách JSON |
| POST | `/api/orders` | Tạo đơn, tự gán priority, trả 201 |
| PUT | `/api/orders/{order_id}` | Cập nhật đầy đủ, phân loại lại, trả 200 |
| DELETE | `/api/orders/{order_id}` | Xóa và cascade log, trả 204 |

JSON POST:

```json
{
  "customer_name": "Nguyễn An",
  "product_description": "Giao hỏa tốc 10 laptop cho khách VIP khai trương ngày mai",
  "status": "Pending"
}
```

PUT nhận đủ ba trường trên; không gửi `priority` hoặc `order_id` trong body.
Chuỗi trắng, dữ liệu quá dài, trạng thái sai hoặc trường không cho phép trả
422; đơn không tồn tại trả 404; thiếu/sai API Key trả 401. Form HTML cũng
kiểm tra toàn bộ trường gửi lên; `status` rỗng và `priority` tự thêm bị từ chối.

## 5. Bật soạn email Gemini

Điền vào `.env` local rồi khởi động lại backend:

```dotenv
GEMINI_API_KEY=YOUR_GEMINI_API_KEY
GEMINI_MODEL=gemini-3.5-flash-lite
```

Lấy key tại <https://aistudio.google.com/apikey>: đăng nhập Google, chọn
**Create API key**, chọn/tạo project rồi sao chép key vào `GEMINI_API_KEY`.
Không gửi key qua chat hoặc đưa vào Git. Model mẫu trong `.env.example` là
`gemini-3.5-flash-lite`; có thể đổi theo quyền truy cập của project.
Gemini có free tier cho một số model/project, có giới hạn quota; không phải
mọi model hoặc mọi tài khoản đều miễn phí. Kiểm tra tier trước khi dùng.
Tham khảo: <https://ai.google.dev/gemini-api/docs/api-key> và
<https://ai.google.dev/api/generate-content>.

**Khác biệt với đề:** PDF yêu cầu OpenAI; dự án chuyển sang Gemini theo yêu
cầu của người học. Cần xác nhận với giảng viên việc thay nhà cung cấp khi chấm bài.


Khi thêm mới đơn High qua web hoặc API:

1. Phân loại và lưu đơn cùng một nhật ký có nội dung rỗng (đang soạn) vào PostgreSQL.
2. Xếp `draft_email_task` vào BackgroundTasks và trả response.
3. Task dùng `httpx.AsyncClient` gọi Gemini bằng `await`; thử lại tối đa 3 lần
   khi lỗi mạng, 429 hoặc 5xx. Không retry lỗi 401/403.
4. Tác vụ dùng session riêng để cập nhật nội dung vào đúng dòng trong `order_logs`.
5. Trang danh sách tự hiển thị bản nháp hoặc lỗi khi tác vụ kết thúc. Ứng dụng chỉ soạn bản nháp, không gửi mail.

Medium/Low không gọi Gemini; sửa đơn cũng không tạo email mới theo phạm vi PDF.
Nhật ký là lịch sử, nên sau khi sửa đơn có thể còn email phản ánh thông tin cũ.
Nếu thiếu key/model, hết quota, timeout, phản hồi rỗng hoặc bị cắt: đơn vẫn được
lưu và nhật ký hiện thông báo bắt đầu bằng `[LỖI]`, không giả lập email thành công.
Sau khi sửa cấu hình, tạo một đơn High mới để kiểm tra gọi Gemini thật.

BackgroundTasks chạy trong cùng tiến trình ứng dụng, không phải hàng đợi bền
vững: nếu tắt server giữa chừng, task chưa hoàn tất có thể bị mất.

## 6. Kiểm tra tự động

```powershell
python -m unittest discover -s tests -v
```

Tests dùng database SQLite trong thư mục tạm và giả lập HTTP bằng
`httpx.MockTransport`; model và nghiệp vụ ứng dụng chạy thật. Không cần
Gemini key, không tiêu tốn quota, không xóa dữ liệu PostgreSQL của bạn.
Việc chạy Gemini thật vẫn cần bạn điền key/model hợp lệ và kiểm tra riêng.

## 7. Phạm vi hiện tại

- Đã viết chặng 1–3 và comment tiếng Việt cho các đoạn quan trọng.
- `GEMINI_API_KEY` để trống cho bạn điền; `GEMINI_MODEL` đã có model mẫu.
- Đã có index.py, vercel.json, .python-version, .vercelignore và mẫu biến môi trường Vercel.
- Chưa điền kết nối Supabase, đẩy code lên GitHub hoặc tạo link deployment; xem DEPLOY_VERCEL.md.
- Chưa đóng gói nộp bài. Khi nộp, bỏ `.env`, `.venv/`, `__pycache__/`, không
  kèm key thật; giữ dataset, script train và model như đề yêu cầu.

## Giao diện dashboard

Giao diện dùng nền sáng, xanh dương và điều chỉnh bố cục cho máy tính/điện thoại.
Tìm kiếm mã đơn, tên khách hoặc mô tả hỗ trợ tiếng Việt không dấu; có thể kết hợp
lọc mức ưu tiên và trạng thái. Thống kê phản ánh toàn bộ đơn, không bị thay đổi
bởi bộ lọc bảng. Bộ lọc chỉ tác động phần hiển thị, không sửa database.

Với mỗi bản nháp đang chờ, trang kiểm tra nhật ký khoảng 3 giây một lần.
Khi có kết quả, trang tự mở đúng email để xem và sao chép. Nếu sau khoảng
2 phút vẫn chưa có kết quả, chọn “Cập nhật kết quả” để kiểm tra lại.
Nhãn “Đã cấu hình Gemini” chỉ cho biết đã điền key và tên model.

Form tạo/sửa có hướng dẫn, bộ đếm ký tự và hiển thị lỗi từ server. Xóa đơn cần
xác nhận; chọn “Giữ lại đơn” hoặc nhấn Escape để hủy. CSS/JavaScript được phục vụ
qua `/static`; không cần cài thêm thư viện giao diện hoặc build bằng Node.js.
