# BookStore3P — Báo cáo kiểm chứng P6-02: Auth & User và Notification Service

Ngày: 01/12/2026 · Người thực hiện: nhóm phát triển (trợ lý AI) · Trạng thái: **CONDITIONAL PASS** (Architect, 01/12/2026), đóng với các kiểm bổ sung ở mục 12; commit cục bộ, chưa push.
Môi trường: PostgreSQL 16.16 (`postgres:16-alpine`), Docker Compose v5.6.1, stack thử nghiệm riêng `bs3p-p602` (volume mới),
bản sao legacy `bs3p-p600-legacy-copy`, PostgreSQL tạm `bs3p-p600-scratch`. Volume gốc của dự án **không** bị chạm tới.

## 1. Phạm vi đã làm

| Hạng mục (yêu cầu P6-02) | Kết quả |
|---|---|
| 1. Migration auth_db Backfill + Contract (N-09) | `0003_contract` — chạy trên DB mới và bản sao legacy; không tự xác minh email legacy; giữ lịch sử quận/huyện; đúng một mặc định |
| 2. Auth UC01–UC04, UC06 (MUST) | Hoàn thành; UC05 đổi mật khẩu (SHOULD) làm sau khi MUST ổn định, có test |
| 3. S9 `POST /internal/users/{user_id}/checkout-profile` | Chỉ `order-service`; dữ liệu hiện hành; địa chỉ phải thuộc `user_id`; `address_version` đổi theo mọi thay đổi |
| 4. Notification Service (port 8006, `notification_db` riêng) | Dockerfile, Compose, migration (`0001_initial` từ P6-00), `/health`, `/ready`, `/metrics`, API tạo/hủy, worker SMTP |
| 5. Bảo mật token/SMTP | Token chỉ lưu hash; link dùng fragment; trang POST token; `Referrer-Policy: no-referrer`; xóa `secret_link`; không log bí mật |
| 6. Frontend | Đăng ký, đăng nhập/đăng xuất, banner chưa xác minh + gửi lại, `verify-email.html`, quên mật khẩu, `reset-password.html`, hồ sơ, sổ địa chỉ 2 cấp |
| 7. Gmail | Chỉ chuẩn bị cấu hình qua env (STARTTLS, App Password). **G-01…G-03 NOT VERIFIED**, AC-NTF-03 **không** đánh dấu PASS |
| 8. Kiểm thử | 63 test mới + hồi quy tích lũy **216 passed, 0 skip** |

Không thêm Microservice nào khác, không Kafka/Redis/Kubernetes, không Checkout Saga, không chuyển sang P6-03.

## 2. File thay đổi (chưa commit)

- **Auth:** `services/auth-service/app/{config,database,exceptions,main,models,schemas,security,seed}.py`, mới `accounts.py`, `migrate.py`, `routers/internal.py`; viết lại `routers/auth.py`, `routers/users.py`; `Dockerfile` (chạy `python -m app.migrate` rồi uvicorn), `requirements.txt` (+alembic, psycopg, httpx).
- **Migration:** `services/auth-service/migrations/sql/0003_contract.sql`, `0003_contract_down.sql`, `versions/0003_contract.py`.
- **Notification (mới):** `services/notification-service/{Dockerfile,requirements.txt}`, `app/{config,database,main,migrate,templates,worker}.py`, `app/routers/{internal,admin}.py`.
- **Shared:** mới `provinces.py` (34 đơn vị hành chính); `errors.py` (`safe_validation_errors`: lỗi 422 không dội lại `input` — mật khẩu — và không chứa `ctx` không tuần tự hóa được); `request_context.py` (hạ log `httpx`/`httpcore` xuống WARNING để URL không vào log).
- **Hạ tầng:** `docker-compose.yml` (notification-service; `mailpit` profile `test`, UI chỉ 127.0.0.1; env auth `PUBLIC_BASE_URL`, `NOTIFICATION_SERVICE_URL`, `MIGRATION_EXPECTED_DB`; `NOTIFICATION_DB_PASSWORD` bắt buộc; bỏ `JWT_EXPIRE_MINUTES`), `infra/prometheus/prometheus.yml` (job notification), `infra/nginx/nginx.conf` (`Referrer-Policy: no-referrer` mức server), `.env.example` (khối SMTP, không có giá trị thật).
- **Frontend:** `login.html`, `account.html`, `js/{api,auth-page,account,checkout}.js`; mới `verify-email.html`, `reset-password.html`, `js/{verify-email,reset-password,token-page,provinces}.js`.
- **Test:** mới `tests/p602/` (7 module + `auth_crash_worker.py`); sửa `tests/conftest.py`, `tests/test_01_auth_rbac.py`, `tests/db/test_migrations.py`, `tests/requirements.txt` — lý do ở mục 10.3.

## 3. Migration auth_db (Backfill + Contract)

