# BookStore3P — P6-05 Pre-Implementation Review: Payment và VNPay Sandbox

> **Bản sửa 2** (01/12/2026), sau Architect review "P6-05 Design Decisions & Corrections". **HEAD:** `e453b4aeee07d3c7272eddbf508b56e6f2faf4f0` (`main`).
> **Trạng thái:** hướng thiết kế được chấp thuận có điều kiện; chờ reviewer duyệt lần cuối bộ tài liệu đã sửa. **Chưa** viết mã Payment, **chưa** chạy test, Docker, migration, **chưa** gọi VNPay, **chưa** mở ngrok, **chưa** commit.
> **Căn cứ:** [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md) P6-05, [`BUSINESS_RULES.md`](BUSINESS_RULES.md) 5.9–5.12, 6.2, 6.11, 11.1, [`ERD_SPECIFICATION.md`](ERD_SPECIFICATION.md) 5.4, 10.4, [`MICROSERVICES_ARCHITECTURE.md`](MICROSERVICES_ARCHITECTURE.md) 5.4, 6.2, 6.5, 7.1, [`API_SPECIFICATION.md`](API_SPECIFICATION.md) 2.3–2.4, 3, [`DESIGN_REVIEW_GATE.md`](DESIGN_REVIEW_GATE.md) §0.1 (D-47, D-48) và §0.2 (D-49 … D-60), tài liệu VNPay chính thức (phụ lục A), repository Seminar (mục 4).

**Nhãn**

| Nhãn | Nghĩa |
|---|---|
| **OBSERVED** | Đọc trực tiếp từ mã, tài liệu, Git hoặc file trong lượt này |
| **VERIFIED** | Có bằng chứng chạy thật được lưu, hoặc Architect đã nghiệm thu |
| **APPROVED** | Architect đã duyệt quyết định thiết kế (chưa phải bằng chứng chạy) |
| **PROPOSED** | Đề xuất, chưa được duyệt |
| **NOT VERIFIED** | Chưa có bằng chứng; không được coi là PASS |

## Phê duyệt cuối ngày 01/12/2026

Architect đã duyệt phương án C của D-54, chính sách mã 99 của D-58, bảy AC bổ sung và diễn tập trên bản sao legacy mới. Design Review Gate §0.2 cùng BR-PAY-06/07/08 và BR-RCN-02/03/04 ghi điều kiện cuối. Các trạng thái chờ duyệt dưới đây ghi lại lịch sử bản sửa 2. Stop gate có hiệu lực sau implementation và automated verification.

> Bổ sung 02/12/2026. Giữ phần khảo sát endpoint và kế hoạch localhost bên dưới làm bằng chứng lịch sử. Quyết định tích hợp hiện hành theo BR-PAY-04, D-58 và [Báo cáo tương thích endpoint và hướng dẫn merchant mới](P6_05_ENDPOINT_COMPATIBILITY_REPORT.md).

## 0. Tóm tắt bản sửa 2 trước phê duyệt cuối

- **Quyết định đã ghi** vào [Design Review Gate §0.2](DESIGN_REVIEW_GATE.md): D-49 … D-60, ánh xạ 18 blocker và mục C của Architect. Mọi mục đã duyệt được đồng bộ sang BR, ERD, ARCH, API, SEQ-04 (draw.io) và Implementation Plan theo N-04.
- **Còn PROPOSED:** D-54 (idempotency S4 bằng bảng ánh xạ `payment_attempt_requests`, mục 6.2) và mã phản hồi IPN `99` cho tham số trùng, sai merchant, dữ liệu không hợp lệ (mục 6.3). Tài liệu VNPay không quy định mã cho các trường hợp này.
- **VNPay Sandbox:** human operator xác nhận đang giữ `VNPAY_TMN_CODE`/`VNPAY_HASH_SECRET` đăng ký cho bài Seminar. Hiệu lực, Return URL `localhost`, QueryDR và IPN cho BookStore3P đều **NOT VERIFIED**. Kế hoạch dùng lại credentials ở mục 11; không yêu cầu đăng ký mới. Lượt này không đọc, in hay lưu secret và không có giao dịch Sandbox.
- **Repository Seminar** (`FogzxJE/vnpay-sandbox-python`, commit `28f0251`) được khảo sát chỉ đọc. Có thể tham khảo cách chặn tham số trùng tên, kiểm 128 ký tự hex, kiểm merchant/số tiền ở Return, thứ tự kiểm IPN. Không phù hợp để chép: SQLite, IPN mô phỏng ký bằng secret thật, công cụ ngrok để trang inspect bật. Seminar **không** có QueryDR, hoàn tiền hay đối soát (mục 4).
- **Gmail:** sửa dòng P6-02 trong `PROGRESS.md`, tách xác nhận của human operator với bằng chứng lưu trong repository, ghi G-02 "log không chứa mật khẩu" là **NOT VERIFIED**, sửa lệnh Docker trong `GMAIL_SMTP_SETUP.md` cho PowerShell 5.1.

## 1. Baseline Git và workspace (OBSERVED)

| Hạng mục | Kết quả |
|---|---|
| HEAD | `e453b4aeee07d3c7272eddbf508b56e6f2faf4f0`, khớp kỳ vọng; `main` |
| Trạng thái đầu lượt | `M docs/GMAIL_SMTP_SETUP.md`, `M docs/PROGRESS.md`, `?? docs/P6_05_PRE_IMPLEMENTATION_REVIEW.md`, `?? evidence/gmail-smtp/*.txt` (hai file, giữ cục bộ theo quyết định của Architect) |
| `AGENTS.md`, `CLAUDE.md` | Không có trong repository, thư mục cha và lịch sử. Dùng N-01 … N-09 và quy tắc trong handover |
| Thao tác lượt này | Chỉ sửa tài liệu (mục 8.1). Đọc repository Seminar qua GitHub API công khai, lưu tạm ở thư mục scratchpad của phiên (ngoài workspace), không chạy mã của Seminar. Thử cú pháp PowerShell 5.1 với JSON mẫu, không chạy Docker. Không đọc secret, không đụng volume, không `git add` |

## 2. Gmail evidence và tài liệu tiến độ

### 2.1. Phân loại evidence (OBSERVED, không đổi so với bản 1)

| File | Nội dung | Dữ liệu nhạy cảm | Quyết định |
|---|---|---|---|
| `evidence/gmail-smtp/notification-final.txt` | 4 dòng trạng thái cuối: `EMAIL_VERIFICATION` SENT/1, `ORDER_PLACED` SENT/1, `ORDER_CANCELLED` SENT/1, `PASSWORD_RESET` SENT/2 | Không có | **Giữ cục bộ, chưa commit** (Architect) |
| `evidence/gmail-smtp/docker-status.txt` | 11 container healthy của `bs3p-demo`; Notification tạo lại sau | Không có | **Giữ cục bộ, chưa commit** (Architect) |

### 2.2. Sửa đổi trong lượt này

- `PROGRESS.md`: dòng P6-02 của bảng Phase 06 ghi Gmail thật **PASS trong phạm vi localhost**. Ngrok, URL công khai, thiết bị khác và AC-NTF-08 vẫn **NOT VERIFIED**. P6-02 giữ **CONDITIONAL PASS**. Bảng mục 5 tách hai cột "Human operator xác nhận" và "Bằng chứng lưu trong `evidence/gmail-smtp/`". Thêm dòng "G-02: log không chứa mật khẩu, địa chỉ, liên kết" = **NOT VERIFIED**. Cập nhật dòng điều kiện P6-05.
- `GMAIL_SMTP_SETUP.md` mục 3 bước 2: Windows PowerShell 5.1 làm mất dấu `"` nằm trong tham số truyền cho `docker`. Đã kiểm bằng một chương trình in tham số: `'{{.Label "x"}}'` tới chương trình thành `{{.Label x}}`, còn `'{{.Label \"x\"}}'` giữ đúng dấu `"`. Hướng dẫn mới dùng hàm `Get-ComposeLabel` đọc nhãn từ JSON của `docker inspect`, nên không cần dấu `"` trong template. Hàm đã được thử trên PowerShell 5.1 với JSON mẫu cùng cấu trúc; **chưa** chạy với Docker thật. Có ghi kèm cách viết `\"` nếu dùng template trên PowerShell 5.1.
- Không sửa `P6_04_VERIFICATION_REPORT.md`.

## 3. Audit Payment Service và điểm tích hợp (OBSERVED)

Nội dung giữ như bản 1. Tóm tắt các phát hiện chính:

| # | Phát hiện | Vị trí | Mức |
|---|---|---|---|
| PAY-A01/A02 | Model baseline `payments`; `create_all` khi khởi động; không có migrate guard | `services/payment-service/app/models.py:14-65`, `app/main.py:18-22`, `Dockerfile:18` | P0 |
| PAY-A03 | Return URL chốt `PAID`/`FAILED` và gọi Order | `app/routers/payments.py:18-93` | P0 |
| PAY-A04 | IPN gọi Order đồng bộ trước khi commit, Order lỗi → `99` | `payments.py:140-143` | P0 |
| PAY-A05 | IPN tra `txn_ref` trước chữ ký; không kiểm merchant | `payments.py:99-115` | P1 |
| PAY-A06/A07 | Mọi mã khác `00/00` → `FAILED`; lần thử đã chốt luôn `02`, không có `LATE_SUCCESS`/`CONFLICT` | `payments.py:124-138` | P0 |
| PAY-A10/A11 | Hạn +15 cố định; idempotency theo từng giao dịch; endpoint `/internal/payments` khác S4 `/internal/payment-attempts` mà Order gọi | `app/vnpay_adapter.py:19`, `app/routers/internal.py:15-89`, `order-service/app/clients.py:84-89` | P0 |
| PAY-A12 | Thiếu S5, QueryDR, REC-07/08, outbox A6, refunds, consumer COD, UC24 | — | P0 |
| PAY-A13/A14 | `403` cho đơn người khác; còn `confirm-cod` trước giao (REPRO-05) | `payments.py:204-254` | P1 |
| PAY-A16/A17/A18 | Ký HMAC-SHA512 đúng thuật toán; bỏ giá trị rỗng khi kiểm; `vnp_OrderInfo` có `-`; `vnp_CreateDate` không được lưu | `vnpay_adapter.py:16-65` | P1–P2 |
| PAY-A19 | `.env.example:60`, `.env`, `.env.demo` dùng host `sandbox.vnpaytest.vn`; hai env cục bộ để trống TmnCode/secret | — | P2 |
| ORD-A04 | Order thiếu `POST /orders/{id}/payments`, receiver `payment-events`, worker UC30, client S5 | `order-service/app/routers/*.py` | P0 |
| ORD-A07/A08 | Outbox thử lại mãi mọi 4xx; Notification trả `422` cho `PAYMENT_CONFIRMED`, `REFUND_REQUESTED` → chặn FIFO của đơn | `shared/bookstore_shared/outbox.py:302-309`, `notification-service/app/templates.py:11` | P0 |
| TEST | Fixture ký IPN dùng cùng cách chuẩn hóa với mã → chỉ kiểm nhất quán nội bộ; thiếu secret test thì `pytest.skip` | `tests/conftest.py:36-62` | P1 |

