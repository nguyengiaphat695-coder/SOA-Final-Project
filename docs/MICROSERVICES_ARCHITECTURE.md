# BookStore3P — Kiến trúc Microservices (Phase 05)

> **Trạng thái:** Phase 05 — **PASS ở mức thiết kế** (Architect, 01/12/2026). **Ngày:** 01/12/2026. Cập nhật theo [`DESIGN_REVIEW_GATE.md`](DESIGN_REVIEW_GATE.md) (D-40 … D-46). **Software Architect phê duyệt ngày 01/12/2026 — thiết kế đóng băng.**
> **Nguồn:** [`BUSINESS_RULES.md`](BUSINESS_RULES.md), [`USE_CASE_SPECIFICATION.md`](USE_CASE_SPECIFICATION.md), [`ERD_SPECIFICATION.md`](ERD_SPECIFICATION.md), [`BUSINESS_DOMAIN_AUDIT.md`](BUSINESS_DOMAIN_AUDIT.md), mã nguồn và cấu hình baseline `dc88e72` (`docker-compose.yml`, `infra/nginx/nginx.conf`, `infra/prometheus/prometheus.yml`, `infra/grafana/…`, `infra/postgres/init-databases.sh`), sơ đồ kiến trúc baseline `docs/diagrams/02. Kien Truc Microservices.drawio.png`, tài liệu VNPay chính thức (đọc lại ngày 01/12/2026).
> **Sơ đồ:** [`docs/diagrams/architecture/`](diagrams/architecture/) — draw.io 10 trang, 10 PNG (nhúng dữ liệu draw.io), 1 PDF A3. **API:** [`API_SPECIFICATION.md`](API_SPECIFICATION.md).
> Tài liệu **chỉ thiết kế**: không sửa mã nguồn, không chạy migration, không triển khai. Mọi tích hợp ngoài chưa được gọi thật ghi rõ **NOT VERIFIED**.

## 1. Cách đọc

| Ký hiệu | Ý nghĩa |
|---|---|
| **[HT]** / **[MT]** | Hiện trạng baseline `dc88e72` / kiến trúc mục tiêu |
| **Thật** | Tích hợp với hệ thống thật (Gmail SMTP, ngrok) |
| **Sandbox** | Môi trường thử của nhà cung cấp (VNPay Sandbox) — tiền không thật |
| **Mô phỏng** | Không có hệ thống ngoài đứng sau: hãng vận chuyển (Admin nhập hành trình), hoàn tiền (Admin ghi nhận) |
| **NOT VERIFIED** | Chưa gọi thử với hệ thống thật/Sandbox; không dùng kết quả giả làm bằng chứng |
| HTTP đồng bộ | Lời gọi REST chờ phản hồi trong cùng request |
| Outbox → HTTP | Bản ghi `outbox_events` ghi cùng transaction nghiệp vụ; **worker** của service gọi gửi bằng HTTP sau khi commit. **Không** phải message broker |

---

## 2. Hiện trạng và mục tiêu

| Thành phần | [HT] `dc88e72` | [MT] | Thay đổi chính |
|---|---|---|---|
| Service | 5 FastAPI (auth, catalog, order, shipping, payment) | **6** — thêm Notification | Thư được lưu và gửi bởi service riêng (BR-NTF) |
| Database | 5 logical database, 5 role, một PostgreSQL 16 | **6** database, 6 role | Thêm `notification_db`; schema mục tiêu theo ERD, đổi bằng Alembic |
| Gateway | Nginx: web tĩnh, `/api/v1/*` → service, chặn `/internal`, `/docs/*` | Giữ; thêm `X-Request-ID`, giới hạn tần suất các API xác thực, CORS theo URL công khai | Không đổi vai trò |
| Giao tiếp nội bộ | HTTP đồng bộ `/internal/*` + token nội bộ; không có outbox | HTTP đồng bộ **chỉ** khi cần câu trả lời ngay; **transactional outbox** cho mọi lệnh sau commit | Hết lỗi `REPRO-08/09/11` (lệnh mất khi service ngừng) |
| Checkout | Order gọi tuần tự, lỗi giữa chừng để lại kho bị giữ | Saga có bù trừ, mã đơn mới mỗi lần chạy, worker phục hồi | BR-CHK, BR-INV-17 |
| VNPay | Tạo URL; Return URL đổi trạng thái; domain sandbox sai | Return chỉ đọc; IPN là căn cứ; QueryDR đối soát; thanh toán lại | BR-PAY, BR-RCN |
| Email | Không có | Gmail SMTP (thật), Mailpit (test) | O-04 chuẩn bị ở tích hợp |
| Giám sát | Prometheus + Grafana kỹ thuật (6 target) | Thêm chỉ số nghiệp vụ, `/ready`, log có `request_id` | BR-RPT-08 |
| Truy cập công khai | Chưa có | ngrok HTTPS → Gateway (profile `public`) | Bắt buộc cho IPN VNPay |

---

## 3. Phân rã service

| Service | Loại | Container | Trách nhiệm | Dữ liệu sở hữu | API cung cấp (số endpoint) | Phụ thuộc | Worker | Use Case | So với [HT] |
|---|---|---|---|---|---|---|---|---|---|
| **Auth & User Service** | Hỗ trợ | `auth-service` :8001 | Tài khoản, xác minh email, đăng nhập, phiên làm mới, đặt/đổi mật khẩu, hồ sơ, sổ địa chỉ; phát sự kiện thư tài khoản | `auth_db`: `users`, `addresses`, `account_tokens`, `refresh_sessions`, `login_attempts`, `outbox_events` | 6 public, 10 customer, 1 internal | Notification (A1) | Bộ chuyển phát outbox (sự kiện thư → Notification); Dọn phiên/lượt đăng nhập hết hạn | UC01–UC06 | Có (sửa) |
| **Catalog & Inventory Service** | Cốt lõi | `catalog-service` :8002 | Danh mục sách, tác giả, thể loại, NXB, tìm kiếm; tồn kho, phiếu giữ kho, sổ biến động; đánh giá và kiểm duyệt | `catalog_db`: `categories`, `publishers`, `authors`, `books`, `book_authors`, `reviews`, `review_moderations`, `inventory_logs`, `stock_reservations`, `stock_reservation_items` | 6 public, 3 customer, 16 admin, 6 internal | Order (S6) | — | UC07, UC15, UC17–UC20 | Có (sửa) |
| **Cart & Order Service** | Cốt lõi | `order-service` :8003 | Giỏ hàng, voucher, checkout (điều phối Saga), vòng đời đơn, lịch sử trạng thái, hủy, hàng hoàn; quyết định lần thanh toán được tính; phát thư đơn hàng | `order_db`: `carts`, `cart_items`, `orders`, `order_items`, `order_status_history`, `vouchers`, `voucher_redemptions`, `order_refund_requests`, `idempotency_keys`, `outbox_events` | 11 customer, 9 admin, 4 internal | Auth (S9), Catalog (A2), Catalog (S1), Catalog (S2), Notification (A5), Payment (A4), Payment (S4), Payment (S5), Shipping (A3), Shipping (S3) | Bộ chuyển phát outbox (→ Catalog, Payment, Shipping, Notification); Phục hồi đơn CREATING quá 2 phút (REC-01); Hết hạn thanh toán T0+30/35 (UC30) | UC09–UC14, UC16, UC21, UC23, UC27, UC30 | Có (sửa) |
| **Payment Service** | Cốt lõi | `payment-service` :8005 | Lần thử VNPay (PAY, Return, IPN, QueryDR), đối soát, COD, hoàn tiền mô phỏng, nhật ký thanh toán | `payment_db`: `payment_attempts`, `cod_records`, `refunds`, `payment_logs`, `outbox_events` | 1 public, 2 customer, 9 admin, 1 callback, 6 internal | Order (A6), VNPay Sandbox (X1), VNPay Sandbox (X3) | Bộ chuyển phát outbox (→ Order); Truy vấn lần thử quá hạn / UNCERTAIN (REC-07/08) | UC12, UC24–UC26, UC31 | Có (sửa) |
| **Shipping Service** | Cốt lõi | `shipping-service` :8004 | Báo phí vận chuyển, vận đơn, hành trình, giao thất bại/giao lại/chuyển hoàn, tra cứu công khai | `shipping_db`: `shipments`, `tracking_events` | 2 public, 1 customer, 3 admin, 4 internal | Order (S7), Order (S8) | — | UC08, UC22 (phí trong UC10) | Có (sửa) |
| **Notification Service** | Hỗ trợ | `notification-service` :8006 | Nhận yêu cầu thư (idempotent theo event_key), lưu trước khi gửi, gửi qua SMTP, thử lại, hủy thư chứa token, Admin gửi lại thư lỗi | `notification_db`: `notifications` | 2 admin, 2 internal | Gmail SMTP (X4) | Worker gửi thư (thử lại 1/5/15/30/60 phút) | UC29 (+ thư của UC01, UC02, UC04, UC10, UC12, UC14, UC22, UC26) | Mới |

Danh sách endpoint đầy đủ: [`API_SPECIFICATION.md`](API_SPECIFICATION.md). Mã phụ thuộc (S…, A…, X…) tham chiếu ma trận giao tiếp mục 5.

### 3.1. Nguyên tắc phân rã và lý do không tách thêm

**Phân rã theo năng lực nghiệp vụ (business capability)** và **quyền sở hữu dữ liệu**: mỗi service sở hữu trọn vẹn dữ liệu và quy tắc của một năng lực, không service nào đọc database của service khác.

| Tiêu chí | Cách đáp ứng |
|---|---|
| **Cohesion** | Dữ liệu thay đổi cùng nhau ở cùng service: giữ kho đi cùng tồn kho (Catalog); voucher đi cùng đơn vì phải nguyên tử với việc tạo đơn (Order); lần thử, COD, hoàn tiền cùng sổ tiền (Payment) |
| **Loose coupling** | Liên kết bằng mã (UUID), API `/internal/*` hẹp, sự kiện outbox; không FK xuyên database; ảnh chụp dữ liệu trên đơn để không phải gọi lại |
| **Autonomy** | Service vẫn nhận yêu cầu của mình khi service khác ngừng: Catalog bán/tìm sách khi Payment ngừng; Payment trả IPN `00` khi Order ngừng; Notification ngừng không làm hỏng đăng ký/đặt hàng |
| **Triển khai độc lập** | Mỗi service một image, một container, một lịch sử Alembic, một database; hợp đồng `/internal/*` có phiên bản trong đường dẫn khi cần đổi không tương thích |

| Phương án tách thêm | Quyết định | Lý do |
|---|---|---|
| Inventory tách khỏi Catalog | **Không** | Giữ kho cần khóa dòng sách và tồn trong **một** transaction; tách ra biến mỗi lần giữ kho thành giao dịch phân tán |
| Voucher service riêng | **Không** | Lượt dùng phải ghi cùng transaction tạo đơn (BR-VOU-09); tách ra cần Saga riêng cho từng đơn |
| Review service riêng | **Không** | Đánh giá gắn với sách (điểm trung bình cập nhật cùng transaction, BR-REV-08); quyền viết hỏi Order đồng bộ (O-13) |
| Search service / Elasticsearch | **Không** | Vài trăm sách; `search_text` + chỉ mục đủ (D-05) |
| Reporting service | **Không** | Dashboard ghép API tóm tắt của từng service (BR-RPT-01/07) |
| Message broker (Kafka, RabbitMQ), Redis, Kubernetes | **Không** | Outbox + HTTP đủ bảo đảm "ít nhất một lần" và thứ tự theo đối tượng ở quy mô đồ án (C-03); thêm hạ tầng tăng điểm lỗi và chi phí vận hành |
| BFF riêng cho Admin | **Không** | Giao diện Admin gọi API `/api/v1/admin/*` của từng service qua Gateway |

---

## 4. Thành phần kiến trúc

| Thành phần | Vai trò | Ghi chú |
|---|---|---|
| Web frontend | HTML/JS tĩnh cho Khách và Admin, do Nginx phục vụ | Access token giữ trong bộ nhớ trang; refresh token trong cookie `HttpOnly; Secure; SameSite=Strict; Path=/api/v1/auth` |
| Nginx API Gateway | Điểm vào duy nhất từ trình duyệt và VNPay: web tĩnh, định tuyến `/api/v1/*`, chặn `/internal/*`, gắn `X-Request-ID`, giới hạn tần suất `/api/v1/auth/*`, `stub_status` ở cổng 8081 nội bộ | Không kiểm JWT (mỗi service tự kiểm, BR-AUTH-13); không chứa logic nghiệp vụ |
| 6 FastAPI service | Mục 3 | Mỗi service: `/health` (sống), `/ready` (kết nối database), `/metrics`, worker nền trong cùng tiến trình |
| PostgreSQL 16 | Một instance, 6 logical database, 6 role owner, `REVOKE ALL FROM PUBLIC` | Cổng 5432 **không** mở ra host |
| Docker Compose | Định nghĩa toàn bộ hệ thống trên một máy | Profile `test`, `public` (mục 10) |
| Prometheus, nginx-exporter, Grafana | Thu thập và hiển thị chỉ số | Chỉ mở `127.0.0.1` |
| ngrok | URL HTTPS công khai tới Gateway | **Thật** (công cụ); bắt buộc để VNPay gọi IPN |
| VNPay Sandbox | Cổng thanh toán thử | **PASS thực tế** cho PAY, IPN, Return và ca hủy. QueryDR **BLOCKED** (O-06) |
| Gmail SMTP | Gửi thư thật | **PASS thực tế** cho xác thực qua HTTPS và thư xác nhận thanh toán trong buổi merchant2 |
| Mailpit | SMTP giả lập để test tự động | **Chỉ** profile `test`; không dùng làm bằng chứng nghiệm thu (C-09) |

### 4.1. Đường đi thực tế của VNPay