`0003_contract.sql` chạy trong **một** transaction:
1. **Kiểm tra trước:** dừng với thông báo rõ nếu có email không chữ thường, trùng email không phân biệt hoa thường, SĐT sai mẫu (users/addresses). Không tự sửa dữ liệu.
2. **Backfill:** `password_changed_at = created_at`; `legacy_district = district`; nhiều mặc định → giữ mặc định mới nhất; có địa chỉ nhưng không mặc định → địa chỉ mới nhất thành mặc định. **Không** đặt `email_verified_at` cho tài khoản nào.
3. **Contract:** default/NOT NULL theo ERD, đổi tên khóa (`pk_users`, `pk_addresses`, `fk_addresses_user_id`, `ix_addresses_user`), `uq_users_email`, CHECK email chữ thường và SĐT (thêm `NOT VALID` rồi `VALIDATE`), `uq_addresses_one_default` (partial unique). `addresses.district` giữ lại, cho phép NULL, đánh dấu deprecated (xóa ở revision dọn dẹp sau).

| Kiểm chứng | Kết quả |
|---|---|
| DB mới (`tests/p602/test_auth_migration.py`, stack `bs3p-p602` khởi động từ volume trống) | 0001 → 0003 thành công; so với `infra/db/target/auth_db.sql`: **chỉ khác cột `addresses.district`** (deprecated, có chủ đích) |
| Dữ liệu dạng legacy ở 0002 (2 mặc định, không mặc định, không địa chỉ) | Số dòng không đổi; 0 tài khoản được xác minh; `password_changed_at = created_at`; `legacy_district = district`; đúng một mặc định; downgrade → upgrade lại được |
| Dữ liệu bẩn (email hoa, SĐT sai) | Dừng với `auth_db contract stopped…`; vẫn ở `0002_expand`; backfill bị rollback |
| Bộ migrate lúc khởi động gặp DB baseline chưa stamp | Từ chối (exit 3, `REFUSED`), không tạo `alembic_version` |
| **Bản sao legacy** `bs3p-p600-legacy-copy` (vai trò `auth_user`, `MIGRATION_EXPECTED_DB=auth_db`) | 0002 → 0003 OK. Hash nội dung trước/sau **trùng nhau**: users 33 dòng `d0a7b489…`, addresses 2 dòng `560b299c…`. 33/33 backfill `password_changed_at`, **0** xác minh, 2/2 giữ quận/huyện, 1 mặc định. So với ERD: chỉ khác `addresses.district`. `notification_db` của bản sao ở `0001_initial` (migration P6-00) |
| Stack thử nghiệm cũ `bs3p-p600-base` (đã stamp 0002 ở P6-00) | Khi khởi động Auth mới đã tự nâng lên 0003 (74 user, chỉ 2 tài khoản seed được xác minh theo ngoại lệ ở mục 4). Đây là stack thử nghiệm, không phải dữ liệu gốc; đã `down` (giữ volume) |

Bằng chứng: `BookStore3P_backups/P6-00_2026-12-01/evidence/p6-02/` (`legacy_auth_*.txt|log`, `full_regression.log`, `baseline_conflicts_before_update.log`).

**Dữ liệu legacy chưa chuẩn hóa:** tên tỉnh cũ (vd. "TP. Hồ Chí Minh") được **giữ nguyên** làm lịch sử; S9 trả đúng giá trị đang lưu. Khi khách sửa địa chỉ cũ, giao diện yêu cầu chọn lại theo danh sách 34. Ánh xạ phí vận chuyển theo tỉnh thuộc P6-05.

## 4. Auth & User — cơ chế thực tế