Frontend: `js/payment-result.js:44` theo hợp đồng Return baseline; `js/orders.js:228` dùng `order.payment_url` không tồn tại; `js/admin.js:567, 601` gọi API baseline.

## 4. Khảo sát repository Seminar (chỉ đọc)

**Cách truy cập (OBSERVED):** GitHub API công khai và `raw.githubusercontent.com`. Repository `FogzxJE/vnpay-sandbox-python`, public, nhánh `main`, commit mới nhất `28f0251` (27/10/2026, "Update README for ngrok account preparation"). Đã đọc: `README.md`, `config.py`, `vnpay.py`, `main.py`, `simulate_ipn.py`, `.env.example`, `requirements.txt`, phần ngrok/IPN của `one_click_launcher.py`. Chưa đọc: `templates/*.html`, `docs/*.docx`, các file launcher. Không clone vào workspace, không sửa, không chạy.

**Mô tả ngắn:** FastAPI + SQLite, một đơn demo 50.000 đ, tạo URL PAY, trang Return chỉ đọc (`/api/payment/verify`), IPN cập nhật SQLite, IPN mô phỏng, launcher bật ngrok. README tự ghi Seminar **chưa** tích hợp QueryDR, hoàn tiền, đối soát nâng cao.

### 4.1. Kỹ thuật có thể tham khảo

| Kỹ thuật trong Seminar | Vị trí | Áp dụng cho BookStore3P |
|---|---|---|
| Chặn tham số trùng tên bằng `request.query_params.multi_items()` trước khi kiểm chữ ký; IPN trả `99`, trang verify trả `400` | `main.py:67-72, 155-157, 174-176` | D-58: phân tích một lần, từ chối tên trùng. Giữ mã `99` cho IPN (PROPOSED), `400 INVALID_SIGNATURE` cho Return |
| Chữ ký phải đúng 128 ký tự hex trước khi so sánh; `hmac.compare_digest` | `vnpay.py:36-45` | D-58 |
| Chuẩn hóa: sắp xếp khóa, chỉ `vnp_*`, bỏ `vnp_SecureHash`/`vnp_SecureHashType`, bỏ giá trị rỗng, `quote_plus(v, safe="")` | `vnpay.py:14-23` | Trùng cách hiện tại của BookStore3P. Là một **cách cài đặt độc lập** để đối chiếu chéo khi lập vector cố định (T-U09). Không phải bằng chứng quy tắc của VNPay |
| Thứ tự IPN: tham số trùng → chữ ký (`97`) → merchant (`99`) → trường bắt buộc (`99`) → định dạng số tiền (`04`) → tra đơn (`01`) → số tiền (`04`) → trạng thái (`02`) → `vnp_TransactionStatus = 01` không đổi (`99`) | `main.py:171-223` | Khớp hướng D-58. BookStore3P giữ bảng quyết định chi tiết hơn (mục 6.3) |
| Return kiểm chữ ký, merchant, đơn tồn tại, số tiền và chỉ đọc trạng thái backend | `main.py:75-103` | BR-PAY-05; thêm kiểm merchant/số tiền ở Return |
| Server tự quyết số tiền, không nhận từ trình duyệt | `main.py:20, 54-57` | Đã có ở Order (BR-PRC-01) |
| Mã giao dịch `HD` + `yyyymmddHHMMSS` + 8 hex | `main.py:125` | Tiền tố `BS3P` của BookStore3P không trùng (D-58) |
| README tách rõ Return và IPN: IPN thật chỉ chạy khi VNPay đã cấu hình URL HTTPS; bật ngrok không tự đăng ký IPN | `README.md:92-99` | Củng cố việc IPN thuộc P6-10 và vấn đề dùng chung merchant (mục 11.3) |
| Link thẻ test: `https://sandbox.vnpayment.vn/apis/vnpay-demo/` | `README.md:88` | Dùng cho V-xx; nội dung trang **chưa đọc** |

### 4.2. Không phù hợp để áp dụng

| Điểm | Lý do |
|---|---|
| SQLite, `BEGIN IMMEDIATE`, một tiến trình | BookStore3P dùng PostgreSQL, khóa dòng, cập nhật có điều kiện, outbox lease |
| `simulate_ipn.py` ký IPN bằng **secret thật** trong `.env` | BookStore3P chỉ dùng secret **test** cho tự động hóa; không đưa secret Sandbox vào test |
| `vnp_TransactionStatus` `04`/`07` → trạng thái `REVIEW` chung | BookStore3P theo BR-PAY-07: `07` → `UNCERTAIN`, `04` → `FAILED` + `CUSTOMER_CARE` |
| Không kiểm trùng `vnp_TransactionNo`, không outbox, không đối soát, không hoàn tiền | Thiếu so với BR-PAY-08/15, D-58 |
| Launcher đọc ngrok Agent API cổng 4040 (trang inspect bật) | Trái G-06/AD-17 (tắt trang inspect khi demo). ngrok thuộc P6-10 |
| `vnp_BankCode=NCB` mặc định | Không cần; khách chọn ngân hàng trên trang VNPay |

### 4.3. Chưa kiểm chứng

- Seminar không lưu log hay ảnh chứng minh đã chạy thật. Việc `.env.example` mặc định Return về `127.0.0.1:8000` **gợi ý** VNPay chấp nhận Return localhost, nhưng không phải bằng chứng.
- Không biết merchant của Seminar đã được VNPay cấu hình IPN URL hay chưa, và URL đó là gì.
- Không biết credentials còn hiệu lực.

## 5. Quyết định cho 18 blocker

| # | Quyết định Architect | Mã | Đồng bộ tài liệu | Còn lại |
|---|---|---|---|---|
| B-01 S5 | APPROVED WITH CORRECTIONS | D-49 | API 2.4 + mục 3, ARCH 5.4 + P1, SEQ-04 draw.io, BR-RCN-06, AC-RCN-06 | PNG/PDF SEQ-04 cần xuất lại |
| B-02 COD | APPROVED | D-50 | Plan P6-05 mục 10, P6-06 mục 3; AC-COD-03 | — |
| B-03 Notification | APPROVED | D-51 | BR-REF-08, AC-NTF-09 | — |
| B-04 Legacy archive | APPROVED WITH CONDITIONS | D-52 | ERD 5.4.1, 10.2 | — |
| B-05 Migration startup | APPROVED | D-53 | Plan P6-05 mục 9 | — |
| B-06 S4 idempotency | **REVISE** → phương án mới | D-54 **APPROVED** | BR-PAY-02, ERD 5.4.2, API S4 và `/orders/{id}/payments`, AC-PAY-15 | Duyệt phương án C |
| B-07 QueryDR | APPROVED WITH CONDITIONS | D-55 | BR-RCN-02, ARCH X3 + 7.1, AC-RCN-07, V-11 | — |
| B-08 Expiry | APPROVED WITH CONDITIONS | D-56 | BR-RCN-06, ARCH P13 | — |
| B-09 Timeout | APPROVED | D-55 | ARCH S5/X3, API S5 | — |
| B-10, B-11 Legacy | APPROVED WITH CONDITIONS | D-57 | BR-MIG-04, ERD 10.4, ARCH 7.4 | — |
| B-12 XFAIL | APPROVED | D-59 | Mục 12.7 | — |
| B-13 Merchant | APPROVED WITH VERIFICATION | D-58 | BR-PAY-06, ARCH 7.1, API IPN | Mã `99` đã duyệt |
| B-14, B-15 URL, ký | APPROVED | D-58, D-59 | ARCH 7.1, 7.4 | Sửa `.env.example` ở bước triển khai |
| B-16 Outbox seq | APPROVED | D-60 | ERD `outbox_events` (3 bảng), ARCH 6.2, API `payment-events` | — |
| B-17 Frontend | APPROVED | D-60 | Plan P6-05 mục 14 | — |
| B-18 Thời gian | APPROVED | D-59 | Mục 12 | — |

## 6. Thiết kế chi tiết theo quyết định

### 6.1. Hợp đồng S5 (D-49, APPROVED WITH CORRECTIONS)

Hợp đồng đầy đủ và ví dụ: [`API_SPECIFICATION.md`](API_SPECIFICATION.md) 2.4 và mục 3. Các chỉnh sửa theo Architect:

