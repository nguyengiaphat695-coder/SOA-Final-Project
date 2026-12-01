# Cấu hình Gmail SMTP thật cho Notification Service

Quyết định (Architect, 01/12/2026, cập nhật O-04 / BR-NTF-11): dùng **Gmail cá nhân do chủ dự án chọn** làm tài khoản gửi,
ngoại lệ chỉ cho **môi trường demo có kiểm soát**. Địa chỉ và App Password **chỉ** nằm trong `.env` (không commit), và
**chỉ** truyền vào `notification-service`. Mailpit chỉ dùng cho test tự động (profile `test`).

## 1. Chủ dự án tự làm (không dán App Password vào chat, không gửi cho ai)

1. Bật xác minh 2 bước cho tài khoản Google đó.
2. Tạo App Password: Google Account → Security → App passwords → tên "BookStore3P" → nhận chuỗi 16 ký tự.
3. Thêm vào `.env` ở thư mục gốc dự án (file đã nằm trong `.gitignore`):

   ```
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=587
   SMTP_STARTTLS=true
   SMTP_USERNAME=<địa chỉ Gmail đã chọn>
   SMTP_PASSWORD=<App Password 16 ký tự, không có dấu cách>
   SMTP_FROM=<cùng địa chỉ Gmail>
   SMTP_FROM_NAME=BookStore3P
   ```

4. Áp dụng cấu hình (chỉ tạo lại Notification, không xóa volume, **không** bật profile `test`):

   ```
   docker compose up -d notification-service
   ```

5. Kiểm tra: `GET http://127.0.0.1:<cổng nội bộ>/ready` không bắt buộc; đơn giản nhất là xem log khởi động
   `notification-service started; smtp_configured=True starttls=True` (log không in địa chỉ hay mật khẩu).

## 2. Kiểm thử G-01 … G-03 (ghi kết quả vào báo cáo phase đang chạy)

| Mã | Cách làm | Đạt khi |
|---|---|---|
| G-01 | Đăng ký một tài khoản bằng **hộp thư do nhóm kiểm soát** (không dùng `admin@`/`khachhang@bookstore3p.vn` — đó là địa chỉ minh họa) | Thư "Xác minh địa chỉ email" đến hộp thư; trong `notification_db` thư `SENT`, `secret_link` rỗng |
| G-02 | Tạm đặt `SMTP_PASSWORD` sai, tạo lại notification-service, đăng ký thêm một tài khoản | Thư được thử lại theo lịch rồi `FAILED`; `docker logs bookstore-notification-service` **không** chứa mật khẩu, địa chỉ hay liên kết. Trả lại mật khẩu đúng sau khi kiểm |
| G-03 | Mở liên kết trong thư của G-01 | Mở đúng `PUBLIC_BASE_URL/verify-email.html` và xác minh được. Liên kết `http://localhost:8080` chỉ mở được trên chính máy chạy hệ thống; URL công khai (ngrok) chưa mở ở giai đoạn này |

Không tự gửi thư tới địa chỉ seed hoặc người ngoài nhóm. AC-NTF-03 (thư `ORDER_PLACED`) chỉ nghiệm thu được sau khi Order phát
thư (P6-04 trở đi).