1. Khách bấm "Đặt hàng"/"Thanh toán" → trình duyệt → **ngrok** → Gateway → Order → (gọi nội bộ) Payment ký URL PAY với `vnp_ReturnUrl = {PUBLIC_BASE_URL}/payment-result.html`.
2. Trình duyệt **chuyển hướng** tới PAY Sandbox mà Payment tạo theo `VNPAY_PAYMENT_URL` (một trong hai URL ở §7.1).
3. **IPN:** máy chủ VNPay gọi `GET {PUBLIC_BASE_URL}/api/v1/payments/vnpay/ipn?…` → ngrok → Gateway → Payment. Đây là căn cứ cập nhật duy nhất (cùng QueryDR). `IPN URL` được khai báo với VNPay khi đăng ký Sandbox; `PUBLIC_BASE_URL` phải là URL ngrok hiện hành.
4. **Return URL:** VNPay chuyển hướng trình duyệt về `{PUBLIC_BASE_URL}/payment-result.html?vnp_…` (file tĩnh qua ngrok → Gateway); trang gọi `GET /api/v1/payments/vnpay/return?vnp_…` để Payment **kiểm chữ ký và đọc** trạng thái — không cập nhật.
5. **QueryDR:** Payment gọi thẳng `https://sandbox.vnpayment.vn/merchant_webapi/api/transaction` (ra Internet, không qua Gateway).

URL ngrok miễn phí đổi sau mỗi lần khởi động → cập nhật `PUBLIC_BASE_URL` và khai báo lại IPN URL với VNPay trước mỗi buổi demo (hoặc dùng tên miền ngrok cố định).

### 4.2. Định tuyến Gateway mục tiêu

| Đường dẫn công khai | Service | Ghi chú |
|---|---|---|
| `/`, `/*.html`, `/assets/*` | Web tĩnh | — |
| `/api/v1/auth/*`, `/api/v1/users/*` | Auth | Giới hạn tần suất `/api/v1/auth/*` |
| `/api/v1/books*`, `/api/v1/categories`, `/api/v1/publishers`, `/api/v1/reviews/*`, `/api/v1/admin/{books,categories,publishers,authors,inventory,reviews,catalog}*` | Catalog | — |
| `/api/v1/cart*`, `/api/v1/checkout/*`, `/api/v1/orders*`, `/api/v1/admin/{orders,vouchers}*` | Order | Chuyển tiếp `Idempotency-Key` |
| `/api/v1/payments/*`, `/api/v1/admin/{payments,cod-records,refunds}*` | Payment | IPN công khai, bảo vệ bằng chữ ký |
| `/api/v1/shipping/*`, `/api/v1/tracking/*`, `/api/v1/shipments/*`, `/api/v1/admin/shipments*` | Shipping | Giới hạn tần suất tra cứu |
| `/api/v1/admin/notifications*` | Notification | — |
| `/internal/*` | **Chặn 403** | Chỉ gọi trong mạng `bookstore_net` |
| *Quy ước ký hiệu* | — | `…/*` = mọi đường dẫn **bên dưới** tiền tố; `…*` = tiền tố kể cả chính nó (ví dụ `/api/v1/admin/books*` khớp `/api/v1/admin/books` và `/api/v1/admin/books/{id}`); Nginx dùng `location ^~` theo tiền tố dài nhất |
| `/docs/*`, `/openapi/*` | Service tương ứng | Tắt ở profile `public` (không công khai tài liệu API qua ngrok) |

---

## 5. Giao tiếp liên service

### 5.1. Nguyên tắc chọn kiểu giao tiếp

| Dùng **HTTP đồng bộ** khi | Dùng **outbox → HTTP** khi |
|---|---|
| Người dùng phải nhận kết quả ngay và bên gọi không thể tiếp tục khi thiếu câu trả lời: giữ kho, phí vận chuyển, tạo liên kết thanh toán, quyền đánh giá, bàn giao | Lệnh phải xảy ra **sau** khi bên gọi đã commit và **không được mất** khi bên nhận ngừng: trả/tiêu thụ kho, tạo vận đơn/COD, hoàn tiền, thư, sự kiện thanh toán |

**Quy tắc chung:** timeout ngắn và cố định; chỉ thử lại thao tác **idempotent**; không giữ transaction/khóa database khi gọi mạng; mọi lời gọi mang `X-Request-ID`, `X-Service-Name`, `X-Internal-Token`; lỗi phụ thuộc trả `503`/`504` có mã lỗi rõ, không treo (NFR-REL-03).

### 5.2. Phụ thuộc vòng và chuỗi gọi

Đồ thị gọi **đồng bộ**: Order → Auth (S9), Order → Catalog, Order → Shipping, Order → Payment, Catalog → Order (S6), Shipping → Order (S7, S8). Có hai cặp hai chiều (Order ↔ Catalog, Order ↔ Shipping) ở **mức service**, nhưng **không có chuỗi quay vòng trong một request**:

| Lời gọi | Bên nhận có gọi đồng bộ ngược lại trong cùng request? |
|---|---|
| S9 hồ sơ checkout (Order → Auth) | Không: Auth chỉ đọc auth_db |
| S2 giữ kho (Order → Catalog) | Không: Catalog chỉ dùng catalog_db |
| S3 phí (Order → Shipping) | Không: tính từ cấu hình |
| S4/S5 lần thử, đối soát (Order → Payment) | Không: Payment gọi VNPay, không gọi Order (kết quả về Order qua outbox A6) |
| S6 quyền đánh giá (Catalog → Order) | Không: Order chỉ đọc order_db |
| S7/S8 bàn giao, giao hàng (Shipping → Order) | Không: Order ghi outbox, không gọi Shipping đồng bộ |

Độ sâu chuỗi đồng bộ tối đa là **1** (trình duyệt → service A → service B). Không có tài nguyên được giữ qua lời gọi mạng (mọi bước Saga commit trước khi gọi), nên không có deadlock phân tán. Lỗi dây chuyền bị chặn bởi timeout ngắn và việc chuyển các lệnh sau commit sang outbox.

### 5.3. Ngân sách thời gian Saga checkout

| Bước | Lời gọi | Trường hợp xấu nhất |
|---|---|---|
| 0 | S9 hồ sơ checkout (2 s, thử lại 1 lần) — **trước** TX1 | 4 s |
| 2 | S2 giữ kho (3 s × tối đa 3 lần + lùi 0,6 s) | 9,6 s |
| 4 | S3 phí vận chuyển (2 s, thử lại 1 lần) | 4 s |
| 7 | S4 tạo lần thử VNPay (5 s, không thử lại) — **sau** TX2 | 5 s |
| | **Tổng một request** | **≈ 22,6 s** (+ thời gian các transaction ngắn) ≤ mục tiêu 30 s; Gateway `proxy_read_timeout` 35 s |
| | **Thời gian đơn ở `CREATING`** (TX1 → TX2 hoặc TX-F: bước 2 + 4) | ≈ 14 s, nhỏ hơn nhiều ngưỡng 2 phút của worker REC-01 (BR-CHK-10) |

Worker REC-01 chỉ chạm vào đơn đã `CREATING` quá 2 phút, tức là khi tiến trình Saga gần như chắc chắn đã chết; nếu Saga vẫn còn sống (treo bất thường), cập nhật có điều kiện bảo đảm chỉ một bên thắng (mục 6.1).

### 5.4. Ma trận giao tiếp

| ID | Bên gọi | Bên nhận | Mục đích | Endpoint | Kiểu | Công khai/nội bộ | Xác thực | Request → Response | Timeout | Retry | Idempotency | Khi lỗi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 | Order | Catalog | Kiểm giá, trạng thái, tồn khi xem giỏ/thêm giỏ/xem trước | `POST /internal/books/lookup` | HTTP đồng bộ | Nội bộ `/internal/*` | `X-Internal-Token` | book_ids[] → 200 {books[{id, title, isbn13, sale_price, is_active, available, cover_url, authors}]} | 2 s | 1 lần (chỉ đọc) | — | Giỏ hiển thị dòng "không lấy được giá", chặn checkout; `503` khi thêm giỏ |
| S2 | Order | Catalog | Giữ kho bước 2 Saga | `POST /internal/reservations` | HTTP đồng bộ | Nội bộ `/internal/*` | `X-Internal-Token` | order_id, items[{book_id, quantity}] → 201 {items[{book_id, quantity, unit_price}]} \| 200 (đã giữ, cùng nội dung) | 3 s | 2 lần, lùi 200/400 ms, **cùng** order_id | order_id + hash nội dung | Hết lượt: **một transaction** (TX-F) ghi đơn FAILED, idempotency FAILED, gỡ khóa giỏ, outbox trả giữ kho theo order_id (A2); `503`. Không gọi trả kho đồng bộ |
| S3 | Order | Shipping | Phí vận chuyển bước 4 Saga | `POST /internal/shipping-quotes` | HTTP đồng bộ | Nội bộ `/internal/*` | `X-Internal-Token` | province, item_count, subtotal_after_discount → 200 {zone, fee, eta_days} | 2 s | 1 lần (chỉ đọc) | — | Bù trừ TX-F như S2, `503` |
| S4 | Order | Payment | Tạo lần thử VNPay sau commit đơn / khi khách bấm Thanh toán | `POST /internal/payment-attempts` | HTTP đồng bộ | Nội bộ `/internal/*` | `X-Internal-Token` | order_id, order_code, user_id, amount, order_deadline_at, client_ip, request_key → 201 {attempt_id, payment_url, expires_at} \| 200 (lần thử cũ) | 5 s | Không tự thử lại trong request (khách bấm lại) | Khóa advisory theo đơn + UNIQUE lần thử mở theo đơn; ánh xạ bền vững (order_id, request_key) → lần thử, cùng khóa luôn trả cùng lần thử (D-54, **APPROVED**) | Đơn vẫn PENDING_PAYMENT, phản hồi không có liên kết (BR-CHK-07); Payment đã commit mà mất phản hồi → lần bấm sau nhận lại đúng lần thử PENDING. Đã có lần thử ghi nhận tiền → `409 PAYMENT_ALREADY_RECEIVED` |
| S5 | Order | Payment | Worker hết hạn: đối soát lần thử chưa chốt (UC31) | `POST /internal/payment-attempts/reconcile` | HTTP đồng bộ | Nội bộ `/internal/*` | `X-Internal-Token` | order_id → 200 {order_id, snapshot_at, querydr, attempts[{attempt_id, txn_ref, status, amount, evidence, paid_at, money_received, countable}], has_paid, paid_attempt_id, open_count} (D-49, API 2.4) | 10 s phía Order; Payment tự giới hạn tổng 8 s, QueryDR ≤ 6 s | Chu kỳ worker kế tiếp (≤ 1 phút) | Chỉ đọc + cập nhật theo kết quả đã xác minh | Trong ân hạn: không đổi đơn. Từ T0+35: không xác nhận được `paid_attempt_id` → hủy `PAYMENT_UNCONFIRMED` (D-56) |
| S6 | Catalog | Order | Quyền viết đánh giá | `GET /internal/orders/review-eligibility` | HTTP đồng bộ | Nội bộ `/internal/*` | `X-Internal-Token` và caller Catalog | user_id, book_id → 200 {eligible, order_id?} theo chủ đơn, sách và trạng thái DELIVERED | 2 s | Không | Chỉ đọc | `503 ORDER_UNAVAILABLE`, không lưu (BR-REV-11) |
| S7 | Shipping | Order | Bàn giao: Order chấp nhận chuyển SHIPPING | `POST /internal/orders/{id}/handover` | HTTP đồng bộ | Nội bộ `/internal/*` | `X-Internal-Token` và caller Shipping | shipment_id → 200 {accepted:true} | 3 s | Admin bấm lại | Trạng thái đơn (gửi lại → 200) | Vận đơn giữ READY_TO_SHIP, Admin thử lại. Order đã commit mà mất phản hồi → lần sau 200, Shipping ghi PICKED_UP. Lệch kéo dài thuộc REC-10 |
| S8 | Shipping | Order | Giao thành công / chuyển hoàn | `POST /internal/orders/{id}/shipping-events` | HTTP đồng bộ | Nội bộ `/internal/*` | `X-Internal-Token` và caller Shipping | type, occurred_at → 200 {status, occurred_at} | 3 s | Admin bấm lại | Trạng thái đơn và thời điểm giao do Order lưu | Vận đơn giữ nguyên, Admin thử lại (BR-SHP-11) |
| S9 | Order | Auth | Hồ sơ checkout: tài khoản, email đã xác minh, địa chỉ thuộc khách | `POST /internal/users/{user_id}/checkout-profile` | HTTP đồng bộ | Nội bộ `/internal/*` | `X-Internal-Token` | address_id → 200 {user_id, is_active, email_verified, email, full_name, address{address_id, recipient_name, recipient_phone, province, ward, street_address, legacy_district, address_version}} | 2 s | 1 lần (chỉ đọc) | Chỉ đọc | Chưa tạo gì (trước TX1): `503 AUTH_UNAVAILABLE`, không giữ kho, không cần bù trừ |
| A1 | Auth | Notification | Thư xác minh, đặt lại mật khẩu; hủy thư token cũ | `POST /internal/notifications, /internal/notifications/cancel` | Outbox → HTTP | Nội bộ `/internal/*` | `X-Internal-Token` | event_key, type, recipient_email, recipient_name, template_data, secret_link?, token_expires_at? → 201 \| 200 (trùng event_key) | 5 s | Outbox: lùi dần tới 10 phút, không bỏ | event_id + event_key | Sự kiện chờ; tài khoản không bị ảnh hưởng (BR-NTF-13) |
| A2 | Order | Catalog | Trả giữ kho (bù trừ Saga, hủy, hết hạn) / tiêu thụ / đã giao / nhập lại hàng hoàn | `POST /internal/reservations/{order_id}/…` | Outbox → HTTP | Nội bộ `/internal/*` | `X-Internal-Token` | reason → 200 {status: RELEASED} | 3 s | Outbox; `409 NOT_READY` → thử lại | event_id + order_id + trạng thái phiếu | Giữ kho treo đến khi Catalog sống lại (INV-S-05 "Sau phục hồi") |
| A3 | Order | Shipping | Tạo / hủy vận đơn, ghi RETURNED | `POST /internal/shipments, …/cancel, …/returned` | Outbox → HTTP | Nội bộ `/internal/*` | `X-Internal-Token` | order_id, order_code, user_id, recipient, address, fee, items_count → 201 \| 200 (đã có) \| 200 (dấu đã hủy → bỏ qua) | 3 s | Outbox | event_id + UNIQUE order_id | Đơn đã xác nhận chưa có vận đơn đến khi Shipping sống lại (REC-04) |
| A4 | Order | Payment | Tạo / thu / hủy COD; yêu cầu hoàn tiền | `POST /internal/cod-records…, /internal/refunds` | Outbox → HTTP | Nội bộ `/internal/*` | `X-Internal-Token` | order_id, order_code, user_id, amount → 201 \| 200 \| 200 (dấu đã hủy → bỏ qua) | 3 s | Outbox | event_id + UNIQUE order_id / attempt_id | COD/hoàn tiền chậm, không mất (REC-04) |
| A5 | Order | Notification | 6 loại thư đơn hàng | `POST /internal/notifications` | Outbox → HTTP | Nội bộ `/internal/*` | `X-Internal-Token` | event_key, type, recipient_email, recipient_name, template_data, secret_link?, token_expires_at? → 201 \| 200 (trùng event_key) | 5 s | Outbox | event_id + event_key | Thư chậm, nghiệp vụ không ảnh hưởng |
| A6 | Payment | Order | Lần thử PAID / FAILED / EXPIRED / UNCERTAIN, hoàn tiền hoàn tất | `POST /internal/orders/{id}/payment-events` | Outbox → HTTP | Nội bộ `/internal/*` | `X-Internal-Token` | — | 3 s | Outbox | event_id + aggregate_seq + cập nhật có điều kiện | IPN vẫn trả `00` (Payment đã commit); đơn cập nhật khi Order sống lại (REC-06) |
| X1 | Payment | VNPay Sandbox | Tạo liên kết thanh toán (không gọi mạng: ký URL) | `URL PAY (redirect trình duyệt)` | Không gọi mạng | Ra Internet | HMAC `vnp_SecureHash` | — | — | — | txn_ref mới mỗi lần thử | — |
| X2 | VNPay Sandbox | Payment | IPN qua URL công khai → ngrok → Gateway | `GET /api/v1/payments/vnpay/ipn` | HTTP đồng bộ | Công khai (qua ngrok, Gateway) | Chữ ký HMAC | tham số `vnp_*` → `{RspCode, Message}` | VNPay quyết định | VNPay gọi lại tối đa 10 lần, cách 5 phút khi không nhận 00/02 | txn_ref + trạng thái lần thử | Ghi nhận trong một transaction rồi trả `00` |
| X3 | Payment | VNPay Sandbox | Truy vấn kết quả (querydr) | `POST merchant_webapi/api/transaction` | HTTP đồng bộ | Ra Internet | HMAC `vnp_SecureHash` | — | 6 s khi chạy trong S5; 10 s ở worker REC-07/08 | Theo lịch BR-RCN-01; giới hạn tần suất bằng cập nhật có điều kiện trên dòng lần thử, commit trước khi gọi mạng | vnp_RequestId mới mỗi lần (32 ký tự hex) | Không có kết quả (kể cả `94`) → không đổi trạng thái (UNCERTAIN nếu đã quá hạn). Chỉ đổi trạng thái tiền khi `VNPAY_QUERYDR_TRUSTED` bật và phản hồi qua đủ kiểm tra (D-55) |
| X4 | Notification | Gmail SMTP | Gửi thư SMTP (STARTTLS 587, App Password) | `SMTP` | SMTP | Ra Internet | SMTP AUTH (App Password) | — | 15 s | 1, 5, 15, 30, 60 phút; tối đa 6 lần | Message-ID theo event_key | FAILED sau 6 lần; Admin gửi lại (UC29); không cam kết đúng một lần |