| Yêu cầu của Architect | Cách đáp ứng |
|---|---|
| Thống nhất tên `attempt_id` | API, ARCH 5.4, SEQ-04 và consumer đều dùng `attempts[].attempt_id`, `paid_attempt_id`. Không còn `id` trơn |
| Phân biệt bằng chứng đã ghi nhận tiền với lần thử đủ điều kiện tính | `money_received` (`PAID`/`REFUND_PENDING`/`REFUNDED`) khác `countable` (`PAID` và có `evidence`) |
| `has_paid = true`, `paid_attempt_id = null` | Nghĩa là chỉ còn lần thử đang/đã hoàn. Order **không** xác nhận, ghi cảnh báo, và từ T0+35 hủy `PAYMENT_UNCONFIRMED` (không bao giờ `PAYMENT_EXPIRED` vì đã có tiền) |
| Không xác nhận bằng lần thử đã hoàn hoặc không có bằng chứng | `paid_attempt_id` chỉ trỏ lần thử `countable`; Order kiểm lại `amount = total_amount` (`ck_orders_counted`) |
| Một snapshot | Payment áp kết quả QueryDR trong transaction riêng và commit; sau đó đọc toàn bộ lần thử trong **một** transaction `REPEATABLE READ` chỉ đọc. `snapshot_at` là `now()` của transaction đó |
| Phân biệt lỗi, rỗng, `UNCERTAIN`, đã đối soát | Lỗi/timeout/5xx = "không có thông tin". `attempts = []` = Payment không có lần thử nào. `open_count > 0` = còn `PENDING`/`UNCERTAIN`. `querydr` ghi kết quả đối soát lần này để nhật ký |
| S5 ∥ `ATTEMPT_PAID` | Một hàm `record_paid_attempt(order_id, attempt_id, amount, evidence)` dùng cho cả hai, chạy sau `SELECT … FOR UPDATE` dòng đơn; ai trước thắng, bên sau thấy `ALREADY_COUNTED` hoặc đơn đã hủy (khoản dư) |
| Deadline tổng | Payment đo thời gian từ lúc nhận S5: chỉ gọi QueryDR nếu còn ≥ 6 s + biên trong ngân sách 8 s, ngược lại trả `querydr = SKIPPED_DEADLINE`. Order dùng timeout 10 s |

**Quyết định của worker UC30 (dưới khóa dòng đơn, đơn còn `PENDING_PAYMENT`):**

| Thời điểm | Kết quả S5 | Hành động |
|---|---|---|
| Trước T0+30 | — | Không xử lý |
| T0+30 → T0+35 | `paid_attempt_id ≠ null` | `record_paid_attempt` → `CONFIRMED` |
| T0+30 → T0+35 | Còn lại, kể cả S5 lỗi | Không đổi đơn |
| Từ T0+35 | `paid_attempt_id ≠ null` | `record_paid_attempt` → `CONFIRMED` |
| Từ T0+35 | `attempts = []` và đơn **không** có lịch sử `MIGRATION`; hoặc mọi lần thử `FAILED`/`EXPIRED` | `CANCELLED` `PAYMENT_EXPIRED` |
| Từ T0+35 | Mọi trường hợp khác: S5 lỗi, `open_count > 0`, chỉ còn lần thử đang/đã hoàn, đơn legacy không có lần thử | `CANCELLED` `PAYMENT_UNCONFIRMED` |

Hủy dùng `UPDATE … WHERE status = 'PENDING_PAYMENT'`, cùng chuỗi outbox của hủy đơn (trả kho → thư), voucher `RELEASED` có điều kiện, nên trả kho/voucher đúng một lần. Tiền đến sau → khoản dư, hoàn một lần, không hồi sinh đơn (BR-PAY-13).

### 6.2. Idempotency S4 (D-54, APPROVED)

**Yêu cầu của Architect:** phân biệt (1) retry kỹ thuật của cùng `request_key` với (2) khách chủ động thanh toán lại bằng khóa mới; ánh xạ bền vững khóa → lần thử, kiểm fingerprint, phạm vi khóa phù hợp; một lần thử `PENDING` có thể được trả cho nhiều khóa; không tạo lần thử mới khi đã có tiền hoặc còn lần thử chưa đối soát.

**Nguồn khóa:** checkout gửi `<Idempotency-Key>:first` (đã có trong `order-service/app/saga.py:423`). Nút "Thanh toán" gửi `pay:<Idempotency-Key>`, trình duyệt giữ khóa qua retry kỹ thuật, tạo khóa mới khi khách chủ động thanh toán lại. Phạm vi khóa: **theo đơn**.

| Phương án | Mô tả | Ưu | Nhược | Kết luận |
|---|---|---|---|---|
| A. Không lưu khóa | Dựa vào UNIQUE lần thử mở | Không đổi schema | Gửi lại cùng khóa sau khi lần thử `FAILED` sẽ tạo giao dịch mới | **Architect từ chối** |
| B. Một cột `payment_attempts.request_key`, UNIQUE `(order_id, request_key)` | Lưu khóa đã tạo lần thử | Thay đổi nhỏ nhất | Khóa thứ hai nhận lại lần thử `PENDING` cũ **không được lưu**; gửi lại khóa đó sau khi lần thử `FAILED` vẫn tạo giao dịch mới. Không đáp ứng "một lần thử trả cho nhiều khóa" | Không đạt |
| **C. Bảng `payment_attempt_requests`** | `(order_id, request_key)` → `attempt_id` + `request_hash`, ghi cùng transaction với việc tạo/trả lần thử | Cùng khóa luôn trả cùng lần thử; nhiều khóa → một lần thử; nguyên tử với việc tạo lần thử | Thêm 1 bảng (5 cột), `payment_db` có 6 bảng, tổng 35 bảng nghiệp vụ | **Duyệt** |
| D. Lưu khóa ở Order | Order ghi khóa → lần thử sau khi S4 trả lời | Gần nguồn yêu cầu | Không nguyên tử: Order chết sau khi Payment commit thì mất ánh xạ | Không đạt |
| E. Dùng `payment_logs.raw_payload` | Tra khóa trong JSONB nhật ký | Không thêm bảng | Không có ràng buộc duy nhất, trộn nhật ký với điều khiển nghiệp vụ | Không đạt |

**Thuật toán S4 theo C** (một transaction ngắn, không gọi mạng; ký URL là phép tính cục bộ):

1. `pg_advisory_xact_lock` theo `attempt:<order_id>`.
2. Tìm `(order_id, request_key)`. Có: khác `request_hash` → `409 IDEMPOTENCY_CONFLICT`. Cùng hash → `200` cùng lần thử với **trạng thái hiện tại**, `replayed: true`; `payment_url` chỉ trả khi Order còn mở và trong hạn, toàn đơn chưa có bằng chứng nhận tiền hoặc mâu thuẫn chưa xử lý, và lần thử đó còn `PENDING` trong hạn. Không tạo gì mới.
3. Chưa có: kiểm theo thứ tự. Đã có lần thử ghi nhận tiền → `409 PAYMENT_ALREADY_RECEIVED`. Có lần thử `UNCERTAIN`, hoặc `PENDING` đã quá hạn → `409 PAYMENT_UNDER_RECONCILIATION`. Quá T0+28 → `409 PAYMENT_WINDOW_CLOSED`. Tổng < 5.000 → `422`.
4. Có `PENDING` còn hạn → ghi ánh xạ khóa mới → lần thử đó, trả `200`. Ngược lại tạo lần thử mới, ghi ánh xạ, trả `201`. Yêu cầu bị từ chối ở bước 3 không được ghi ánh xạ.

`request_hash` = SHA-256 của `{order_id, order_code, user_id, amount, order_deadline_at}` chuẩn hóa, không gồm `client_ip`. Order chuyển kết quả cho trình duyệt; lần thử không còn `PENDING` thì phản hồi không có liên kết và giao diện mời khách bấm lại (khóa mới). FK kép `(order_id, attempt_id)` bảo đảm ánh xạ thuộc đúng đơn. Bảng không bị xóa dòng trong phạm vi dự án.

**Architect đã duyệt:** bảng mới (35 bảng), mã lỗi mới `PAYMENT_ALREADY_RECEIVED`, trường `replayed`, ngữ nghĩa "replay trả trạng thái hiện tại" thay vì phát lại nguyên văn phản hồi cũ. Lý do không phát lại nguyên văn: liên kết của lần thử đã `FAILED`/`EXPIRED` không còn dùng được.

### 6.3. Quy tắc bằng chứng thanh toán (D-58, APPROVED)

Phân tích query một lần, giữ giá trị rỗng để kiểm trùng. Trùng tên → 99. Chữ ký khác 128 hex hoặc sai → 97. Sai merchant hoặc thiếu trường bắt buộc → 99. Số tiền sai định dạng → 04. Tham chiếu không tồn tại → 01. Sai amount × 100 → 04. Các lỗi này chỉ ghi audit. Mã 99 là chính sách BookStore3P.

Ưu tiên phân loại BR-PAY-07 sau khi xác minh danh tính và số tiền:

1. Có 07, chỉ một mã là 00 hoặc trạng thái 05/06/09 → UNCERTAIN.
2. Cặp 00/00 cần số giao dịch dương chưa thuộc attempt khác và PayDate hợp lệ để thành PAID. PayDate là ngày giờ GMT+7, 14 chữ số, nằm giữa lúc tạo trừ 5 phút và lúc nhận cộng 5 phút.
3. Mã phản hồi lạ → INVALID. Trạng thái 01 với mã đã biết → NOT_FINAL. Trạng thái 04 với mã thất bại đã biết → FAILED + CUSTOMER_CARE. Cặp mã thất bại đã biết với trạng thái 02 → FAILED.
4. Cặp còn lại hoặc bằng chứng 00/00 thiếu, sai hoặc trùng số giao dịch → INVALID.

