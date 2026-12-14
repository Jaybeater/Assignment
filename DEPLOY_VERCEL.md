# Triển khai Assignment lên Vercel như Bài 8

Repo dự kiến: https://github.com/Jaybeater/Assignment.git

Các file cấu hình đã được chuẩn bị. Chưa tạo kết nối tới Supabase, đẩy code
lên GitHub hoặc tạo deployment Vercel ở bước chuẩn bị này.

## Các file đã chuẩn bị

| File | Vai trò |
| --- | --- |
| `index.py` | Xuất lại `app` từ main, cùng cách tổ chức như Bài 8 |
| `vercel.json` | Chọn FastAPI, giới hạn function 120 giây, đóng gói model/template/static |
| `.python-version` | Chọn Python 3.13, cùng nhánh phiên bản đã train model |
| `.vercelignore` | Bỏ .env thật, .venv, dataset, script train, tests, docs khỏi bản upload Vercel |
| `.env.vercel.example` | Mẫu bốn biến môi trường cho Vercel, chỉ dùng placeholder |
| `.gitignore` | Chặn cấu hình bí mật và thư mục local, cho phép hai file .env mẫu |

Vercel dùng preset FastAPI hiện tại; không cần `builds`, catch-all rewrite,
Output Directory hay lệnh chạy `uvicorn` trong Build Command. `functions`
dùng `*.py` để khớp entrypoint Python được preset chọn; index/main đều xuất
cùng một ứng dụng. Model đã được train local và lưu trong Git; Vercel chỉ
nạp `model/priority_model.pkl`, không huấn luyện lại khi build hoặc nhận request.
Giữ `scikit-learn==1.9.0` trong requirements để tương thích model đã lưu.

## 1. Chuẩn bị database Supabase

Tạo project Supabase cho Assignment. Trong **Connect**, chọn **Transaction
pooler**, loại **URI**. Sao chép đúng host/user trong màn hình của project;
không tự suy ra host từ region và không dùng URL localhost của máy cá nhân.

Đổi tiền tố `postgresql://` thành `postgresql+psycopg2://`. Thay placeholder
mật khẩu bằng mật khẩu database đã percent-encode, ví dụ `@` thành `%40`.
Giữ port pooler được Supabase cung cấp (transaction pooler thường là 6543).
Thêm `?sslmode=require&connect_timeout=10`; nếu URI đã có query thì nối bằng `&`.

Không sửa `.env` local chỉ để triển khai. Hai môi trường có thể dùng database
khác nhau. Backend hiện tạo các bảng còn thiếu trong lifespan khi khởi động;
điều này không tự sao chép dữ liệu từ PostgreSQL local lên Supabase và không
thực hiện migration cho các bảng đã có.

## 2. Đưa code lên repo Assignment

Cách đề xuất: mở terminal trong **ASM**, để các file `main.py`, `index.py`,
`requirements.txt`, `vercel.json` nằm ngay ở gốc repo GitHub.

Nếu repo GitHub còn trống và thư mục ASM chưa có Git:

```powershell
git init
git branch -M main
git remote add origin https://github.com/Jaybeater/Assignment.git
git add .
git status --short
```

Kiểm tra danh sách có `model/priority_model.pkl`, `templates/`, `static/`, các
file code/cấu hình; không có `.env` thật hoặc `.venv/`. Dataset vẫn có thể
nộp/lưu trên GitHub; `.vercelignore` chỉ loại nó khỏi bản triển khai Vercel.

```powershell
git commit -m "Chuan bi Assignment deploy Vercel"
git push -u origin main
```

Nếu `origin` đã có, kiểm tra bằng `git remote -v` rồi dùng
`git remote set-url origin https://github.com/Jaybeater/Assignment.git` khi
cần. Nếu repo GitHub đã có commit, kiểm tra lịch sử và đồng bộ trước khi push;
không ghi đè lịch sử bằng force push.

## 3. Import repo vào Vercel

Import **Jaybeater/Assignment**, chọn nhánh `main` và preset **FastAPI**.

- Root Directory: `./` nếu đã đẩy nội dung ASM làm gốc repo như trên.
- Nếu repo giữ cả thư mục `ASM/`, chọn Root Directory là `ASM` (hoặc đúng
  đường dẫn chứa `main.py` và `requirements.txt` trong repo).
- Build/Output Settings: để mặc định; không đặt `fastapi dev main.py` làm
  Build Command và không đặt thư mục output kiểu frontend.

Trong **Environment Variables**, thêm cho Production và Preview:

| Key | Value |
| --- | --- |
| `DATABASE_URL` | URI PostgreSQL Supabase đã chỉnh ở bước 1 |
| `GEMINI_API_KEY` | Gemini key thật của bạn |
| `GEMINI_MODEL` | Model đang dùng, ví dụ gemini-3.5-flash-lite |
| `APP_API_KEY` | Chuỗi bí mật cho REST API; dùng X-API-Key hoặc Authorize tại /docs |

Tên biến phải đúng như trên, không dùng `LLM_API_KEY`/`LLM_MODEL` của Bài 8.
File `.env.vercel.example` chỉ là tài liệu mẫu, không tự được ứng dụng đọc.
Có thể tự tạo APP_API_KEY bằng `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
Sau khi điền đủ thông tin mới chọn **Deploy**. Đổi biến môi trường sau này
cần Redeploy để deployment mới nhận giá trị mới.

## 4. Kiểm tra sau deployment

Mở trang gốc và `/html/orders`: giao diện, CSS và JavaScript phải tải được.
Mở `/docs`, Authorize bằng APP_API_KEY rồi thử API.

Tạo ba đơn High/Medium/Low như bảng ví dụ trong README. Đơn High mới sẽ tạo
tác vụ Gemini. Nhật ký email AI tự cập nhật khi có kết quả. Kiểm tra hai bảng `orders`
và `order_logs` trên Supabase để xác nhận dữ liệu lưu đúng môi trường.

Nếu startup lỗi: xem Runtime Logs, kiểm tra DATABASE_URL, quyền tạo bảng,
file model đã được commit và đúng phiên bản sklearn. Nếu chỉ email lỗi:
kiểm tra key/model/quota Gemini và nhật ký của đơn High đó.

BackgroundTasks vẫn chạy trong cùng function, chịu giới hạn thời gian và
vòng đời của instance. `maxDuration=120` không biến task thành hàng đợi bền
vững; đây là luồng thực hành tương tự Bài 8. Chỉ xác nhận deployment thành
công sau khi kiểm tra cả CRUD và bản nháp email thật trên URL đã deploy.

## Tài liệu tham khảo

- [FastAPI trên Vercel](https://vercel.com/docs/frameworks/backend/fastapi)
- [Chọn phiên bản Python](https://vercel.com/docs/functions/runtimes/python/python-version)
- [Cấu hình functions](https://vercel.com/docs/project-configuration/vercel-json#functions)
- [Kết nối PostgreSQL Supabase](https://supabase.com/docs/guides/database/connecting-to-postgres)
