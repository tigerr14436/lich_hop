# Hệ thống đặt lịch họp trường học (MVP)

Stack: FastAPI · React (Vite + TS) · PostgreSQL · Mailpit (dev email)

## Chạy dự án
```bash
cp .env.example .env
make up            # hoặc: docker compose up --build
```

| Dịch vụ | URL |
|---|---|
| Frontend | http://localhost:5173 |
| API docs (Swagger) | http://localhost:8000/api/docs |
| Kiểm tra backend | http://localhost:8000/api/health |
| Kiểm tra DB | http://localhost:8000/api/health/db |
| Xem email thử (Mailpit) | http://localhost:8025 |

## Lệnh hữu ích
- `make test` – chạy pytest · `make lint` – chạy ruff · `make logs` · `make down`

## Cấu trúc
```
backend/app/{api,core,db,models,schemas,services}
frontend/src
docker-compose.yml  .env.example  .github/workflows/ci.yml
```

## Lộ trình
Bước 0 ✅ khung dự án → Bước 1 mô hình dữ liệu → 2 xác thực → 3 giờ rảnh → 4 đặt lịch → 5 họp nội bộ → 6 email → 7 giao diện → 8 kiểm thử.

## Cơ sở dữ liệu (Bước 1)
Chạy trong thư mục `backend` (đã kích hoạt venv):
```bash
alembic upgrade head        # tạo bảng (cần user có quyền tạo extension btree_gist, vd: postgres)
python -m app.db.seed       # nạp dữ liệu mẫu
pytest -q                   # test model + ràng buộc chống trùng lịch
```
Tài khoản mẫu: `admin@school.local / Admin@12345`, `gv1..3@school.local` và `ph1..4@school.local / Test@12345`.

## API đã có (Bước 2) — xem đầy đủ tại /api/docs
- Đăng nhập: `POST /api/auth/login` (form: `username` = email, `password`), `GET /api/auth/me`, `POST /api/auth/change-password`
- Admin: `/api/users` (tạo, tìm, sửa, khoá, đặt lại mật khẩu), `/api/classes`, `/api/students`, liên kết `/api/students/{id}/parents`
- Import Excel: `GET /api/import/template`, `POST /api/import/students`
- Mọi người dùng: `GET /api/teachers`; phụ huynh: `GET /api/me/children`
- Trong Swagger: bấm **Authorize**, nhập email vào `username` và mật khẩu.

## Giờ rảnh & giờ trống (Bước 3)
- Giáo viên (hoặc Admin) quản lý: `GET/PUT /api/teachers/{id}/availability`, `/exceptions`, `PATCH /settings`
- Mọi người dùng: `GET /api/teachers/{id}/settings`, `GET /api/teachers/{id}/slots?from=YYYY-MM-DD&to=YYYY-MM-DD`
- Thuật toán nằm ở `app/services/slot_engine.py` (thuần, có test riêng), phần truy vấn DB ở `app/services/slots.py`.
- Cần cài thêm `tzdata` (đã có trong requirements.txt) để Windows hiểu múi giờ `Asia/Ho_Chi_Minh`.

## Đặt lịch 1:1 (Bước 4)
- Phụ huynh: `POST /api/appointments` (teacher_id, student_id, start_at lấy từ `/slots`, note), `POST /{id}/cancel`, `POST /{id}/reschedule`
- Giáo viên/Admin: `POST /{id}/confirm`, `/reject` (kèm lý do), `/complete`, `/cancel`
- Mọi vai trò: `GET /api/appointments?scope=upcoming|past|all&status=...`, `GET /api/appointments/{id}`
- Quy tắc: phụ huynh chỉ huỷ/đổi trước giờ hẹn ≥ `cancel_before_hours` (mặc định 24); tối đa 2 lịch đang chờ/đã xác nhận với cùng một giáo viên (`MAX_ACTIVE_APPOINTMENTS_PER_TEACHER`); giáo viên bật `auto_confirm` thì lịch tự xác nhận.
- Chống trùng lịch: kiểm tra slot ở tầng ứng dụng + ràng buộc EXCLUDE của PostgreSQL (đặt cùng lúc thì người đến sau nhận 409).

## Họp nội bộ giáo viên (Bước 5)
- `POST /api/meetings` (title, start_at, end_at, online_link, location, participant_ids), `GET /api/meetings?scope=upcoming|past|all&from=&to=`, `GET/PATCH /api/meetings/{id}`
- `POST /{id}/respond` (accepted/declined), `POST /{id}/cancel`, `POST /{id}/participants`, `DELETE /{id}/participants/{user_id}`
- Chỉ mời được giáo viên/Admin. Đổi giờ họp thì người được mời phải phản hồi lại. Hệ thống **cảnh báo** (không chặn) khi người được mời đã có họp hoặc lịch hẹn trùng giờ.
- Cần chạy migration mới: `alembic upgrade head` (thêm cột `meetings.cancelled_at`).