---

## 6. Thiết kế giao dịch phân tán

**Không có ACID xuyên 6 database.** Mỗi bước là một transaction cục bộ trong database của service sở hữu dữ liệu; tính nhất quán liên service đạt được bằng Saga điều phối (Order), bù trừ, transactional outbox, bên nhận idempotent và worker phục hồi. Bất biến liên database thuộc loại **"Sau phục hồi"** (BUSINESS_RULES mục 8).

### 6.1. Ranh giới transaction cục bộ

| Luồng | Transaction | Database | Ghi cùng transaction |
|---|---|---|---|
| Checkout | (không có) | — | S9: đọc hồ sơ checkout từ Auth — chưa ghi gì, lỗi ở đây không cần bù trừ |
| | TX1 | order_db | khóa idempotency, khóa giỏ, đơn `CREATING` kèm ảnh chụp địa chỉ và email từ Auth |
| | TX giữ kho | catalog_db | trừ tồn, phiếu `HELD` + dòng, log `RESERVE` |
| | TX2 (thành công) | order_db | **`WHERE status = 'CREATING'`**: dòng đơn, tổng, lượt voucher, trạng thái đơn, xóa dòng giỏ, gỡ khóa giỏ, idempotency `COMPLETED`, **outbox** |
| | **TX-F** (thất bại bước 2–5, hoặc worker REC-01) | order_db | **`WHERE status = 'CREATING'`**: đơn `FAILED`, idempotency `FAILED`, gỡ khóa giỏ, **outbox** `RELEASE_RESERVATION` theo mã đơn |
| | TX lần thử | payment_db | lần thử `PENDING` |
| IPN / QueryDR | TX | payment_db | trạng thái lần thử (cập nhật có điều kiện), log, **outbox** `ATTEMPT_PAID`/… (khóa theo đơn) |
| Ghi nhận thanh toán | TX | order_db | khóa dòng đơn; lần được tính → `CONFIRMED`, voucher `USED`, **outbox** vận đơn + thư; hoặc khoản dư → dòng `order_refund_requests` + **outbox** yêu cầu hoàn |
| Hoàn tất hoàn tiền | TX | order_db | khóa dòng đơn; `order_refund_requests` → `COMPLETED`; tính lại `payment_status` (BR-PAY-11) |
| Hủy | TX | order_db | `CANCELLED`, lịch sử, voucher, **outbox** trả kho → hủy vận đơn → hủy COD/hoàn tiền → thư |
| Bàn giao | TX | order_db | `SHIPPING`, **outbox** tiêu thụ + thư; sau đó TX shipping_db `PICKED_UP` |
| Hàng hoàn | TX | order_db | kết quả kiểm, `RETURNED`, **outbox** nhập lại → vận đơn → hoàn tiền/hủy COD |

**TX2 và TX-F loại trừ nhau.** Cả hai cùng là cập nhật có điều kiện trên đúng một dòng `orders`; PostgreSQL khóa dòng khi cập nhật nên chỉ một transaction thấy `status = 'CREATING'`:

| Ai thắng | Bên thua thấy | Bên thua làm gì |
|---|---|---|
| TX2 của Saga | Worker REC-01: 0 dòng | Bỏ qua đơn |
| TX-F của Saga (lỗi bước 2–5) | — (không có TX2) | Trả `409`/`503` cho khách |
| TX-F của worker REC-01 | TX2 của Saga: 0 dòng | Không ghi gì thêm, trả `503`; khách gửi lại cùng khóa → Saga mới, mã đơn mới |

Lệnh trả kho luôn là **sự kiện outbox ghi cùng transaction với `FAILED`**, không bao giờ là lời gọi đồng bộ "gọi rồi mới ghi". Vì vậy Catalog ngừng, lời gọi trả kho hết giờ, hay Order chết ngay sau khi ghi `FAILED` đều không làm mất lệnh: worker outbox gửi lại cho đến khi Catalog xác nhận. Nếu chính TX-F không chạy được (Order chết, database lỗi), đơn vẫn `CREATING` và worker REC-01 thực hiện TX-F sau 2 phút. Lệnh giữ kho đến muộn sau lệnh trả bị Catalog từ chối nhờ dấu đã hủy (BR-INV-08).

Sơ đồ tuần tự: SEQ-01 … SEQ-07 (mục 13).

### 6.2. Transactional outbox

**Ghi:** trong transaction nghiệp vụ, service lấy khóa của đối tượng (dòng `orders`/`users` `FOR UPDATE`, hoặc `pg_advisory_xact_lock(hashtext(aggregate_type || aggregate_id))` khi không có dòng gốc, ví dụ Payment theo đơn), đọc `MAX(aggregate_seq)` của đối tượng, ghi sự kiện với `aggregate_seq = MAX + 1`. UNIQUE `(aggregate_type, aggregate_id, aggregate_seq)` phát hiện mọi lỗi cấp số.

**Vì sao không dựa vào `id` (IDENTITY):** giá trị IDENTITY được cấp lúc INSERT; transaction cấp `id` nhỏ hơn có thể commit **sau** transaction cấp `id` lớn hơn, nên `id` không phản ánh thứ tự commit. Số thứ tự cấp **khi đang giữ khóa đối tượng** thì các transaction cùng đối tượng bị tuần tự hóa: transaction sau chỉ đọc được `MAX` sau khi transaction trước commit.

**Gửi (worker của service phát) — nhận việc bằng lease, không giữ khóa khi gọi mạng (BR-OBX-08):**

1. **Nhận việc (transaction ngắn).** Tìm **sự kiện đầu hàng đợi** của từng đối tượng — `aggregate_seq` nhỏ nhất trong các sự kiện `PENDING` — **không lọc trước** theo hạn thử lại hay lease. Chỉ nhận sự kiện đầu nếu nó đã đến hạn (`next_attempt_at ≤ now()`) và không có lease còn hiệu lực. Nếu sự kiện đầu đang bị worker khác nhận hoặc chưa đến hạn, **cả đối tượng bị bỏ qua** ở chu kỳ này — không bao giờ gửi sự kiện thứ hai khi sự kiện thứ nhất chưa xong. Nhận bằng cập nhật có điều kiện rồi commit ngay:
   ```sql
   WITH heads AS (
     SELECT DISTINCT ON (aggregate_type, aggregate_id) id, next_attempt_at, locked_until
     FROM outbox_events WHERE status = 'PENDING'
     ORDER BY aggregate_type, aggregate_id, aggregate_seq)
   UPDATE outbox_events o
   SET claim_token = :token, locked_until = now() + interval '30 seconds', attempts = o.attempts + 1
   FROM (SELECT id FROM heads
         WHERE next_attempt_at <= now() AND (locked_until IS NULL OR locked_until < now())
         ORDER BY next_attempt_at LIMIT 20) h
   WHERE o.id = h.id AND o.status = 'PENDING' AND (o.locked_until IS NULL OR o.locked_until < now())
   RETURNING o.*;
   ```
   Hai worker cùng chọn một sự kiện: worker thứ hai chờ khóa dòng của worker thứ nhất, PostgreSQL đánh giá lại điều kiện `locked_until` và cập nhật 0 dòng. Khóa dòng chỉ tồn tại trong transaction ngắn này. Chỉ mục `ix_outbox_pending_aggregate` (một phần, `WHERE status = 'PENDING'`) phục vụ truy vấn.
2. **Gửi (ngoài transaction).** `POST` tới endpoint nội bộ, timeout 3–5 s (nhỏ hơn lease 30 s), header `X-Event-Id`, `X-Aggregate-Seq`, `X-Request-ID` gốc. Riêng sự kiện thư chứa token của Auth: nếu token đã hết hạn thì **không gửi** mà ghi `SKIPPED` ở bước 3.
3. **Ghi kết quả (transaction ngắn)** — luôn kèm `WHERE id = :id AND claim_token = :token`:
   - `2xx` → `DISPATCHED`, `completed_at`, xóa lease, xóa dữ liệu nhạy cảm khỏi payload (BR-OBX-07);
   - token đã hết hạn → `SKIPPED`, `completed_at`, xóa lease, xóa liên kết khỏi payload;
   - `409 NOT_READY`/`5xx`/timeout → giữ `PENDING`, `next_attempt_at` lùi dần (2 s, 10 s, 1 phút, … tối đa 10 phút), xóa lease, ghi `last_error`; **không bao giờ xóa** sự kiện. `4xx` khác → như trên và báo động lỗi hợp đồng trên Grafana.
   Nếu 0 dòng được cập nhật (lease đã hết và worker khác đã nhận lại), kết quả cũ bị bỏ — không ghi đè kết quả mới.

| Yêu cầu | Cách thiết kế đáp ứng |
|---|---|
| Không giữ khóa database khi gọi mạng | Nhận việc và ghi kết quả là hai transaction ngắn tách rời; HTTP nằm giữa, ngoài transaction |
| Không bỏ qua sự kiện đầu hàng đợi | Sự kiện đầu được xác định trên **mọi** sự kiện `PENDING`; đầu bị khóa hoặc chưa đến hạn → bỏ cả đối tượng, không gửi sự kiện sau |
| Gửi trùng không gây tác động trùng | Bên nhận idempotent theo khóa tự nhiên (bảng dưới); gửi trùng chỉ xảy ra khi lease hết hạn giữa lúc gửi |
| Worker chết không làm kẹt sự kiện | Lease hết hạn sau 30 s → worker khác nhận lại; `attempts` tăng lúc nhận nên vòng lặp chết–nhận lại hiện trên Grafana |
| `aggregate_seq` không bị dùng lại sai | Cấp `MAX + 1` khi giữ khóa đối tượng; sự kiện **không bao giờ bị xóa** trong phạm vi dự án (chỉ xóa nội dung nhạy cảm), nên `MAX` không lùi; UNIQUE `(aggregate_type, aggregate_id, aggregate_seq)` chặn mọi lỗi cấp số |
| Không thêm broker | Chỉ dùng bảng `outbox_events` trong database của service phát và HTTP nội bộ |