| Hiện tại | Bằng chứng PAID hợp lệ | UNCERTAIN / INVALID | FAILED | NOT_FINAL |
|---|---|---|---|---|
| PENDING | PAID và outbox, 00 | UNCERTAIN và outbox. 00 nếu kết quả chưa chắc đã ghi nhận hợp lệ; 99 nếu INVALID | FAILED và outbox, 00 | Giữ nguyên, 99 |
| UNCERTAIN | PAID + LATE_SUCCESS và outbox, 00 | 02 nếu lặp bằng chứng hợp lệ đã ghi. 99 và audit đối soát cho trường hợp khác | FAILED và outbox, 00 | Giữ nguyên, 99 |
| FAILED / EXPIRED | PAID + LATE_SUCCESS và outbox, 00 | Giữ trạng thái đóng, cờ CONFLICT và lịch đối soát, 99 | 02 khi lặp bằng chứng đã lưu; 99 và CONFLICT nếu khác | Giữ trạng thái đóng, cờ CONFLICT, 99 |
| PAID / REFUND_PENDING / REFUNDED | 02 khi cùng số giao dịch và PayDate đã lưu; khác thì CONFLICT, 99 | Giữ trạng thái, CONFLICT, 99 | Giữ trạng thái, CONFLICT, 99 | Giữ trạng thái, CONFLICT, 99 |

IPN, QueryDR và Admin dùng một thủ tục áp bằng chứng với khóa theo order, khóa dòng và khóa theo số giao dịch. Chỉ mục UNIQUE bảo vệ số giao dịch trên mọi đường. Một lần thử đã đóng có bằng chứng thiếu không được mở lại, kể cả khi đơn đã có lần thử mới. paid_at lấy từ provider hoặc bằng chứng Admin. Giá trị giờ máy chủ chỉ dùng cho nhật ký, thời cửa sổ và đối soát.

Return giữ nguyên quy tắc chữ ký, merchant, tham chiếu và số tiền, đọc trạng thái và ghi audit. Kết quả không hợp lệ trả 400 INVALID_SIGNATURE với reason phù hợp.

### 6.4. QueryDR (D-55)

- `VNPAY_QUERYDR_TRUSTED` mặc định `false`: phản hồi được ghi nhật ký cùng kết quả kiểm chữ ký nhưng không đổi trạng thái tiền. Lần thử `PENDING` quá hạn → `UNCERTAIN` theo BR-RCN-04.
- Đổi trạng thái tiền chỉ khi cờ bật **và** khớp chữ ký (HMAC-SHA512 trên chuỗi `|` theo thứ tự đã công bố), `vnp_TmnCode`, `vnp_TxnRef`, `vnp_Amount = amount × 100`, mã nhận diện được, quy tắc `vnp_TransactionNo`/`vnp_PayDate`.
- **Claim chung:** worker, API trang kết quả, S5 và Admin dùng một cập nhật có điều kiện, khóa dòng ngắn, cùng khoảng cách tối thiểu 30 giây và lịch next_query_at. Commit rồi mới gọi mạng. Đối chiếu trạng thái hiện tại khi áp phản hồi.
- `94` (bảng mã lỗi ghi giới hạn 5 phút) → không có kết quả, `next_query_at ≥ now() + 5 phút`. V-11 xác định `94` áp theo giao dịch hay theo `vnp_RequestId`.
- `vnp_RequestId` = 32 ký tự hex ngẫu nhiên.
- Bộ mô phỏng QueryDR ở profile `test` ký bằng secret test; kết quả của nó **không** phải bằng chứng tích hợp VNPay.

### 6.5. Order nhận `payment-events` (giữ như bản 1, thêm thủ tục chung)

| Sự kiện | Điều kiện dưới khóa dòng đơn | Tác động | Phản hồi |
|---|---|---|---|
| `ATTEMPT_PAID` | `counted_attempt_id = attempt_id` | Không đổi | `200 ALREADY_COUNTED` |
| | Đơn `PENDING_PAYMENT`, chưa có lần được tính, `amount = total_amount` | `record_paid_attempt`: `CONFIRMED`, `PAID`, voucher `USED`, lịch sử, outbox `CREATE_SHIPMENT` → `PAYMENT_CONFIRMED` | `200 COUNTED` |
| | Đơn `CANCELLED`/`FAILED` hoặc đã có lần được tính khác | `order_refund_requests` `EXCESS` (`LATE_PAYMENT`/`DUPLICATE_PAYMENT`), `ON CONFLICT DO NOTHING`; mới thêm → `payment_status` theo BR-PAY-11, outbox `REQUEST_REFUND` → `REFUND_REQUESTED` | `200` |
| | `amount ≠ total_amount` | Không đổi, cảnh báo hợp đồng | `422` (outbox thử lại, không mất) |
| `ATTEMPT_FAILED/EXPIRED/UNCERTAIN` | — | Không đổi đơn, không tạo vận đơn | `200` |
| `REFUND_COMPLETED` | — | P6-06 | — |

Bên nhận không kiểm `aggregate_seq` liên tục (D-60).

## 7. Ma trận bao phủ yêu cầu P6-05

Ma trận kế hoạch kiểm. Kết quả thực thi ở Báo cáo kiểm chứng P6-05.

| Yêu cầu | Nguồn | Triển khai (theo quyết định) | Kiểm |
|---|---|---|---|
| S4 một lần thử mở, `txn_ref` `BS3P…`, hạn `min(+15, T0+30)`, T0+28, ≥ 5.000, không tạo khi đã có tiền | BR-PAY-01/02/03, D-58 | Khóa advisory theo đơn + `uq_attempts_one_open` | T-C01–05 |
| Idempotency S4 | BR-PAY-02, D-54 (**APPROVED**) | Mục 6.2 | T-C06–09 |
| Ký PAY, host sandbox | BR-PAY-04, D-58 | Chặn host khác `sandbox.vnpayment.vn`, lưu `vnp_create_date` | T-U01–04, T-U09, T-S04 |
| IPN: phân tích, thứ tự kiểm, phân loại, bảng trạng thái, nhật ký | BR-PAY-06/07/08, D-58 | Mục 6.3 | T-U05, T-U10–12, T-I01–09, T-I30–31 |
| Lần thử + outbox một transaction, không phụ thuộc Order | BR-PAY-07, P1 | Outbox Payment, aggregate `ORDER/<order_id>` | T-R01, T-R07 |
| Return chỉ đọc | BR-PAY-05 | Mục 6.3 | T-I10/11 |
| Khách hỏi trạng thái, QueryDR ≤ 1 lần/30 s | BR-RCN-01a, D-55 | Cập nhật có điều kiện `last_query_at` | T-I12, T-X07 |
| Thanh toán lại phía Order | FR-PAY-02, REPRO-12 | `POST /orders/{id}/payments` → S4 → đọc lại đơn | T-I13–15, T-X04 |
| Order ghi nhận `ATTEMPT_*` | BR-PAY-09…13, P5–P8 | Mục 6.5 | T-C10–16 |
| S5 + worker UC30 | BR-RCN-06, D-49, D-56 | Mục 6.1 | T-C17–19, T-I17–20, T-X01, T-R05 |
| QueryDR + REC-07/08 | BR-RCN-01…05/09, D-55 | Mục 6.4 | T-U06–08, T-I21–24, T-I32, T-R08 |
| Admin UC24 | BR-RCN-07, BR-ADM-01/02 | 4 endpoint `/api/v1/admin/payments/attempts…` | T-I25–28 |
| Refunds A4 | BR-REF-01/03/04/05 | UNIQUE `attempt_id`, số tiền = lần thử | T-C20–23 |
| COD tạo/hủy | BR-COD-01/04, BR-OBX-04, D-50 | Idempotent, dấu đã hủy | T-C24–27 |
| Thư thanh toán | BR-NTF-01, BR-REF-08, D-51 | Template mới | T-C30 |
| `payment_db` migration | N-09, D-52, D-53, D-57 | Mục 9 | T-M01–09 |
| Frontend tối thiểu | D-60 | Nút "Thanh toán", trang kết quả chỉ đọc, tab Admin không gọi API đã xóa | T-F01–03 |
| AC | Plan P6-05 | AC-PAY-01…04, 06…09, 11…15, AC-RCN-01…07, AC-CHK-04, AC-VOU-02, AC-COD-03, AC-NTF-09 | Mục 12 |

Phân biệt trạng thái: **lần thử** (`payment_attempts.status`, 7 giá trị) ≠ **thanh toán của đơn** (`orders.payment_status`, 5 giá trị, chỉ theo lần được tính hoặc yêu cầu hoàn) ≠ **vai trò** `COUNTED`/`EXCESS` (chỉ Order quyết định).

## 8. File thay đổi

### 8.1. Trong lượt này (chỉ tài liệu, chưa stage)

| File | Phạm vi thay đổi |
|---|---|
| `docs/P6_05_PRE_IMPLEMENTATION_REVIEW.md` | Viết lại thành bản sửa 2 |
| `docs/PROGRESS.md` | Dòng P6-02 (Gmail PASS ở localhost), dòng điều kiện P6-02, P6-05; bảng G-xx tách xác nhận/bằng chứng; G-02 log = NOT VERIFIED |
| `docs/GMAIL_SMTP_SETUP.md` | Kết quả chạy thật (bản 1); lệnh Docker template cho PowerShell 5.1 ở mục 3 bước 2 |
| `docs/DESIGN_REVIEW_GATE.md` | Thêm §0.2: D-49 … D-60, AC bổ sung, trạng thái Gmail và VNPay |
| `docs/DESIGN_DECISIONS.md` | Thêm 3 dòng trỏ tới §0.2 |
| `docs/BUSINESS_RULES.md` | Bảng quyết định 2.2 (D-49 … D-60); BR-PAY-02, 06, 07, 08; BR-RCN-02, 06; BR-REF-08; BR-MIG-04; AC-PAY-13/14/15, AC-RCN-06/07, AC-COD-03, AC-NTF-09 |
| `docs/ERD_SPECIFICATION.md` | Ghi chú 5.4; mục 5.4.1 (lưu trữ legacy), 5.4.2 (bảng ánh xạ, PROPOSED); mô tả `txn_ref`, `vnp_transaction_no`, `paid_at`; `aggregate_seq` của 3 bảng outbox; 10.2; 10.4; bảng quyết định 12 |
| `docs/MICROSERVICES_ARCHITECTURE.md` | 5.4 S4, S5, X3; ghi chú bên nhận ở 6.2; P1, P10–P13 ở 6.5; 7.1 (`vnp_TxnRef`, chữ ký, IPN, QueryDR, trạng thái credentials, V-00, V-11, IPN dùng chung merchant); 7.4 biến môi trường |
| `docs/API_SPECIFICATION.md` | `POST /orders/{id}/payments`, `payment-events`, IPN, Return, S4, S5; ví dụ S5 ở mục 3. Số endpoint không đổi (106) |
| `docs/IMPLEMENTATION_PLAN.md` | P6-05: việc làm 9–14, AC, test, điểm kiểm thêm, tiêu chí thoát; P6-06 mục 3 |
| `docs/diagrams/architecture/BookStore3P_Architecture.drawio` | SEQ-04: nhãn phản hồi S5 và guard `paid_attempt_id`; nới rộng hai ô chữ. XML parse được, 10 trang |