- **Khóa:** mọi thao tác có khóa đều khóa `users FOR UPDATE` trước, rồi `account_tokens`/`refresh_sessions` (BR-AUTH-14). Tìm token/phiên trước **không khóa** chỉ để lấy `user_id`.
- **Token một lần:** `secrets.token_urlsafe(32)`, chỉ lưu SHA-256 hex. Xác minh 24 giờ, đặt lại 30 phút. `uq_tokens_one_active` bảo đảm mỗi mục đích chỉ một token hiệu lực.
- **Đăng ký (UC01):** email chữ thường, SĐT `0` + 9 số, mật khẩu ≥ 8 ký tự có chữ và số, ≤ 72 byte (bcrypt). Người dùng + token + sự kiện thư ghi **cùng transaction**; `201 {user_id, email, email_verified:false}`.
- **Xác minh (UC02):** POST token; đã xác minh → `200 already_verified:true` (AC-AUTH-01); đã dùng → `TOKEN_INVALID`; bị thay thế → `TOKEN_SUPERSEDED`; hết hạn → `TOKEN_EXPIRED`.
- **Gửi lại:** khóa user → kiểm đã xác minh (`409`) → giới hạn 1 lần/60 s và 5 lần/24 h (không tính token đăng ký) → **một transaction:** vô hiệu token cũ → outbox `NOTIFICATION_CANCEL(cũ)` → token mới → outbox `NOTIFICATION_REQUEST(mới)` (test xác nhận cùng `xmin`, đúng thứ tự `aggregate_seq`).
- **Đăng nhập (UC03):** sai email hoặc mật khẩu đều `401 INVALID_CREDENTIALS` (bcrypt giả khi email không tồn tại); khóa → `403 ACCOUNT_LOCKED`; 5 lần sai/15 phút theo HMAC(email) + HMAC(IP từ `X-Real-IP` của Gateway) → `429`. Access token 15 phút với `sub, role, email, email_verified, name, iat, exp, jti`.
- **Refresh token:** cookie `refresh_token` HttpOnly, **Secure luôn bật** (trình duyệt coi `http://localhost` là ngữ cảnh an toàn — đã thử trong trình duyệt thật), `SameSite=Strict`, `Path=/api/v1/auth`, 7 ngày; chỉ lưu hash. Làm mới: bắt buộc `X-Requested-With`; khóa user → khóa phiên; chỉ chấp nhận phiên chưa thu hồi, chưa hết hạn và `created_at > password_changed_at`; xoay vòng với `previous_session_id` (UNIQUE). Phiên mới có `created_at = GREATEST(clock_timestamp(), password_changed_at + 1µs)`.
- **Đăng xuất:** thu hồi phiên hiện tại (`LOGOUT`), xóa cookie, `204`.
- **Quên mật khẩu (UC04):** luôn `202` cùng nội dung; email không tồn tại, tài khoản khóa hoặc vượt 3 yêu cầu/giờ → im lặng.
- **Đặt lại:** kiểm chính sách mật khẩu trước (`422 WEAK_PASSWORD`, token không bị tiêu); băm trước khi khóa; khóa user → token; cập nhật `password_changed_at = clock_timestamp()`; thu hồi **mọi** phiên (`PASSWORD_RESET`); `204`.
- **Đổi mật khẩu (UC05, SHOULD):** cần mật khẩu hiện tại; thu hồi mọi phiên (`PASSWORD_CHANGED`) rồi cấp phiên mới cho thiết bị đang dùng.
- **Hồ sơ/sổ địa chỉ (UC06):** sửa họ tên, SĐT (trường `email` bị bỏ qua); tối đa 10 địa chỉ (`409 ADDRESS_LIMIT`); địa chỉ đầu tiên thành mặc định; đặt mặc định mới trong một transaction; xóa mặc định → địa chỉ mới nhất còn lại thành mặc định; `DELETE` → `204`; địa chỉ của người khác → `404`. Tỉnh/thành kiểm theo 34 đơn vị (chấp nhận "TP. HCM", "Hà Nội"… và lưu tên chuẩn); trường `district` bị bỏ qua.
- **Seed (ngoại lệ có tài liệu, BR-AUTH-11):** chỉ hai tài khoản cố định `admin@bookstore3p.vn` và `khachhang@bookstore3p.vn` được tạo (hoặc đánh dấu, nếu đã có từ seed baseline) là đã xác minh. Không tài khoản nào khác bị chạm.
- **Outbox Auth → Notification (A1):** `OutboxWorker` của P6-01 chạy trong lifespan (lease 30 s, batch 5, timeout 5 s), aggregate `USER/<user_id>`, đích `notification`; metric `outbox_*` có trên `/metrics` của Auth.

## 5. S9 — checkout-profile

`require_internal_caller("order-service")`. Đọc trạng thái **hiện tại** từ `auth_db` (không dựa vào JWT): `is_active`, `email_verified`. Địa chỉ phải thuộc `user_id`; không có / đã xóa / của người khác → cùng `422 ADDRESS_NOT_FOUND`; user không tồn tại → `404 USER_NOT_FOUND`. `address_version` = `updated_at` (ISO), mọi thay đổi địa chỉ đặt bằng `clock_timestamp()`. Gateway chặn `/internal/*` (403). Việc từ chối checkout (`403 EMAIL_NOT_VERIFIED`, `409 CHECKOUT_CHANGED`) thuộc Order ở P6-04.

## 6. Notification Service