Đối tượng khác nhau không chờ nhau; sự kiện sau của **cùng** đối tượng chỉ được gửi khi sự kiện trước đã `DISPATCHED`/`SKIPPED` → FIFO theo đối tượng (BR-OBX-02).

**D-47, triển khai Order chuyển tiếp:** `ORDER_OUTBOX_ALLOW_DISABLED_CONSUMERS=true` cho phép loại các hàng của Payment/Shipping đang tắt khỏi truy vấn head trước `DISTINCT ON (aggregate_type, aggregate_id)`. `ORDER_OUTBOX_DESTINATIONS` xác định nhóm đang bật. Chọn head trước khi lọc theo thời điểm đến hạn hoặc lease. Khi opt-in tắt, head được tính trên mọi hàng `PENDING`; nếu head có đích chưa bật thì cả đơn chờ. Khi đủ consumer, dùng FIFO toàn đơn và tắt opt-in, bắt buộc ở P6-10. Auth luôn dùng mọi hàng `PENDING`. Các hàng được hoãn giữ trạng thái, thứ tự, lịch thử và thông tin giám sát.

Khi áp dụng ngoại lệ D-47, thư COD có thể tới khách trong thời gian bản ghi COD hoặc vận đơn còn chờ. Khi hủy, Catalog xử lý `RELEASE_RESERVATION` trước thư hủy nếu cả hai đích bật. `RESERVATION_CONSUMED` kết thúc có cảnh báo và giữ nguyên tồn. P6-06 dùng cùng khóa dòng Order để phân xử bàn giao và hủy. Shipping dùng khóa theo mã đơn và dấu hủy để xử lý lệnh đến muộn. Khi đổi cấu hình, dừng worker dùng danh sách cũ, để lần gửi đang chạy kết thúc hoặc lease hết, rồi khởi động các worker với cùng danh sách mới. Khi đủ bốn đích, lệnh `CREATE` đứng trước `CANCEL` trong backlog chưa gửi. Consumer giao thành công, trả hàng và hoàn tiền tiếp tục kiểm trạng thái nghiệp vụ và yêu cầu thử lại khi chưa sẵn sàng.

Stack QA P6-06 bật Catalog, Notification, Payment và Shipping với D-47 tắt. Ca mất Shipping kiểm tiền đã xác nhận vẫn được lưu, `CREATE_SHIPMENT` chờ thử lại và thư xác nhận chờ FIFO. Thư bàn giao và hoàn tiền hoàn tất đi qua Notification. Nghiệm thu mọi đích và bỏ ngoại lệ D-47 ở môi trường nghiệm thu thuộc P6-10.

**Nhận:** idempotent theo khóa tự nhiên, không cần bảng inbox (ERD E-16):

| Bên nhận | Khóa chống trùng | Gửi lại |
|---|---|---|
| Catalog | PK phiếu giữ kho; `UPDATE … WHERE status = 'HELD'`; UNIQUE (đơn, sách, loại biến động) | `200` với trạng thái hiện tại |
| Shipping | UNIQUE `order_id`; dấu đã hủy | `200` |
| Payment | UNIQUE `order_id` (COD), UNIQUE `attempt_id` (hoàn tiền) | `200` bản ghi cũ |
| Order | Khóa dòng đơn; `counted_attempt_id IS NULL`, `WHERE status = …`; PK `order_refund_requests.attempt_id` | `200` không đổi |
| Notification | UNIQUE `event_key`; dấu đã hủy | `200` bản ghi cũ |

Bên nhận **không** kiểm tính liên tục của `aggregate_seq` và không từ chối khi thấy khoảng trống: ngoại lệ D-47 có thể làm một đích thấy dãy số gián đoạn. `X-Event-Id` và `X-Aggregate-Seq` chỉ dùng để truy vết; idempotency dựa trên khóa tự nhiên và chuyển trạng thái có điều kiện ở bảng trên (D-60).

### 6.3. Timeout sau khi service đích đã commit

| Tình huống | Hệ quả | Xử lý |
|---|---|---|
| Catalog commit giữ kho, Order hết giờ chờ | Order không biết đã giữ hay chưa | Thử lại **cùng** `order_id` → Catalog trả `200` phiếu cũ (cùng hash). Bỏ cuộc → TX-F ghi `release` theo `order_id` vào outbox (an toàn cả khi chưa giữ: tạo dấu đã hủy chặn lệnh giữ đến muộn) |
| Catalog ngừng hẳn khi Saga cần trả kho | Lệnh trả không gửi được ngay | Lệnh đã nằm trong outbox cùng transaction `FAILED`; gửi lại lùi dần đến khi Catalog sống lại (AC-CHK-06) |
| Order chết sau TX1, trước TX2/TX-F | Đơn `CREATING` không ai xử lý | Worker REC-01 thực hiện TX-F sau 2 phút |
| Order chết sau TX-F, trước khi trả lời khách | Khách không nhận phản hồi | Gửi lại cùng khóa → khóa `FAILED` → Saga mới với mã đơn mới; lệnh trả kho của đơn cũ đã an toàn trong outbox |
| Worker outbox chết sau khi gửi, trước khi ghi kết quả | Sự kiện còn `PENDING` với lease cũ | Lease hết hạn → worker khác gửi lại; bên nhận idempotent (AC-OBX-03) |
| Payment commit lần thử, Order hết giờ chờ | Đơn không có liên kết | Đơn vẫn `PENDING_PAYMENT`; lần bấm "Thanh toán" sau → Payment thấy lần thử `PENDING` còn hạn → trả đúng liên kết đó |
| Order commit bàn giao, Shipping hết giờ chờ | Đơn `SHIPPING`, vận đơn `READY_TO_SHIP` | Admin bấm lại → Order trả `200` (đã `SHIPPING`) → Shipping ghi `PICKED_UP`; lệch kéo dài → hàng đợi REC-10 |
| Bên nhận outbox commit, phản hồi mất | Worker gửi lại | Bên nhận idempotent → `200`, không tác động lần hai |
| VNPay không nhận được `00` | VNPay gọi lại IPN (tối đa 10 lần, cách 5 phút) | Lần sau thấy lần thử đã chốt → `02` |

### 6.4. Phục hồi sau khởi động lại

| Service khởi động lại | Worker | Làm gì |
|---|---|---|
| Order | Phục hồi `CREATING` (REC-01) | Đơn `CREATING` > 2 phút: TX-F — `UPDATE … WHERE status = 'CREATING'` → `FAILED`, idempotency `FAILED`, gỡ khóa giỏ, outbox `release` theo `order_id`, tất cả trong một transaction |
| Order | Hết hạn thanh toán (UC30) | Quét `PENDING_PAYMENT` quá T0+30; đối soát; chốt tại T0+35 |
| Auth, Order, Payment | Bộ chuyển phát outbox | Tiếp tục gửi mọi sự kiện `PENDING` theo `aggregate_seq`; lease của worker cũ hết hạn sau 30 s rồi được nhận lại |
| Payment | Đối soát (REC-07/08) | Lần thử `PENDING` quá hạn, `UNCERTAIN` đến lịch → QueryDR |
| Notification | Gửi thư | Thư `PENDING` đến hạn |
| Catalog, Shipping | — | Không có worker; nhận lại lệnh từ outbox của Order |

Mọi worker dựa trên **trạng thái đã lưu**, không dựa trên bộ nhớ, nên khởi động lại không mất việc (REC-16). Nhiều bản sao worker an toàn nhờ cập nhật có điều kiện và lease có mã nhận việc.

### 6.5. Tình huống đồng thời của thanh toán (BR-PAY-15)

Nguyên tắc: (1) chỉ **bằng chứng đã xác minh** làm thay đổi tiền — IPN chữ ký đúng, phản hồi QueryDR chữ ký đúng khớp `txn_ref` và số tiền, hoặc chốt thủ công của Admin kèm bằng chứng; Return URL chỉ hiển thị; (2) Payment cập nhật lần thử bằng cập nhật có điều kiện và ghi sự kiện outbox **theo đơn** trong cùng transaction; (3) Order xử lý mọi sự kiện thanh toán và mọi quyết định của worker hết hạn **sau khi khóa dòng đơn** (`SELECT … FOR UPDATE`), không gọi mạng khi đang giữ khóa; (4) không trình xử lý nào đưa trạng thái lùi lại; (5) hoàn tiền là **mô phỏng**: Admin ghi nhận hoàn tất, hệ thống không gọi API hoàn tiền của VNPay.

| # | Tình huống | Xử lý | Kết quả bảo đảm |
|---|---|---|---|
| P1 | IPN đến khi Order ngừng | Payment ghi lần thử `PAID` + outbox `ATTEMPT_PAID` trong một transaction rồi trả `00`; không gọi Order đồng bộ | VNPay không phải gọi lại; Order nhận khi sống lại (A6). Nếu worker hết hạn chạy trước sự kiện: S5 trả `paid_attempt_id` → worker xác nhận đơn bằng đúng lần thử đó qua **cùng thủ tục** với sự kiện `ATTEMPT_PAID`, dưới khóa dòng đơn; sự kiện đến sau thấy lần thử đã được tính → không làm gì. `has_paid = true` mà `paid_attempt_id = null` (chỉ còn lần thử đang/đã hoàn) → **không** xác nhận đơn (D-49) |
| P2 | IPN lặp sau khi lần thử đã đổi trạng thái | `PAID` cho lần thử đã `PAID`/`REFUND_PENDING`/`REFUNDED` → `02`, không đổi; thất bại cho lần thử đã `PAID` → không đổi, cờ `CONFLICT`; thành công có chữ ký cho lần thử `FAILED`/`EXPIRED`/`UNCERTAIN` → `PAID` + `LATE_SUCCESS` (BR-PAY-08) | Không có IPN nào làm lần thử đi lùi |
| P3 | QueryDR xác nhận `PAID` đúng lúc worker hết hạn chốt T0+35 | Worker gọi S5 **không giữ khóa**, rồi khóa dòng đơn và kiểm lại trạng thái. Sự kiện `PAID` cũng khóa dòng đơn. Bên trước thắng: `CONFIRMED` → worker bỏ qua; `CANCELLED` → `PAID` thành khoản dư, hoàn một lần | Không bao giờ vừa hủy vừa xác nhận (AC-PAY-11) |
| P4 | Tạo lần thử song song với hủy đơn | Sau khi S4 trả liên kết, Order đọc lại đơn: không còn `PENDING_PAYMENT` → `409 ORDER_NOT_PAYABLE`, không trả liên kết. Khách vẫn trả được bằng liên kết cũ → tiền đến sau hủy | Khoản dư, hoàn đúng một lần (BR-PAY-13); đơn giữ `CANCELLED` |
| P5 | Nhiều khoản dư, nhiều yêu cầu hoàn | Mỗi khoản dư: một dòng `order_refund_requests` (PK `attempt_id`) + outbox yêu cầu hoàn, cùng transaction; Payment UNIQUE `refunds.attempt_id` | Mỗi lần thử hoàn tối đa một lần; `payment_status` tính từ các dòng này (BR-PAY-11, AC-PAY-10) |
| P6 | `REFUND_COMPLETED` đến khi khoản dư khác chưa có yêu cầu | Yêu cầu hoàn được Order ghi **trước** khi gửi Payment; Payment phát sự kiện theo đơn FIFO, nên `ATTEMPT_PAID` của khoản dư thứ hai (nếu Payment ghi nhận trước) luôn tới Order trước `REFUND_COMPLETED` phát sau nó. Khoản tiền đến **sau** khi mọi yêu cầu đã hoàn → đơn quay lại `REFUND_PENDING` vì có nghĩa vụ hoàn mới | Không có lúc nào Order báo "đã hoàn hết" khi vẫn còn khoản đã biết chưa hoàn |
| P7 | Sự kiện thanh toán cũ ghi đè trạng thái mới | FIFO theo đơn (`aggregate_seq`) ở bên gửi; ở bên nhận mọi cập nhật có điều kiện (`counted_attempt_id IS NULL`, `WHERE status = 'REQUESTED'`, `WHERE status = 'PENDING_PAYMENT'`); `ATTEMPT_FAILED`/`EXPIRED` không đổi đơn đã có lần được tính | Sự kiện cũ hoặc lặp chỉ trả `200`, không đổi gì |
| P8 | Thành công đến sau `FAILED`/`EXPIRED` | Lần thử → `PAID` + `LATE_SUCCESS`, vào hàng đợi Admin; Order: đơn còn `PENDING_PAYMENT` chưa có lần được tính → được tính; ngược lại → khoản dư | AC-PAY-07 |
| P9 | Bằng chứng không xác minh được | Return URL, IPN sai chữ ký, QueryDR không kiểm được chữ ký (O-06) → **không** đổi trạng thái tiền; lần thử giữ `UNCERTAIN` và vào hàng đợi đối soát | Không ghi nhận tiền dựa trên dữ liệu chưa xác minh |
| P10 | Một `vnp_TransactionNo` xuất hiện ở hai lần thử | Trước khi ghi `PAID`, Payment lấy khóa advisory theo mã giao dịch và kiểm lần thử khác đã mang mã đó. Có → lần thử hiện tại `UNCERTAIN` + `CONFLICT`, không phát `ATTEMPT_PAID` | Không ghi nhận tiền trùng trong hệ thống (D-58) |
| P11 | Tin có chữ ký đúng nhưng dữ liệu thiếu, mã không nhận diện, `00/00` thiếu `vnp_TransactionNo`/`vnp_PayDate`, tham số trùng tên, sai merchant | Không tự chuyển `PAID`/`FAILED`. Lần thử `PENDING` có thể chuyển `UNCERTAIN` để đối soát (BR-PAY-07). Tham số trùng tên và sai merchant bị từ chối trước khi đọc dữ liệu nghiệp vụ | Dữ liệu không hợp lệ được tách khỏi mã thất bại đã định nghĩa (D-58) |
| P12 | IPN/QueryDR đến muộn hoặc sai thứ tự | QueryDR gọi ngoài khóa, sau đó khóa dòng lần thử và so với trạng thái **hiện tại** theo bảng chuyển trạng thái; trạng thái đã ghi nhận tiền không lùi; tin trái chiều cho lần thử đã `PAID` chỉ gắn `CONFLICT` | Không làm lùi trạng thái tài chính đã xác minh |
| P13 | S5 lỗi quanh T0+35 | Trong ân hạn: không đổi đơn. Từ T0+35: hủy `PAYMENT_UNCONFIRMED` dưới khóa dòng đơn, trả kho và voucher đúng một lần; tiền đến sau → khoản dư, hoàn một lần (P3, BR-PAY-13) | Kho không bị giữ vô hạn khi Payment ngừng; không mất tiền (D-56) |