### 8.2. Dự kiến ở bước triển khai (chưa làm)

| Khu vực | File/module |
|---|---|
| Payment — dữ liệu | `migrations/versions/0003_contract.py`, `migrations/sql/0003_contract.sql`, `0003_contract_down.sql`, `app/migrate.py`, `Dockerfile`, `requirements.txt` |
| Payment — miền | `app/models.py` (viết lại), `app/vnpay.py` (phân tích tham số, ký, phân loại, QueryDR), `app/attempts.py` (S4, D-54 nếu duyệt), `app/ipn.py`, `app/reconcile.py` (S5, REC-07/08), `app/refunds.py`, `app/cod.py` |
| Payment — API, worker | `app/routers/public.py`, `app/routers/admin.py`, `app/routers/internal.py`, `app/main.py` (outbox worker dùng `bookstore_shared.outbox`, worker đối soát), `app/config.py`, `app/schemas.py`; bỏ `app/clients.py`, `app/vnpay_adapter.py` baseline |
| Order | `app/payments.py` (mới: `record_paid_attempt`, receiver, thanh toán lại, worker UC30), `app/routers/customer.py`, `app/routers/internal.py` (mới), `app/clients.py` (S5), `app/main.py`, `app/config.py` (`PAYMENT_EXPIRY_ENABLED`), `app/orders.py` |
| Notification | `app/templates.py` |
| Shared | `bookstore_shared/contracts.py` (QueryDR 6 s/10 s) |
| Hạ tầng | `docker-compose.yml` (migrate Payment, `MIGRATION_EXPECTED_DB`, `VNPAY_QUERY_URL`, `VNPAY_QUERYDR_TRUSTED`, mock QueryDR ở profile `test`), `.env.example` (host sandbox, `VNPAY_QUERY_URL`), `infra/db/target/payment_db.sql` và `infra/db/target/expected_schema.json` (lưu trữ legacy; bảng ánh xạ nếu D-54 được duyệt) |
| Frontend | `js/orders.js`, `js/payment-result.js`, `js/admin.js` |
| Test | `tests/p605/*`, `tests/test_04_vnpay_flow.py`, `tests/test_05_cancel_idor.py`, `tests/db/test_migrations.py`, `tests/conftest.py` (secret test bắt buộc, bỏ skip ngầm), vector ký cố định |
| Sơ đồ | Xuất lại `SEQ-04_ThanhToanLai_DoiSoat_HetHan.png` và `BookStore3P_Architecture.pdf`; ERD-04 nếu D-54 được duyệt |

## 9. Kế hoạch migration `payment_db` (`0003_contract`)

**Nguyên tắc:** Expand → Backfill → Contract trong một transaction; dừng không đổi gì khi thiếu bằng chứng; không suy diễn đã thu; không tạo lịch sử giả; không sinh outbox cho dữ liệu legacy.

1. **Kiểm trước (dừng có kiểm soát):** VNPay thiếu `payment_url` hoặc không đọc được `vnp_CreateDate`/`vnp_ExpireDate` đã ký; số tiền < 5.000; `vnp_transaction_no` > 20 ký tự; `expires_at ≤ created_at`; sau ánh xạ có > 1 lần thử mở mỗi đơn; COD thiếu `order_code`/`user_id` hoặc trùng đơn; COD `PAID` thiếu bản xuất Shipping; phương thức/trạng thái ngoài tập baseline.
2. **Backfill (giữ UUID):**

| Legacy | Đích | Căn cứ |
|---|---|---|
| VNPay `PAID` có IPN chữ ký hợp lệ | `UNCERTAIN` + danh sách đối soát, trừ khi chứng minh được secret ký là secret Sandbox của merchant | D-57, ERD 10.4 |
| VNPay `PAID` chỉ có Return | `UNCERTAIN` | Gate P6-00 |
| VNPay `PENDING`/`FAILED`/`CANCELLED` | `UNCERTAIN`; `FAILED` chỉ khi có thất bại hợp lệ **và** chữ ký thỏa điều kiện secret | D-57 |
| COD `COD_PENDING`/`CANCELLED` | `COD_PENDING` giữ, `cancelled_at` rỗng. `CANCELLED`: `cancelled_at` = `created_at` của **đúng một** log legacy `CANCEL` cùng `payment_id`, `raw_payload.reason = order_cancelled`, không mang cột của bộ ghi mới; log này là sự kiện cuối, không có `COD_CONFIRM`, không sớm hơn `created_at` của thanh toán và cách `updated_at` (≤) tối đa 5 giây (cùng commit legacy). Thiếu log → dừng "COD CANCELLED without legacy CANCEL evidence"; vi phạm điều kiện → dừng "COD CANCELLED with conflicting CANCEL evidence". Không dùng `updated_at` làm thời điểm hủy. Downgrade dựng lại giá trị từ `legacy_payment_logs` và từ chối nếu lệch (Architect, 02/12/2026). *Phương án cũ `cancelled_at` = `updated_at` đã bị thay thế.* | ERD 10.4 |
| COD `PAID` + bản xuất `DELIVERED` | `COLLECTED` | BR-COD-02 |

3. **Contract:** `payments` → `legacy_payments`, `payment_logs` → `legacy_payment_logs` (chỉ đọc, trigger `reject_modification`, COMMENT); tạo `payment_logs` đích; FK mới `NOT VALID` rồi `VALIDATE`; kiểm số dòng và hash trước/sau trong cùng transaction (ERD 5.4.1).
4. **Downgrade (D-52):** tất cả giá trị và số dòng backfill phải trùng bản chiếu lại từ archive; các bảng nhật ký mới, hoàn, outbox và ánh xạ phải trống. Nếu không chứng minh được, từ chối và dùng quy trình backup/restore đã duyệt.
5. **Liên database:** `payment_db` trước `order_db` (ERD 10.5). Contract `order_db` trên bản sao legacy chỉ chạy lại khi có danh sách đối soát `payment_db` đã duyệt.
6. **Kiểm trên PostgreSQL 16:** DB mới → head khớp `infra/db/target/payment_db.sql` (bản cập nhật); downgrade → upgrade trên DB mới; bộ legacy hợp lệ giữ số dòng/hash; từng loại dữ liệu xấu dừng "no change made"; downgrade bị từ chối khi có dữ liệu mới; bản sao `bs3p-p600-legacy-copy` chỉ khi Architect cho phép, kỳ vọng dừng có kiểm soát/PARTIAL. **AC-MIG-01 giữ NOT PASSED.**

**Môi trường:** volume mới riêng cho P6-05. Không ghi `bs3p-demo_postgres_data`, `bs3p-p604-closure-final-postgres`, `bs3p-sectest_postgres_data`. Không `down -v`, không prune.

## 10. Thứ tự triển khai (sau khi được duyệt lần cuối)

| Bước | Nội dung | Điều kiện sang bước sau |
|---|---|---|
| 0 | Architect duyệt bản sửa 2, chốt D-54 và mã `99` | Có phê duyệt |
| 1 | `payment_db 0003_contract`, `migrate.py`, bỏ `create_all`, cập nhật `infra/db/target` | T-M01–09 |
| 2 | Module VNPay thuần + vector ký cố định độc lập | T-U01–12 |
| 3 | S4 (+ D-54 nếu duyệt), outbox Payment, IPN, Return | T-C01–09, T-I01–11, T-I30–31 |
| 4 | Template Notification | T-C30 |
| 5 | Order: `record_paid_attempt`, receiver, `POST /orders/{id}/payments` | T-C10–16 |
| 6 | Payment A4: refunds, COD tạo/hủy. Bật đích `payment` trên stack test khi cả ba tuyến đã kiểm; giữ `shipping` hoãn | T-C20–27, T-R06 |
| 7 | QueryDR + REC-07/08 + S5 + worker UC30 (cờ `PAYMENT_EXPIRY_ENABLED`) | T-C17–19, T-I17–24, T-I32, T-X01, T-X07 |
| 8 | Admin UC24 | T-I25–28 |
| 9 | Frontend tối thiểu | T-F01–03 |
| 10 | Đổi kỳ vọng 5 XFAIL có log trước/sau, `tests/p605`, đồng thời/phục hồi, hồi quy tích lũy **một lượt**, diễn tập migration | Mục 13 |
| 11 | Human operator chạy V-00 … V-11 khả thi trên localhost (mục 11), khi reviewer cho phép | Bằng chứng V-xx |
| 12 | `P6_05_VERIFICATION_REPORT.md` | Gửi reviewer |

## 11. Kế hoạch kiểm chứng VNPay Sandbox với credentials hiện có

### 11.1. Nguyên tắc