- **Tạo** `POST /internal/notifications` (bên gọi `auth-service`, `order-service`; nguồn AUTH/ORDER theo bên gọi): `INSERT … ON CONFLICT (event_key) DO NOTHING` → `201` lần đầu, `200 duplicate` sau đó. Lưu trước, gửi sau. Kiểm `event_key` bắt đầu bằng `<type>:`; thư token phải có `secret_link` và `token_expires_at`; token đã hết hạn khi nhận → lưu `CANCELLED`, không giữ link. Hiện chỉ hỗ trợ `EMAIL_VERIFICATION`, `PASSWORD_RESET`; Order không được gửi thư token (`422 TYPE_NOT_ALLOWED`); loại thư đơn hàng → `422 TYPE_NOT_SUPPORTED` (các phase sau).
- **Hủy** `POST /internal/notifications/cancel` (chỉ `auth-service`): khóa dòng; `PENDING` → `CANCELLED` + xóa link; chưa có → tạo **tombstone** (`is_tombstone`, `CANCELLED`), lệnh tạo đến sau thành bản trùng của thư đã hủy; `SENT`/`FAILED` → không làm gì.
- **Worker SMTP:** mỗi vòng 1 thư. CLAIM (transaction ngắn): quét thư token hết hạn → `CANCELLED`, thư kẹt sau lần thử cuối → `FAILED`; khóa **một** dòng `PENDING` đến hạn, token còn hạn, `FOR UPDATE SKIP LOCKED`; tăng `attempt_count` (số rào chắn) và đẩy `next_attempt_at` thêm lease 120 s. GỬI bằng `smtplib` trong thread, timeout 15 s, **không** giữ transaction/khóa. GHI NHẬN `WHERE status='PENDING' AND attempt_count=<của tôi>`: lệnh hủy đến giữa lúc gửi hoặc worker cũ hết lease đều không ghi đè được.
- **Thử lại:** lỗi tạm thời (4xx SMTP, mạng, timeout, sai đăng nhập SMTP) theo `NOTIFY_RETRY_SCHEDULE_S` mặc định 60, 300, 900, 1800, 3600 giây; tối đa 6 lần → `FAILED`. Lỗi vĩnh viễn (5xx trừ 530/535, người nhận bị từ chối) → `FAILED` ngay. Thiếu `SMTP_HOST` → `SKIPPED`. Rời `PENDING` là xóa `secret_link` (CHECK `ck_ntf_secret_link` cũng bảo đảm).
- **Message-ID** cố định `<sha256(event_key)[:40]@<miền của SMTP_FROM>>`. **Ít nhất một lần, không cam kết đúng một lần** (test: chết sau khi SMTP nhận → gửi lại cùng Message-ID).
- **UC29 (SHOULD):** `GET /api/v1/admin/notifications`, `POST …/{id}/resend` (Admin JWT). Không trả link/địa chỉ/nội dung; thư token → `409 TOKEN_MAIL_NOT_RESENDABLE`; chỉ gửi lại thư `FAILED`.
- **Vận hành:** `/health` (DB), `/ready` (DB + revision `0001_initial` + worker chạy; báo `smtp_configured`), `/metrics` (`notification_send_total{type,outcome}`, `notification_status{status}` + HTTP). Prometheus job `notification-service` **up** (đã kiểm qua API Prometheus).

## 7. Bảo mật token và SMTP

| Yêu cầu | Cách đáp ứng | Bằng chứng test |
|---|---|---|
| Token chỉ lưu hash | SHA-256 trong `account_tokens`, `refresh_sessions` | `test_register_unverified_hash_only…`, `test_links_purged…` |
| Token trong fragment, trang POST | Link `/verify-email.html#token=…`; trang đọc fragment, `history.replaceState` xóa khỏi thanh địa chỉ, gửi trong thân POST; xác minh chỉ khi bấm nút | e2e Mailpit; thử trình duyệt (URL sau khi tải không còn `#token`) |
| `Referrer-Policy: no-referrer` | Header mức server ở Nginx + `<meta name="referrer">` trên 2 trang | `curl -I` trả header |
| Race worker SMTP ↔ hủy | Rào chắn `status='PENDING' AND attempt_count=n` | `test_cancel_during_send_is_not_overwritten` (`sent_unrecorded`, vẫn `CANCELLED`) |
| Kiểm trạng thái + hạn token ngay trước khi gửi | Claim khóa dòng và lọc token còn hạn; quét hết hạn → `CANCELLED` | `test_expired_token_is_checked_before_send` |
| Token cũ không dùng được | Auth đánh dấu `superseded_at` trước khi tạo token mới | `test_superseded_token_is_unusable`, `test_resend_supersedes…` |
| Xóa `secret_link` (BR-NTF-15, BR-OBX-07) | Outbox xóa khi `DISPATCHED`/`SKIPPED`; Notification xóa khi rời `PENDING` | `test_links_purged_from_finished_events_and_mails` |
| Không log token, mật khẩu, thông tin SMTP, nội dung nhạy cảm | Log chỉ có id thư, loại, kết quả, lớp lỗi; 422 không dội lại `input`; `httpx` không log URL | `test_zz_no_secrets.py` quét log Gateway/Auth/Notification của toàn bộ phiên test |
| Không gửi thông tin đăng nhập SMTP khi không có STARTTLS | Worker từ chối (`CONFIG…`, `FAILED`) | `test_credentials_never_sent_without_starttls` |

**Giới hạn nêu rõ (BR-NTF-15):** nếu lệnh hủy đến Notification trong lúc thư cũ đang được gửi, thư cũ **có thể** vẫn đi; điều được bảo đảm là token cũ đã bị Auth vô hiệu nên liên kết không dùng được.