---

## 7. Hợp đồng tích hợp ngoài

### 7.1. VNPay (đối chiếu tài liệu chính thức ngày 01/12/2026)

| Hạng mục | Tài liệu VNPay | Thiết kế BookStore3P |
|---|---|---|
| URL thanh toán (Sandbox) | `https://sandbox.vnpayment.vn/paymentv2/vpcpay.html` hoặc `https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html`, GET | So khớp toàn bộ `VNPAY_PAYMENT_URL` với allowlist. Mặc định giữ endpoint đầu. Merchant mới dùng endpoint thứ hai theo thông tin operator nhận từ VNPay. |
| Tham số PAY bắt buộc | `vnp_Version=2.1.0`, `vnp_Command=pay`, `vnp_TmnCode`, `vnp_Amount`, `vnp_CreateDate`, `vnp_CurrCode=VND`, `vnp_IpAddr`, `vnp_Locale`, `vnp_OrderInfo` (không dấu, không ký tự đặc biệt), `vnp_OrderType`, `vnp_ReturnUrl`, `vnp_ExpireDate`, `vnp_TxnRef`, `vnp_SecureHash` | Đủ; `vnp_OrderInfo = "Thanh toan don hang <mã đơn>"`; `vnp_ExpireDate` = hạn lần thử |
| Số tiền | Nhân 100, không dấu phân tách | `vnp_Amount = amount × 100`; kiểm lại khi nhận |
| Thời gian | `yyyyMMddHHmmss`, GMT+7 | Lưu nguyên chuỗi `vnp_CreateDate` để dùng làm `vnp_TransactionDate` khi QueryDR |
| `vnp_TxnRef` | Alphanumeric[1,100], không trùng trong ngày | Duy nhất **toàn hệ thống** (UNIQUE), mỗi lần thử một mã: `BS3P` + 32 ký tự hex của `attempt_id`. Tiền tố riêng để không trùng giao dịch của dự án khác dùng chung merchant Sandbox (bài Seminar dùng tiền tố `HD`) (D-58) |
| Chữ ký PAY/IPN/Return | Sắp tham số tăng dần theo tên, nối `key=value` bằng `&` (giá trị URL-encode), HMAC-SHA512 với `vnp_HashSecret` (mã mẫu); trang tham số ghi hỗ trợ SHA256, HMACSHA512 | HMAC-SHA512; bỏ `vnp_SecureHash`/`vnp_SecureHashType` khi tính; so sánh thời gian hằng. Chuỗi truy vấn được phân tích **một lần**; tên tham số trùng lặp → từ chối trước khi kiểm chữ ký; `vnp_SecureHash` phải đúng 128 ký tự hex; dữ liệu đã kiểm chữ ký chính là dữ liệu dùng cho nghiệp vụ. Bỏ tham số rỗng khi ký/kiểm (như mẫu Java của VNPay; **NOT VERIFIED** đến V-02). Kiểm thử bằng vector cố định tính độc lập với mã triển khai (D-58, D-59) |
| IPN | GET, cần SSL; phản hồi JSON `RspCode`/`Message`; `00`, `02` → VNPay dừng; `01`, `04`, `97`, `99` hoặc timeout → gọi lại tối đa 10 lần, cách 5 phút | Thứ tự: tham số trùng → chữ ký (`97`) → `vnp_TmnCode` → trường bắt buộc/định dạng → `vnp_TxnRef` (`01`) → số tiền (`04`) → khóa dòng lần thử → bảng quyết định (`00`/`02`). Tham số trùng, sai merchant, dữ liệu thiếu/mã không nhận diện: tài liệu VNPay không quy định mã phản hồi; BookStore3P trả `99` theo BR-PAY-06/07. IPN URL cần HTTPS công khai (P6-10) |
| Diễn giải kết quả IPN | `vnp_ResponseCode` (00 thành công; **07: trừ tiền thành công, giao dịch bị nghi ngờ**) và `vnp_TransactionStatus` (00 thành công, 01 chưa hoàn tất, 02 lỗi, 04 đảo, 07 nghi gian lận). Mã mẫu của VNPay dùng điều kiện "một trong hai bằng 00" | **Thận trọng hơn mã mẫu** (BR-PAY-07 đã cập nhật): `00`/`00` → `PAID`; một trong hai là `07` → `UNCERTAIN` (Admin); chỉ một trong hai là `00` → `UNCERTAIN` + QueryDR; mã thất bại đã biết → `FAILED`; mã lạ hoặc thiếu bằng chứng → đối soát theo BR-PAY-07/08 |
| Return URL | Chỉ kiểm chữ ký và hiển thị, không cập nhật | Đúng như vậy (BR-PAY-05) |
| QueryDR | POST JSON `https://sandbox.vnpayment.vn/merchant_webapi/api/transaction`. Request ID duy nhất. `vnp_TransactionDate` lấy từ `vnp_CreateDate` của PAY. HMAC-SHA512 trên chuỗi các trường theo thứ tự quy định trong 2.1.0 | `vnp_IpAddr` lấy từ địa chỉ máy chủ cấu hình bằng `VNPAY_QUERYDR_IP_ADDR`. Phản hồi chỉ đổi trạng thái tiền khi trust được bật và chữ ký, merchant, ref, số tiền và điều kiện giao dịch hợp lệ. Provider trả lỗi unsigned 99 trong buổi thật. Giữ trust tắt. Ca `94` và lịch hoãn 5 phút có bằng chứng mock, phạm vi rate limit thật còn mở |
| Số tiền tối thiểu | 5.000 VND (FAQ, C-04) | `CHECK amount >= 5000` |
| `vnp_TransactionNo` | "Mã giao dịch ghi nhận tại hệ thống VNPAY", không nêu phạm vi duy nhất | UNIQUE và khóa theo mã ở cả IPN, QueryDR và Admin; trùng → cờ `CONFLICT` |
| Hoàn tiền API (`vnp_Command=refund`) | Có | **Ngoài phạm vi** (O-12): hoàn tiền mô phỏng |

Ngày 02/12/2026, merchant mới đã có hai giao dịch thanh toán thành công và một giao dịch hủy, cùng IPN và Return có chữ ký hợp lệ trên HTTPS. QueryDR **BLOCKED**, nguyên nhân phản hồi unsigned 99 chưa được xác định. [Báo cáo nghiệm thu và ma trận V00–V11](P6_05_FINAL_ACCEPTANCE_REPORT.md)

| # | Kiểm thử | Kết quả mong đợi |
|---|---|---|
| V-00 | Mở URL PAY của lần thử BookStore3P trên stack merchant mới | Cổng thanh toán mở ở đúng endpoint được cấp. Return quay về trang kết quả qua HTTPS |
| V-01 | Tạo URL PAY, thanh toán thẻ test NCB thành công | Trang VNPay mở; IPN tới URL ngrok; lần thử `PAID`; đơn `CONFIRMED` |
| V-02 | Chữ ký IPN do VNPay gửi khớp chữ ký tự tính | Không có `97` |
| V-03 | Khách hủy trên trang VNPay | IPN `vnp_ResponseCode=24` → `FAILED`; đơn vẫn chờ |
| V-04 | Gửi lại IPN (VNPay gọi lại hoặc dùng công cụ IPN của Sandbox) | Lần sau `02`; không tác động lần hai |
| V-05 | QueryDR với lần thử đã thanh toán | Phản hồi `00`/`00`; chữ ký phản hồi hợp lệ — **xác định thuật toán `hashWithSecureType` (đóng O-06)** |
| V-06 | QueryDR với `txn_ref` không tồn tại | `91` → không đổi trạng thái trước hạn |
| V-07 | Thanh toán sau `vnp_ExpireDate` | Xác nhận giả định A-05 |
| V-08 | Return URL với tham số bị sửa | `400 INVALID_SIGNATURE`, không đổi dữ liệu |
| V-09 | Đơn 4.999 đ | Không có lựa chọn VNPay (`422` nếu gửi thẳng) |
| V-10 | Kiểm phạm vi duy nhất của `vnp_TransactionNo` qua nhiều giao dịch | Xác minh phạm vi duy nhất phía provider (E-28) |
| V-11 | Gọi QueryDR hai lần cho cùng `vnp_TxnRef` trong 5 phút, mỗi lần một `vnp_RequestId` mới | Xác định `94` áp cho cùng giao dịch hay cùng `vnp_RequestId`; hệ thống không đổi trạng thái khi nhận `94` |

V-01 (phần IPN), V-04 và V-07 cần IPN URL HTTPS công khai được đăng ký cho merchant mới. Các ca có thể chạy trong buổi Sandbox merchant mới, trước full regression và cổng nghiệm thu tích hợp.

### 7.2. Gmail SMTP và Mailpit

| Hạng mục | Thiết kế |
|---|---|
| Kết nối | `smtp.gmail.com:587`, STARTTLS, App Password của tài khoản Gmail riêng (A-08, C-07) |
| Cấu hình | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_STARTTLS` chỉ trong `.env`, chỉ truyền vào Notification |
| Thiếu cấu hình | Thư `SKIPPED`, nghiệp vụ không ảnh hưởng (BR-NTF-08) |
| Test tự động | Profile `test`: `SMTP_HOST=mailpit`, `SMTP_PORT=1025`, không TLS; kiểm bằng API Mailpit |
| Trạng thái | **NOT VERIFIED** (O-04: tài khoản chuẩn bị ở tích hợp). Kiểm thử cần chạy: G-01 gửi thư xác minh tới hộp thư nhóm kiểm soát; G-02 sai App Password → thư thử lại rồi `FAILED`, log không chứa mật khẩu; G-03 liên kết trong thư mở đúng URL công khai |

### 7.3. ngrok

`ngrok http api-gateway:80` (container profile `public`) hoặc `ngrok http 8080` trên máy chủ; `NGROK_AUTHTOKEN` trong `.env`. `PUBLIC_BASE_URL` (Payment, Notification, Auth) = URL HTTPS của ngrok, dùng cho Return URL, IPN URL, liên kết trong thư. **NOT VERIFIED** ở phase này (không mở ngrok theo yêu cầu).

### 7.4. Biến môi trường (chỉ tên, không giá trị)

| Nhóm | Biến | Dùng bởi |
|---|---|---|
| Database | `POSTGRES_*`, `{AUTH,CATALOG,ORDER,PAYMENT,SHIPPING,NOTIFICATION}_DB_{NAME,USER,PASSWORD}` | postgres, từng service |
| Bảo mật | `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `JWT_ACCESS_TTL_MINUTES=15`, `REFRESH_TTL_DAYS=7`, `INTERNAL_SERVICE_TOKEN` (mục tiêu: một token cho mỗi cặp gọi) | 6 service |
| Công khai | `PUBLIC_BASE_URL`, `CORS_ALLOWED_ORIGIN` | Auth, Payment, Notification, Gateway |
| VNPay | `VNPAY_TMN_CODE`, `VNPAY_HASH_SECRET`, `VNPAY_PAYMENT_URL`, `VNPAY_QUERY_URL` (endpoint QueryDR độc lập ở §7.1), `VNPAY_QUERYDR_IP_ADDR` (IP máy chủ gọi), `VNPAY_RETURN_URL`, `VNPAY_QUERYDR_TRUSTED` (mặc định `false`) | Payment |
| Thanh toán | `VNPAY_CHECKOUT_ENABLED`, `PAYMENT_EXPIRY_ENABLED` (mặc định `false`; trên dữ liệu legacy chỉ bật sau migration và đối soát được duyệt, D-57) | Order |
| SMTP | `SMTP_*` | Notification |
| ngrok | `NGROK_AUTHTOKEN`, `NGROK_DOMAIN` (tùy chọn) | ngrok |
| Giám sát | `GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD` | Grafana |
| Seed | `SEED_ADMIN_PASSWORD`, `SEED_CUSTOMER_PASSWORD` | Auth |

Secret chỉ nằm trong `.env` (đã nằm trong `.gitignore`), không có trong mã nguồn, tài liệu, sơ đồ, log; `.env.example` chỉ có tên biến.

---

## 8. Bảo mật