- **Dùng lại** `VNPAY_TMN_CODE`/`VNPAY_HASH_SECRET` human operator đang giữ từ bài Seminar; không đăng ký mới trước khi V-00 cho thấy credentials không dùng được.
- Human operator tự nhập vào `.env.demo` (bị Git ignore) ở bước reviewer cho phép. Secret không xuất hiện trong chat, báo cáo, log, ảnh, test hay commit. Không đọc hay in secret để "kiểm tra".
- Chỉ chạy trên stack demo dùng **volume mới** của P6-05, `VNPAY_QUERYDR_TRUSTED=false` cho tới khi V-05 được duyệt.
- Không chạy trong hồi quy tự động. Hồi quy dùng secret test và bộ mô phỏng.
- Lượt này **không** thực hiện giao dịch Sandbox.

### 11.2. Danh sách kiểm (localhost, không cần ngrok)

| Mã | Làm gì | Đạt khi | Đóng |
|---|---|---|---|
| V-00 | Tạo đơn VNPay nhỏ, mở URL PAY | Trang VNPay mở, không báo sai chữ ký/merchant; sau thanh toán thẻ test, trình duyệt về `http://localhost:8080/payment-result.html` | Credentials còn hiệu lực; Return localhost được chấp nhận |
| V-01 (phần PAY/Return) | Thanh toán thẻ test NCB | Return có `vnp_ResponseCode=00`; Payment kiểm chữ ký Return đúng; lần thử vẫn `PENDING` (Return chỉ đọc) | Một phần V-01 |
| V-02 (qua Return) | Đối chiếu chữ ký VNPay ký trên Return | Không có `INVALID_SIGNATURE`. Nhật ký ghi Return có mang `vnp_SecureHashType`, `vnp_PayDate`, giá trị rỗng hay không | Quy tắc chuẩn hóa, 128 hex, giả định `vnp_PayDate` |
| V-03 | Hủy trên trang VNPay | Return mang `24`; lần thử không đổi | — |
| V-05 | QueryDR cho giao dịch V-01 | Yêu cầu không nhận `97`; chữ ký phản hồi khớp HMAC-SHA512 | **O-06**, AC-RCN-05 |
| V-06 | QueryDR với `vnp_TxnRef` không tồn tại | `91`, không đổi trạng thái | — |
| V-08 | Return bị sửa tham số | `400 INVALID_SIGNATURE` | — |
| V-09 | Đơn 4.999 đ | Không có lựa chọn VNPay | — |
| V-11 | QueryDR lặp trong 5 phút | Xác định phạm vi `94` | D-55 |

**Bằng chứng được lưu:** ảnh trang VNPay (không có secret), dòng `payment_logs` (loại, `signature_valid`, mã), kết quả QueryDR có kết quả kiểm chữ ký. Không lưu `.env.demo`, URL chứa chữ ký hay log thô có thông tin nhạy cảm.

### 11.3. Dùng chung merchant với bài Seminar

| Điểm | Ảnh hưởng | Xử lý |
|---|---|---|
| `vnp_TxnRef` | VNPay chỉ yêu cầu không trùng trong ngày theo merchant | `BS3P` + 32 hex khác hẳn dạng `HD…` của Seminar |
| Return URL | Gửi theo từng giao dịch (`vnp_ReturnUrl`) | Không ảnh hưởng nhau |
| QueryDR | Theo `vnp_TxnRef` | Không ảnh hưởng nhau |
| IPN URL | Cấu hình ở phía VNPay cho cả merchant (README Seminar). **NOT VERIFIED**: đã cấu hình chưa, trỏ đâu | IPN của giao dịch BookStore3P sẽ tới URL của Seminar (nếu có), Seminar trả `01`, VNPay gửi lại. Không đổi dữ liệu Seminar. BookStore3P không nhận IPN trên localhost nên dựa vào QueryDR. Đổi IPN URL sang BookStore3P ở P6-10 sẽ làm Seminar mất IPN, cần thống nhất trước hoặc dùng merchant riêng |
| Danh sách giao dịch trên cổng merchant | Lẫn hai dự án | Lọc bằng tiền tố `BS3P` khi lập bằng chứng |

IPN thật (V-01 phần IPN, V-04, V-07), V-10 và AC-OPS-01 thuộc P6-10.

## 12. Ma trận kiểm thử

Test tự động dùng TmnCode/secret **test** (tiền tố `TESTONLY`), Mailpit, và bộ mô phỏng QueryDR ở profile `test`. Không dùng credentials Sandbox thật. Chờ có hạn chót (poll theo trạng thái) thay cho `sleep` cố định. Mốc thời gian được dời bằng SQL trên stack test; mốc 15/28/30/35 phút trong mã không đổi.

### 12.1. Đơn vị và dữ liệu

| ID | Kiểm | Kỳ vọng |
|---|---|---|
| T-U01 | Ký PAY: thứ tự khóa, `quote_plus`, không tham số rỗng | Khớp vector cố định |
| T-U02 | Kiểm IPN/Return: bỏ `vnp_SecureHash`/`vnp_SecureHashType`, bỏ rỗng, chữ hoa/thường | Đúng/sai như kỳ vọng |
| T-U03 | `vnp_Amount = amount × 100`; từ chối âm, thập phân, không phải số | — |
| T-U04 | `expires_at = min(+15, T0+30)`; CreateDate/ExpireDate GMT+7 qua ranh giới ngày | — |
| T-U05 | Phân loại BR-PAY-07 đủ tổ hợp, gồm 01, 04, 05/06/09, 07, mã lạ | Đúng lớp ở mục 6.3 |
| T-U06–08 | Chuỗi ký QueryDR yêu cầu/phản hồi; bảng BR-RCN-03/04; `94` | — |
| T-U09 | **Vector độc lập:** hash HMAC-SHA512 tính trước bằng công cụ ngoài mã triển khai (OpenSSL) trên chuỗi chuẩn hóa viết tay, đối chiếu thêm với cách chuẩn hóa của Seminar; lưu thành hằng số | Mã triển khai cho đúng hằng số; không test nào tự tính kỳ vọng bằng hàm đang kiểm |
| T-U10 | Tham số trùng tên; `vnp_SecureHash` khác 128 hex | Từ chối trước khi đọc dữ liệu nghiệp vụ |
| T-U11 | `vnp_PayDate`: đúng, sai định dạng, ngày không tồn tại, ngoài cửa sổ | Chỉ giá trị hợp lệ thành `paid_at` |
| T-U12 | `vnp_TransactionNo` rỗng, `0`, chữ | Không đủ bằng chứng `PAID` |
| T-D01–06 | `uq_attempts_one_open`, `ck_attempts_paid`, FK kép hoàn tiền, `uq_refunds_attempt_id`, trigger chỉ-thêm, `ck_cod_*`, bảng lưu trữ chỉ đọc | Từ chối đúng tên ràng buộc |

### 12.2. Hợp đồng nội bộ

| ID | Kiểm | Kỳ vọng |
|---|---|---|
| T-C01–05 | S4 lần đầu; < 2 phút; < 5.000; `PENDING` còn hạn; `UNCERTAIN` | `201`; `409 PAYMENT_WINDOW_CLOSED`; `422`; `200` cùng liên kết; `409 PAYMENT_UNDER_RECONCILIATION` |
| T-C06 | (D-54) Cùng khóa sau khi lần thử `FAILED`, `EXPIRED`, `PAID` | Cùng `attempt_id`, trạng thái hiện tại, không liên kết, **0** lần thử mới (AC-PAY-15) |
| T-C07 | (D-54) Mất phản hồi sau commit: gửi lại cùng khóa; bấm lại bằng khóa mới | Cùng lần thử ở cả hai |
| T-C08 | (D-54) Hai yêu cầu song song cùng khóa; hai yêu cầu song song khác khóa | Một lần thử; hai ánh xạ ở trường hợp sau |
| T-C09 | (D-54) Cùng khóa khác nội dung; khóa mới khi đã có lần thử `PAID`; cùng khóa trên đơn khác | `409 IDEMPOTENCY_CONFLICT`; `409 PAYMENT_ALREADY_RECEIVED`; độc lập theo đơn |
| T-C10–15 | `ATTEMPT_PAID`: được tính, gửi lại 3 lần, đơn đã hủy, lần thứ hai, sai số tiền, khoảng trống `aggregate_seq` | AC-PAY-04/06, BR-PAY-13, D-60 |
| T-C16 | `ATTEMPT_UNCERTAIN` | Không `CREATE_SHIPMENT`; đóng gói `409 NOT_PAID` |
| T-C17 | S5 `has_paid = true`, `paid_attempt_id = null` | Order không xác nhận; từ T0+35 `PAYMENT_UNCONFIRMED` (AC-RCN-06c) |
| T-C18 | S5 trả `[]` (đơn mới) / S5 trả `503` / S5 timeout / đơn `MIGRATION` với `[]` | `PAYMENT_EXPIRED` / không có thông tin / không có thông tin / `PAYMENT_UNCONFIRMED` |
| T-C19 | Snapshot: trạng thái lần thử đổi giữa lúc áp QueryDR và lúc đọc | Phản hồi nhất quán nội bộ (`has_paid`, `paid_attempt_id`, `open_count` khớp `attempts`) |
| T-C20–23 | `REQUEST_REFUND` lần đầu, lặp, chưa `PAID`, số tiền | Một bản ghi; `409 ATTEMPT_NOT_PAID`; số tiền = lần thử |
| T-C24–27 | COD tạo, tạo lặp, hủy trước tạo, tạo sau dấu đã hủy | AC-COD-03 |
| T-C30 | `PAYMENT_CONFIRMED`, `REFUND_REQUESTED` trùng `event_key` | Một thư mỗi loại; nội dung hoàn tiền là "đã ghi nhận yêu cầu (mô phỏng)" (AC-NTF-09) |

### 12.3. Tích hợp qua Gateway