## 8. Frontend

`api.js`: tự làm mới phiên một lần khi gặp `401` (gộp các yêu cầu đồng thời, `credentials: same-origin`, `X-Requested-With`), thất bại thì xóa phiên. Trang đăng nhập có form quên mật khẩu; đăng ký hiển thị chính sách mật khẩu mới và chuyển tới trang Tài khoản; trang Tài khoản có banner "Email chưa được xác minh" + nút gửi lại; sổ địa chỉ dùng `select` 34 tỉnh/thành, bỏ ô quận/huyện, hiển thị dữ liệu cũ; checkout tạm gửi `district = legacy_district` hoặc "Không áp dụng" vì API Order baseline còn bắt buộc trường này (đến P6-04).

Đã thử trong trình duyệt thật (stack thử nghiệm): đăng ký → banner chưa xác minh → thêm địa chỉ 2 cấp (tự thành mặc định) → mở liên kết từ Mailpit → bấm xác minh thành công → làm hỏng access token, trang tự làm mới phiên (cookie không đọc được từ JS) → đăng xuất, làm mới sau đó trả `401` → trang đặt lại mật khẩu báo đúng khi thiếu token. Không thiết kế lại giao diện.

**Sai khác có chủ đích (lúc bàn giao):** access token ở `localStorage` — **đã khắc phục khi đóng P6-02, mục 12.1**.

## 9. Gmail SMTP

Cấu hình chỉ qua env của notification-service: `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_STARTTLS=true`, `SMTP_USERNAME`, `SMTP_PASSWORD` (App Password 16 ký tự), `SMTP_FROM` — ghi chú trong `.env.example`, không có giá trị thật. Mailpit chỉ dùng cho test tự động (profile `test`, `SMTP_STARTTLS=false`, không có thông tin đăng nhập).
**G-01 … G-03: NOT VERIFIED** (chưa có tài khoản Gmail của dự án). **AC-NTF-03: NOT VERIFIED.** Mọi kết quả gửi thư ở báo cáo này là với Mailpit hoặc sink SMTP cục bộ, **không** phải Gmail.

## 10. Kiểm thử

### 10.1. Tiêu chí nghiệm thu

| AC | Kết quả | Bằng chứng |
|---|---|---|
| AC-AUTH-01 | PASS | dùng token lần hai → `200 already_verified`, vẫn đã xác minh |
| AC-AUTH-02 | PASS | email có/không tồn tại: cùng `202` và nội dung; không thư cho email không tồn tại |
| AC-AUTH-03 | PASS | refresh cũ (2 thiết bị) `401`; access token cũ vẫn dùng được ≤ 15 phút (ghi nhận, không tuyên bố thu hồi tức thì) |
| AC-AUTH-04 | PASS (SHOULD) | đổi mật khẩu trên A: phiên B bị từ chối, A nhận phiên mới |
| AC-AUTH-05 | PASS | không địa chỉ hợp lệ; địa chỉ đầu tiên mặc định; xóa mặc định → mới nhất còn lại |
| AC-AUTH-06 | PASS | `201`, chưa xác minh, sự kiện thư trong outbox |
| AC-AUTH-07 | PASS (SHOULD) | 5 lần sai `401` chung; lần tiếp theo `429` |
| AC-AUTH-08 | PASS | sửa tên/SĐT `200`; SĐT 9 số `422`; email không đổi; không token `401` |
| AC-AUTH-09 | PASS | 8 vòng refresh ∥ reset: sau cả hai **0** phiên hiệu lực; R và token cấp từ R đều `401` |
| AC-NTF-01 | PASS (với thư tài khoản) | cùng `event_key` hai lần → 1 dòng, 1 thư; Order chưa phát thư ở P6-02 |
| AC-NTF-02 | PASS (với thư tài khoản) | Notification dừng lúc đăng ký: đăng ký thành công, thư đến sau khi hồi phục. Phần "đặt hàng" kiểm ở P6-04 |
| AC-NTF-03 | **NOT VERIFIED** | cần Gmail thật |
| AC-NTF-04 | PASS | thư cũ `CANCELLED`, chỉ thư mới được gửi, token cũ không dùng được |
| AC-NTF-05 | PASS | log và outbox sau khi gửi không có token/liên kết |
| AC-NTF-06 | NOT VERIFIED | chưa có thư đơn hàng `FAILED` (P6-04); phần "thư token không có nút gửi lại" PASS (`409 TOKEN_MAIL_NOT_RESENDABLE`, `resendable:false`) |
| AC-NTF-07 | PASS | SMTP lỗi tạm thời khi bấm gửi lại: thư cũ `CANCELLED` không gửi, chỉ thư mới đi, log sạch |
| AC-NTF-08 | PARTIAL | phần cục bộ PASS (access log Nginx, log service, payload outbox, sự kiện hết hạn `SKIPPED` đã xóa link); phần **ngrok NOT VERIFIED** |
| AC-CHK-05 | PARTIAL (phía Auth) | dữ liệu cho (a) `422` địa chỉ người khác, (c) `422` địa chỉ đã xóa, (b) `address_version` đổi khi sửa, (d) `is_active` hiện hành — đều đúng từ S9. Quyết định của Order (`409 CHECKOUT_CHANGED`, `403`, không giữ kho/không tạo đơn) kiểm ở P6-04 |
| AC-OBX-01 | Ngoài phạm vi (vận đơn, P6-05/06) | cùng mẫu đã kiểm ở Notification: hủy đến trước tạo → tombstone, lệnh tạo đến sau không gửi thư |