| Hạng mục | Thiết kế | Căn cứ |
|---|---|---|
| Access token | JWT 15 phút; claim `sub`, `role`, `email`, `email_verified`, `name`, `iat`, `exp`, `jti`; ký HS256 bằng `JWT_SECRET_KEY` (giữ như baseline). RS256 (Auth giữ khóa riêng, service khác chỉ có khóa công khai) là **SHOULD** — giảm rủi ro một service bị lộ có thể tự cấp token | BR-AUTH-06/13 |
| Refresh session | Token ngẫu nhiên, chỉ lưu hash; cookie `HttpOnly; Secure; SameSite=Strict; Path=/api/v1/auth`; xoay vòng mỗi lần làm mới (UNIQUE `previous_session_id`); thu hồi khi đăng xuất, đặt lại/đổi mật khẩu; khóa `users` trước `refresh_sessions` | BR-AUTH-07/14 |
| RBAC | `role` trong JWT: `customer`, `admin`; `/api/v1/admin/*` yêu cầu `admin`, kiểm ở **từng service** | INV-A-02 |
| Sở hữu tài nguyên | `user_id` từ JWT; **mỗi service tự kiểm trong database của mình** (`WHERE user_id = :sub`), không hỏi service khác: `orders`, `shipments`, `payment_attempts`, `cod_records` đều lưu `user_id`; tài nguyên của người khác → `404` (không tiết lộ tồn tại). Bảng đầy đủ: `API_SPECIFICATION.md` mục 1.1 | INV-A-01 |
| Địa chỉ giao hàng | Order không nhận địa chỉ tự do từ trình duyệt; lấy ảnh chụp từ Auth theo `address_id` **thuộc chính khách** (S9); không đọc auth_db | BR-CHK-01/02 |
| Xác thực nội bộ | Header `X-Internal-Token` so sánh thời gian hằng; `X-Service-Name` để ghi log; mục tiêu: token riêng cho mỗi cặp gọi (bên nhận biết danh sách bên gọi hợp lệ) | INV-A-03 |
| Gateway | `/internal/*` → `403`; chỉ Gateway mở cổng ra host; service, database không mở cổng; giới hạn tần suất API xác thực, tra vận đơn | NFR-SEC-02/05 |
| HTTPS | Lưu lượng công khai qua ngrok (TLS kết thúc tại ngrok); trong máy chủ là HTTP nội bộ | C-02 |
| Callback VNPay | IPN xác minh chữ ký HMAC, `vnp_TmnCode`, `txn_ref`, số tiền và trạng thái. Xử lý idempotent. Audit lưu các trường quan sát được phép và kết quả xác minh | BR-PAY-06/08 |
| CORS | Chỉ `PUBLIC_BASE_URL` (baseline đang `*`) | — |
| Dữ liệu cá nhân | Tra vận đơn, đánh giá chỉ trả cột công khai; log không ghi email đầy đủ, SĐT, địa chỉ, token, liên kết chứa token, mật khẩu; metrics không có nhãn định danh | NFR-SEC-04, BR-NTF-15 |
| Token trong URL | Liên kết trong thư đặt token ở **fragment** (`/verify-email.html#token=…`, `/reset-password.html#token=…`): trình duyệt không gửi fragment lên máy chủ nên token không vào access log Nginx/ngrok, không vào header `Referer`; trang đọc fragment, xóa nó khỏi thanh địa chỉ (`history.replaceState`), gửi token trong **thân** `POST`; trang có `Referrer-Policy: no-referrer` | BR-NTF-15 |
| Access log | Nginx ghi `$uri` (không có query string) thay cho `$request`; không ghi thân request; log ứng dụng không ghi thân request của API xác thực. Trang kiểm tra yêu cầu của ngrok (`127.0.0.1:4040`) hiển thị thân request trên máy demo → tắt bằng `inspect: false` khi demo công khai | NFR-SEC-04 |
| Token trong outbox/thư | Tồn tại tạm thời trong payload outbox Auth và thư `PENDING`; xóa khi sự kiện `DISPATCHED`/`SKIPPED` và khi thư `SENT`/`FAILED`/`CANCELLED` — rủi ro và xử lý: `ERD_SPECIFICATION.md` mục 7.1 | BR-OBX-07 |
| Giới hạn hủy thư | Lệnh hủy thư cũ đi qua outbox nên có thể đến **sau** khi thư cũ đã gửi; hệ thống **không** cam kết thư cũ không bao giờ đi. Bảo đảm thực sự nằm ở Auth: token cũ bị vô hiệu ngay khi cấp token mới, nên liên kết cũ không dùng được. SMTP: ít nhất một lần, không cam kết đúng một lần | BR-NTF-15 |
| Secret | Chỉ `.env`; không commit | INV-A-05 |

---

## 9. Quan sát (observability)

**Healthcheck.** `/health`: tiến trình sống (Docker healthcheck). `/ready`: kết nối được database của mình (Gateway và người vận hành dùng khi chẩn đoán). Không đưa `/ready` của service khác vào healthcheck để tránh lỗi dây chuyền khi khởi động.

**Log có correlation ID.** Nginx gán `X-Request-ID` nếu thiếu hoặc sai định dạng. Gateway ghi JSON theo nhóm upstream và dùng danh sách đường dẫn tĩnh cho trường `uri`. Các service ghi một dòng JSON với method, route template, status, thời gian xử lý và `request_id`. Lời gọi nội bộ và sự kiện outbox mang ID gốc. Access log bỏ query string, header xác thực, đường dẫn động và body.

**Chỉ số Prometheus.** Kỹ thuật (đã có ở baseline): `http_requests_total`, `http_request_duration_seconds` theo `handler`, `method`, `status`; nginx-exporter. Nghiệp vụ (mới, BR-RPT-08):

| Chỉ số | Loại | Nhãn | Ý nghĩa |
|---|---|---|---|
| `bookstore_orders_created_total` | counter | `payment_method` | Đơn tạo thành công |
| `bookstore_orders_cancelled_total` | counter | `reason_code` | Đơn hủy |
| `bookstore_orders_stuck_creating` | gauge | — | Đơn `CREATING` > 2 phút (phải về 0) |
| `bookstore_orders_payment_overdue` | gauge | — | Đơn `PENDING_PAYMENT` quá T0+36 phút |
| `bookstore_payment_attempts_total` | counter | `result` | Lần thử `PAID`/`FAILED`/`EXPIRED`/`UNCERTAIN` |
| `bookstore_payment_attempts_uncertain` | gauge | — | Giao dịch chưa rõ |
| `bookstore_refunds_requested` | gauge | — | Yêu cầu hoàn đang chờ |
| `bookstore_cod_collected_unsettled` | gauge | — | COD đã thu chưa đối soát |
| `bookstore_outbox_pending_events` | gauge | `service` | Sự kiện outbox tồn đọng |
| `bookstore_outbox_oldest_pending_seconds` | gauge | `service` | Tuổi sự kiện tồn đọng lâu nhất |
| `bookstore_notifications_failed` | gauge | — | Thư `FAILED` |

Nhãn chỉ là tập giá trị cố định (phương thức, lý do, kết quả, tên service) — **không** có mã đơn, email, user id.

**Grafana P6-09.** Dashboard kỹ thuật dùng 7 scrape target, gồm sáu service và Nginx exporter. Gateway cung cấp `nginx_up`, bộ đếm request và kết nối qua exporter. Độ trễ và tỷ lệ lỗi HTTP lấy từ sáu service. Dashboard vận hành dùng `order_status`, `order_stale_creating` theo ngưỡng REC-01, `payment_attempt_status`, `payment_refunds_requested`, `payment_cod_unsettled`, `notification_status`, `outbox_backlog`, `outbox_oldest_pending_age_seconds` và `outbox_dispatch_total`. Panel vận hành kiểm `up` để tránh hiển thị mẫu cũ khi service mất kết nối. UC28 lấy ba API tóm tắt quản trị qua Gateway, mỗi API tính từ database của service sở hữu.

---

## 10. Triển khai

| Container | Image | Cổng nội bộ | Cổng host | Volume | Healthcheck | Phụ thuộc khởi động |
|---|---|---|---|---|---|---|
| postgres | `postgres:16-alpine` | 5432 | — | `postgres_data`, script init (đọc) | `pg_isready` | — |
| auth-service | build | 8001 | — | — | `/health` | postgres healthy |
| catalog-service | build | 8002 | — | — | `/health` | postgres healthy |
| order-service | build | 8003 | — | — | `/health` | postgres healthy |
| shipping-service | build | 8004 | — | — | `/health` | postgres healthy |
| payment-service | build | 8005 | — | — | `/health` | postgres healthy |
| notification-service | build (**mới**) | 8006 | — | — | `/health` | postgres healthy |
| api-gateway | build (nginx) | 80, 8081 | `0.0.0.0:8080` | web tĩnh (trong image) | `/gateway/health` | 6 service healthy |
| nginx-exporter | build | 9113 | — | — | `/metrics` | gateway healthy |
| prometheus | `prom/prometheus:v2.55.1` | 9090 | `127.0.0.1:9090` | `prometheus_data`, cấu hình (đọc) | `/-/healthy` | service + exporter |
| grafana | `grafana/grafana:11.3.1` | 3000 | `127.0.0.1:3000` | `grafana_data`, provisioning (đọc) | `/api/health` | prometheus |
| mailpit | `axllent/mailpit` (phiên bản cố định khi triển khai) | 1025, 8025 | `127.0.0.1:8025` | — | UI | profile `test` |
| ngrok | `ngrok/ngrok` (phiên bản cố định khi triển khai) | — | `127.0.0.1:4040` (giám sát) | — | — | profile `public`, gateway healthy |

**Mạng:** một mạng bridge `bookstore_net`; tên container là tên DNS. **Role database:** mỗi service một role owner của database của mình; `notification_db` cần tạo bằng script quản trị trên volume hiện có (init chỉ chạy khi volume mới).

**Cấu hình theo môi trường:**

| Môi trường | Lệnh | Khác biệt |
|---|---|---|
| Phát triển / demo nội bộ | `docker compose up -d` | VNPay chưa cấu hình → chỉ COD (BR-CHK-09); SMTP chưa cấu hình → thư `SKIPPED` |
| Test tự động | `docker compose --profile test up -d` | Mailpit; SMTP trỏ Mailpit; dữ liệu seed test |
| Demo công khai | `docker compose --profile public up -d` | ngrok; `PUBLIC_BASE_URL` = URL ngrok; VNPay Sandbox, Gmail thật; tắt `/docs` công khai |

**Giới hạn một máy (giải thích khi bảo vệ).** Một PostgreSQL instance chứa 6 database là **điểm lỗi chung**: instance ngừng thì mọi service ngừng ghi. Lựa chọn này phù hợp đồ án (một máy, chi phí thấp) và **không** phá vỡ database-per-service về mặt logic: mỗi service một database, một role, không truy cập chéo, có thể tách sang instance riêng chỉ bằng đổi `DATABASE_URL`. Không có dự phòng, không tự mở rộng; sao lưu `pg_dump` từng database; khôi phục đã mô tả trong ERD mục 10.5.

---

## 11. Ma trận truy vết UC → BR → Service → API → Database → AC

Sinh tự động từ mô hình endpoint và đặc tả Use Case; kiểm tra: mọi Use Case có ít nhất một endpoint hoặc worker, mọi endpoint thuộc ít nhất một Use Case.