| ID | Kiểm | Kỳ vọng |
|---|---|---|
| T-I01–04 | IPN sai chữ ký / `txn_ref` lạ / sai merchant / sai số tiền | `97` / `01` / `99` theo chính sách BookStore3P, không đổi / `04`; có nhật ký |
| T-I05/06 | IPN thành công; lặp 10 lần | `00` rồi `02` × 9; đơn `CONFIRMED/PAID` sau outbox; đúng một `CREATE_SHIPMENT` + `PAYMENT_CONFIRMED` |
| T-I07–09 | Thành công sau `FAILED`/`EXPIRED`; thất bại sau `PAID` | `LATE_SUCCESS` (AC-PAY-07/08); `CONFLICT` |
| T-I10/11 | Return thành công khi IPN chưa tới; Return bị sửa hoặc có tham số trùng | `PENDING`, "đang xác nhận" (AC-PAY-01); `400 INVALID_SIGNATURE` |
| T-I12 | Hỏi trạng thái hai lần trong 30 s | Tối đa một QueryDR |
| T-I13–15 | Thanh toán lại: bấm hai lần khi `PENDING`; sau `FAILED`; sau T0+28 | AC-PAY-09; `409 PAYMENT_WINDOW_CLOSED` |
| T-I16 | IPN thất bại | Lần thử `FAILED`, đơn giữ `PENDING_PAYMENT` |
| T-I17 | Hết hạn, lần thử `EXPIRED` | `PAYMENT_EXPIRED`, kho và voucher trả (AC-RCN-02, AC-VOU-02) |
| T-I18 | Hết hạn với `UNCERTAIN`; sau đó QueryDR `PAID` và IPN lặp | `PAYMENT_UNCONFIRMED`; đúng một yêu cầu hoàn `LATE_PAYMENT`; kho không giữ lại (AC-RCN-03) |
| T-I19/20 | `PAID` trong ân hạn; khách bỏ dở | `CONFIRMED`; kho trả trong T0+35 … T0+36 (AC-RCN-04) |
| T-I21–24 | QueryDR `99` sau hạn; `91` trước/sau hạn; chữ ký phản hồi sai; cờ trusted tắt | `UNCERTAIN` (AC-RCN-01); `PENDING` rồi `EXPIRED`; không đổi; không đổi |
| T-I25–28 | Admin: hàng đợi, đối soát ngay, chốt thủ công trước 7 ngày hoặc thiếu bằng chứng, xác nhận cờ | `409 NOT_RESOLVABLE`, `422`, có người và thời điểm |
| T-I29 | Tổng 4.000 đ chọn VNPay | `422` (AC-CHK-04) |
| T-I30 | Hai lần thử nhận `00/00` cùng `vnp_TransactionNo` | AC-PAY-14 |
| T-I31 | IPN có chữ ký đúng nhưng dữ liệu không hợp lệ (5 biến thể) | AC-PAY-13 |
| T-I32 | QueryDR khởi động khi lần thử `PENDING`, IPN `PAID` tới trước khi QueryDR trả `01` | Lần thử vẫn `PAID` (P12) |

### 12.4. Đồng thời

| ID | Kiểm | Kỳ vọng |
|---|---|---|
| T-X01 | Worker T0+35 ∥ `ATTEMPT_PAID`; ∥ S5 thấy `PAID` | Không vừa hủy vừa xác nhận (AC-PAY-11, AC-RCN-06d) |
| T-X02 | 10 IPN thành công song song cho một lần thử | Một `PAID`, một sự kiện |
| T-X03 | Hai S4 song song cho một đơn | Một lần thử |
| T-X04 | S4 ∥ hủy đơn | `409 ORDER_NOT_PAYABLE` hoặc liên kết; tiền đến sau → khoản dư hoàn một lần |
| T-X05 | Hai lần thử cùng `PAID` | AC-PAY-04 |
| T-X06 | IPN ∥ QueryDR worker | Một chuyển trạng thái, không lùi |
| T-X07 | Hai worker + trang kết quả cùng kích hoạt QueryDR | ≤ 1 lời gọi VNPay (AC-RCN-07) |
| T-X08 | Hai IPN song song cho hai lần thử, cùng `vnp_TransactionNo` | Đúng một `PAID` (khóa advisory theo mã) |

### 12.5. Phục hồi và replay

| ID | Kiểm | Kỳ vọng |
|---|---|---|
| T-R01 | Dừng Order, IPN thành công, bật Order | AC-PAY-02 |
| T-R02 | Dừng Payment khi đặt đơn / khi bấm thanh toán | Đơn giữ `PENDING_PAYMENT`, bấm lại được / `503 PAYMENT_UNAVAILABLE` |
| T-R03 | Worker outbox Payment chết sau HTTP | Gửi lại sau lease, một tác động |
| T-R04 | Payment ngừng khi hủy đơn đã trả | `REQUEST_REFUND` chờ và chặn sự kiện sau của đơn (D-47 không bỏ qua consumer lỗi); hồi phục thì đúng thứ tự |
| T-R05 | Payment ngừng tại T0+35 | `PAYMENT_UNCONFIRMED`, tiền đến sau → hoàn một lần |
| T-R06 | Bật đích `payment` với backlog `CREATE_COD`/`CANCEL_COD` | Tạo trước hủy, kết quả `CANCELLED` |
| T-R07 | Payment chết sau commit IPN, trước khi trả lời; VNPay gửi lại | Lần sau `02`; đúng một sự kiện |
| T-R08 | Payment chết giữa commit nhận việc QueryDR và lúc áp kết quả | Chu kỳ sau truy vấn lại khi đến hạn; không chuyển trạng thái hai lần |

### 12.6. Bảo mật và frontend

| ID | Kiểm | Kỳ vọng |
|---|---|---|
| T-S01 | Khách A gọi API thanh toán/hoàn tiền/COD của khách B | `404` (AC-PAY-12) |
| T-S02 | `/internal/payment-attempts*`, `/internal/refunds`, `/internal/cod-records*` qua Gateway | `403` |
| T-S03 | Quét log sau luồng VNPay | Không có secret, không có query string IPN trong access log |
| T-S04 | Host PAY/QueryDR khác `sandbox.vnpayment.vn` | Từ chối khởi động |
| T-F01 | Nút "Thanh toán" trên chi tiết đơn `PENDING_PAYMENT` | Gọi `POST /orders/{id}/payments` với khóa mới mỗi lần bấm (REPRO-12) |
| T-F02 | Trang kết quả | Chỉ đọc; "đang xác nhận" khi `PENDING`; không ghi "đã thanh toán" khi chưa có IPN/QueryDR |
| T-F03 | Tab Admin thanh toán | Không gọi API đã xóa; không hiện nút xác nhận COD trước giao |

### 12.7. Migration và hồi quy

| ID | Kiểm | Kỳ vọng |
|---|---|---|
| T-M01–08 | Mục 9 bước 6 | Như mục 9 |
| T-M09 | Downgrade khi có lần thử mới / khi chỉ có dữ liệu backfill | Từ chối / thành công, lưu trữ đổi tên ngược đúng |
| T-G01 | `test_vnpay_invalid_signature_rejected` | Gỡ XFAIL, kỳ vọng giữ nguyên |
| T-G02 | `test_vnpay_ipn_success_creates_shipment_and_is_idempotent` | Tách: phần P6-05 (IPN `00` → `02`, đơn `CONFIRMED/PAID`, đúng một `CREATE_SHIPMENT`) gỡ XFAIL; phần vận đơn `READY_TO_SHIP` giữ `XFAIL(strict)` tới P6-06 |
| T-G03 | `test_vnpay_return_url_success_confirms_order` | Đổi kỳ vọng theo BR-PAY-05: Return chỉ đọc |
| T-G04 | `test_vnpay_failed_callback_cancels_order_and_releases_stock` | Đổi kỳ vọng theo BR-PAY-10: `FAILED`, đơn giữ `PENDING_PAYMENT`, tồn vẫn giữ |
| T-G05 | `test_customer_cannot_cancel_paid_vnpay` | Đổi kỳ vọng theo D-04: hủy `CONFIRMED` đã trả → `200` + đúng một yêu cầu hoàn; thêm `PROCESSING` → `409` |
| T-G06 | `test_cod_delivery_lifecycle_after_shipping` | Giữ `XFAIL(strict)` (P6-06) |
| T-G07 | REPRO-06, REPRO-12 | Như Gate §8 |
| T-G08 | Hồi quy tích lũy **một lượt** trên stack test mới | Ghi đúng PASS/FAIL/SKIP/XFAIL; không gộp số liệu nhiều lượt |

Mỗi lần đổi kỳ vọng có log chạy trước và sau (D-59). Không xóa test, không nới khẳng định tiền và tồn kho.

## 13. Điều kiện nghiệm thu P6-05

**PASS** (development/demo) khi có đủ:

1. Architect đã duyệt bản sửa 2 và D-54 (hoặc phương án thay thế).
2. Toàn bộ việc MUST của Plan P6-05 (gồm mục 9–14) chạy qua Gateway với bộ ký giả lập.
3. `payment_db 0003_contract` đạt trên DB mới, fixture, kiểm downgrade; bản sao legacy dừng có kiểm soát hoặc đạt, có hash trước/sau.
4. AC-PAY-01…04, 06…09, 11…15; AC-RCN-01…04, 06, 07; AC-CHK-04; AC-VOU-02; AC-COD-03; AC-NTF-09; REPRO-06, REPRO-12: PASS có bằng chứng test.
5. Bất biến tiền: không vừa hủy vừa xác nhận; không hai lần được tính; không ghi `PAID` hai lần cho một `vnp_TransactionNo`; mỗi lần thử hoàn tối đa một lần; Return không đổi dữ liệu; dữ liệu không hợp lệ không thành `PAID`/`FAILED`; `UNCERTAIN` không tạo vận đơn; lần thử đã hoàn không xác nhận đơn.
6. Hồi quy tích lũy một lượt: 0 FAIL, 0 SKIP ngầm; XFAIL còn lại đúng mục 12.7.
7. Human operator chạy V-00, V-01 (PAY/Return), V-02, V-03, V-05, V-06, V-08, V-09, V-11 bằng credentials hiện có; **O-06 đóng** bằng V-05; AC-RCN-05 PASS.
8. Không có secret trong repository hay log; không đụng các volume được bảo vệ.