### 10.2. Kịch bản bắt buộc

| Kịch bản | Test | Kết quả |
|---|---|---|
| register → outbox → Notification → Mailpit → verify qua Gateway | `test_e2e_register_outbox_notification_mailpit_verify` | PASS (outbox `DISPATCHED` không còn link; thư `SENT`, Message-ID khớp) |
| Notification ngừng rồi hồi phục | `test_notification_down_then_recovers` | PASS |
| Worker Auth chết sau HTTP, trước khi ghi nhận | `test_auth_worker_dies_after_http_before_record` (tiến trình riêng `os._exit` sau khi gửi) | PASS: giao lại lần 2, Notification `200` trùng, 1 dòng, **1 thư** |
| resend/cancel, token cũ không dùng được | `test_resend_supersedes_old_token_and_cancels_old_mail`, `test_superseded_token_is_unusable` | PASS |
| Bản trùng đến muộn | `test_create_is_idempotent_by_event_key` (sau `SENT`), `test_cancel_before_create_leaves_tombstone` | PASS |
| `SKIPPED` không chặn | `test_expired_token_event_is_skipped_and_does_not_block` | PASS (seq 1 `SKIPPED` không link, seq 2 `DISPATCHED`) |
| Token hết hạn / dùng lại / bị thay thế | `test_verify_token_expired_invalid`, `test_reset_token_expired_and_superseded`, AC-AUTH-01 | PASS |
| Refresh đồng thời với reset (AC-AUTH-09) | `test_refresh_concurrent_with_reset` ×8 | PASS |
| Hai refresh cùng token | `test_two_refreshes_with_the_same_token` (5 luồng) | PASS: đúng 1 × `200`, 4 × `401` |
| Thao tác địa chỉ đồng thời; truy cập địa chỉ người khác | `test_concurrent_creates…` (12 luồng → 10 × `201`, 2 × `409`, 1 mặc định), `test_concurrent_default_changes_and_delete`, `test_other_users_address_is_not_found` | PASS |
| S9 đúng và từ chối sai chủ | `test_checkout_profile_*` | PASS |
| Migration Auth trên bản sao legacy | mục 3 | PASS |
| Notification health + Prometheus scrape | `test_health_ready_metrics`, `test_prometheus_scrapes_notification` | PASS |
| Không có token trong log | `test_zz_no_secrets.py` | PASS |
| Worker SMTP: lịch thử lại, lỗi vĩnh viễn, race hủy, rào chắn worker cũ, chết sau gửi, `SKIPPED` | `test_smtp_worker.py` (12) | PASS |

### 10.3. Test baseline mâu thuẫn với quy tắc đã duyệt (đã giải thích, giữ bằng chứng cũ)

Bằng chứng trước khi sửa: `evidence/p6-02/baseline_conflicts_before_update.log` (2 failed / 1 passed trên code mới).
1. `test_register_duplicate_login_wrong_password_and_rbac` chờ `reg.json()["role"]`. API_SPECIFICATION 2.1 quy định `201 {user_id, email, email_verified:false}` → kiểm `email_verified is False`; vai trò vẫn được kiểm qua đăng nhập.
2. `test_profile_and_address_crud` chờ `DELETE` → `200`; spec quy định `204`. Thêm kiểm tỉnh được chuẩn hóa ("Hà Nội" → "Thành phố Hà Nội", BR-AUTH-12); trường `district` gửi kèm được bỏ qua.
3. Mật khẩu test `secrets.token_urlsafe(18)` có thể thiếu chữ số → thêm hậu tố `a1` (BR-AUTH-01), ở `tests/conftest.py` và test 1.
4. `tests/db/test_migrations.py`: head của auth-service thành `0003_contract` (revision mới, không phải mâu thuẫn BR).
Không xóa test nào.

### 10.4. Hồi quy tích lũy

`pytest tests` trên stack `bs3p-p602` + PostgreSQL tạm: **216 passed, 0 skipped, 0 failed** (6 phút 54 giây) = baseline 14 + database 94 + outbox 20 + quy ước 15 + Gateway 10 (kể cả test xóa header lúc chạy) + P6-02 63.