| UC | Use Case | Quy tắc | Service | API | Database | AC |
|---|---|---|---|---|---|---|
| UC01 | Đăng ký tài khoản | BR-AUTH-01/02, BR-NTF-05/06/15, BR-OBX-01 | Auth, Notification | `POST /api/v1/auth/register`; nội bộ: `POST /internal/notifications` | `auth_db`, `notification_db` | AC-AUTH-06; TC-02 [HT] |
| UC02 | Xác minh email | BR-AUTH-02/03/04, BR-NTF-06/15 | Auth, Notification | `POST /api/v1/auth/verify-email`; `POST /api/v1/auth/verify-email/resend`; nội bộ: `POST /internal/notifications`, `POST /internal/notifications/cancel` | `auth_db`, `notification_db` | AC-AUTH-01, AC-NTF-04, AC-NTF-05, AC-NTF-07, AC-NTF-08 |
| UC03 | Đăng nhập | BR-AUTH-05/06/07/13/14 | Auth | `POST /api/v1/auth/login`; `POST /api/v1/auth/refresh`; `POST /api/v1/auth/logout` | `auth_db` | AC-AUTH-07, AC-AUTH-03, AC-AUTH-09; TC-02 [HT] |
| UC04 | Đặt lại mật khẩu | BR-AUTH-07/08/09, BR-NTF-15 | Auth, Notification | `POST /api/v1/auth/password/forgot`; `POST /api/v1/auth/password/reset`; nội bộ: `POST /internal/notifications`, `POST /internal/notifications/cancel` | `auth_db`, `notification_db` | AC-AUTH-02, AC-AUTH-03, AC-NTF-05, AC-NTF-08 |
| UC05 | Đổi mật khẩu | BR-AUTH-10 | Auth | `POST /api/v1/auth/password/change` | `auth_db` | AC-AUTH-04 |
| UC06 | Quản lý hồ sơ và sổ địa chỉ | BR-AUTH-01/11/12 | Auth | `GET /api/v1/users/me`; `PUT /api/v1/users/me`; `GET /api/v1/users/me/addresses`; `POST /api/v1/users/me/addresses` (+3) | `auth_db` | AC-AUTH-05, AC-AUTH-08; TC-03 [HT] |
| UC07 | Tìm kiếm và xem sách | BR-CAT-05/11, BR-SRC-01…07, BR-REV-04/08/09 | Catalog | `GET /api/v1/books`; `GET /api/v1/books/home`; `GET /api/v1/books/{book_ref}`; `GET /api/v1/books/{book_id}/reviews` (+2) | `catalog_db` | AC-SRC-01/02/03/04, AC-CAT-04, AC-REV-03, AC-REV-07; TC-04 [HT] |
| UC08 | Tra cứu vận đơn | BR-SHP-12, INV-A-04 | Shipping | `GET /api/v1/tracking/{tracking_code}` | `shipping_db` | AC-SHP-04 |
| UC09 | Quản lý giỏ hàng | BR-CART-01…05 | Catalog, Order | `GET /api/v1/cart`; `POST /api/v1/cart/items`; `PUT /api/v1/cart/items/{book_id}`; `DELETE /api/v1/cart/items/{book_id}`; nội bộ: `POST /internal/books/lookup` | `catalog_db`, `order_db` | AC-CART-01, AC-CART-02; TC-06 [HT] |
| UC10 | Đặt hàng | BR-CHK-01…10, BR-PRC-01…03, BR-ORD-01…03, BR-INV-06…08/17, BR-VOU-03…09, BR-SHP-01, BR-OBX-01…08, REC-01 | Auth, Catalog, Order, Payment, Shipping, Notification | `POST /api/v1/checkout/preview`; `POST /api/v1/orders`; `GET /api/v1/shipping/quote`; nội bộ: `POST /internal/users/{user_id}/checkout-profile`, `POST /internal/books/lookup`, `POST /internal/reservations` (+6) | `auth_db`, `catalog_db`, `order_db`, `payment_db`, `shipping_db`, `notification_db` | AC-CHK-01…06, AC-INV-01/07/08/09, AC-VOU-01, AC-SHP-05, AC-OBX-01/03; TC-06, TC-13, TC-14 [HT] |
| UC11 | Áp dụng mã giảm giá («extend» UC10) | BR-VOU-03…08, 14, 17 | Auth, Order | `POST /api/v1/checkout/preview`; `POST /api/v1/orders`; nội bộ: `POST /internal/users/{user_id}/checkout-profile` | `auth_db`, `order_db` | AC-VOU-04, AC-VOU-08, AC-SHP-05 |
| UC12 | Thanh toán đơn hàng qua VNPay | BR-PAY-01…15, BR-RCN-01/05, BR-CHK-07/09, BR-REF-02 | Order, Payment, Shipping, Notification | `POST /api/v1/orders`; `POST /api/v1/orders/{order_id}/payments`; `GET /api/v1/payments/vnpay/ipn`; `GET /api/v1/payments/vnpay/return` (+1); nội bộ: `POST /internal/orders/{order_id}/payment-events`, `POST /internal/payment-attempts`, `POST /internal/shipments` (+1) | `order_db`, `payment_db`, `shipping_db`, `notification_db` | AC-PAY-01…09, AC-CHK-04, AC-OPS-01; TC-07…TC-10 [HT] |
| UC13 | Theo dõi đơn hàng | BR-ORD-03/06, BR-CHK-08, BR-PAY-11, INV-A-01 | Order, Payment, Shipping | `GET /api/v1/orders`; `GET /api/v1/orders/{order_id}`; `GET /api/v1/payments/orders/{order_id}`; `GET /api/v1/shipments/by-order/{order_id}` | `order_db`, `payment_db`, `shipping_db` | AC-ORD-01, AC-ORD-02, AC-PAY-12; TC-12 [HT] |
| UC14 | Hủy đơn hàng | BR-CAN-01…04, BR-VOU-11, BR-REF-02, BR-OBX-02 | Catalog, Order, Payment, Shipping, Notification | `POST /api/v1/orders/{order_id}/cancel`; nội bộ: `POST /internal/reservations/{order_id}/release`, `POST /internal/cod-records/{order_id}/cancel`, `POST /internal/refunds` (+2) | `catalog_db`, `order_db`, `payment_db`, `shipping_db`, `notification_db` | AC-CAN-01/02/03, AC-VOU-02/05/07, AC-OBX-02; TC-11 [HT] |
| UC15 | Đánh giá sách đã mua | BR-REV-01…13 | Catalog, Order | `GET /api/v1/books/{book_id}/reviews/me`; `POST /api/v1/books/{book_id}/reviews`; `PUT /api/v1/reviews/{review_id}`; `DELETE /api/v1/reviews/{review_id}`; nội bộ: `GET /internal/orders/review-eligibility` | `catalog_db`, `order_db` | AC-REV-01/02/04/05/06/07 |
| UC16 | Mua lại đơn hàng | BR-ORD-07 | Catalog, Order | `POST /api/v1/orders/{order_id}/reorder`; nội bộ: `POST /internal/books/lookup` | `catalog_db`, `order_db` | AC-ORD-04 |
| UC17 | Quản lý danh mục sách | BR-CAT-01…15 | Catalog | `GET /api/v1/admin/books`; `POST /api/v1/admin/books`; `PUT /api/v1/admin/books/{book_id}`; `PATCH /api/v1/admin/books/{book_id}/status` (+3) | `catalog_db` | AC-CAT-01/02/03, AC-SRC-03; TC-05 [HT] |
| UC18 | Nhập kho | BR-INV-01…03, 13 | Catalog | `POST /api/v1/admin/inventory/receipts` | `catalog_db` | AC-INV-10 |
| UC19 | Điều chỉnh và kiểm kê tồn kho | BR-INV-01/02/04/05/13/15 | Catalog | `POST /api/v1/admin/inventory/adjustments`; `POST /api/v1/admin/inventory/stocktakes`; `GET /api/v1/admin/inventory/low-stock`; `GET /api/v1/admin/inventory/movements` | `catalog_db` | AC-INV-05, AC-INV-11 |
| UC20 | Kiểm duyệt đánh giá | BR-REV-07/08, BR-ADM-01/02 | Catalog | `GET /api/v1/admin/reviews`; `GET /api/v1/admin/reviews/{review_id}/moderations`; `POST /api/v1/admin/reviews/{review_id}/hide`; `POST /api/v1/admin/reviews/{review_id}/unhide` | `catalog_db` | AC-REV-03 |
| UC21 | Xử lý đơn hàng | BR-ORD-03/04/05, BR-CAN-01…04, BR-ADM-01/02 | Catalog, Order, Payment, Shipping | `GET /api/v1/admin/orders`; `GET /api/v1/admin/orders/{order_id}`; `POST /api/v1/admin/orders/{order_id}/start-processing`; `POST /api/v1/admin/orders/{order_id}/cancel`; nội bộ: `POST /internal/reservations/{order_id}/release`, `POST /internal/cod-records/{order_id}/cancel`, `POST /internal/refunds` (+1) | `catalog_db`, `order_db`, `payment_db`, `shipping_db` | AC-ORD-03, AC-CAN-03, AC-ADM-01 |
| UC22 | Cập nhật vận chuyển | BR-SHP-03…08/11/13, BR-INV-09/16, BR-COD-02 | Catalog, Order, Payment, Shipping, Notification | `GET /api/v1/admin/shipments`; `POST /api/v1/admin/shipments/{shipment_id}/handover`; `POST /api/v1/admin/shipments/{shipment_id}/events`; nội bộ: `POST /internal/reservations/{order_id}/consume`, `POST /internal/reservations/{order_id}/delivered`, `POST /internal/orders/{order_id}/handover` (+3) | `catalog_db`, `order_db`, `payment_db`, `shipping_db`, `notification_db` | AC-SHP-01/02/03/06, AC-INV-03/06; TC-06 [HT] |
| UC23 | Nhận và kiểm tra hàng hoàn | BR-SHP-09, BR-INV-11/12, BR-REF-02/04, BR-VOU-12, BR-COD-04 | Catalog, Order, Payment, Shipping | `POST /api/v1/admin/orders/{order_id}/return-inspection`; `GET /api/v1/admin/shipments`; nội bộ: `POST /internal/reservations/{order_id}/return-inspection`, `POST /internal/cod-records/{order_id}/cancel`, `POST /internal/refunds` (+1) | `catalog_db`, `order_db`, `payment_db`, `shipping_db` | AC-INV-04, AC-VOU-03 |
| UC24 | Đối soát giao dịch VNPay | BR-RCN-01…09, BR-PAY-08 | Order, Payment | `GET /api/v1/admin/payments/attempts`; `POST /api/v1/admin/payments/attempts/{attempt_id}/reconcile`; `POST /api/v1/admin/payments/attempts/{attempt_id}/resolve`; `POST /api/v1/admin/payments/attempts/{attempt_id}/acknowledge`; nội bộ: `POST /internal/orders/{order_id}/payment-events` | `order_db`, `payment_db` | AC-RCN-01/05, AC-PAY-07/08, AC-ADM-01 |
| UC25 | Đối soát tiền COD | BR-COD-01…06 | Payment | `GET /api/v1/admin/cod-records`; `POST /api/v1/admin/cod-records/settle` | `payment_db` | AC-COD-01, AC-COD-02 |
| UC26 | Xử lý hoàn tiền | BR-REF-01…08, BR-PAY-11/12 | Order, Payment, Notification | `GET /api/v1/admin/refunds`; `POST /api/v1/admin/refunds/{refund_id}/complete`; nội bộ: `POST /internal/orders/{order_id}/payment-events`, `POST /internal/notifications` | `order_db`, `payment_db`, `notification_db` | AC-REF-01/02, AC-PAY-05, AC-PAY-10 |
| UC27 | Quản lý voucher | BR-VOU-01/02/10/15, BR-ADM-01 | Order | `GET /api/v1/admin/vouchers`; `POST /api/v1/admin/vouchers`; `PUT /api/v1/admin/vouchers/{voucher_id}` | `order_db` | AC-VOU-06 |
| UC28 | Xem dashboard kinh doanh | BR-RPT-01…07, BR-INV-15 | Catalog, Order, Payment | `GET /api/v1/admin/catalog/summary`; `GET /api/v1/admin/orders/summary`; `GET /api/v1/admin/payments/summary` | `catalog_db`, `order_db`, `payment_db` | AC-RPT-01, AC-RPT-02, AC-INV-11 |
| UC29 | Theo dõi và gửi lại thư lỗi | BR-NTF-07/14/15 | Notification | `GET /api/v1/admin/notifications`; `POST /api/v1/admin/notifications/{notification_id}/resend` | `notification_db` | AC-NTF-06 |
| UC30 | Hủy đơn quá hạn thanh toán | BR-PAY-03/13/15, BR-RCN-06, BR-VOU-11, INV-S-09, REC-09/16 | Catalog, Order, Payment | Worker hết hạn trong Order; ; nội bộ: `POST /internal/reservations/{order_id}/release`, `POST /internal/orders/{order_id}/payment-events`, `POST /internal/payment-attempts/reconcile` (+1) | `catalog_db`, `order_db`, `payment_db` | AC-RCN-02/03/04, AC-VOU-02, AC-PAY-11 |
| UC31 | Xác minh kết quả thanh toán với VNPay | BR-RCN-01…09 | Payment | `POST /api/v1/admin/payments/attempts/{attempt_id}/reconcile`; nội bộ: `POST /internal/payment-attempts/reconcile` | `payment_db` | AC-RCN-01, AC-RCN-05, AC-PAY-08 |

---

## 12. Quyết định kiến trúc

| # | Quyết định | Lý do | Phương án bị loại |
|---|---|---|---|
| AD-01 | Giữ 6 service theo năng lực nghiệp vụ | Mục 3.1 | Tách Inventory, Voucher, Review; gộp Shipping vào Order |
| AD-02 | Saga **điều phối** (orchestration) bởi Order cho checkout | Một nơi quyết định bù trừ, dễ đọc, dễ chứng minh trước giảng viên | Choreography qua sự kiện (khó theo dõi, khó bù trừ) |
| AD-03 | Transactional outbox + worker gửi HTTP, không message broker | Đủ "ít nhất một lần" + FIFO theo đối tượng; không thêm hạ tầng (C-03) | Kafka/RabbitMQ; gọi HTTP sau commit không có outbox (mất lệnh — `REPRO-08`) |
| AD-04 | Thứ tự outbox theo `aggregate_seq` cấp dưới khóa đối tượng | IDENTITY không phản ánh thứ tự commit | Sắp theo `id` |
| AD-05 | Bên nhận idempotent bằng khóa tự nhiên, không bảng inbox | Mọi lệnh có khóa tự nhiên; ít bảng | Bảng `processed_events` mỗi service |
| AD-06 | Gateway Nginx không kiểm JWT; mỗi service tự kiểm | Không tin mạng nội bộ; service tự chủ | Gateway xác thực tập trung (một điểm lỗi, service tin header) |
| AD-07 | IPN đi qua ngrok → Gateway → Payment; Return chỉ đọc | Đúng tài liệu VNPay; Return có thể bị giả mạo | Cập nhật ở Return URL (baseline) |
| AD-08 | Một PostgreSQL instance, 6 database, 6 role | Phù hợp một máy; vẫn tách logic | Một database chung nhiều schema (dễ đọc chéo); 6 instance (tốn tài nguyên) |
| AD-09 | Worker chạy trong tiến trình của service | Ít container; dữ liệu worker cùng database | Container worker riêng (thêm vận hành) |
| AD-10 | Dashboard ghép API tóm tắt từng service | BR-RPT-07 | Service báo cáo đọc mọi database |
| AD-11 | Refresh token trong cookie HttpOnly, access token trong bộ nhớ | Giảm rủi ro XSS lấy refresh token | localStorage |
| AD-12 | HS256 giữ như baseline; RS256 là SHOULD | Đã kiểm chứng ở baseline; thay đổi khóa là rủi ro không cần thiết trước demo | RS256 bắt buộc ngay |
| AD-13 | Order lấy hồ sơ checkout từ Auth qua API nội bộ (S9) | Trạng thái tài khoản, xác minh email, địa chỉ do Auth sở hữu; JWT có thể cũ 15 phút; không tin địa chỉ từ trình duyệt | Đọc auth_db; nhận địa chỉ tự do; tin claim JWT |
| AD-14 | Outbox nhận việc bằng lease + mã nhận việc | Không giữ khóa khi gọi mạng; worker chết không làm kẹt; vẫn FIFO | `FOR UPDATE SKIP LOCKED` giữ khóa suốt lúc gửi; broker |
| AD-15 | Bù trừ Saga ghi vào outbox cùng transaction `FAILED` (TX-F) | Lệnh bù trừ không mất khi Catalog/Order ngừng | Gọi trả kho đồng bộ rồi mới ghi trạng thái |
| AD-16 | Order lưu `order_refund_requests` | Tính `payment_status` đúng khi có nhiều khoản dư mà không đọc payment_db | Gửi kèm số yêu cầu còn mở trong sự kiện (dễ sai thứ tự) |
| AD-17 | Token trong fragment của liên kết | Không lộ qua access log, `Referer` | Token trong query string |

---

## 12.1. Đối chiếu 9 tiêu chí phiếu chấm (mức thiết kế)