**CONDITIONAL PASS:** đạt 1–6 và 8 nhưng thiếu 7 (credentials không dùng được, Return localhost bị từ chối, hoặc V-05 chưa đạt). Khi đó V-xx, AC-RCN-05 **NOT VERIFIED**, `VNPAY_QUERYDR_TRUSTED=false` trên demo và phải ghi giới hạn "lần thử không có IPN sẽ thành `UNCERTAIN`". Cũng là CONDITIONAL PASS nếu bản sao legacy chỉ PARTIAL.

**Không đạt:** vi phạm bất kỳ bất biến ở điểm 5, FAIL chưa giải thích, lộ secret, hoặc nới kỳ vọng test để tạo PASS.

## 14. Hạng mục chuyển tiếp

| Phase | Hạng mục |
|---|---|
| P6-06 | Consumer `CREATE_SHIPMENT`/`CANCEL_SHIPMENT`; phần vận đơn của T-G02; `test_cod_delivery_lifecycle_after_shipping`; COD thu khi giao, đối soát, UI (UC25, AC-COD-01/02, REPRO-05); hoàn tất hoàn tiền mô phỏng (UC26), `REFUND_COMPLETED` ở Order và thư; AC-PAY-05, AC-PAY-10, AC-REF-01/02; REPRO-07, REPRO-08; tắt hoãn `shipping` |
| P6-08 | UI Admin đối soát/hoàn tiền/COD đầy đủ; trang kết quả hoàn chỉnh; nhãn "mô phỏng" |
| P6-09 | Chỉ số `UNCERTAIN`, backlog outbox Payment, hoàn tiền chờ |
| P6-10 | URL HTTPS công khai, cấu hình IPN (thống nhất với bài Seminar hoặc merchant riêng); V-01 phần IPN, V-04, V-07, V-10 (E-28); AC-OPS-01; tắt opt-in D-47, FIFO toàn aggregate; AC-MIG-01; AC-NTF-08; thiết bị khác |

## 15. Điểm chờ duyệt trước implementation, lưu theo lịch sử bản sửa 2

**Cần duyệt:**

1. **D-54**: bảng `payment_attempt_requests` (35 bảng nghiệp vụ), mã `PAYMENT_ALREADY_RECEIVED`, trường `replayed`, ngữ nghĩa replay trả trạng thái hiện tại; AC-PAY-15 phụ thuộc quyết định này.
2. **Mã phản hồi IPN `99`** cho tham số trùng, sai merchant, dữ liệu thiếu/không hợp lệ, `vnp_TransactionStatus = 01`. Đây là lựa chọn của dự án, không phải quy định VNPay đã kiểm chứng.
3. Bảy AC bổ sung ở BR 11.1.
4. Thời điểm cho phép human operator chạy V-00 … V-11 và cấu hình credentials vào `.env.demo`.
5. Cho phép diễn tập migration trên bản sao legacy ở bước triển khai.

**Chưa giải quyết (ghi nhận, không chặn duyệt thiết kế):**

| # | Vấn đề | Xử lý |
|---|---|---|
| U-01 | PNG `SEQ-04_ThanhToanLai_DoiSoat_HetHan.png` và PDF kiến trúc chưa xuất lại. Máy không có draw.io CLI; script sinh sơ đồ (`arch/build.py`) không có trong repository. Hai ô chữ đã được nới rộng nhưng chưa kiểm hình | Xuất lại và kiểm mắt bằng draw.io trước khi đóng P6-05 |
| U-02 | `infra/db/target/payment_db.sql`, `expected_schema.json` chưa phản ánh bảng lưu trữ (và bảng ánh xạ nếu duyệt) | Cập nhật cùng revision `0003_contract` ở bước 1, kèm test DB |
| U-03 | `.env.example` vẫn dùng `sandbox.vnpaytest.vn`, chưa có `VNPAY_QUERY_URL` | Sửa ở bước triển khai (B-14). Human operator tự sửa `.env`/`.env.demo` |
| U-04 | Hiệu lực credentials, Return localhost, cấu hình IPN của merchant Seminar | V-00, mục 11.3 |
| U-05 | Thuật toán chữ ký QueryDR (O-06), phạm vi `94` | V-05, V-11 |
| U-06 | IPN thật có thể thiếu `vnp_PayDate`; giả định `vnp_TransactionNo = 0` không phải giao dịch thành công; khả năng Return/IPN mang `vnp_SecureHashType=SHA256` làm quy tắc 128 hex từ chối | V-00/V-02 qua Return, P6-10 với IPN |
| U-07 | ERD-04 (sơ đồ `payment_db`) chưa vẽ bảng lưu trữ và bảng ánh xạ | Cập nhật khi D-54 được chốt |
| U-08 | Số liệu tổng (34 bảng, 104 AC) ở Gate mục 1/6 là số liệu lịch sử | Giữ nguyên; số mới ghi ở Gate §0.2 |

**Stop gate theo ủy quyền cuối:** dừng sau implementation và automated verification để Architect review. Human operator chạy VNPay Sandbox sau khi được phép.

## Phụ lục A. Đối chiếu tài liệu VNPay chính thức (đọc ngày 01/12/2026)

Nguồn (HTTP 200): `https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html` (phần đầu khoảng 40 000 ký tự đọc nguyên văn, phần sau chỉ có tóm tắt), `https://sandbox.vnpayment.vn/apis/docs/truy-van-hoan-tien/querydr&refund.html` (toàn trang), `https://sandbox.vnpayment.vn/apis/docs/chuyen-doi-thuat-toan/changeTypeHash.html` (phần đầu nguyên văn), `https://sandbox.vnpayment.vn/apis/docs/bang-ma-loi/` (toàn trang).

| Hạng mục | Tài liệu nói | So với thiết kế | Trạng thái |
|---|---|---|---|
| URL PAY | `https://sandbox.vnpayment.vn/paymentv2/vpcpay.html`, GET | Khớp ARCH 7.1; env cục bộ sai host | Sửa ở triển khai |
| `vnp_TmnCode` | Alphanumeric[8] | — | — |
| `vnp_Amount` | Numeric[1,12], nhân 100 | Khớp | — |
| `vnp_CreateDate`, `vnp_ExpireDate` | `yyyyMMddHHmmss`, GMT+7 | Khớp | — |
| `vnp_TxnRef` | Alphanumeric[1,100], không trùng trong ngày | `BS3P` + 32 hex, UNIQUE toàn hệ thống | D-58 |
| `vnp_OrderInfo` | Không dấu, không ký tự đặc biệt | Chỉ giữ `[A-Za-z0-9 ]` | NOT VERIFIED với VNPay |
| Chữ ký 2.1.0 | Sắp xếp khóa, URL-encode, nối `&`, HMAC-SHA512, không gửi `vnp_SecureHashType`. Trang tham số ghi hỗ trợ SHA256 và HMACSHA512 | Khớp. Quy tắc giá trị rỗng: Java bỏ, PHP không kiểm, không có quy tắc thành văn | NOT VERIFIED (V-02) |
| IPN | GET, **cần SSL**; `vnp_BankTranNo`, `vnp_CardType`, `vnp_PayDate` tùy chọn; trang đổi thuật toán liệt kê thêm `vnp_SecureHashType` | IPN thuộc P6-10; giả định `vnp_PayDate` là U-06 | — |
| Phản hồi IPN | `00`, `01`, `02`, `04`, `97`, `99`; `00`/`02` dừng, còn lại gọi lại tối đa 10 lần cách 5 phút | Khớp BR-PAY-06. Không có mã cho tham số trùng/sai merchant/dữ liệu thiếu | `99` theo chính sách BookStore3P |
| Thứ tự kiểm IPN (mã mẫu) | Chữ ký → đơn → số tiền → trạng thái | Khớp, thêm bước tham số trùng và merchant | — |
| Điều kiện thành công trong mã mẫu | Trang PAY dùng OR, trang đổi thuật toán dùng AND | BR-PAY-07 dùng AND và `UNCERTAIN` | Tài liệu tự mâu thuẫn |
| `vnp_ResponseCode` | 00, 07, 09, 10, 11, 12, 13, 24, 51, 65, 75, 79, 99 | Danh sách mã thất bại đã định nghĩa ở BR-PAY-07 | — |
| `vnp_TransactionStatus` | 00, 01, 02, 04, 05, 06, 07, 09 | Khớp BR-PAY-07, BR-RCN-03 | — |
| Return URL | Bản tóm tắt: chỉ kiểm chữ ký và hiển thị | Khớp BR-PAY-05 | Chưa đọc nguyên văn |
| QueryDR | POST JSON; `vnp_RequestId` [1,32] không trùng trong ngày; `vnp_TransactionDate` = `vnp_CreateDate` của PAY | Khớp | — |
| Chuỗi ký QueryDR | Yêu cầu và phản hồi nối bằng `\|` theo thứ tự đã công bố; thuật toán chỉ ghi `hashWithSecureType` | Khớp thứ tự | **O-06 NOT VERIFIED** |
| Mã QueryDR | 00, 02, 03, 91, 94 (trùng trong giới hạn, bảng mã lỗi ghi 5 phút), 97, 99 | `94` = không có kết quả | V-11 |
| Refund API | Có | Ngoài phạm vi; hoàn tiền mô phỏng | — |
| Thẻ test | Không có trên trang PAY | Seminar trỏ `https://sandbox.vnpayment.vn/apis/vnpay-demo/` | Chưa đọc |