## 11. Rủi ro, NOT VERIFIED và kết luận

**NOT VERIFIED:** Gmail SMTP (G-01…G-03, AC-NTF-03); ngrok (phần AC-NTF-08); AC-NTF-06 với thư đơn hàng; phần Order của AC-CHK-05 (P6-04). Giảng viên **chưa** xác nhận phạm vi.

**Giới hạn và sai khác đã biết:**
- ~~Access token ở `localStorage`~~ — đã khắc phục khi đóng (mục 12.1). Access token đã cấp còn hiệu lực tối đa 15 phút sau đặt lại/đổi mật khẩu/khóa tài khoản ở các service khác (Auth tự kiểm trạng thái hiện hành ở các API của mình).
- Dùng lại refresh token đã xoay vòng chỉ bị từ chối `401`; **không** thu hồi cả chuỗi phiên (tránh đăng xuất khi hai tab làm mới cùng lúc).
- Quên mật khẩu: thời gian phản hồi giữa email có và không tồn tại chênh lệch nhỏ (ghi token + outbox). Nội dung và mã trả về giống nhau.
- Giới hạn đăng nhập theo IP lấy `X-Real-IP` từ Gateway; qua ngrok mọi khách có thể chung một IP (giới hạn vẫn tính theo cặp email + IP).
- `X-Service-Name` vẫn chỉ là khai báo vì token nội bộ dùng chung (giới hạn đã nêu ở P6-01).
- Lỗi đăng nhập SMTP (530/535) được xem là lỗi tạm thời (lỗi cấu hình), sau 6 lần thành `FAILED`.
- `addresses.district` còn trong `auth_db` (nullable, deprecated) — khác ERD có chủ đích, xóa ở revision dọn dẹp sau khi Order/Shipping thôi dùng.
- Checkout tạm gửi `district` giữ chỗ cho API Order baseline đến P6-04.
- Stack thử nghiệm `bs3p-p602` được khởi động với một số giá trị **chỉ dùng cho thử nghiệm** từ biến môi trường shell (token nội bộ, JWT secret, mật khẩu seed); không phải thông tin thật và không nằm trong repo.

**Môi trường còn lại:** stack `bs3p-p602` đang chạy (gateway 18080, auth 127.0.0.1:18001, notification 127.0.0.1:18006, Mailpit 127.0.0.1:18025, PostgreSQL 127.0.0.1:55441); `bs3p-p600-scratch` đang chạy; `bs3p-p600-legacy` đã dừng (auth_db ở 0003); `bs3p-p600-base` đã `down`, volume giữ nguyên. Không xóa volume nào.

**Kết luận (Final Verdict) — đề xuất ban đầu của người thực hiện: PASS ở phạm vi P6-02** (Architect kết luận **CONDITIONAL PASS**, xem mục 12), kèm các mục NOT VERIFIED ở trên (Gmail thật, ngrok, phần Order). Quyết định nghiệm thu thuộc Architect. Chưa commit, chưa push, chưa bắt đầu P6-03.

## 12. Đóng P6-02 (yêu cầu của Architect, 01/12/2026)

Architect: **P6-02 CONDITIONAL PASS**. AC-MIG-01 vẫn NOT PASSED. AC-NTF-01/02 mới đạt với thư tài khoản (kiểm tiếp với Order);
AC-NTF-03, AC-NTF-06, phần ngrok của AC-NTF-08, phần Order của AC-CHK-05 chưa nghiệm thu.

### 12.1. Access token chỉ trong bộ nhớ (AD-11) — đã khắc phục

`frontend/js/api.js` viết lại: access token và claim chỉ nằm trong biến của module; refresh token chỉ trong cookie HttpOnly,
Secure, SameSite=Strict. Mỗi lần tải trang, `sessionReady` khôi phục phiên bằng `POST /api/v1/auth/refresh`; mọi trang `await
sessionReady` trước khi đọc phiên. Làm mới: gộp một lần trong mỗi tab, **Web Locks** tuần tự hóa giữa các tab (không có Web
Locks thì thử lại một lần sau 400 ms vì tab khác có thể vừa xoay cookie); làm mới chủ động khi access token còn < 30 s; gặp
`401` thì làm mới một lần rồi gửi lại. Đăng xuất phát `BroadcastChannel` để các tab khác xóa phiên trong bộ nhớ. Chỉ còn một
cờ **không bí mật** `bookstore3p_session_hint` trong localStorage (tránh gọi refresh vô ích cho khách vãng lai); khóa cũ
`bookstore3p_token`/`bookstore3p_user` bị xóa khi tải trang.