| Tiêu chí (điểm) | Đã có ở thiết kế (Phase 02–05) | Còn cần ở triển khai / demo | Đánh giá thiết kế |
|---|---|---|---|
| TC1 Phân tích và thiết kế (1.5) | Quy tắc nghiệp vụ, 31 Use Case + đặc tả, ERD 35 bảng nghiệp vụ + từ điển, kiến trúc, 7 sơ đồ tuần tự, API | Cập nhật README/báo cáo theo thiết kế | Đáp ứng |
| TC2 Kiến trúc Microservices (1.5) | 6 service theo năng lực, database-per-service, Gateway, Saga, outbox, phân tích coupling/autonomy | Mã đúng ranh giới; thêm Notification | Đáp ứng |
| TC3 Chức năng và nghiệp vụ (1.5) | 104 tiêu chí nghiệm thu đo được, luồng ngoại lệ | Triển khai và chạy AC | Thiết kế đủ; chưa kiểm chứng |
| TC4 Giao tiếp và tích hợp (1.0) | Ma trận giao tiếp, hợp đồng VNPay 2.1.0, SMTP, ngrok | Kiểm thử V00–V11 và bằng chứng SMTP ở báo cáo nghiệm thu | PAY/IPN/Return và một luồng Gmail HTTPS **PASS thực tế**. QueryDR **BLOCKED** |
| TC5 Dữ liệu và bảo mật (1.0) | Ràng buộc hai trị, JWT + refresh, RBAC, sở hữu tài nguyên, nội bộ, token, PII | Triển khai, kiểm quyền bằng test | Đáp ứng |
| TC6 Đóng gói và triển khai (1.0) | Compose 6 service + hạ tầng, profile, healthcheck, thứ tự khởi động, kế hoạch migration | Thêm container Notification, Alembic, ngrok | Thiết kế đủ |
| TC7 Giám sát (1.0) | Chỉ số kỹ thuật + nghiệp vụ, log có request ID, dashboard nghiệp vụ | Thêm metric, dashboard | Thiết kế đủ |
| TC8 Kiểm thử và chất lượng mã (0.5) | AC đo được, ca kiểm CHECK, danh sách kiểm thử tích hợp | Bộ test tự động mới | Chưa đánh giá được |
| TC9 Báo cáo, demo, hỏi đáp (1.0) | Câu hỏi phản biện ở cả 4 tài liệu, sơ đồ trình bày được | Slide, kịch bản demo | Chuẩn bị tốt; chưa đánh giá |

---

## 13. Sơ đồ

Thư mục [`docs/diagrams/architecture/`](diagrams/architecture/). Sơ đồ kiến trúc baseline `docs/diagrams/02. Kien Truc Microservices.drawio.png` **giữ nguyên**.

| File | Nội dung |
|---|---|
| `BookStore3P_Architecture.drawio` | Nguồn chỉnh sửa, 10 trang |
| `ARCH-01_TongQuan.png` | Tổng quan: trình duyệt, ngrok, Gateway, 6 service, 6 database, VNPay, Gmail, Mailpit, giám sát; đường IPN/Return thật |
| `ARCH-02_GiaoTiep.png` | Giao tiếp liên service: HTTP đồng bộ (S1–S9), outbox (A1–A6), ngoài (X1–X4) |
| `ARCH-03_TrienKhai.png` | Triển khai Docker Compose: container, cổng, mạng, volume, profile, thứ tự khởi động |
| `SEQ-01_DangKy_XacMinh.png` | Đăng ký, xác minh email, gửi lại thư |
| `SEQ-02_Checkout_COD.png` | Checkout COD: Saga, bù trừ, outbox, phục hồi |
| `SEQ-03_Checkout_VNPay_IPN.png` | Checkout VNPay, IPN, Return, ghi nhận thanh toán |
| `SEQ-04_ThanhToanLai_DoiSoat_HetHan.png` | Thanh toán lại, QueryDR, hết hạn T0+30/35 |
| `SEQ-05_Huy_TienDenMuon_ThuTrung.png` | Hủy đơn đã trả, tiền đến muộn, thu trùng, hoàn tiền |
| `SEQ-06_BanGiao_GiaoHang_COD.png` | Bàn giao, giao thành công, đối soát COD |
| `SEQ-07_GiaoThatBai_HangHoan_HoanTien.png` | Giao thất bại, chuyển hoàn, nhập lại kho, hoàn tiền |
| `BookStore3P_Architecture.pdf` | 10 trang A3 ngang, vector |

**Kiểm tra:** *cấu trúc* — 10 trang draw.io parse XML hợp lệ, PNG nhúng đúng trang; kiểm tự động không chồng hình, đường không cắt qua hình, không giao cắt, không chồng đoạn, chữ vừa hình, nhãn không đè hình, chú giải không đè hình: **0 lỗi**. *Bằng mắt* — xem trực tiếp 10 PNG; PDF dựng bằng pdf.js và xem cả 10 trang; file draw.io mở bằng draw.io viewer cho trang tổng quan và một trang tuần tự (mục kiểm tra trong báo cáo bàn giao).

---

## 14. Rủi ro và vấn đề còn mở

| Mã | Rủi ro / vấn đề | Ảnh hưởng | Xử lý |
|---|---|---|---|
| R-01 | QueryDR unsigned 99, quyền và endpoint dành cho merchant2 cần xác nhận | Không có kết quả đủ điều kiện áp dụng | BLOCKED, giữ trust tắt. V05/V06/V11 ở báo cáo nghiệm thu |
| R-02 | PAY/IPN/Return và Gmail đã chạy với merchant2 qua HTTPS | Bằng chứng trong phạm vi giao dịch Sandbox và tài khoản đã kiểm | PASS thực tế cho mẫu ở báo cáo nghiệm thu |
| R-03 | URL ngrok miễn phí đổi mỗi lần chạy | IPN gửi tới URL cũ | Cập nhật `PUBLIC_BASE_URL` và IPN URL trước demo; hoặc tên miền ngrok cố định |
| R-04 | PostgreSQL là điểm lỗi chung | Toàn hệ thống ngừng ghi | Chấp nhận ở phạm vi đồ án; giải thích AD-08 |
| R-05 | Token nội bộ dùng chung (baseline) | Lộ một token → gọi được mọi API nội bộ | Mục tiêu: token theo cặp gọi; mạng nội bộ không mở ra host |
| R-06 | HS256 dùng chung khóa | Service bị chiếm có thể cấp token | SHOULD RS256 (AD-12) |
| R-07 | `vnp_TransactionNo` chưa rõ phạm vi duy nhất | Có thể bỏ sót xung đột | UNIQUE + cờ CONFLICT; E-28 |
| R-08 | Bộ hẹn giờ/worker dựa trên đồng hồ máy chủ | Lệch giờ → hết hạn sai vài giây | A-07; đồng bộ giờ hệ điều hành |
| R-09 | Thiết kế chưa chạy (DDL, endpoint, worker) | Lỗi phát hiện muộn | Phase 06 kiểm từng phần bằng test; Design Review Gate trước khi viết mã |
| R-10 | Checkout phụ thuộc Auth (S9) | Auth ngừng → không đặt được hàng (`503`), dù chưa giữ gì | Chấp nhận: không được đặt hàng khi không kiểm được tài khoản và địa chỉ; Auth là service nhẹ |
| R-11 | Lease 30 s ngắn hơn một lần gửi bị treo bất thường | Gửi trùng | Timeout HTTP 3–5 s ≪ 30 s; bên nhận idempotent |
| R-12 | Lệnh hủy thư token đến muộn | Thư cũ có thể vẫn được gửi | Token cũ đã vô hiệu ở Auth; nêu rõ giới hạn (BR-NTF-15) |
| O-04, O-05 | Gmail; công nghệ seminar (đã xác nhận: VNPay Sandbox, Python/FastAPI) | — | O-04 như Phase 02; credentials Seminar NOT VERIFIED (mục VNPay) |

---

## 15. Câu hỏi phản biện kiến trúc SOA

| # | Câu hỏi | Trả lời ngắn |
|---|---|---|
| Q1 | Vì sao 6 service mà không 3 hay 10? | Mỗi service là một năng lực nghiệp vụ có dữ liệu và quy tắc riêng (mục 3.1). Gộp làm mất ranh giới sở hữu; tách thêm biến giao dịch cục bộ thành giao dịch phân tán (Inventory, Voucher) mà không có lợi ích ở quy mô đồ án. |
| Q2 | Một PostgreSQL chung có còn là database-per-service? | Có về mặt logic: 6 database, 6 role, không truy cập chéo, đổi sang instance riêng chỉ bằng cấu hình. Về vận hành là điểm lỗi chung — chấp nhận và nêu rõ (AD-08). |
| Q3 | Không có message broker thì giao tiếp bất đồng bộ bằng gì? | Transactional outbox: sự kiện ghi cùng transaction nghiệp vụ, worker gửi HTTP sau commit, thử lại đến khi bên nhận xác nhận. Không mất lệnh khi bên nhận ngừng; không cần thêm hạ tầng. |
| Q4 | Outbox có bảo đảm thứ tự không? | Có theo từng đối tượng: `aggregate_seq` cấp khi giữ khóa đối tượng, worker chỉ gửi sự kiện kế tiếp khi sự kiện trước đã được xác nhận. Không dựa vào `id` tự tăng vì không phản ánh thứ tự commit. |
| Q5 | Nếu worker gửi hai lần thì sao? | Bên nhận idempotent theo khóa tự nhiên (PK phiếu giữ kho, UNIQUE order_id/attempt_id/event_key); lần hai trả `200` không tác động. |
| Q6 | Checkout lỗi giữa chừng thì tiền và kho thế nào? | Một transaction (TX-F) ghi đơn `FAILED`, khóa idempotency `FAILED`, gỡ khóa giỏ và lệnh trả kho vào outbox; lệnh được gửi đến khi Catalog nhận, kể cả khi Catalog đang ngừng. Voucher và giỏ không đổi; tiền chưa thu vì lần thử chỉ tạo sau khi đơn đã lưu. Order chết giữa chừng → worker REC-01 làm đúng TX-F đó sau 2 phút. |
| Q7 | Có giao dịch ACID xuyên service không? | Không. Mỗi bước là transaction cục bộ; nhất quán liên service là "sau phục hồi". Những gì phải "luôn đúng" (tiền đơn, tồn ≥ 0, không thu trùng) nằm gọn trong một database và được ràng buộc ở đó. |
| Q8 | Order gọi Catalog và Catalog cũng gọi Order — có vòng lặp, deadlock? | Hai chiều ở mức service nhưng không có chuỗi quay vòng trong một request; không giữ khóa khi gọi mạng; độ sâu chuỗi đồng bộ 1 (mục 5.2). |
| Q9 | Vì sao IPN mà không dùng Return URL để xác nhận thanh toán? | Return đi qua trình duyệt, có thể không tới hoặc bị sửa; IPN là lời gọi máy chủ–máy chủ có chữ ký và cơ chế gọi lại (tài liệu VNPay). Return chỉ hiển thị. |
| Q10 | IPN tới khi Order đang ngừng? | Payment ghi lần thử `PAID` và sự kiện outbox trong một transaction rồi trả `00`; Order nhận sự kiện khi sống lại. VNPay không phải gọi lại. |
| Q11 | Khách thanh toán hai lần cho một đơn? | Database chặn hai lần thử mở cùng lúc; nếu vẫn có hai lần `PAID`, chỉ một được tính (UNIQUE `counted_attempt_id`), lần kia là khoản dư có đúng một yêu cầu hoàn. |
| Q12 | Ai đảm bảo một service không gọi API nội bộ của service khác từ Internet? | Gateway chặn `/internal/*`; service không mở cổng ra host; bên nhận kiểm token nội bộ. |
| Q13 | Mỗi service tự kiểm JWT có trùng lặp không? | Có chủ ý: không tin mạng nội bộ, service tự chủ khi Gateway cấu hình sai; thư viện dùng chung, chi phí nhỏ. |
| Q14 | Làm sao lần theo một lỗi đi qua 3 service? | `X-Request-ID` từ Gateway đi theo lời gọi nội bộ và sự kiện outbox; log JSON có `request_id`. |
| Q15 | Grafana cho biết điều gì về nghiệp vụ? | Đơn treo, giao dịch chưa rõ, outbox tồn đọng, thư lỗi, hoàn tiền chờ, COD chưa đối soát — đúng các điểm cần người vận hành can thiệp. |
| Q16 | Hệ thống có thật sự tích hợp VNPay, Gmail chưa? | Hai giao dịch VNPay có IPN và Return hợp lệ. Một giao dịch đã nhận email xác thực và email xác nhận thanh toán qua Gmail SMTP. QueryDR thật còn BLOCKED. |
| Q17 | Thêm Kubernetes có giúp gì? | Không cần cho một máy và một nhóm sinh viên; Compose đủ cho build, chạy, healthcheck, thứ tự khởi động. |
| Q18 | Đổi quy tắc phí vận chuyển ảnh hưởng service nào? | Chỉ Shipping (cấu hình phí); Order nhận phí qua API và chụp vào đơn. |
| Q19 | Order lấy địa chỉ giao hàng từ đâu? Có đọc database của Auth không? | Không. Order gọi API nội bộ của Auth với `address_id`; Auth chỉ trả địa chỉ thuộc đúng khách, kèm phiên bản để phát hiện địa chỉ bị sửa sau bước xem trước. |
| Q20 | Worker outbox chết giữa lúc gửi thì sự kiện có bị kẹt không? | Không: lease hết hạn sau 30 s, worker khác nhận lại; sự kiện có thể gửi hai lần nhưng bên nhận idempotent; thứ tự theo đối tượng vẫn giữ. |
| Q21 | Token xác minh có lộ trong log không? | Token nằm ở fragment `#` nên không tới máy chủ; trang gửi token trong thân POST; Nginx ghi URI không có query; liên kết bị xóa khỏi outbox và thư sau khi xong. |