Kiểm trong trình duyệt thật (stack `bs3p-p602`): đăng nhập Khách hàng → storage chỉ có cờ, không có JWT, `document.cookie`
rỗng; chuyển trang/tải lại account, cart vẫn giữ phiên; 5 lệnh làm mới đồng thời trong một tab và **5 "tab"** (4 iframe cùng
origin + trang chính, bộ nhớ JS riêng, chung cookie và Web Locks) làm mới cùng lúc → đều thành công, gọi API sau đó đều được;
đối chứng: 2 lệnh refresh thô song song không khóa → `200` + `401` (đúng rủi ro mà khóa ngăn), phiên vẫn còn; access token hết
hạn và token chữ ký sai đều tự phục hồi; đăng xuất → tải lại trang bảo vệ chuyển về đăng nhập, refresh `401`, storage trống;
Admin đăng nhập, tải lại `admin.html` vẫn vào được bảng điều khiển.

### 12.2. Đăng nhập bằng mật khẩu cũ song song với đặt lại/đổi mật khẩu — **phát hiện lỗi thật, đã sửa**

Test mới `test_login_with_old_password_concurrent_with_reset` (8 độ trễ) trên code cũ: **7/8 vòng thất bại** — đăng nhập đọc
hash cũ, bcrypt kiểm (~250 ms, ngoài khóa), đặt lại mật khẩu commit giữa chừng, rồi đăng nhập vẫn chèn được một phiên hợp lệ từ
mật khẩu cũ (bằng chứng `closure_race_before_fix.log`). Sửa tối thiểu trong `login`: trong transaction tạo phiên, khóa
`users FOR UPDATE` và so `password_hash` hiện tại với hash đã xác thực; khác → `401 INVALID_CREDENTIALS`; đồng thời kiểm lại
`is_active`. Sau khi sửa: 8/8 vòng đặt lại và 4/4 vòng đổi mật khẩu đạt — sau khi cả hai hoàn tất không còn phiên nào từ
mật khẩu cũ; với đổi mật khẩu chỉ còn đúng phiên của thiết bị vừa đổi (`closure_race_after_fix.log`).

### 12.3. Kiểm bổ sung

- **UC04 với Admin:** tác nhân UC04 chỉ là Khách hàng. Code cũ cấp token đặt lại cho `admin@…` (test thất bại trước khi sửa).
  Nay: quên mật khẩu với tài khoản không phải `customer` trả cùng `202`, không tạo token, không gửi thư; đặt lại bằng token của
  tài khoản không phải `customer` → `400 TOKEN_INVALID` (phòng thủ thêm). Admin đổi mật khẩu qua UC05.
- **Tài khoản seed:** code cũ đánh dấu đã xác minh **mọi** dòng có email seed (kiểm tra mã nguồn). Nay chỉ đánh dấu khi dòng đó
  đúng vai trò **và** mật khẩu seed cấu hình khớp; ngược lại ghi cảnh báo (không có email) và không đổi gì; seed **không bao giờ
  đổi vai trò**. Test: người dùng thường đăng ký trước `admin@…`/`khachhang@…` → vẫn `customer`, chưa xác minh; seed thật
  (baseline) chưa xác minh → được đánh dấu; chạy lại không nhân đôi địa chỉ.
- Refresh token cũ bị từ chối `401`, không thu hồi cả chuỗi — Architect chấp nhận.
- Token hết hạn, lỗi SMTP, log nhạy cảm: đã có test ở mục 10 (giữ nguyên, vẫn đạt).
- Địa chỉ seed là minh họa, **không** dùng làm bằng chứng Gmail thật.

### 12.4. Migration và tương thích

Architect chấp thuận `0003_contract` và việc giữ `addresses.district` (nullable, deprecated). Điều kiện tiếp theo:
**P6-04** bỏ giá trị `district` giữ chỗ ở checkout và xử lý ánh xạ tỉnh/thành legacy cho báo giá vận chuyển (không đợi
P6-05); cột deprecated được dọn ở một revision sau khi không còn bên gọi cũ.

### 12.5. Gmail

Ghi nhận thay đổi quyết định O-04 / BR-NTF-11 (Gmail cá nhân do chủ dự án chọn, chỉ demo có kiểm soát). Hướng dẫn cấu hình App
Password trực tiếp vào `.env`, chạy tách khỏi profile Mailpit và kịch bản G-01…G-03: [`GMAIL_SMTP_SETUP.md`](GMAIL_SMTP_SETUP.md).
Tại thời điểm đóng, `.env` **chưa** có cấu hình SMTP (chỉ kiểm sự có mặt của khóa, không đọc giá trị) → **G-01…G-03, AC-NTF-03:
NOT VERIFIED**. Không mở ngrok.

### 12.6. Hồi quy khi đóng

`pytest tests`: **231 passed, 0 skipped** (7 phút 11 giây) = 216 + 8 (đăng nhập ∥ đặt lại) + 4 (đăng nhập ∥ đổi mật khẩu)
+ 1 (UC04 Admin) + 2 (seed). Bằng chứng: `evidence/p6-02/full_regression_closure.log`.
