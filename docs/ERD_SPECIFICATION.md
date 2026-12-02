# BookStore3P — Đặc tả mô hình dữ liệu (ERD, Phase 04)

> **Trạng thái:** Phase 04 — **PASS ở mức thiết kế** (Architect, 01/12/2026; vòng trước CONDITIONAL PASS → sửa A1–A4). **Ngày:** 30/11/2026. Cập nhật theo [`DESIGN_REVIEW_GATE.md`](DESIGN_REVIEW_GATE.md) (D-40 … D-46). **Software Architect phê duyệt ngày 01/12/2026 — thiết kế đóng băng.**
> **Nguồn:** [`BUSINESS_RULES.md`](BUSINESS_RULES.md), [`USE_CASE_SPECIFICATION.md`](USE_CASE_SPECIFICATION.md), [`BUSINESS_DOMAIN_AUDIT.md`](BUSINESS_DOMAIN_AUDIT.md), model SQLAlchemy và `infra/postgres/init-databases.sh` ở baseline `dc88e72`, ERD baseline `docs/diagrams/erd.drawio`.
> **Sơ đồ:** [`docs/diagrams/erd/`](diagrams/erd/) — draw.io 7 trang, 7 PNG (nhúng dữ liệu draw.io), 1 PDF A3.
> Tài liệu **chỉ thiết kế**: không sửa mã nguồn, không đổi schema thật, không chạy migration. Mọi DDL trong tài liệu là phác thảo **chưa chạy**.

## 1. Cách đọc

| Ký hiệu | Ý nghĩa |
|---|---|
| **[HT]** / **[MT]** | Hiện trạng baseline `dc88e72` / thiết kế mục tiêu |
| PK, FK, UQ | Khóa chính, khóa ngoại vật lý (cùng database), duy nhất |
| REF | Tham chiếu **logic** sang database khác: chỉ lưu mã (UUID), **không có FK** |
| `?` sau kiểu (trên sơ đồ) | Cột cho phép NULL |
| Crow's foot | `‖` đúng một · `o|` không hoặc một · `o<` không hoặc nhiều · `|<` một hoặc nhiều |
| Nét liền / nét đứt | FK vật lý / tham chiếu logic liên database |

**Mức bảo đảm** của mỗi ràng buộc — tài liệu không tuyên bố database bảo đảm điều mà thực tế do nghiệp vụ kiểm:

| Mức | Nghĩa |
|---|---|
| **DB** | Ràng buộc khai báo (PK, FK, UNIQUE, UNIQUE một phần, CHECK, NOT NULL) — database từ chối dữ liệu sai |
| **DB-TRG** | Trigger trong database (chặn sửa/xóa, chặn quay lại trạng thái) |
| **TX** | Transaction của service: khóa dòng (`SELECT … FOR UPDATE`), cập nhật có điều kiện (`UPDATE … WHERE status = …`), ghi nhiều bảng cùng lúc |
| **APP** | Logic ứng dụng kiểm trước khi ghi (không có cơ chế database tương ứng) |
| **REC** | Đúng **sau phục hồi**: outbox, worker, đối soát (BUSINESS_RULES mục 8, loại "Sau phục hồi") |

**Logic ba trị.** Trong PostgreSQL, `CHECK` chỉ từ chối khi biểu thức là `FALSE`; kết quả `UNKNOWN` (do so sánh với `NULL`) được **chấp nhận**. Vì vậy mọi `CHECK` trong tài liệu được viết **hai trị**: cột cho phép `NULL` luôn được xử lý tường minh bằng `IS NULL`/`IS NOT NULL`. Đã kiểm tự động: 123 `CHECK` (113 tên khác nhau — 5 `CHECK` của `outbox_events` lặp ở auth_db, order_db, payment_db; khóa ngoại kép `fk_refunds_attempt_amount` không tính là CHECK) được đánh giá với các tổ hợp giá trị (kể cả `NULL`) bằng bộ đánh giá logic ba trị của SQLite — **0** biểu thức có thể cho `UNKNOWN`; thêm 42 ca chấp nhận/từ chối có chủ đích đều đúng. Đây là kiểm tra logic biểu thức, **chưa** phải chạy trên PostgreSQL (D-01); kiểm trên PostgreSQL 16 thuộc P6-00 (`IMPLEMENTATION_PLAN.md`). **Kết quả P6-00:** DDL sinh từ mô hình này chạy trên PostgreSQL 16.16; 123 CHECK và 27 FK khớp từng tên giữa tài liệu, DDL và catalog; 42/42 ca CHECK đúng trên ràng buộc đã triển khai ([`P6_00_VERIFICATION_REPORT.md`](P6_00_VERIFICATION_REPORT.md)).

**UNIQUE constraint và UNIQUE INDEX.** Tài liệu phân biệt: *UNIQUE constraint* (khai báo trên cột/tổ hợp cột, đặt tên, làm đích được cho FK, dùng được `ON CONFLICT ON CONSTRAINT`); *UNIQUE INDEX biểu thức* như `lower(name)` (bảo đảm duy nhất không phân biệt hoa thường nhưng không phải constraint, không làm đích FK); *UNIQUE INDEX một phần* có `WHERE` (chỉ ràng buộc các dòng thỏa điều kiện; `INSERT … ON CONFLICT` phải lặp lại đúng vị từ `WHERE` để PostgreSQL suy ra chỉ mục).

---

## 2. Quyền sở hữu dữ liệu và triển khai

**Database-per-service:** mỗi service sở hữu đúng một logical database; service khác **không** kết nối, không đọc, không ghi database đó. Liên kết giữa các database chỉ là **mã tham chiếu logic** (UUID), truy cập qua API hoặc sự kiện.

**Triển khai trong phạm vi đồ án:** một PostgreSQL 16 instance (container `postgres` hiện có), **6 logical database**, mỗi database có **một role riêng** là owner; `REVOKE ALL … FROM PUBLIC` như `init-databases.sh` hiện tại. Mỗi service chỉ nhận chuỗi kết nối tới database của mình. Không có FK xuyên database vì PostgreSQL không hỗ trợ FK giữa hai database, và vì ràng buộc như vậy sẽ buộc các service triển khai, sao lưu, nâng cấp cùng nhau — trái nguyên tắc SOA.

| Database | Service sở hữu | Role | Số bảng | Bảng | So với [HT] |
|---|---|---|---|---|---|
| `auth_db` | Auth & User | `auth_user` | 6 | `users`, `addresses`, `account_tokens`, `refresh_sessions`, `login_attempts`, `outbox_events` | 2 → 6 bảng |
| `catalog_db` | Catalog & Inventory | `catalog_user` | 10 | `categories`, `publishers`, `authors`, `books`, `book_authors`, `reviews`, `review_moderations`, `inventory_logs`, `stock_reservations`, `stock_reservation_items` | 4 → 10 bảng |
| `order_db` | Cart & Order | `order_user` | 10 | `carts`, `cart_items`, `orders`, `order_items`, `order_status_history`, `vouchers`, `voucher_redemptions`, `order_refund_requests`, `idempotency_keys`, `outbox_events` | 5 → 10 bảng |
| `payment_db` | Payment | `payment_user` | 6 | `payment_attempts`, `payment_attempt_requests`, `cod_records`, `refunds`, `payment_logs`, `outbox_events` | 2 → 6 bảng nghiệp vụ + 2 bảng lưu trữ |
| `shipping_db` | Shipping | `shipping_user` | 2 | `shipments`, `tracking_events` | 2 → 2 bảng |
| `notification_db` | Notification | `notification_user` | 1 | `notifications` | Mới (database mới) |

**Tổng:** 35 bảng nghiệp vụ, 28 khóa ngoại vật lý trong các bảng nghiệp vụ (26 một cột và 2 khóa ngoại kép), cùng hai bảng lưu trữ legacy, 30 cột tham chiếu logic liên database.

**Quy ước chung**

| Hạng mục | Quy ước | Lý do |
|---|---|---|
| Khóa chính | `UUID` mặc định `gen_random_uuid()` (có sẵn từ PostgreSQL 13); `BIGINT IDENTITY` cho bảng chỉ thêm, khối lượng lớn, cần thứ tự (outbox, lịch sử, nhật ký) | UUID sinh được ở mọi service, không lộ số lượng; giữ như baseline. IDENTITY cho thứ tự ghi ổn định |
| Tiền | `BIGINT`, đơn vị **đồng VND**, không số lẻ, không `FLOAT`/`REAL` | Tránh sai số làm tròn; `BIGINT` đủ cho số tiền × 100 gửi VNPay và tổng dashboard. Baseline dùng `INTEGER` → mở rộng kiểu (an toàn) |
| Thời gian | `TIMESTAMPTZ` lưu UTC; hiển thị GMT+7 | Hạn thanh toán, đối soát cần mốc tuyệt đối (A-07) |
| Giá trị liệt kê | `VARCHAR` + `CHECK (… IN (…))` | Thêm giá trị bằng một migration đơn giản; nhất quán baseline. Không dùng `ENUM` của PostgreSQL |
| Xóa | Không xóa cứng dữ liệu nghiệp vụ (sách, đơn, tiền, đánh giá); `ON DELETE RESTRICT` cho dữ liệu tài chính/kiểm toán; `CASCADE` chỉ cho thành phần thuần của một thực thể (địa chỉ, token, phiên, dòng giỏ, sách–tác giả) | Giữ lịch sử, chống xóa nhầm |
| Cập nhật khóa | Không đổi khóa chính (UUID bất biến); FK dùng `ON UPDATE NO ACTION` | — |
| Cột thời gian | `created_at`, `updated_at` (trừ bảng chỉ thêm chỉ có `created_at`) | Truy vết |
| Đặt tên | `snake_case`; ràng buộc `pk_`, `fk_`, `uq_`, `ck_`, chỉ mục `ix_` | Đọc được trong thông báo lỗi |

---

## 3. Quyết định thiết kế

| # | Quyết định | Lý do (nghiệp vụ · kiến trúc) | Phương án bị loại |
|---|---|---|---|
| E-01 | **Chốt O-11:** `authors` + `book_authors` (nhiều-nhiều) với `role` (`AUTHOR`/`TRANSLATOR`) và `position` | Sách nhiều tác giả, người dịch, thứ tự hiển thị (BR-CAT-05); tìm theo từng tên. Đạt 1NF (không lưu danh sách trong một cột) | Chuỗi `author` như baseline (vi phạm 1NF, không tìm theo từng người); bảng `translators` riêng (trùng cấu trúc) |
| E-02 | `authors` **không** duy nhất theo tên; có `disambiguation` | Hai người trùng tên là hai bản ghi; gộp sai làm hỏng trang tác giả. Admin chọn tác giả có sẵn hoặc tạo mới khi nhập sách | UNIQUE theo tên (đồng nhất sai) |
| E-03 | `books.isbn13 CHAR(13)` chuẩn hóa + `UNIQUE` + `CHECK is_valid_isbn13()` | ISBN là định danh ấn bản (BR-CAT-01/02); checksum ở database chặn dữ liệu sai từ mọi đường ghi | Chỉ kiểm ở ứng dụng; `VARCHAR(20)` tự do như baseline |
| E-04 | Tồn kho: chỉ lưu **tồn có thể bán** (`books.stock_quantity`); tồn đang giữ = Σ phiếu `HELD` (tính khi cần) | 3NF: không lưu giá trị suy ra; tránh hai con số lệch nhau | Lưu thêm `reserved_quantity` (dư thừa, dễ lệch) |
| E-05 | Phiếu giữ kho tách **đầu phiếu** (`stock_reservations`, PK = `order_id`) và **dòng** (`stock_reservation_items`) | Trạng thái thuộc cả phiếu (BR-INV-07); phiếu `RELEASED` **không dòng** là dấu đã hủy chặn lệnh giữ đến muộn (BR-INV-08) | Một bảng dòng có trạng thái (không biểu diễn được dấu đã hủy không dòng) |
| E-06 | `delivered_at` đặt trên **đầu phiếu** giữ kho, không trên dòng | Một đơn giao một lần (A-02) → thời điểm giao phụ thuộc mã đơn, không phụ thuộc (đơn, sách): 3NF. Đã đồng bộ BR-INV-16 | Cột trên từng dòng (lặp giá trị) |
| E-07 | `inventory_logs` có `quantity` và `available_change` riêng + `CHECK` dấu theo loại; `UNIQUE (order_id, book_id, movement_type)` một phần | Tiêu thụ và ghi hỏng không đổi tồn có thể bán (BR-INV-09); database chặn giữ/trả/tiêu thụ/nhập lại **trùng** | Một cột `change_amount` (không phân biệt "0 vì tiêu thụ" với dữ liệu sai) |
| E-08 | Thanh toán tách `payment_attempts` (VNPay) và `cod_records` (COD) | Hai vòng đời khác nhau (mục 6.2, 6.3 BUSINESS_RULES); bảng `payments` baseline trộn hai loại khiến `CHECK` trạng thái lỏng | Giữ một bảng có `method` |
| E-09 | **Lần thử được tính** lưu ở `orders.counted_attempt_id` (order_db) | Vai trò được tính/khoản dư do Order quyết định (BR-PAY-12). Một cột → tối đa một lần được tính **theo cấu trúc** | Cờ `is_counted` trên `payment_attempts` (Payment không biết trạng thái đơn) |
| E-10 | `UNIQUE (order_id) WHERE status IN ('PENDING','UNCERTAIN')` trên `payment_attempts` | INV-D-03 do database bảo đảm, kể cả hai yêu cầu "Thanh toán" đồng thời | Kiểm ở ứng dụng (có khe hở cạnh tranh) |
| E-11 | `refunds.attempt_id UNIQUE` + **FK kép** `(attempt_id, amount) → payment_attempts (id, amount)` | Một hoàn tiền mỗi lần thử (INV-D-07); số tiền hoàn luôn bằng số tiền lần thử (INV-M-05) — do database bảo đảm | Lưu số tiền tự do; kiểm ở ứng dụng |
| E-12 | `vouchers.redeemed_count` + `CHECK redeemed_count <= usage_limit_total`; tăng bằng `UPDATE … WHERE redeemed_count < usage_limit_total` | Không vượt tổng lượt khi đặt hàng đồng thời (INV-D-06); cập nhật có điều kiện vừa khóa dòng vừa kiểm | Đếm `COUNT(*)` không khóa (vượt lượt khi đồng thời) |
| E-13 | Ảnh chụp voucher trên `voucher_redemptions`; `orders.discount_amount` lặp `voucher_redemptions.discount_amount` | BR-VOU-10; `CHECK` tổng tiền đơn kiểm được trong **một dòng** | Tính giảm giá từ voucher hiện tại (sai khi voucher đổi) |
| E-14 | Khóa checkout là cột `carts.checkout_order_id` (+ thời điểm), lấy bằng cập nhật có điều kiện | BR-CHK-03 không giữ transaction mở trong khi gọi Catalog/Shipping (Saga có lời gọi mạng) | `SELECT … FOR UPDATE` suốt Saga (giữ khóa lâu, nghẽn) |
| E-15 | Transactional outbox **cùng cấu trúc** ở auth_db, order_db, payment_db; thứ tự theo **`aggregate_seq`** cấp dưới khóa của đối tượng | BR-OBX-01/02. `BIGINT IDENTITY` cấp giá trị lúc INSERT nên **không** phản ánh thứ tự commit; số thứ tự theo đối tượng (cấp khi giữ khóa dòng đơn/người dùng hoặc `pg_advisory_xact_lock` theo đối tượng) + UNIQUE bảo đảm thứ tự và phát hiện lỗ hổng. Worker nhận việc bằng **lease** (`claim_token`, `locked_until`), không giữ khóa khi gửi HTTP, không bỏ qua sự kiện đầu hàng đợi (BR-OBX-08). Chi tiết: `MICROSERVICES_ARCHITECTURE.md` mục 6.2 | Message broker (ngoài phạm vi, C-03); sắp theo `id`; `FOR UPDATE SKIP LOCKED` giữ khóa suốt lúc gửi |
| E-16 | **Không** có bảng inbox; bên nhận idempotent bằng **khóa tự nhiên** | Mọi lệnh có khóa tự nhiên: PK phiếu giữ kho, `UNIQUE order_id` của vận đơn/COD, `UNIQUE attempt_id` của hoàn tiền, `UNIQUE event_key` của thư, cập nhật có điều kiện. Bớt một bảng ở 5 service | Bảng `processed_events` ở mỗi service (trùng chức năng) |
| E-17 | **Dấu đã hủy** (tombstone) cho lệnh hủy đến trước lệnh tạo: `is_tombstone` trên `stock_reservations`, `cod_records`, `shipments`, `notifications` | BR-OBX-04; lệnh tạo đến sau đụng UNIQUE và bị bỏ qua | Xếp hàng chờ lệnh tạo (phức tạp, dễ treo) |
| E-18 | Bảng **chỉ thêm** có trigger chặn INSERT, UPDATE, DELETE và TRUNCATE: `order_status_history`, `inventory_logs`, `payment_logs`, `tracking_events`, `review_moderations` | INV-H-02…04 "Luôn đúng" cần bảo đảm ở database, không chỉ dựa vào mã | Chỉ quy ước trong mã |
| E-19 | `notifications.secret_link` tách khỏi `template_data` + `CHECK secret_link IS NULL OR status = 'PENDING'` | BR-NTF-15: liên kết chứa token chỉ tồn tại khi chờ gửi — database bảo đảm | Liên kết nằm trong JSON (không kiểm được) |
| E-20 | Token và refresh token chỉ lưu **SHA-256**; `UNIQUE (user_id, purpose) WHERE còn hiệu lực`; `refresh_sessions.previous_session_id UNIQUE` | Lộ database không lộ token; chỉ token mới nhất hiệu lực; một phiên chỉ xoay vòng một lần (chặn làm mới song song) | Lưu token gốc; JWT không thu hồi |
| E-21 | Điểm đánh giá lưu `rating_sum` + `rating_count` (không lưu điểm trung bình) | Dư thừa có chủ đích cho trang danh sách; tổng nguyên không trôi số khi làm tròn; `CHECK` nhất quán | Tính `AVG` mỗi lần hiển thị (chậm ở danh sách); lưu số thực |
| E-22 | `books.search_text` không dấu do ứng dụng tính khi ghi | Tìm không dấu (SHOULD) mà không phụ thuộc extension; `pg_trgm` là tùy chọn khi dữ liệu lớn | Extension `unaccent` bắt buộc |
| E-23 | Quy tắc phí vận chuyển, danh sách 34 tỉnh/thành là **cấu hình trong mã** Shipping (như baseline), không thành bảng | Thay đổi hiếm, không có màn hình quản trị trong phạm vi | Bảng biểu phí (không có Use Case quản lý) |
| E-24 | `login_attempts` (SHOULD) lưu hash email và HMAC IP, xóa sau 1 ngày | Giới hạn đăng nhập sai (BR-AUTH-05) mà không lưu dữ liệu cá nhân của người lạ | Lưu email/IP gốc; Redis (thêm hạ tầng) |
| E-25 | Admin là `users.role = 'admin'`; không bảng Admin riêng | Cùng cơ chế đăng nhập, JWT (BR-AUTH-11) | Bảng tách (trùng cột) |
| E-26 | `orders.counted_attempt_id` **UNIQUE** + `counted_attempt_amount` với `CHECK` bằng tổng đơn | Một lần thử không thể được tính cho hai đơn (DB); số tiền được tính phải đúng tổng đơn (DB). Lần thử **thuộc đúng đơn** là ràng buộc xuyên database → TX: Order chỉ chấp nhận sự kiện `PAID` có `order_id` trùng đơn đang khóa | Không có kiểm tra (sai đơn/sai tiền lọt qua) |
| E-27 | Kết quả kiểm hàng hoàn lưu cả trên `stock_reservation_items` (Catalog) và `order_items` (Order) với `CHECK` nhập lại + hỏng = số lượng | Catalog tự bảo đảm không nhập lại vượt số đã tiêu thụ, không phụ thuộc dữ liệu Order gửi | Chỉ tin số liệu trong lệnh |
| E-28 | UNIQUE số giao dịch đã ghi tiền | IPN, QueryDR và Admin dùng chung khóa và chỉ mục UNIQUE; mâu thuẫn đưa vào đối soát. Phạm vi số của provider chờ V-10 | D-58 |
| E-29 | Voucher hợp lệ nhưng mức giảm sau làm tròn **= 0** → không áp dụng, **không** tạo lượt dùng | Không tiêu hao lượt của khách cho mức giảm 0 đồng; `CHECK discount_amount > 0` trên lượt dùng | Tạo lượt dùng 0 đồng |
| E-30 | `order_db.order_refund_requests` (PK `attempt_id`): Order lưu mọi yêu cầu hoàn **do chính nó phát ra**, cùng transaction với lệnh outbox | `payment_status` của đơn (BR-PAY-11) tính được trong order_db, đúng khi có nhiều khoản dư; không có lúc nào Order coi là "đã hoàn hết" khi một yêu cầu còn đang trên đường; không đọc payment_db | Gửi kèm số yêu cầu còn mở trong sự kiện từ Payment (phụ thuộc thứ tự, khó chứng minh đúng) |
| E-31 | `payment_db.cod_records.user_id` (chép từ lệnh tạo COD) | Payment tự kiểm chủ sở hữu cho `GET /api/v1/payments/orders/{order_id}` trong database của mình (INV-A-01), giống `payment_attempts.user_id` | Hỏi Order mỗi lần xem (thêm phụ thuộc đồng bộ); không kiểm |
| E-32 | Outbox có trạng thái `SKIPPED` và cột `completed_at` (thay `dispatched_at`) | Sự kiện thư chứa token đã hết hạn trước khi gửi được thì rời hàng đợi mà không gửi, liên kết bị xóa ngay (BR-OBX-07) | Gửi thư chứa token đã biết là hết hiệu lực; giữ liên kết trong payload vô thời hạn |
| E-33 | Địa chỉ trên đơn là **ảnh chụp** do Auth trả theo `address_id` thuộc khách (API nội bộ), không có cột tham chiếu `address_id` | Đơn không đổi khi khách sửa/xóa địa chỉ sau này; Order không đọc auth_db; không tin địa chỉ từ trình duyệt (BR-CHK-01/02) | Lưu `address_id` và đọc lại khi hiển thị (đơn cũ đổi theo sổ địa chỉ) |

---

## 4. Sơ đồ

Thư mục [`docs/diagrams/erd/`](diagrams/erd/). Ký pháp **crow's foot** thống nhất, chú giải trên mỗi trang. Sơ đồ chi tiết vẽ đường nét liền cho FK vật lý, nét đứt màu cam cho tham chiếu logic tới bảng của database khác (hộp xám nét đứt). Mỗi PNG nhúng trang draw.io tương ứng. ERD baseline `docs/diagrams/erd.drawio`, `erd.drawio.png` **giữ nguyên** để đối chiếu.

| File | Nội dung |
|---|---|
| `BookStore3P_ERD.drawio` | Nguồn chỉnh sửa, 7 trang |
| `ERD-00_TongQuan.png` | Tổng quan: 6 vùng sở hữu dữ liệu, 35 bảng nghiệp vụ, tham chiếu logic liên database (có tên cột) |
| `ERD-01_auth_db.png` | auth_db: đầy đủ cột, khóa, ràng buộc chính |
| `ERD-02_catalog_db.png` | catalog_db |
| `ERD-03_order_db.png` | order_db |
| `ERD-04_payment_db.png` | payment_db |
| `ERD-05_shipping_db.png` | shipping_db |
| `ERD-06_notification_db.png` | notification_db |
| `BookStore3P_ERD.pdf` | 7 trang A3 ngang, vector, để trình bày/in |

**Kiểm tra sơ đồ:** tự động trên cả 7 trang — bảng không chồng nhau, đường nối không cắt qua bảng, không giao cắt, không chồng đoạn: **0 lỗi**; XML draw.io hợp lệ (đã parse); 7 PNG xem trực tiếp; PDF dựng lại bằng pdf.js và xem cả 7 trang; file draw.io mở bằng draw.io viewer cho trang tổng quan và trang shipping_db (bố cục, ký pháp, cột khớp PNG).

---

## 5. Từ điển dữ liệu

Mỗi bảng: mục đích, so với baseline, cột (kiểu, NULL, mặc định, khóa, mô tả), ràng buộc và chỉ mục. Tiền: VND (đồng). Thời gian: `TIMESTAMPTZ` (UTC).

### 5.1. `auth_db` — Auth & User

#### `auth_db.users`

Tài khoản Khách hàng và Admin. **Sửa** (baseline `users`).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã người dùng |
| `email` | VARCHAR(150) | không |  | UQ | Email đăng nhập, lưu chữ thường (BR-AUTH-01) |
| `password_hash` | VARCHAR(255) | không |  |  | Hash mật khẩu (bcrypt); không lưu mật khẩu gốc |
| `full_name` | VARCHAR(120) | không |  |  | Họ tên |
| `phone` | VARCHAR(20) | có |  |  | SĐT 10 số; ứng dụng bắt buộc khi đăng ký mới; NULL chỉ còn ở dữ liệu cũ |
| `role` | VARCHAR(20) | không | `'customer'` |  | `customer` / `admin` (giữ giá trị baseline) |
| `is_active` | BOOLEAN | không | `true` |  | `false` = tài khoản bị khóa (COULD) |
| `email_verified_at` | TIMESTAMPTZ | có |  |  | NULL = chưa xác minh; có giá trị = đã xác minh (BR-AUTH-02) |
| `password_changed_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm đổi mật khẩu gần nhất (BR-AUTH-09) |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `updated_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm cập nhật cuối |

Ràng buộc và chỉ mục:

- **PK** `pk_users` (id)
- **UNIQUE constraint** `uq_users_email` (email)
- **CHECK** `ck_users_role`: `role IN ('customer','admin')` — Vai trò hợp lệ
- **CHECK** `ck_users_email_lower`: `email = lower(email)` — Email duy nhất không phân biệt hoa thường
- **CHECK** `ck_users_phone`: `phone IS NULL OR phone ~ '^0[0-9]{9}$'` — SĐT Việt Nam 10 số (tạo `NOT VALID`, xem migration)

#### `auth_db.addresses`

Sổ địa chỉ giao hàng của khách (tối đa 10, 0 hoặc đúng 1 mặc định). **Sửa** (baseline `addresses`).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã địa chỉ |
| `user_id` | UUID | không |  | FK → `users.id` | Chủ địa chỉ |
| `recipient_name` | VARCHAR(120) | không |  |  | Người nhận |
| `recipient_phone` | VARCHAR(20) | không |  |  | SĐT người nhận |
| `province` | VARCHAR(100) | không |  |  | Tỉnh/thành, chọn từ danh sách 34 đơn vị (cấu hình dùng chung với Shipping) |
| `ward` | VARCHAR(100) | không |  |  | Phường/xã |
| `street_address` | VARCHAR(255) | không |  |  | Số nhà, đường |
| `legacy_district` | VARCHAR(100) | có |  |  | Quận/huyện của địa chỉ cũ 3 cấp; NULL với địa chỉ mới (BR-AUTH-12) |
| `is_default` | BOOLEAN | không | `false` |  | Địa chỉ mặc định |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `updated_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm cập nhật cuối |

Ràng buộc và chỉ mục:

- **PK** `pk_addresses` (id)
- **FK** `fk_addresses_user_id`: `user_id` → `users(id)` ON DELETE CASCADE
- **UNIQUE INDEX một phần** `uq_addresses_one_default` (user_id) WHERE is_default — Tối đa **một** địa chỉ mặc định mỗi khách (BR-AUTH-12)
- **CHECK** `ck_addresses_phone`: `recipient_phone ~ '^0[0-9]{9}$'` — SĐT 10 số (tạo `NOT VALID`)
- **INDEX** `ix_addresses_user` (user_id) — Liệt kê sổ địa chỉ

#### `auth_db.account_tokens`

Token xác minh email và đặt lại mật khẩu; chỉ lưu hash. **Mới** (không có ở baseline).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã token (dùng trong `event_key` của thư) |
| `user_id` | UUID | không |  | FK → `users.id` | Chủ token |
| `purpose` | VARCHAR(20) | không |  |  | `EMAIL_VERIFICATION` / `PASSWORD_RESET` |
| `token_hash` | CHAR(64) | không |  | UQ | SHA-256 của token ngẫu nhiên ≥ 32 byte; token gốc không lưu |
| `expires_at` | TIMESTAMPTZ | không |  |  | Hạn: 24 giờ (xác minh), 30 phút (đặt lại) |
| `used_at` | TIMESTAMPTZ | có |  |  | Thời điểm dùng; dùng một lần |
| `superseded_at` | TIMESTAMPTZ | có |  |  | Thời điểm bị token mới thay thế |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo; dùng đếm giới hạn gửi |

Ràng buộc và chỉ mục:

- **PK** `pk_account_tokens` (id)
- **FK** `fk_account_tokens_user_id`: `user_id` → `users(id)` ON DELETE CASCADE
- **UNIQUE constraint** `uq_account_tokens_token_hash` (token_hash)
- **UNIQUE INDEX một phần** `uq_tokens_one_active` (user_id, purpose) WHERE used_at IS NULL AND superseded_at IS NULL — Chỉ **một** token còn hiệu lực mỗi mục đích (token mới nhất, BR-AUTH-03/08)
- **CHECK** `ck_tokens_purpose`: `purpose IN ('EMAIL_VERIFICATION','PASSWORD_RESET')`
- **CHECK** `ck_tokens_expiry`: `expires_at > created_at`
- **INDEX** `ix_tokens_rate` (user_id, purpose, created_at) — Đếm giới hạn gửi lại (60 giây, 5/ngày, 3/giờ)

#### `auth_db.refresh_sessions`

Phiên làm mới (refresh token 7 ngày, xoay vòng). **Mới** (không có ở baseline).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã phiên |
| `user_id` | UUID | không |  | FK → `users.id` | Chủ phiên |
| `token_hash` | CHAR(64) | không |  | UQ | SHA-256 của refresh token |
| `previous_session_id` | UUID | có |  | FK → `refresh_sessions.id`, UQ | Phiên bị thay thế khi xoay vòng; UQ: một phiên chỉ được xoay **một** lần |
| `expires_at` | TIMESTAMPTZ | không |  |  | Hạn 7 ngày |
| `revoked_at` | TIMESTAMPTZ | có |  |  | Thời điểm thu hồi |
| `revoke_reason` | VARCHAR(20) | có |  |  | `ROTATED`, `LOGOUT`, `PASSWORD_RESET`, `PASSWORD_CHANGED` |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm cấp |

Ràng buộc và chỉ mục:

- **PK** `pk_refresh_sessions` (id)
- **FK** `fk_refresh_sessions_user_id`: `user_id` → `users(id)` ON DELETE CASCADE
- **FK** `fk_refresh_sessions_previous_session_id`: `previous_session_id` → `refresh_sessions(id)` ON DELETE SET NULL
- **UNIQUE constraint** `uq_refresh_sessions_token_hash` (token_hash)
- **UNIQUE constraint** `uq_refresh_sessions_previous_session_id` (previous_session_id)
- **CHECK** `ck_sessions_reason`: `revoke_reason IS NULL OR revoke_reason IN ('ROTATED','LOGOUT','PASSWORD_RESET','PASSWORD_CHANGED')`
- **CHECK** `ck_sessions_revoked`: `(revoked_at IS NULL) = (revoke_reason IS NULL)` — Thu hồi phải có lý do
- **INDEX** `ix_sessions_active_user` (user_id) WHERE revoked_at IS NULL — Thu hồi mọi phiên khi đặt lại/đổi mật khẩu

#### `auth_db.login_attempts`

Lượt đăng nhập để giới hạn 5 lần sai/15 phút theo email + IP (SHOULD). **Mới** (không có ở baseline).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | BIGINT IDENTITY | không |  | PK | Mã lượt |
| `email_hash` | CHAR(64) | không |  |  | SHA-256 của email chữ thường (không lưu email của người lạ) |
| `ip_hash` | CHAR(64) | không |  |  | HMAC của địa chỉ IP |
| `succeeded` | BOOLEAN | không |  |  | Thành công hay không |
| `attempted_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm |

Ràng buộc và chỉ mục:

- **PK** `pk_login_attempts` (id)
- **INDEX** `ix_login_attempts_lookup` (email_hash, ip_hash, attempted_at) — Đếm lần sai trong 15 phút

#### `auth_db.outbox_events`

Transactional outbox (BR-OBX-01): sự kiện/lệnh gửi Notification, ghi cùng transaction với thay đổi nghiệp vụ; gửi tuần tự theo người dùng. **Mới** (không có ở baseline).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | BIGINT IDENTITY | không |  | PK | Khóa kỹ thuật; **không** dùng làm thứ tự (giá trị cấp lúc INSERT, không theo thứ tự commit) |
| `event_id` | UUID | không | `gen_random_uuid()` | UQ | Khóa duy nhất của sự kiện; bên nhận idempotent theo khóa này (BR-OBX-03) |
| `aggregate_type` | VARCHAR(30) | không |  |  | Loại đối tượng (người dùng) |
| `aggregate_id` | UUID | không |  |  | Mã đối tượng (người dùng hoặc đơn) |
| `aggregate_seq` | BIGINT | không |  |  | Số thứ tự tăng dần trong đối tượng, cấp = MAX + 1 khi đang giữ khóa của đối tượng; quyết định thứ tự gửi (BR-OBX-02). Phía phát không dùng lại số; bên nhận **không** được giả định dãy số liên tục, vì ngoại lệ D-47 có thể làm một đích thấy khoảng trống (D-60) |
| `event_type` | VARCHAR(60) | không |  |  | Ví dụ `RESERVATION_RELEASE`, `EMAIL_REQUESTED` |
| `destination` | VARCHAR(20) | không |  |  | Service nhận: Notification |
| `payload` | JSONB | không |  |  | Nội dung lệnh; liên kết chứa token bị xóa ngay khi gửi xong (BR-OBX-07) |
| `status` | VARCHAR(12) | không | `'PENDING'` |  | `PENDING` / `DISPATCHED` / `SKIPPED` (thư chứa token đã hết hạn trước khi gửi) |
| `claim_token` | UUID | có |  |  | Mã lần nhận việc (lease) của worker; kết quả chỉ ghi được khi còn đúng mã này |
| `locked_until` | TIMESTAMPTZ | có |  |  | Hết hạn lease; quá hạn → worker khác được nhận lại (worker chết không làm kẹt sự kiện) |
| `attempts` | INTEGER | không | `0` |  | Số lần gửi |
| `next_attempt_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm thử lại (lùi dần, tối đa cách 10 phút) |
| `last_error` | VARCHAR(500) | có |  |  | Lỗi cuối, không chứa token |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `completed_at` | TIMESTAMPTZ | có |  |  | Thời điểm rời hàng đợi (DISPATCHED hoặc SKIPPED) |

Ràng buộc và chỉ mục:

- **PK** `pk_outbox_events` (id)
- **UNIQUE constraint** `uq_outbox_events_event_id` (event_id)
- **UNIQUE constraint** `uq_outbox_aggregate_seq` (aggregate_type, aggregate_id, aggregate_seq) — Một số thứ tự cho mỗi vị trí trong luồng sự kiện của đối tượng
- **CHECK** `ck_outbox_status`: `status IN ('PENDING','DISPATCHED','SKIPPED')` — Trạng thái hợp lệ
- **CHECK** `ck_outbox_completed`: `(status = 'PENDING') = (completed_at IS NULL)` — Rời hàng đợi thì có thời điểm
- **CHECK** `ck_outbox_lease`: `(claim_token IS NULL) = (locked_until IS NULL) AND (status = 'PENDING' OR claim_token IS NULL)` — Lease đủ cặp và chỉ tồn tại khi còn PENDING
- **CHECK** `ck_outbox_attempts`: `attempts >= 0`
- **CHECK** `ck_outbox_seq`: `aggregate_seq >= 1`
- **INDEX** `ix_outbox_pending_aggregate` (aggregate_type, aggregate_id, aggregate_seq) WHERE status = 'PENDING' — Lấy sự kiện có số thứ tự nhỏ nhất chưa gửi của từng đối tượng (FIFO)
- **INDEX** `ix_outbox_pending_due` (next_attempt_at) WHERE status = 'PENDING' — Bộ chuyển phát quét sự kiện đến hạn

### 5.2. `catalog_db` — Catalog & Inventory

#### `catalog_db.categories`

Thể loại sách (phẳng, không phân cấp). **Sửa** (baseline `categories`).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã thể loại |
| `name` | VARCHAR(100) | không |  |  | Tên; duy nhất không phân biệt hoa thường |
| `slug` | VARCHAR(120) | không |  | UQ | Đường dẫn thân thiện |
| `description` | TEXT | có |  |  | Mô tả |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `updated_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm cập nhật cuối |

Ràng buộc và chỉ mục:

- **PK** `pk_categories` (id)
- **UNIQUE constraint** `uq_categories_slug` (slug)
- **UNIQUE INDEX biểu thức** `uq_categories_name_ci` (lower(name)) — Tên duy nhất không phân biệt hoa thường (BR-CAT-07)

#### `catalog_db.publishers`

Nhà xuất bản. **Sửa** (baseline `publishers`).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã NXB |
| `name` | VARCHAR(150) | không |  |  | Tên; duy nhất không phân biệt hoa thường |
| `slug` | VARCHAR(160) | không |  | UQ | Đường dẫn thân thiện |
| `country` | VARCHAR(80) | không | `'Việt Nam'` |  | Quốc gia |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `updated_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm cập nhật cuối |

Ràng buộc và chỉ mục:

- **PK** `pk_publishers` (id)
- **UNIQUE constraint** `uq_publishers_slug` (slug)
- **UNIQUE INDEX biểu thức** `uq_publishers_name_ci` (lower(name)) — Tên duy nhất không phân biệt hoa thường (BR-CAT-07)

#### `catalog_db.authors`

Tác giả và người dịch (một người có thể đóng cả hai vai trò ở các sách khác nhau). **Không** duy nhất theo tên: hai người trùng tên là hai bản ghi. **Mới** (không có ở baseline).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã tác giả |
| `display_name` | VARCHAR(150) | không |  |  | Tên hiển thị |
| `search_name` | VARCHAR(150) | không |  |  | Tên không dấu, chữ thường (đ → d) để tìm kiếm; ứng dụng tính khi ghi |
| `disambiguation` | VARCHAR(150) | có |  |  | Ghi chú phân biệt người trùng tên (năm sinh, quốc tịch, lĩnh vực) |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `updated_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm cập nhật cuối |

Ràng buộc và chỉ mục:

- **PK** `pk_authors` (id)
- **INDEX** `ix_authors_search_name` (search_name) — Tìm và gợi ý tác giả khi nhập sách

#### `catalog_db.books`

Một ấn bản bán được, định danh bằng ISBN-13 (BR-CAT-01). **Sửa** (baseline `books`).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã sách |
| `isbn13` | CHAR(13) | không |  | UQ | ISBN-13 chuẩn hóa: 13 chữ số, 978/979, đúng checksum; ISBN-10 quy đổi trước khi lưu |
| `title` | VARCHAR(255) | không |  |  | Tên sách |
| `slug` | VARCHAR(300) | không |  | UQ | Tên không dấu + ISBN-13 → luôn duy nhất (BR-CAT-04) |
| `category_id` | UUID | không |  | FK → `categories.id` | Thể loại (đúng một) |
| `publisher_id` | UUID | không |  | FK → `publishers.id` | NXB (đúng một) |
| `publish_year` | SMALLINT | không |  |  | Năm xuất bản; cận trên (năm hiện tại + 1) kiểm ở ứng dụng |
| `pages` | INTEGER | không |  |  | Số trang ≥ 1 |
| `weight_grams` | INTEGER | không | `300` |  | Trọng lượng (gram) ≥ 1 |
| `original_price` | BIGINT | không |  |  | Giá bìa (VND, đồng) |
| `sale_price` | BIGINT | không |  |  | Giá bán (VND), 0 < giá bán ≤ giá bìa |
| `stock_quantity` | INTEGER | không | `0` |  | Tồn **có thể bán** (`available`); chỉ đổi qua nghiệp vụ kho |
| `low_stock_threshold` | INTEGER | không | `5` |  | Ngưỡng cảnh báo sắp hết (BR-INV-15) |
| `cover_url` | VARCHAR(500) | không |  |  | Ảnh bìa |
| `description` | TEXT | có |  |  | Mô tả |
| `search_text` | TEXT | không | `''` |  | Chuỗi tìm kiếm không dấu: tên, tác giả, người dịch, NXB, ISBN (dư thừa có chủ đích) |
| `is_featured` | BOOLEAN | không | `false` |  | Nổi bật (Admin chọn) |
| `is_active` | BOOLEAN | không | `true` |  | `true` = `ACTIVE`, `false` = `INACTIVE` (ngừng kinh doanh) |
| `rating_count` | INTEGER | không | `0` |  | Số đánh giá **đang hiển thị** |
| `rating_sum` | INTEGER | không | `0` |  | Tổng số sao của đánh giá đang hiển thị; điểm TB = sum/count, làm tròn 1 chữ số |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `updated_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm cập nhật cuối |

Ràng buộc và chỉ mục:

- **PK** `pk_books` (id)
- **FK** `fk_books_category_id`: `category_id` → `categories(id)` ON DELETE RESTRICT
- **FK** `fk_books_publisher_id`: `publisher_id` → `publishers(id)` ON DELETE RESTRICT
- **UNIQUE constraint** `uq_books_isbn13` (isbn13)
- **UNIQUE constraint** `uq_books_slug` (slug)
- **CHECK** `ck_books_isbn13`: `is_valid_isbn13(isbn13)` — Định dạng 978/979 + checksum ISBN-13 (hàm `IMMUTABLE`, tạo `NOT VALID` cho đến khi sửa dữ liệu cũ)
- **CHECK** `ck_books_prices`: `original_price > 0 AND sale_price > 0 AND sale_price <= original_price` — BR-CAT-08
- **CHECK** `ck_books_stock`: `stock_quantity >= 0` — Tồn có thể bán không âm (INV-S-01)
- **CHECK** `ck_books_physical`: `pages >= 1 AND weight_grams >= 1 AND publish_year >= 1900` — BR-CAT-10
- **CHECK** `ck_books_threshold`: `low_stock_threshold >= 0`
- **CHECK** `ck_books_rating`: `rating_count >= 0 AND rating_sum BETWEEN rating_count AND 5 * rating_count` — Tổng sao nhất quán với số lượt (1–5 sao)
- **INDEX** `ix_books_category` (category_id) WHERE is_active — Lọc theo thể loại
- **INDEX** `ix_books_publisher` (publisher_id) WHERE is_active — Lọc theo NXB
- **INDEX** `ix_books_new` (created_at DESC) WHERE is_active — Sách mới (BR-SRC-05)
- **INDEX** `ix_books_price` (sale_price) WHERE is_active — Lọc, sắp xếp theo giá

#### `catalog_db.book_authors`

Sách–Tác giả (nhiều-nhiều), có vai trò và thứ tự hiển thị (O-11). **Mới** (không có ở baseline).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `book_id` | UUID | không |  | PK, FK → `books.id` | Sách |
| `role` | VARCHAR(12) | không |  | PK | `AUTHOR` / `TRANSLATOR` |
| `position` | SMALLINT | không |  | PK | Thứ tự trong vai trò, bắt đầu từ 1 |
| `author_id` | UUID | không |  | FK → `authors.id` | Tác giả/người dịch |

Ràng buộc và chỉ mục:

- **PK** `pk_book_authors` (book_id, role, position)
- **FK** `fk_book_authors_book_id`: `book_id` → `books(id)` ON DELETE CASCADE
- **FK** `fk_book_authors_author_id`: `author_id` → `authors(id)` ON DELETE RESTRICT
- **UNIQUE constraint** `uq_book_authors_person` (book_id, author_id, role) — Một người không lặp lại trong cùng vai trò của một sách
- **CHECK** `ck_book_authors_role`: `role IN ('AUTHOR','TRANSLATOR')`
- **CHECK** `ck_book_authors_position`: `position BETWEEN 1 AND 10 AND (role = 'AUTHOR' OR position <= 5)` — 1–10 tác giả, 0–5 người dịch (BR-CAT-05)

#### `catalog_db.reviews`

Đánh giá của khách đã nhận sách (Verified Purchase). **Mới** (không có ở baseline).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã đánh giá |
| `book_id` | UUID | không |  | FK → `books.id` | Sách được đánh giá |
| `user_id` | UUID | không |  | REF → `auth_db.users.id` | Khách viết (không công khai) |
| `order_id` | UUID | không |  | REF → `order_db.orders.id` | Đơn `DELIVERED` làm bằng chứng mua (không công khai) |
| `reviewer_display_name` | VARCHAR(60) | không |  |  | Tên rút gọn chụp lúc viết, ví dụ "Nguyễn M. A." (BR-REV-04) |
| `rating` | SMALLINT | không |  |  | Số sao 1–5 |
| `comment` | VARCHAR(1000) | có |  |  | Nhận xét văn bản thuần; escape khi hiển thị |
| `status` | VARCHAR(10) | không | `'VISIBLE'` |  | `VISIBLE` / `HIDDEN` / `DELETED` |
| `edited_at` | TIMESTAMPTZ | có |  |  | Thời điểm khách sửa gần nhất (nhãn "đã chỉnh sửa") |
| `deleted_at` | TIMESTAMPTZ | có |  |  | Thời điểm khách xóa mềm |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `updated_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm cập nhật cuối |

Ràng buộc và chỉ mục:

- **PK** `pk_reviews` (id)
- **FK** `fk_reviews_book_id`: `book_id` → `books(id)` ON DELETE RESTRICT
- **UNIQUE INDEX một phần** `uq_reviews_one_active` (user_id, book_id) WHERE status IN ('VISIBLE','HIDDEN') — Một đánh giá chưa xóa mỗi (khách, sách); đánh giá `HIDDEN` vẫn chiếm chỗ nên chặn viết lại (INV-D-13)
- **CHECK** `ck_reviews_rating`: `rating BETWEEN 1 AND 5` — BR-REV-03
- **CHECK** `ck_reviews_status`: `status IN ('VISIBLE','HIDDEN','DELETED')`
- **CHECK** `ck_reviews_deleted`: `(status = 'DELETED') = (deleted_at IS NOT NULL)` — Xóa mềm có thời điểm
- **INDEX** `ix_reviews_book_visible` (book_id, created_at DESC) WHERE status = 'VISIBLE' — Danh sách đánh giá trên trang sách
- **INDEX** `ix_reviews_admin` (status, created_at DESC) — Danh sách kiểm duyệt

#### `catalog_db.review_moderations`

Lịch sử ẩn/hiện đánh giá của Admin (chỉ thêm). **Mới** (không có ở baseline).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã thao tác |
| `review_id` | UUID | không |  | FK → `reviews.id` | Đánh giá |
| `action` | VARCHAR(8) | không |  |  | `HIDE` / `UNHIDE` |
| `reason` | VARCHAR(255) | có |  |  | Lý do; bắt buộc khi ẩn (BR-ADM-02) |
| `admin_id` | UUID | không |  | REF → `auth_db.users.id` | Admin thao tác |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm |

Ràng buộc và chỉ mục:

- **PK** `pk_review_moderations` (id)
- **FK** `fk_review_moderations_review_id`: `review_id` → `reviews(id)` ON DELETE RESTRICT
- **CHECK** `ck_moderations_action`: `action IN ('HIDE','UNHIDE')`
- **CHECK** `ck_moderations_reason`: `action <> 'HIDE' OR reason IS NOT NULL` — Ẩn phải có lý do
- **Trigger** `trg_reject_modification`: chặn `UPDATE`/`DELETE` (bảng chỉ thêm)

#### `catalog_db.inventory_logs`

Sổ biến động kho (chỉ thêm). **Sửa** (baseline `inventory_logs`).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã biến động |
| `book_id` | UUID | không |  | FK → `books.id` | Sách |
| `movement_type` | VARCHAR(20) | không |  |  | `RECEIPT`, `ADJUSTMENT`, `RESERVE`, `RELEASE`, `CONSUME`, `RETURN_RESTOCK`, `RETURN_WRITE_OFF` |
| `quantity` | INTEGER | không |  |  | Số lượng của nghiệp vụ, luôn > 0 |
| `available_change` | INTEGER | không |  |  | Thay đổi tồn có thể bán (0 với `CONSUME`, `RETURN_WRITE_OFF`) |
| `available_before` | INTEGER | không |  |  | Tồn có thể bán trước |
| `available_after` | INTEGER | không |  |  | Tồn có thể bán sau |
| `reason_code` | VARCHAR(20) | có |  |  | Bắt buộc với `ADJUSTMENT`: `STOCKTAKE`, `DAMAGED`, `LOST`, `CORRECTION` |
| `document_no` | VARCHAR(50) | có |  |  | Số chứng từ; bắt buộc với `RECEIPT` |
| `order_id` | UUID | có |  | REF → `order_db.orders.id` | Mã đơn; bắt buộc với biến động theo đơn |
| `note` | VARCHAR(255) | có |  |  | Ghi chú; bắt buộc với `ADJUSTMENT` |
| `actor_type` | VARCHAR(10) | không |  |  | `ADMIN` / `SYSTEM` |
| `actor_id` | UUID | có |  | REF → `auth_db.users.id` | Admin thao tác |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm |

Ràng buộc và chỉ mục:

- **PK** `pk_inventory_logs` (id)
- **FK** `fk_inventory_logs_book_id`: `book_id` → `books(id)` ON DELETE RESTRICT
- **UNIQUE INDEX một phần** `uq_inv_once_per_order_line` (order_id, book_id, movement_type) WHERE movement_type IN ('RESERVE','RELEASE','CONSUME','RETURN_RESTOCK','RETURN_WRITE_OFF') — Mỗi dòng đơn được giữ/trả/tiêu thụ/nhập lại/ghi hỏng **tối đa một lần** (INV-S-04, INV-S-06)
- **CHECK** `ck_inv_type`: `movement_type IN ('RECEIPT','ADJUSTMENT','RESERVE','RELEASE','CONSUME','RETURN_RESTOCK','RETURN_WRITE_OFF')` — BR-INV-02
- **CHECK** `ck_inv_quantity`: `quantity > 0`
- **CHECK** `ck_inv_balance`: `available_after = available_before + available_change AND available_after >= 0` — Sổ tự cân và không âm
- **CHECK** `ck_inv_sign`: `CASE movement_type WHEN 'RECEIPT' THEN available_change = quantity WHEN 'RELEASE' THEN available_change = quantity WHEN 'RETURN_RESTOCK' THEN available_change = quantity WHEN 'RESERVE' THEN available_change = -quantity WHEN 'CONSUME' THEN available_change = 0 WHEN 'RETURN_WRITE_OFF' THEN available_change = 0 ELSE available_change <> 0 AND abs(available_change) = quantity END` — Dấu của thay đổi đúng theo loại (BR-INV-09: tiêu thụ không trừ lần hai)
- **CHECK** `ck_inv_receipt_doc`: `movement_type <> 'RECEIPT' OR document_no IS NOT NULL` — Nhập kho phải có chứng từ (BR-INV-03)
- **CHECK** `ck_inv_adjust_reason`: `(movement_type = 'ADJUSTMENT') = (reason_code IS NOT NULL) AND (reason_code IS NULL OR reason_code IN ('STOCKTAKE','DAMAGED','LOST','CORRECTION')) AND (movement_type <> 'ADJUSTMENT' OR note IS NOT NULL)` — BR-INV-04: điều chỉnh bắt buộc mã lý do hợp lệ và ghi chú; loại khác không có mã lý do
- **CHECK** `ck_inv_order_ref`: `movement_type IN ('RECEIPT','ADJUSTMENT') OR order_id IS NOT NULL` — Biến động theo đơn phải có mã đơn
- **CHECK** `ck_inv_actor`: `actor_type IN ('ADMIN','SYSTEM') AND (actor_type <> 'ADMIN' OR actor_id IS NOT NULL)` — BR-ADM-01
- **INDEX** `ix_inv_book_time` (book_id, created_at) — Lịch sử kho của sách
- **Trigger** `trg_reject_modification`: chặn `UPDATE`/`DELETE` (bảng chỉ thêm)

#### `catalog_db.stock_reservations`

Đầu phiếu giữ kho theo mã đơn (BR-INV-07/08). Phiếu `RELEASED` không dòng là **dấu đã hủy**. **Mới** (không có ở baseline).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `order_id` | UUID | không |  | PK, REF → `order_db.orders.id` | Mã đơn; mỗi đơn tối đa một phiếu |
| `status` | VARCHAR(10) | không |  |  | `HELD` / `RELEASED` / `CONSUMED` |
| `request_hash` | CHAR(64) | có |  |  | Hash danh sách {sách, số lượng}; so khớp lệnh giữ gửi lại; NULL với dấu đã hủy |
| `is_tombstone` | BOOLEAN | không | `false` |  | `true` = tạo bởi lệnh trả đến trước lệnh giữ |
| `release_reason` | VARCHAR(30) | có |  |  | `CHECKOUT_FAILED`, `ORDER_CANCELLED`, `PAYMENT_EXPIRED`, `PRICE_CHANGED`, `TOMBSTONE` |
| `held_at` | TIMESTAMPTZ | có |  |  | Thời điểm giữ |
| `released_at` | TIMESTAMPTZ | có |  |  | Thời điểm trả |
| `consumed_at` | TIMESTAMPTZ | có |  |  | Thời điểm tiêu thụ (bàn giao vận chuyển) |
| `delivered_at` | TIMESTAMPTZ | có |  |  | Thời điểm đơn giao thành công (bán chạy, BR-INV-16) |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `updated_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm cập nhật cuối |

Ràng buộc và chỉ mục:

- **PK** `pk_stock_reservations` (order_id)
- **CHECK** `ck_resv_status`: `status IN ('HELD','RELEASED','CONSUMED')`
- **CHECK** `ck_resv_times`: `(status = 'HELD' AND held_at IS NOT NULL AND released_at IS NULL AND consumed_at IS NULL) OR (status = 'RELEASED' AND released_at IS NOT NULL AND consumed_at IS NULL) OR (status = 'CONSUMED' AND held_at IS NOT NULL AND consumed_at IS NOT NULL AND released_at IS NULL)` — Mốc thời gian khớp trạng thái; không thể vừa trả vừa tiêu thụ (X-04, X-05)
- **CHECK** `ck_resv_tombstone`: `NOT is_tombstone OR (status = 'RELEASED' AND request_hash IS NULL AND held_at IS NULL)` — Dấu đã hủy chưa từng giữ
- **CHECK** `ck_resv_hash`: `is_tombstone OR request_hash IS NOT NULL`
- **CHECK** `ck_resv_delivered`: `delivered_at IS NULL OR status = 'CONSUMED'` — Chỉ hàng đã tiêu thụ mới có thời điểm giao
- **INDEX** `ix_resv_delivered` (delivered_at) WHERE delivered_at IS NOT NULL — Bán chạy 30 ngày (BR-SRC-06)
- **Trigger** `trg_reservation_no_reopen`: phiếu `RELEASED`/`CONSUMED` không đổi trạng thái

#### `catalog_db.stock_reservation_items`

Dòng phiếu giữ kho: sách, số lượng, đơn giá tại thời điểm giữ. **Mới** (không có ở baseline).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `order_id` | UUID | không |  | PK, FK → `stock_reservations.order_id` | Phiếu |
| `book_id` | UUID | không |  | PK, FK → `books.id` | Sách |
| `quantity` | INTEGER | không |  |  | Số lượng giữ |
| `unit_price` | BIGINT | không |  |  | Giá bán lúc giữ; là đơn giá của đơn (BR-INV-06) |
| `return_restock_qty` | INTEGER | có |  |  | Số nhập lại sau kiểm hàng hoàn (một lần) |
| `return_write_off_qty` | INTEGER | có |  |  | Số ghi hỏng sau kiểm hàng hoàn (một lần) |

Ràng buộc và chỉ mục:

- **PK** `pk_stock_reservation_items` (order_id, book_id)
- **FK** `fk_stock_reservation_items_order_id`: `order_id` → `stock_reservations(order_id)` ON DELETE RESTRICT
- **FK** `fk_stock_reservation_items_book_id`: `book_id` → `books(id)` ON DELETE RESTRICT
- **CHECK** `ck_resv_items_qty`: `quantity BETWEEN 1 AND 99`
- **CHECK** `ck_resv_items_price`: `unit_price > 0`
- **CHECK** `ck_resv_items_return`: `(return_restock_qty IS NULL) = (return_write_off_qty IS NULL) AND (return_restock_qty IS NULL OR (return_restock_qty >= 0 AND return_write_off_qty >= 0 AND return_restock_qty + return_write_off_qty = quantity))` — Nhập lại + hỏng = số đã giữ/tiêu thụ của dòng; không vượt (INV-S-06)

### 5.3. `order_db` — Cart & Order

#### `order_db.carts`

Giỏ hàng; mỗi khách một giỏ, lưu bền, không giữ kho. **Sửa** (baseline `carts`).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã giỏ |
| `user_id` | UUID | không |  | REF → `auth_db.users.id`, UQ | Chủ giỏ; UQ: một khách tối đa một giỏ |
| `checkout_order_id` | UUID | có |  | FK → `orders.id`, UQ | Khóa checkout: đơn của lần đặt hàng đang chạy (BR-CHK-03) |
| `checkout_locked_at` | TIMESTAMPTZ | có |  |  | Thời điểm khóa; worker phục hồi gỡ khóa của đơn `FAILED` |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `updated_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm cập nhật cuối |

Ràng buộc và chỉ mục:

- **PK** `pk_carts` (id)
- **FK** `fk_carts_checkout_order_id`: `checkout_order_id` → `orders(id)` ON DELETE RESTRICT
- **UNIQUE constraint** `uq_carts_user_id` (user_id)
- **UNIQUE constraint** `uq_carts_checkout_order_id` (checkout_order_id)
- **CHECK** `ck_carts_lock`: `(checkout_order_id IS NULL) = (checkout_locked_at IS NULL)` — Khóa đầy đủ hoặc không khóa

#### `order_db.cart_items`

Dòng giỏ hàng. **Sửa** (baseline `cart_items`).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã dòng |
| `cart_id` | UUID | không |  | FK → `carts.id` | Giỏ |
| `book_id` | UUID | không |  | REF → `catalog_db.books.id` | Sách |
| `quantity` | INTEGER | không |  |  | 1–99; ≤ tồn kiểm ở ứng dụng khi thêm/sửa |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `updated_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm cập nhật cuối |

Ràng buộc và chỉ mục:

- **PK** `pk_cart_items` (id)
- **FK** `fk_cart_items_cart_id`: `cart_id` → `carts(id)` ON DELETE CASCADE
- **UNIQUE constraint** `uq_cart_items_cart_book` (cart_id, book_id) — Một dòng mỗi sách trong giỏ
- **CHECK** `ck_cart_items_qty`: `quantity BETWEEN 1 AND 99` — BR-CART-02

#### `order_db.orders`

Đơn hàng và ảnh chụp tại thời điểm đặt. **Sửa** (baseline `orders`).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã đơn nội bộ; mỗi lần chạy Saga một mã mới (BR-INV-17) |
| `order_code` | VARCHAR(32) | không |  | UQ | Mã đơn hiển thị cho khách |
| `user_id` | UUID | không |  | REF → `auth_db.users.id` | Khách đặt |
| `customer_email` | VARCHAR(150) | không |  |  | Email đã xác minh, chụp từ hồ sơ checkout do Auth trả (không lấy từ JWT); người nhận thư đơn hàng (BR-NTF-03) |
| `status` | VARCHAR(20) | không | `'CREATING'` |  | 10 trạng thái (mục 6.1 BUSINESS_RULES) |
| `payment_method` | VARCHAR(10) | không |  |  | `COD` / `VNPAY` |
| `payment_status` | VARCHAR(16) | không | `'UNPAID'` |  | `UNPAID`, `PAID`, `REFUND_PENDING`, `REFUNDED`, `VOID` (BR-PAY-11) |
| `subtotal` | BIGINT | có |  |  | Tạm tính = Σ thành tiền dòng (VND); NULL khi `CREATING`/`FAILED` |
| `discount_amount` | BIGINT | không | `0` |  | Giảm giá (VND) |
| `shipping_fee` | BIGINT | có |  |  | Phí vận chuyển chụp lúc đặt (VND) |
| `total_amount` | BIGINT | có |  |  | Tổng = tạm tính − giảm giá + phí (VND) |
| `recipient_name` | VARCHAR(120) | không |  |  | Ảnh chụp người nhận (địa chỉ lấy từ Auth theo `address_id` thuộc khách, không lấy từ trình duyệt) |
| `recipient_phone` | VARCHAR(20) | không |  |  | Ảnh chụp SĐT |
| `province` | VARCHAR(100) | không |  |  | Ảnh chụp tỉnh/thành |
| `ward` | VARCHAR(100) | không |  |  | Ảnh chụp phường/xã |
| `street_address` | VARCHAR(255) | không |  |  | Ảnh chụp số nhà, đường |
| `legacy_district` | VARCHAR(100) | có |  |  | Quận/huyện của đơn cũ |
| `payment_deadline_at` | TIMESTAMPTZ | có |  |  | Hạn thanh toán T0 + 30 (đơn VNPay) |
| `counted_attempt_id` | UUID | có |  | REF → `payment_db.payment_attempts.id`, UQ | **Lần thử được tính** (BR-PAY-09/12); một cột → tối đa một lần mỗi đơn; UQ → một lần thử không được tính cho hai đơn |
| `counted_attempt_amount` | BIGINT | có |  |  | Số tiền của lần thử được tính, chép từ sự kiện `PAID`; phải bằng tổng đơn |
| `cancel_reason_code` | VARCHAR(30) | có |  |  | `CUSTOMER_REQUEST`, `ADMIN_REQUEST`, `PAYMENT_EXPIRED`, `PAYMENT_UNCONFIRMED`, `LEGACY_UNKNOWN` |
| `cancel_note` | VARCHAR(500) | có |  |  | Lý do chi tiết (Admin bắt buộc) |
| `delivered_at` | TIMESTAMPTZ | có |  |  | Thời điểm giao thành công (doanh thu theo ngày giao) |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `updated_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm cập nhật cuối |

Ràng buộc và chỉ mục:

- **PK** `pk_orders` (id)
- **UNIQUE constraint** `uq_orders_order_code` (order_code)
- **UNIQUE constraint** `uq_orders_counted_attempt_id` (counted_attempt_id)
- **CHECK** `ck_orders_status`: `status IN ('CREATING','FAILED','PENDING_PAYMENT','CONFIRMED','PROCESSING','SHIPPING','DELIVERED','RETURNING','RETURNED','CANCELLED')`
- **CHECK** `ck_orders_method`: `payment_method IN ('COD','VNPAY')`
- **CHECK** `ck_orders_payment_status`: `payment_status IN ('UNPAID','PAID','REFUND_PENDING','REFUNDED','VOID')`
- **CHECK** `ck_orders_amounts_present`: `(subtotal IS NULL) = (total_amount IS NULL) AND (shipping_fee IS NULL) = (total_amount IS NULL) AND (status IN ('CREATING','FAILED') OR total_amount IS NOT NULL)` — Ba cột tiền cùng có hoặc cùng chưa có; đơn đã tạo phải có tiền
- **CHECK** `ck_orders_total`: `total_amount IS NULL OR (subtotal IS NOT NULL AND shipping_fee IS NOT NULL AND discount_amount >= 0 AND discount_amount < subtotal AND shipping_fee >= 0 AND total_amount = subtotal - discount_amount + shipping_fee AND total_amount > 0)` — INV-M-01, INV-M-10
- **CHECK** `ck_orders_vnpay_min`: `payment_method <> 'VNPAY' OR total_amount IS NULL OR total_amount >= 5000` — INV-M-07
- **CHECK** `ck_orders_deadline`: `payment_method <> 'VNPAY' OR status IN ('CREATING','FAILED') OR payment_deadline_at IS NOT NULL` — Đơn VNPay có hạn thanh toán
- **CHECK** `ck_orders_counted`: `(counted_attempt_id IS NULL) = (counted_attempt_amount IS NULL) AND (counted_attempt_id IS NULL OR (payment_method = 'VNPAY' AND total_amount IS NOT NULL AND counted_attempt_amount = total_amount))` — Lần được tính chỉ cho đơn VNPay và đúng số tiền đơn (phần "đúng đơn" kiểm ở TX: sự kiện mang `order_id`)
- **CHECK** `ck_orders_cancel`: `(status <> 'CANCELLED' OR cancel_reason_code IS NOT NULL) AND (cancel_reason_code IS NULL OR cancel_reason_code IN ('CUSTOMER_REQUEST','ADMIN_REQUEST','PAYMENT_EXPIRED','PAYMENT_UNCONFIRMED','LEGACY_UNKNOWN'))` — Hủy phải có lý do thuộc danh sách; `LEGACY_UNKNOWN` chỉ dùng cho dữ liệu chuyển đổi không rõ tác nhân
- **CHECK** `ck_orders_delivered`: `(status = 'DELIVERED') = (delivered_at IS NOT NULL)`
- **INDEX** `ix_orders_user` (user_id, created_at DESC) WHERE status <> 'FAILED' — Danh sách đơn của khách
- **INDEX** `ix_orders_expiry` (payment_deadline_at) WHERE status = 'PENDING_PAYMENT' — Worker hết hạn thanh toán (UC30)
- **INDEX** `ix_orders_creating` (created_at) WHERE status = 'CREATING' — Worker phục hồi `CREATING` (REC-01)
- **INDEX** `ix_orders_status` (status, created_at) — Hàng đợi Admin, dashboard

#### `order_db.order_items`

Dòng đơn: ảnh chụp sách và giá lúc đặt; kết quả kiểm hàng hoàn. **Sửa** (baseline `order_items`).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã dòng |
| `order_id` | UUID | không |  | FK → `orders.id` | Đơn |
| `book_id` | UUID | không |  | REF → `catalog_db.books.id` | Sách |
| `title_snapshot` | VARCHAR(255) | không |  |  | Tên sách lúc đặt |
| `isbn_snapshot` | VARCHAR(20) | không |  |  | ISBN lúc đặt (đơn cũ có thể là ISBN chưa chuẩn hóa) |
| `authors_snapshot` | VARCHAR(500) | có |  |  | Tác giả lúc đặt; NULL ở đơn cũ |
| `cover_url_snapshot` | VARCHAR(500) | có |  |  | Ảnh bìa lúc đặt |
| `unit_price` | BIGINT | không |  |  | Đơn giá từ phiếu giữ kho (VND) |
| `quantity` | INTEGER | không |  |  | Số lượng |
| `line_total` | BIGINT | không |  |  | Thành tiền = đơn giá × số lượng |
| `return_restock_qty` | INTEGER | có |  |  | Số bán được khi nhận hàng hoàn (UC23) |
| `return_write_off_qty` | INTEGER | có |  |  | Số hỏng khi nhận hàng hoàn |

Ràng buộc và chỉ mục:

- **PK** `pk_order_items` (id)
- **FK** `fk_order_items_order_id`: `order_id` → `orders(id)` ON DELETE RESTRICT
- **UNIQUE constraint** `uq_order_items_order_book` (order_id, book_id) — Một dòng mỗi sách trong đơn
- **CHECK** `ck_order_items_qty`: `quantity BETWEEN 1 AND 99`
- **CHECK** `ck_order_items_price`: `unit_price > 0 AND line_total = unit_price * quantity` — INV-M-01 trên từng dòng
- **CHECK** `ck_order_items_return`: `(return_restock_qty IS NULL) = (return_write_off_qty IS NULL) AND (return_restock_qty IS NULL OR (return_restock_qty >= 0 AND return_write_off_qty >= 0 AND return_restock_qty + return_write_off_qty = quantity))` — INV-S-06: hai cột cùng có hoặc cùng trống; bán được + hỏng = số đã giao

#### `order_db.order_status_history`

Lịch sử chuyển trạng thái đơn (chỉ thêm, BR-ORD-03). **Mới** (không có ở baseline).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | BIGINT IDENTITY | không |  | PK | Thứ tự ghi |
| `order_id` | UUID | không |  | FK → `orders.id` | Đơn |
| `from_status` | VARCHAR(20) | có |  |  | Trạng thái cũ; NULL ở dòng đầu |
| `to_status` | VARCHAR(20) | không |  |  | Trạng thái mới |
| `actor_type` | VARCHAR(10) | không |  |  | `CUSTOMER`, `ADMIN`, `SYSTEM`, `PAYMENT`, `SHIPPING` |
| `actor_id` | UUID | có |  | REF → `auth_db.users.id` | Người thao tác (khách/Admin) |
| `reason` | VARCHAR(500) | có |  |  | Lý do |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm |

Ràng buộc và chỉ mục:

- **PK** `pk_order_status_history` (id)
- **FK** `fk_order_status_history_order_id`: `order_id` → `orders(id)` ON DELETE RESTRICT
- **CHECK** `ck_history_actor`: `actor_type IN ('CUSTOMER','ADMIN','SYSTEM','PAYMENT','SHIPPING') AND (actor_type NOT IN ('CUSTOMER','ADMIN') OR actor_id IS NOT NULL)`
- **CHECK** `ck_history_admin_cancel`: `NOT (actor_type = 'ADMIN' AND to_status = 'CANCELLED' AND reason IS NULL)` — Admin hủy phải có lý do (BR-ADM-02)
- **INDEX** `ix_history_order` (order_id, id) — Dòng thời gian của đơn
- **Trigger** `trg_reject_modification`: chặn `UPDATE`/`DELETE` (bảng chỉ thêm)

#### `order_db.vouchers`

Mã giảm giá (BR-VOU-01). **Mới** (không có ở baseline).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã voucher nội bộ |
| `code` | VARCHAR(20) | không |  | UQ | Mã nhập, lưu chữ hoa, 4–20 ký tự A–Z 0–9 - |
| `name` | VARCHAR(120) | không |  |  | Tên chương trình |
| `description` | VARCHAR(500) | có |  |  | Mô tả |
| `discount_type` | VARCHAR(8) | không |  |  | `PERCENT` / `FIXED` |
| `discount_value` | BIGINT | không |  |  | Phần trăm (1–90) hoặc số tiền (VND) |
| `max_discount` | BIGINT | có |  |  | Mức giảm tối đa (chỉ `PERCENT`) |
| `min_order_amount` | BIGINT | không | `0` |  | Tạm tính tối thiểu (VND) |
| `starts_at` | TIMESTAMPTZ | không |  |  | Bắt đầu |
| `ends_at` | TIMESTAMPTZ | không |  |  | Kết thúc |
| `usage_limit_total` | INTEGER | có |  |  | Tổng lượt tối đa; NULL = không giới hạn |
| `usage_limit_per_user` | INTEGER | không | `1` |  | Lượt tối đa mỗi khách |
| `redeemed_count` | INTEGER | không | `0` |  | Số lượt đang `RESERVED` + `USED` (bộ đếm có kiểm soát) |
| `is_active` | BOOLEAN | không | `true` |  | `ACTIVE` / `INACTIVE` |
| `created_by` | UUID | không |  | REF → `auth_db.users.id` | Admin tạo |
| `updated_by` | UUID | có |  | REF → `auth_db.users.id` | Admin sửa gần nhất |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `updated_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm cập nhật cuối |

Ràng buộc và chỉ mục:

- **PK** `pk_vouchers` (id)
- **UNIQUE constraint** `uq_vouchers_code` (code)
- **CHECK** `ck_vouchers_code`: `code ~ '^[A-Z0-9-]{4,20}$'` — BR-VOU-01
- **CHECK** `ck_vouchers_type`: `discount_type IN ('PERCENT','FIXED')`
- **CHECK** `ck_vouchers_value`: `discount_value > 0 AND (discount_type <> 'PERCENT' OR discount_value BETWEEN 1 AND 90)` — BR-VOU-02
- **CHECK** `ck_vouchers_min_amount`: `min_order_amount >= 0` — Đơn tối thiểu không âm
- **CHECK** `ck_vouchers_fixed_min`: `discount_type <> 'FIXED' OR discount_value < min_order_amount` — Tiền hàng sau giảm luôn > 0 (BR-VOU-02)
- **CHECK** `ck_vouchers_max`: `max_discount IS NULL OR (discount_type = 'PERCENT' AND max_discount > 0)`
- **CHECK** `ck_vouchers_period`: `ends_at > starts_at`
- **CHECK** `ck_vouchers_limits`: `(usage_limit_total IS NULL OR usage_limit_total > 0) AND usage_limit_per_user >= 1`
- **CHECK** `ck_vouchers_redeemed`: `redeemed_count >= 0 AND (usage_limit_total IS NULL OR redeemed_count <= usage_limit_total)` — Không vượt tổng lượt, kể cả đặt hàng đồng thời (INV-D-06)

#### `order_db.voucher_redemptions`

Lượt dùng voucher của một đơn, kèm ảnh chụp voucher. **Mới** (không có ở baseline).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã lượt |
| `voucher_id` | UUID | không |  | FK → `vouchers.id` | Voucher |
| `order_id` | UUID | không |  | FK → `orders.id`, UQ | Đơn; UQ: tối đa một voucher mỗi đơn |
| `user_id` | UUID | không |  | REF → `auth_db.users.id` | Khách (đếm giới hạn mỗi khách) |
| `voucher_code` | VARCHAR(20) | không |  |  | Ảnh chụp mã |
| `discount_type` | VARCHAR(8) | không |  |  | Ảnh chụp loại |
| `discount_value` | BIGINT | không |  |  | Ảnh chụp giá trị |
| `max_discount` | BIGINT | có |  |  | Ảnh chụp mức giảm tối đa |
| `discount_amount` | BIGINT | không |  |  | Mức giảm thực tế (= `orders.discount_amount`) |
| `status` | VARCHAR(10) | không |  |  | `RESERVED` / `USED` / `RELEASED` |
| `reserved_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm giữ lượt |
| `used_at` | TIMESTAMPTZ | có |  |  | Thời điểm dùng |
| `released_at` | TIMESTAMPTZ | có |  |  | Thời điểm trả lượt |

Ràng buộc và chỉ mục:

- **PK** `pk_voucher_redemptions` (id)
- **FK** `fk_voucher_redemptions_voucher_id`: `voucher_id` → `vouchers(id)` ON DELETE RESTRICT
- **FK** `fk_voucher_redemptions_order_id`: `order_id` → `orders(id)` ON DELETE RESTRICT
- **UNIQUE constraint** `uq_voucher_redemptions_order_id` (order_id)
- **CHECK** `ck_redemptions_status`: `status IN ('RESERVED','USED','RELEASED')`
- **CHECK** `ck_redemptions_amount`: `discount_amount > 0`
- **CHECK** `ck_redemptions_times`: `(status <> 'USED' OR used_at IS NOT NULL) AND ((status = 'RELEASED') = (released_at IS NOT NULL))`
- **INDEX** `ix_redemptions_user` (voucher_id, user_id) WHERE status IN ('RESERVED','USED') — Đếm lượt của khách (BR-VOU-03)

#### `order_db.order_refund_requests`

Yêu cầu hoàn tiền **do Order phát ra**, theo từng lần thử: căn cứ để Order tính `payment_status` chính xác và idempotent khi có nhiều khoản dư (BR-PAY-11). Bản ghi gốc của hoàn tiền nằm ở `payment_db.refunds`. **Mới** (không có ở baseline).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `attempt_id` | UUID | không |  | PK, REF → `payment_db.payment_attempts.id` | Lần thử được yêu cầu hoàn; PK: tối đa một yêu cầu mỗi lần thử |
| `order_id` | UUID | không |  | FK → `orders.id` | Đơn |
| `attempt_role` | VARCHAR(8) | không |  |  | `COUNTED` / `EXCESS` |
| `reason` | VARCHAR(20) | không |  |  | `ORDER_CANCELLED`, `DELIVERY_FAILED`, `LATE_PAYMENT`, `DUPLICATE_PAYMENT` |
| `amount` | BIGINT | không |  |  | Số tiền yêu cầu hoàn (= số tiền lần thử) |
| `status` | VARCHAR(10) | không | `'REQUESTED'` |  | `REQUESTED` / `COMPLETED` (nhận sự kiện REFUND_COMPLETED) |
| `requested_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm Order ghi yêu cầu (cùng transaction với outbox yêu cầu hoàn) |
| `completed_at` | TIMESTAMPTZ | có |  |  | Thời điểm nhận xác nhận hoàn tất |

Ràng buộc và chỉ mục:

- **PK** `pk_order_refund_requests` (attempt_id)
- **FK** `fk_order_refund_requests_order_id`: `order_id` → `orders(id)` ON DELETE RESTRICT
- **CHECK** `ck_orr_role`: `attempt_role IN ('COUNTED','EXCESS')`
- **CHECK** `ck_orr_reason`: `reason IN ('ORDER_CANCELLED','DELIVERY_FAILED','LATE_PAYMENT','DUPLICATE_PAYMENT')`
- **CHECK** `ck_orr_amount`: `amount > 0`
- **CHECK** `ck_orr_status`: `status IN ('REQUESTED','COMPLETED') AND ((status = 'COMPLETED') = (completed_at IS NOT NULL))`
- **INDEX** `ix_orr_open` (order_id) WHERE status = 'REQUESTED' — Đơn còn yêu cầu hoàn mở → REFUND_PENDING

#### `order_db.idempotency_keys`

Khóa idempotency của yêu cầu đặt hàng (BR-CHK-04), lưu 24 giờ. **Sửa** (baseline `idempotency_keys`).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã bản ghi |
| `user_id` | UUID | không |  | REF → `auth_db.users.id` | Khách |
| `idempotency_key` | VARCHAR(128) | không |  |  | Khóa do giao diện sinh |
| `request_hash` | CHAR(64) | không |  |  | Hash nội dung yêu cầu; khác nội dung → `409` |
| `status` | VARCHAR(12) | không | `'IN_PROGRESS'` |  | `IN_PROGRESS` / `COMPLETED` / `FAILED` |
| `order_id` | UUID | có |  | FK → `orders.id`, UQ | Đơn của lần chạy Saga gần nhất |
| `response_status` | INTEGER | có |  |  | Mã HTTP đã trả |
| `response_body` | JSONB | có |  |  | Phản hồi đã trả (trả lại khi gửi lại) |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `updated_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm cập nhật cuối |
| `expires_at` | TIMESTAMPTZ | không | `now() + interval '24 hours'` |  | Hạn 24 giờ |

Ràng buộc và chỉ mục:

- **PK** `pk_idempotency_keys` (id)
- **FK** `fk_idempotency_keys_order_id`: `order_id` → `orders(id)` ON DELETE RESTRICT
- **UNIQUE constraint** `uq_idempotency_keys_order_id` (order_id)
- **UNIQUE constraint** `uq_idem_user_key` (user_id, idempotency_key) — Một bản ghi mỗi (khách, khóa) (INV-D-01)
- **CHECK** `ck_idem_status`: `status IN ('IN_PROGRESS','COMPLETED','FAILED')`
- **CHECK** `ck_idem_completed`: `status <> 'COMPLETED' OR (order_id IS NOT NULL AND response_status IS NOT NULL)`

#### `order_db.outbox_events`

Transactional outbox (BR-OBX-01): sự kiện/lệnh gửi Catalog, Payment, Shipping, Notification, ghi cùng transaction với thay đổi nghiệp vụ; gửi tuần tự theo đơn hàng. **Mới** (không có ở baseline).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | BIGINT IDENTITY | không |  | PK | Khóa kỹ thuật; **không** dùng làm thứ tự (giá trị cấp lúc INSERT, không theo thứ tự commit) |
| `event_id` | UUID | không | `gen_random_uuid()` | UQ | Khóa duy nhất của sự kiện; bên nhận idempotent theo khóa này (BR-OBX-03) |
| `aggregate_type` | VARCHAR(30) | không |  |  | Loại đối tượng (đơn hàng) |
| `aggregate_id` | UUID | không |  |  | Mã đối tượng (người dùng hoặc đơn) |
| `aggregate_seq` | BIGINT | không |  |  | Số thứ tự tăng dần trong đối tượng, cấp = MAX + 1 khi đang giữ khóa của đối tượng; quyết định thứ tự gửi (BR-OBX-02). Phía phát không dùng lại số; bên nhận **không** được giả định dãy số liên tục, vì ngoại lệ D-47 có thể làm một đích thấy khoảng trống (D-60) |
| `event_type` | VARCHAR(60) | không |  |  | Ví dụ `RESERVATION_RELEASE`, `EMAIL_REQUESTED` |
| `destination` | VARCHAR(20) | không |  |  | Service nhận: Catalog, Payment, Shipping, Notification |
| `payload` | JSONB | không |  |  | Nội dung lệnh; liên kết chứa token bị xóa ngay khi gửi xong (BR-OBX-07) |
| `status` | VARCHAR(12) | không | `'PENDING'` |  | `PENDING` / `DISPATCHED` / `SKIPPED` (thư chứa token đã hết hạn trước khi gửi) |
| `claim_token` | UUID | có |  |  | Mã lần nhận việc (lease) của worker; kết quả chỉ ghi được khi còn đúng mã này |
| `locked_until` | TIMESTAMPTZ | có |  |  | Hết hạn lease; quá hạn → worker khác được nhận lại (worker chết không làm kẹt sự kiện) |
| `attempts` | INTEGER | không | `0` |  | Số lần gửi |
| `next_attempt_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm thử lại (lùi dần, tối đa cách 10 phút) |
| `last_error` | VARCHAR(500) | có |  |  | Lỗi cuối, không chứa token |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `completed_at` | TIMESTAMPTZ | có |  |  | Thời điểm rời hàng đợi (DISPATCHED hoặc SKIPPED) |

Ràng buộc và chỉ mục:

- **PK** `pk_outbox_events` (id)
- **UNIQUE constraint** `uq_outbox_events_event_id` (event_id)
- **UNIQUE constraint** `uq_outbox_aggregate_seq` (aggregate_type, aggregate_id, aggregate_seq) — Một số thứ tự cho mỗi vị trí trong luồng sự kiện của đối tượng
- **CHECK** `ck_outbox_status`: `status IN ('PENDING','DISPATCHED','SKIPPED')` — Trạng thái hợp lệ
- **CHECK** `ck_outbox_completed`: `(status = 'PENDING') = (completed_at IS NULL)` — Rời hàng đợi thì có thời điểm
- **CHECK** `ck_outbox_lease`: `(claim_token IS NULL) = (locked_until IS NULL) AND (status = 'PENDING' OR claim_token IS NULL)` — Lease đủ cặp và chỉ tồn tại khi còn PENDING
- **CHECK** `ck_outbox_attempts`: `attempts >= 0`
- **CHECK** `ck_outbox_seq`: `aggregate_seq >= 1`
- **INDEX** `ix_outbox_pending_aggregate` (aggregate_type, aggregate_id, aggregate_seq) WHERE status = 'PENDING' — Lấy sự kiện có số thứ tự nhỏ nhất chưa gửi của từng đối tượng (FIFO)
- **INDEX** `ix_outbox_pending_due` (next_attempt_at) WHERE status = 'PENDING' — Bộ chuyển phát quét sự kiện đến hạn

### 5.4. `payment_db` — Payment

> D-54 bổ sung payment_attempt_requests; hai bảng lưu trữ chỉ đọc ở mục 5.4.1 nằm ngoài 35 bảng nghiệp vụ.

#### `payment_db.payment_attempts`

Lần thử thanh toán VNPay (0..N mỗi đơn). **Sửa** (baseline `payments (phần VNPay)`).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã lần thử |
| `order_id` | UUID | không |  | REF → `order_db.orders.id` | Đơn |
| `order_code` | VARCHAR(32) | không |  |  | Ảnh chụp mã đơn (nội dung thanh toán) |
| `user_id` | UUID | không |  | REF → `auth_db.users.id` | Chủ đơn (kiểm quyền trang kết quả) |
| `txn_ref` | VARCHAR(64) | không |  | UQ | `vnp_TxnRef`, duy nhất toàn hệ thống (INV-D-04). Dạng `BS3P` + 32 ký tự hex của `id` (36 ký tự chữ-số), có tiền tố riêng của dự án để không trùng giao dịch của dự án khác dùng chung merchant Sandbox (D-58) |
| `amount` | BIGINT | không |  |  | Số tiền VND = tổng đơn (gửi VNPay × 100) |
| `status` | VARCHAR(16) | không | `'PENDING'` |  | `PENDING`, `PAID`, `FAILED`, `EXPIRED`, `UNCERTAIN`, `REFUND_PENDING`, `REFUNDED` |
| `vnp_create_date` | CHAR(14) | không |  |  | `vnp_CreateDate` đã gửi (yyyyMMddHHmmss, GMT+7); dùng làm `vnp_TransactionDate` khi truy vấn |
| `expires_at` | TIMESTAMPTZ | không |  |  | min(tạo + 15 phút, T0 + 30) |
| `payment_url` | TEXT | có |  |  | Liên kết đã ký; trả lại khi lần thử còn `PENDING` (không chứa khóa bí mật) |
| `vnp_transaction_no` | VARCHAR(20) | có |  |  | Mã giao dịch VNPay. Một mã không bao giờ được tự động ghi nhận `PAID` cho hai lần thử: trùng mã → lần thử sau giữ `UNCERTAIN` + cờ `CONFLICT` (kiểm dưới khóa advisory theo mã, D-58, E-28) |
| `vnp_bank_code` | VARCHAR(20) | có |  |  | Mã ngân hàng |
| `vnp_response_code` | VARCHAR(4) | có |  |  | `vnp_ResponseCode` cuối |
| `vnp_transaction_status` | VARCHAR(4) | có |  |  | `vnp_TransactionStatus` cuối |
| `paid_at` | TIMESTAMPTZ | có |  |  | Thời điểm thanh toán **theo VNPay** (`vnp_PayDate`, GMT+7) hoặc theo bằng chứng Admin nhập khi chốt thủ công. Không dùng thời điểm máy chủ nhận tin (thời điểm đó nằm ở `payment_logs.created_at`). Thiếu/sai `vnp_PayDate` → không đủ bằng chứng `PAID` (D-58) |
| `review_flag` | VARCHAR(16) | có |  |  | Cần Admin xem: `LATE_SUCCESS`, `CONFLICT`, `CUSTOMER_CARE` (mã 04) |
| `review_resolved_at` | TIMESTAMPTZ | có |  |  | Admin đã xem xét |
| `review_resolved_by` | UUID | có |  | REF → `auth_db.users.id` | Admin xem xét |
| `last_query_at` | TIMESTAMPTZ | có |  |  | Lần truy vấn `querydr` gần nhất (giới hạn 1 lần/30 giây) |
| `next_query_at` | TIMESTAMPTZ | có |  |  | Lịch truy vấn kế tiếp (`UNCERTAIN`: 5 phút → mỗi giờ, đến 7 ngày) |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `updated_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm cập nhật cuối |

Ràng buộc và chỉ mục:

- **PK** `pk_payment_attempts` (id)
- **UNIQUE constraint** `uq_payment_attempts_txn_ref` (txn_ref)
- **UNIQUE INDEX một phần** `uq_attempts_one_open` (order_id) WHERE status IN ('PENDING','UNCERTAIN') — Tối đa **một** lần thử `PENDING`/`UNCERTAIN` mỗi đơn (INV-D-03)
- **UNIQUE constraint** `uq_attempts_id_amount` (id, amount) — Đích của khóa ngoại kép từ `refunds` (số tiền hoàn = số tiền lần thử)
- **CHECK** `ck_attempts_status`: `status IN ('PENDING','PAID','FAILED','EXPIRED','UNCERTAIN','REFUND_PENDING','REFUNDED')`
- **CHECK** `ck_attempts_amount`: `amount >= 5000` — C-04, INV-M-11
- **CHECK** `ck_attempts_paid`: `status NOT IN ('PAID','REFUND_PENDING','REFUNDED') OR (vnp_transaction_no IS NOT NULL AND paid_at IS NOT NULL)` — Đã trả phải có mã giao dịch
- **CHECK** `ck_attempts_flag`: `review_flag IS NULL OR review_flag IN ('LATE_SUCCESS','CONFLICT','CUSTOMER_CARE')`
- **CHECK** `ck_attempts_expiry`: `expires_at > created_at`
- **INDEX** `ix_attempts_order` (order_id) — Các lần thử của đơn
- **INDEX** `ix_attempts_pending_due` (expires_at) WHERE status = 'PENDING' — Truy vấn lần thử quá hạn (REC-07)
- **INDEX** `ix_attempts_uncertain_due` (next_query_at) WHERE status = 'UNCERTAIN' — Đối soát định kỳ (REC-08)
- **INDEX** `ix_attempts_review` (created_at) WHERE review_flag IS NOT NULL AND review_resolved_at IS NULL — Hàng đợi Admin (UC24)
- **UNIQUE INDEX** `uq_attempts_vnp_txn` (vnp_transaction_no) WHERE vnp_transaction_no IS NOT NULL — Chặn ghi nhận cùng số giao dịch trên hai lần thử, kể cả khi IPN, QueryDR và Admin chạy đồng thời.
- **UNIQUE** `uq_attempts_order_id_id` (order_id, id) — Đích của FK kép từ bảng khóa yêu cầu.

#### `payment_db.cod_records`

Bản ghi tiền thu hộ COD của một đơn. **Mới** (baseline `payments (phần COD)`).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã bản ghi |
| `order_id` | UUID | không |  | REF → `order_db.orders.id`, UQ | Đơn; UQ: một bản ghi COD mỗi đơn (INV-D-05) |
| `order_code` | VARCHAR(32) | có |  |  | Ảnh chụp mã đơn; NULL với dấu đã hủy |
| `user_id` | UUID | có |  | REF → `auth_db.users.id` | Chủ đơn, chép từ lệnh tạo COD; dùng kiểm quyền xem (NULL với dấu đã hủy) |
| `amount` | BIGINT | có |  |  | Số tiền thu = tổng đơn (VND); NULL với dấu đã hủy |
| `status` | VARCHAR(12) | không |  |  | `COD_PENDING`, `COLLECTED`, `SETTLED`, `CANCELLED` |
| `is_tombstone` | BOOLEAN | không | `false` |  | Lệnh hủy đến trước lệnh tạo (BR-OBX-04) |
| `collected_at` | TIMESTAMPTZ | có |  |  | Thời điểm giao thành công (đơn vị vận chuyển đã thu) |
| `settled_at` | TIMESTAMPTZ | có |  |  | Thời điểm đối soát |
| `settlement_ref` | VARCHAR(50) | có |  |  | Số tham chiếu bảng kê đối soát |
| `settled_by` | UUID | có |  | REF → `auth_db.users.id` | Admin đối soát |
| `cancelled_at` | TIMESTAMPTZ | có |  |  | Thời điểm hủy |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `updated_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm cập nhật cuối |

Ràng buộc và chỉ mục:

- **PK** `pk_cod_records` (id)
- **UNIQUE constraint** `uq_cod_records_order_id` (order_id)
- **CHECK** `ck_cod_status`: `status IN ('COD_PENDING','COLLECTED','SETTLED','CANCELLED')`
- **CHECK** `ck_cod_amount`: `is_tombstone OR (amount IS NOT NULL AND amount > 0 AND order_code IS NOT NULL AND user_id IS NOT NULL)` — Bản ghi thật phải có số tiền > 0 và chủ đơn (viết rõ IS NOT NULL vì CHECK cho qua giá trị NULL)
- **CHECK** `ck_cod_tombstone`: `NOT is_tombstone OR status = 'CANCELLED'`
- **CHECK** `ck_cod_collected`: `status NOT IN ('COLLECTED','SETTLED') OR collected_at IS NOT NULL` — INV-M-06: `SETTLED` ⇒ đã `COLLECTED`
- **CHECK** `ck_cod_settled`: `status <> 'SETTLED' OR (settled_at IS NOT NULL AND settlement_ref IS NOT NULL AND settled_by IS NOT NULL)` — BR-COD-03
- **INDEX** `ix_cod_status` (status, collected_at) — Hàng đợi COD chưa đối soát, dashboard

#### `payment_db.refunds`

Yêu cầu hoàn tiền mô phỏng cho một lần thử `PAID` (BR-REF). **Mới** (không có ở baseline).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã hoàn tiền |
| `attempt_id` | UUID | không |  | FK → `payment_attempts.id`, UQ | Lần thử; UQ: tối đa một hoàn tiền mỗi lần thử (INV-D-07) |
| `amount` | BIGINT | không |  |  | = số tiền lần thử; khóa ngoại kép (attempt_id, amount) bảo đảm |
| `attempt_role` | VARCHAR(8) | không |  |  | `COUNTED` (lần được tính) / `EXCESS` (khoản dư) — do Order quyết định |
| `reason` | VARCHAR(20) | không |  |  | `ORDER_CANCELLED`, `DELIVERY_FAILED`, `LATE_PAYMENT`, `DUPLICATE_PAYMENT` |
| `status` | VARCHAR(10) | không | `'REQUESTED'` |  | `REQUESTED` / `COMPLETED` |
| `requested_by_type` | VARCHAR(10) | không |  |  | `CUSTOMER`, `ADMIN`, `SYSTEM` |
| `requested_by_id` | UUID | có |  | REF → `auth_db.users.id` | Người yêu cầu |
| `request_note` | VARCHAR(500) | có |  |  | Ghi chú yêu cầu |
| `requested_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm yêu cầu |
| `reference_no` | VARCHAR(50) | có |  |  | Mã tham chiếu ghi nhận nội bộ (không phải mã ngân hàng) |
| `completion_note` | VARCHAR(500) | có |  |  | Ghi chú hoàn tất |
| `completed_by` | UUID | có |  | REF → `auth_db.users.id` | Admin ghi nhận |
| `completed_at` | TIMESTAMPTZ | có |  |  | Thời điểm ghi nhận |

Ràng buộc và chỉ mục:

- **PK** `pk_refunds` (id)
- **FK** `fk_refunds_attempt_id`: `attempt_id` → `payment_attempts(id)` ON DELETE RESTRICT
- **UNIQUE constraint** `uq_refunds_attempt_id` (attempt_id)
- **CHECK** `ck_refunds_role`: `attempt_role IN ('COUNTED','EXCESS')`
- **CHECK** `ck_refunds_reason`: `reason IN ('ORDER_CANCELLED','DELIVERY_FAILED','LATE_PAYMENT','DUPLICATE_PAYMENT')`
- **CHECK** `ck_refunds_status`: `status IN ('REQUESTED','COMPLETED')`
- **CHECK** `ck_refunds_requester`: `requested_by_type IN ('CUSTOMER','ADMIN','SYSTEM')`
- **CHECK** `ck_refunds_completed`: `(status = 'COMPLETED') = (reference_no IS NOT NULL AND completed_by IS NOT NULL AND completed_at IS NOT NULL)` — BR-REF-06
- **FK kép** `fk_refunds_attempt_amount`: `FOREIGN KEY (attempt_id, amount) REFERENCES payment_attempts (id, amount)` — Số tiền hoàn = số tiền lần thử (INV-M-05)
- **INDEX** `ix_refunds_pending` (requested_at) WHERE status = 'REQUESTED' — Hàng đợi hoàn tiền (UC26)
- **Trigger** `trg_refund_completed_immutable`: hoàn tiền `COMPLETED` không sửa/xóa

#### `payment_db.payment_logs`

Nhật ký thanh toán: tạo URL, Return, IPN, truy vấn, thao tác Admin (chỉ thêm). **Sửa** (baseline `payment_logs`).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | BIGINT IDENTITY | không |  | PK | Thứ tự ghi |
| `attempt_id` | UUID | có |  | FK → `payment_attempts.id` | Lần thử; NULL khi IPN có `txn_ref` không tồn tại (trả `01`) |
| `cod_record_id` | UUID | có |  | FK → `cod_records.id` | Bản ghi COD liên quan |
| `refund_id` | UUID | có |  | FK → `refunds.id` | Hoàn tiền liên quan |
| `event_type` | VARCHAR(30) | không |  |  | `CREATE_URL`, `RETURN`, `IPN`, `QUERYDR`, `LATE_SUCCESS`, `MANUAL_RESOLUTION`, `COD_EVENT`, `REFUND_EVENT` |
| `raw_payload` | JSONB | có |  |  | Tham số nhận/gửi; không có khóa bí mật |
| `signature_valid` | BOOLEAN | có |  |  | Kết quả kiểm chữ ký; NULL nếu sự kiện không ký |
| `response_code` | VARCHAR(4) | có |  |  | `RspCode` trả VNPay hoặc mã nhận được |
| `result_status` | VARCHAR(16) | có |  |  | Trạng thái sau xử lý |
| `actor_id` | UUID | có |  | REF → `auth_db.users.id` | Admin (chốt thủ công, xem xét) |
| `note` | VARCHAR(500) | có |  |  | Bằng chứng chốt thủ công (BR-RCN-07) |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm |

Ràng buộc và chỉ mục:

- **PK** `pk_payment_logs` (id)
- **FK** `fk_payment_logs_attempt_id`: `attempt_id` → `payment_attempts(id)` ON DELETE RESTRICT
- **FK** `fk_payment_logs_cod_record_id`: `cod_record_id` → `cod_records(id)` ON DELETE RESTRICT
- **FK** `fk_payment_logs_refund_id`: `refund_id` → `refunds(id)` ON DELETE RESTRICT
- **CHECK** `ck_paylogs_type`: `event_type IN ('CREATE_URL','RETURN','IPN','QUERYDR','LATE_SUCCESS','MANUAL_RESOLUTION','COD_EVENT','REFUND_EVENT')`
- **CHECK** `ck_paylogs_manual`: `event_type <> 'MANUAL_RESOLUTION' OR (actor_id IS NOT NULL AND note IS NOT NULL)` — Chốt thủ công phải có người và bằng chứng
- **INDEX** `ix_paylogs_attempt` (attempt_id, id) — Nhật ký của lần thử
- **Trigger** `trg_reject_modification`: chặn `UPDATE`/`DELETE` (bảng chỉ thêm)

#### `payment_db.outbox_events`

Transactional outbox (BR-OBX-01): sự kiện/lệnh gửi Order, ghi cùng transaction với thay đổi nghiệp vụ; gửi tuần tự theo đơn hàng. **Mới** (không có ở baseline).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | BIGINT IDENTITY | không |  | PK | Khóa kỹ thuật; **không** dùng làm thứ tự (giá trị cấp lúc INSERT, không theo thứ tự commit) |
| `event_id` | UUID | không | `gen_random_uuid()` | UQ | Khóa duy nhất của sự kiện; bên nhận idempotent theo khóa này (BR-OBX-03) |
| `aggregate_type` | VARCHAR(30) | không |  |  | Loại đối tượng (đơn hàng) |
| `aggregate_id` | UUID | không |  |  | Mã đối tượng (người dùng hoặc đơn) |
| `aggregate_seq` | BIGINT | không |  |  | Số thứ tự tăng dần trong đối tượng, cấp = MAX + 1 khi đang giữ khóa của đối tượng; quyết định thứ tự gửi (BR-OBX-02). Phía phát không dùng lại số; bên nhận **không** được giả định dãy số liên tục, vì ngoại lệ D-47 có thể làm một đích thấy khoảng trống (D-60) |
| `event_type` | VARCHAR(60) | không |  |  | Ví dụ `RESERVATION_RELEASE`, `EMAIL_REQUESTED` |
| `destination` | VARCHAR(20) | không |  |  | Service nhận: Order |
| `payload` | JSONB | không |  |  | Nội dung lệnh; liên kết chứa token bị xóa ngay khi gửi xong (BR-OBX-07) |
| `status` | VARCHAR(12) | không | `'PENDING'` |  | `PENDING` / `DISPATCHED` / `SKIPPED` (thư chứa token đã hết hạn trước khi gửi) |
| `claim_token` | UUID | có |  |  | Mã lần nhận việc (lease) của worker; kết quả chỉ ghi được khi còn đúng mã này |
| `locked_until` | TIMESTAMPTZ | có |  |  | Hết hạn lease; quá hạn → worker khác được nhận lại (worker chết không làm kẹt sự kiện) |
| `attempts` | INTEGER | không | `0` |  | Số lần gửi |
| `next_attempt_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm thử lại (lùi dần, tối đa cách 10 phút) |
| `last_error` | VARCHAR(500) | có |  |  | Lỗi cuối, không chứa token |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `completed_at` | TIMESTAMPTZ | có |  |  | Thời điểm rời hàng đợi (DISPATCHED hoặc SKIPPED) |

Ràng buộc và chỉ mục:

- **PK** `pk_outbox_events` (id)
- **UNIQUE constraint** `uq_outbox_events_event_id` (event_id)
- **UNIQUE constraint** `uq_outbox_aggregate_seq` (aggregate_type, aggregate_id, aggregate_seq) — Một số thứ tự cho mỗi vị trí trong luồng sự kiện của đối tượng
- **CHECK** `ck_outbox_status`: `status IN ('PENDING','DISPATCHED','SKIPPED')` — Trạng thái hợp lệ
- **CHECK** `ck_outbox_completed`: `(status = 'PENDING') = (completed_at IS NULL)` — Rời hàng đợi thì có thời điểm
- **CHECK** `ck_outbox_lease`: `(claim_token IS NULL) = (locked_until IS NULL) AND (status = 'PENDING' OR claim_token IS NULL)` — Lease đủ cặp và chỉ tồn tại khi còn PENDING
- **CHECK** `ck_outbox_attempts`: `attempts >= 0`
- **CHECK** `ck_outbox_seq`: `aggregate_seq >= 1`
- **INDEX** `ix_outbox_pending_aggregate` (aggregate_type, aggregate_id, aggregate_seq) WHERE status = 'PENDING' — Lấy sự kiện có số thứ tự nhỏ nhất chưa gửi của từng đối tượng (FIFO)
- **INDEX** `ix_outbox_pending_due` (next_attempt_at) WHERE status = 'PENDING' — Bộ chuyển phát quét sự kiện đến hạn

#### 5.4.1. Lưu trữ legacy chỉ đọc (D-52, APPROVED WITH CONDITIONS, P6-05)

Revision `0003_contract` của `payment_db` **đổi tên** hai bảng baseline thay vì biến đổi hay xóa: `payments` → `legacy_payments`, `payment_logs` → `legacy_payment_logs`. Hai bảng này giữ nguyên cột, kiểu, dữ liệu và UUID của baseline, có trigger `reject_modification` chặn `UPDATE`/`DELETE` và COMMENT ghi "lưu trữ legacy, không dùng trong mã". Chúng **không** thuộc 35 bảng nghiệp vụ mục tiêu.

- Dòng `payment_attempts`/`cod_records` được backfill từ `legacy_payments` dùng **cùng UUID** với dòng gốc, nên nối được với lưu trữ mà không cần cột mới.
- `payment_logs` mục tiêu được tạo mới với khóa `BIGINT IDENTITY` và bộ `event_type` mục tiêu. Migration **không** chép hay ánh xạ lại nhật ký cũ: `SIGNATURE_INVALID` không cho biết là Return hay IPN, `CANCEL` của VNPay không có mã đích tương ứng.
- Kiểm trước/sau trên cùng một transaction: số dòng và hash (UUID, số tiền, trạng thái, `txn_ref`) của `legacy_payments`, `legacy_payment_logs` phải trùng với `payments`, `payment_logs` trước khi đổi tên.
- **Downgrade:** so sánh đầy đủ từng dòng backfill với bản chiếu xác định từ archive. Yêu cầu không có nhật ký, hoàn tiền, outbox hoặc ánh xạ trong bảng đích. Nếu không chứng minh được an toàn, từ chối và dùng quy trình backup/restore đã duyệt.

#### 5.4.2. `payment_db.payment_attempt_requests` — **APPROVED** (D-54)

Ánh xạ bền vững khóa yêu cầu tạo lần thử (S4) tới lần thử đã trả về. Mục đích: gửi lại **cùng** khóa luôn nhận **cùng** lần thử, kể cả khi lần thử đã `FAILED`/`EXPIRED`/`PAID`, và một lần thử `PENDING` có thể được trả cho nhiều khóa khác nhau. `payment_db` có 6 bảng và tổng số bảng nghiệp vụ là 35.

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `order_id` | UUID | không |  | PK (1), REF → `order_db.orders.id` | Phạm vi khóa: theo đơn |
| `request_key` | VARCHAR(160) | không |  | PK (2) | Khóa do Order gửi: `<Idempotency-Key>:first` (lần thử đầu của checkout) hoặc `pay:<Idempotency-Key>` (khách bấm "Thanh toán") |
| `request_hash` | CHAR(64) | không |  |  | SHA-256 của nội dung chuẩn hóa `{order_id, order_code, user_id, amount, order_deadline_at}`. Không gồm `client_ip` |
| `attempt_id` | UUID | không |  | FK kép với order_id | Lần thử đã trả về cho khóa này |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm ghi |

Ràng buộc và chỉ mục: **PK** `pk_payment_attempt_requests` (order_id, request_key); **FK** `fk_par_order_attempt` (order_id, attempt_id) → `payment_attempts(order_id, id) ON DELETE RESTRICT; **CHECK** `ck_par_key_len`: `length(request_key) BETWEEN 8 AND 160`; **INDEX** `ix_par_attempt` (attempt_id). Dòng ghi **cùng transaction** với việc tạo hoặc trả lại lần thử, dưới khóa advisory theo đơn. Yêu cầu bị từ chối (`409`/`422`) không được ghi. Dòng không bị xóa trong phạm vi dự án. Phân tích phương án: `P6_05_PRE_IMPLEMENTATION_REVIEW.md` mục 6.2.

### 5.5. `shipping_db` — Shipping

#### `shipping_db.shipments`

Vận đơn: một đơn một vận đơn; Admin đóng vai đơn vị vận chuyển. **Sửa** (baseline `shipments`).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã vận đơn nội bộ |
| `order_id` | UUID | không |  | REF → `order_db.orders.id`, UQ | Đơn; UQ: một vận đơn mỗi đơn (INV-D-05) |
| `order_code` | VARCHAR(32) | có |  |  | Ảnh chụp mã đơn (chỉ Admin, chủ đơn) |
| `user_id` | UUID | có |  | REF → `auth_db.users.id` | Chủ đơn (kiểm quyền xem đầy đủ) |
| `tracking_code` | VARCHAR(20) | có |  | UQ | Mã vận đơn ngẫu nhiên, không đoán được; NULL với dấu đã hủy |
| `carrier_name` | VARCHAR(80) | không | `'BookStore3P Express'` |  | Tên hãng (mô phỏng) |
| `recipient_name` | VARCHAR(120) | có |  |  | Người nhận (không công khai) |
| `recipient_phone` | VARCHAR(20) | có |  |  | SĐT (không công khai) |
| `province` | VARCHAR(100) | có |  |  | Tỉnh/thành đích (công khai) |
| `full_address` | VARCHAR(500) | có |  |  | Địa chỉ đầy đủ (không công khai) |
| `zone` | VARCHAR(20) | có |  |  | Vùng phí |
| `shipping_fee` | BIGINT | có |  |  | Phí của đơn (VND) |
| `status` | VARCHAR(20) | không | `'READY_TO_SHIP'` |  | 9 trạng thái (mục 6.6 BUSINESS_RULES) |
| `failed_attempt_count` | SMALLINT | không | `0` |  | Số lần giao thất bại (0–3) |
| `last_failure_reason` | VARCHAR(20) | có |  |  | `UNREACHABLE`, `ABSENT`, `WRONG_ADDRESS`, `REFUSED` |
| `estimated_delivery_date` | DATE | có |  |  | Ngày giao dự kiến (công khai) |
| `picked_up_at` | TIMESTAMPTZ | có |  |  | Bàn giao |
| `delivered_at` | TIMESTAMPTZ | có |  |  | Giao thành công |
| `returned_at` | TIMESTAMPTZ | có |  |  | Hàng hoàn đã về kho |
| `cancelled_at` | TIMESTAMPTZ | có |  |  | Hủy |
| `is_tombstone` | BOOLEAN | không | `false` |  | Lệnh hủy đến trước lệnh tạo |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `updated_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm cập nhật cuối |

Ràng buộc và chỉ mục:

- **PK** `pk_shipments` (id)
- **UNIQUE constraint** `uq_shipments_order_id` (order_id)
- **UNIQUE constraint** `uq_shipments_tracking_code` (tracking_code)
- **CHECK** `ck_shipments_status`: `status IN ('READY_TO_SHIP','PICKED_UP','IN_TRANSIT','OUT_FOR_DELIVERY','DELIVERED','DELIVERY_FAILED','RETURNING','RETURNED','CANCELLED')`
- **CHECK** `ck_shipments_failures`: `failed_attempt_count BETWEEN 0 AND 3` — BR-SHP-06
- **CHECK** `ck_shipments_reason`: `last_failure_reason IS NULL OR last_failure_reason IN ('UNREACHABLE','ABSENT','WRONG_ADDRESS','REFUSED')`
- **CHECK** `ck_shipments_failed`: `status <> 'DELIVERY_FAILED' OR last_failure_reason IS NOT NULL` — Giao thất bại có lý do
- **CHECK** `ck_shipments_data`: `is_tombstone OR (tracking_code IS NOT NULL AND recipient_name IS NOT NULL AND recipient_phone IS NOT NULL AND province IS NOT NULL AND full_address IS NOT NULL AND shipping_fee IS NOT NULL AND shipping_fee >= 0 AND order_code IS NOT NULL)` — Vận đơn thật đủ dữ liệu giao hàng
- **CHECK** `ck_shipments_tombstone`: `NOT is_tombstone OR status = 'CANCELLED'`
- **CHECK** `ck_shipments_delivered`: `(status = 'DELIVERED') = (delivered_at IS NOT NULL)`
- **INDEX** `ix_shipments_status` (status, updated_at) — Hàng đợi Admin: cần cập nhật, `RETURNING`

#### `shipping_db.tracking_events`

Sự kiện hành trình (chỉ thêm); mô tả công khai không chứa dữ liệu cá nhân. **Sửa** (baseline `tracking_events`).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | BIGINT IDENTITY | không |  | PK | Thứ tự ghi |
| `shipment_id` | UUID | không |  | FK → `shipments.id` | Vận đơn |
| `status` | VARCHAR(20) | không |  |  | Trạng thái sau sự kiện |
| `delivery_attempt_no` | SMALLINT | có |  |  | Lần giao (1–3) cho `OUT_FOR_DELIVERY`, `DELIVERY_FAILED` |
| `failure_reason` | VARCHAR(20) | có |  |  | Lý do giao thất bại |
| `location` | VARCHAR(150) | có |  |  | Địa điểm (cấp tỉnh/kho) |
| `public_description` | VARCHAR(255) | không |  |  | Mô tả công khai, không chứa tên, SĐT, địa chỉ |
| `actor_type` | VARCHAR(10) | không |  |  | `ADMIN` / `SYSTEM` |
| `actor_id` | UUID | có |  | REF → `auth_db.users.id` | Admin thao tác |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm |

Ràng buộc và chỉ mục:

- **PK** `pk_tracking_events` (id)
- **FK** `fk_tracking_events_shipment_id`: `shipment_id` → `shipments(id)` ON DELETE RESTRICT
- **UNIQUE constraint** `uq_tracking_once` (shipment_id, status, delivery_attempt_no) NULLS NOT DISTINCT — Mỗi bước (và mỗi lần giao) có đúng một sự kiện; gửi lại không tạo thêm (AC-SHP-06; PostgreSQL ≥ 15)
- **CHECK** `ck_tracking_status`: `status IN ('READY_TO_SHIP','PICKED_UP','IN_TRANSIT','OUT_FOR_DELIVERY','DELIVERED','DELIVERY_FAILED','RETURNING','RETURNED','CANCELLED')`
- **CHECK** `ck_tracking_attempt`: `(status IN ('OUT_FOR_DELIVERY','DELIVERY_FAILED')) = (delivery_attempt_no IS NOT NULL) AND (delivery_attempt_no IS NULL OR delivery_attempt_no BETWEEN 1 AND 3)` — Lần giao bắt buộc và chỉ có ở bước đi giao/giao thất bại
- **CHECK** `ck_tracking_failed`: `(status = 'DELIVERY_FAILED') = (failure_reason IS NOT NULL) AND (failure_reason IS NULL OR failure_reason IN ('UNREACHABLE','ABSENT','WRONG_ADDRESS','REFUSED'))` — BR-SHP-05
- **CHECK** `ck_tracking_actor`: `actor_type IN ('ADMIN','SYSTEM') AND (actor_type <> 'ADMIN' OR actor_id IS NOT NULL)` — BR-ADM-01
- **Trigger** `trg_reject_modification`: chặn `UPDATE`/`DELETE` (bảng chỉ thêm)

### 5.6. `notification_db` — Notification

#### `notification_db.notifications`

Thư thông báo: lưu trước khi gửi; idempotent theo `event_key` (BR-NTF-04/07). **Mới (database mới)** (không có ở baseline).

| Cột | Kiểu | NULL | Mặc định | Khóa | Mô tả |
|---|---|---|---|---|---|
| `id` | UUID | không | `gen_random_uuid()` | PK | Mã thư |
| `event_key` | VARCHAR(150) | không |  | UQ | Ví dụ `ORDER_PLACED:<mã đơn>`, `PASSWORD_RESET:<mã token>` (INV-D-08) |
| `type` | VARCHAR(30) | không |  |  | 8 loại thư (BR-NTF-01) |
| `source_service` | VARCHAR(10) | không |  |  | `AUTH` / `ORDER` |
| `recipient_email` | VARCHAR(150) | có |  |  | Người nhận; NULL với dấu đã hủy |
| `recipient_name` | VARCHAR(120) | có |  |  | Tên người nhận |
| `template_data` | JSONB | có |  |  | Biến của mẫu thư (mã đơn, tổng tiền, trạng thái); không có SĐT, địa chỉ đầy đủ |
| `secret_link` | TEXT | có |  |  | Liên kết chứa token; chỉ tồn tại khi `PENDING` |
| `token_expires_at` | TIMESTAMPTZ | có |  |  | Hạn token đi kèm sự kiện; quá hạn → `CANCELLED` |
| `status` | VARCHAR(10) | không | `'PENDING'` |  | `PENDING`, `SENT`, `FAILED`, `SKIPPED`, `CANCELLED` |
| `attempt_count` | SMALLINT | không | `0` |  | Số lần gửi (tối đa 6) |
| `next_attempt_at` | TIMESTAMPTZ | có |  |  | Thời điểm thử lại (1, 5, 15, 30, 60 phút) |
| `last_error` | VARCHAR(500) | có |  |  | Lỗi cuối; không chứa token, liên kết |
| `message_id` | VARCHAR(200) | có |  |  | `Message-ID` cố định theo `event_key` |
| `sent_at` | TIMESTAMPTZ | có |  |  | Gmail chấp nhận |
| `is_tombstone` | BOOLEAN | không | `false` |  | Lệnh hủy đến trước lệnh tạo |
| `resent_by` | UUID | có |  | REF → `auth_db.users.id` | Admin yêu cầu gửi lại (UC29) |
| `resent_at` | TIMESTAMPTZ | có |  |  | Thời điểm yêu cầu gửi lại |
| `created_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm tạo |
| `updated_at` | TIMESTAMPTZ | không | `now()` |  | Thời điểm cập nhật cuối |

Ràng buộc và chỉ mục:

- **PK** `pk_notifications` (id)
- **UNIQUE constraint** `uq_notifications_event_key` (event_key)
- **CHECK** `ck_ntf_type`: `type IN ('EMAIL_VERIFICATION','PASSWORD_RESET','ORDER_PLACED','PAYMENT_CONFIRMED','ORDER_CANCELLED','REFUND_REQUESTED','REFUND_COMPLETED','SHIPMENT_HANDED_OVER')`
- **CHECK** `ck_ntf_source`: `source_service IN ('AUTH','ORDER')`
- **CHECK** `ck_ntf_status`: `status IN ('PENDING','SENT','FAILED','SKIPPED','CANCELLED')`
- **CHECK** `ck_ntf_attempts`: `attempt_count BETWEEN 0 AND 6` — BR-NTF-07
- **CHECK** `ck_ntf_secret_link`: `secret_link IS NULL OR status = 'PENDING'` — Liên kết chứa token bị xóa khi thư kết thúc (BR-NTF-15)
- **CHECK** `ck_ntf_token_resend`: `resent_by IS NULL OR type NOT IN ('EMAIL_VERIFICATION','PASSWORD_RESET')` — Không gửi lại thư chứa token (UC29)
- **CHECK** `ck_ntf_tombstone`: `NOT is_tombstone OR status = 'CANCELLED'`
- **CHECK** `ck_ntf_recipient`: `is_tombstone OR recipient_email IS NOT NULL`
- **INDEX** `ix_ntf_due` (next_attempt_at) WHERE status = 'PENDING' — Worker gửi thư
- **INDEX** `ix_ntf_failed` (updated_at) WHERE status = 'FAILED' — Danh sách thư lỗi (UC29)

---

## 6. Tham chiếu logic liên database và cơ chế nhất quán

Không có FK xuyên database. Mỗi tham chiếu logic dưới đây có cơ chế bảo đảm riêng; bất biến liên database thuộc loại **Sau phục hồi** (BUSINESS_RULES mục 8). Cột "Vẽ": có đường nét đứt trên sơ đồ hay không.

| Cột tham chiếu | Đích | Bản số | Vẽ | Cơ chế |
|---|---|---|---|---|
| `catalog_db.reviews.user_id` | `auth_db.users.id` | 1 users — 0..N reviews | có | JWT |
| `catalog_db.reviews.order_id` | `order_db.orders.id` | 1 orders — 0..N reviews | có | Gọi đồng bộ Order xác nhận đơn `DELIVERED` chứa sách (BR-REV-01); Order ngừng → `503` |
| `catalog_db.review_moderations.admin_id` | `auth_db.users.id` | 1 users — 0..N review_moderations | không (người thao tác) | Người thao tác lấy từ JWT Admin/khách; chỉ để kiểm toán |
| `catalog_db.inventory_logs.order_id` | `order_db.orders.id` | 0..1 orders — 0..N inventory_logs | không (người thao tác) | Ghi cùng biến động theo đơn |
| `catalog_db.inventory_logs.actor_id` | `auth_db.users.id` | 0..1 users — 0..N inventory_logs | không (người thao tác) | Người thao tác lấy từ JWT Admin/khách; chỉ để kiểm toán |
| `catalog_db.stock_reservations.order_id` | `order_db.orders.id` | 1 orders — 0..1 stock_reservations | có | Saga đồng bộ (giữ) + outbox Order (trả, tiêu thụ, đã giao); dấu đã hủy khi trả đến trước |
| `order_db.carts.user_id` | `auth_db.users.id` | 1 users — 0..1 carts | có | `user_id` lấy từ JWT khi tạo giỏ; người dùng không bị xóa |
| `order_db.cart_items.book_id` | `catalog_db.books.id` | 1 books — 0..N cart_items | có | Kiểm qua API Catalog khi thêm/xem giỏ; dòng sách ngừng bán vẫn hiển thị (BR-CART-03) |
| `order_db.orders.user_id` | `auth_db.users.id` | 1 users — 0..N orders | có | JWT; email đã xác minh chụp vào `customer_email` |
| `order_db.orders.counted_attempt_id` | `payment_db.payment_attempts.id` | 0..1 payment_attempts — 0..1 orders | có | Đặt khi nhận sự kiện `PAID` qua outbox Payment, cập nhật có điều kiện `IS NULL` |
| `order_db.order_items.book_id` | `catalog_db.books.id` | 1 books — 0..N order_items | có | Saga đồng bộ: đơn giá từ phiếu giữ kho; ảnh chụp tên, ISBN, ảnh, giá |
| `order_db.order_status_history.actor_id` | `auth_db.users.id` | 0..1 users — 0..N order_status_history | không (người thao tác) | Người thao tác lấy từ JWT Admin/khách; chỉ để kiểm toán |
| `order_db.vouchers.created_by` | `auth_db.users.id` | 1 users — 0..N vouchers | không (người thao tác) | Người thao tác lấy từ JWT Admin/khách; chỉ để kiểm toán |
| `order_db.vouchers.updated_by` | `auth_db.users.id` | 0..1 users — 0..N vouchers | không (người thao tác) | Người thao tác lấy từ JWT Admin/khách; chỉ để kiểm toán |
| `order_db.voucher_redemptions.user_id` | `auth_db.users.id` | 1 users — 0..N voucher_redemptions | không (người thao tác) | JWT, cùng giá trị `orders.user_id` |
| `order_db.order_refund_requests.attempt_id` | `payment_db.payment_attempts.id` | 1 payment_attempts — 0..1 order_refund_requests | không (người thao tác) | Order ghi khi phát yêu cầu hoàn (cùng transaction với outbox → Payment); chuyển `COMPLETED` khi nhận sự kiện `REFUND_COMPLETED` |
| `order_db.idempotency_keys.user_id` | `auth_db.users.id` | 1 users — 0..N idempotency_keys | không (người thao tác) | JWT |
| `payment_db.payment_attempts.order_id` | `order_db.orders.id` | 1 orders — 0..N payment_attempts | có | Order gọi Payment tạo lần thử sau khi commit đơn; số tiền = tổng đơn |
| `payment_db.payment_attempts.user_id` | `auth_db.users.id` | 1 users — 0..N payment_attempts | không (người thao tác) | Chụp từ Order khi tạo lần thử; dùng kiểm quyền trang kết quả |
| `payment_db.payment_attempts.review_resolved_by` | `auth_db.users.id` | 0..1 users — 0..N payment_attempts | không (người thao tác) | Người thao tác lấy từ JWT Admin/khách; chỉ để kiểm toán |
| `payment_db.cod_records.order_id` | `order_db.orders.id` | 1 orders — 0..1 cod_records | có | Outbox Order (tạo, thu, hủy); dấu đã hủy; UNIQUE `order_id` |
| `payment_db.cod_records.user_id` | `auth_db.users.id` | 0..1 users — 0..N cod_records | không (người thao tác) | Chép từ lệnh tạo COD (outbox Order); kiểm chủ sở hữu trong payment_db |
| `payment_db.cod_records.settled_by` | `auth_db.users.id` | 0..1 users — 0..N cod_records | không (người thao tác) | Người thao tác lấy từ JWT Admin/khách; chỉ để kiểm toán |
| `payment_db.refunds.requested_by_id` | `auth_db.users.id` | 0..1 users — 0..N refunds | không (người thao tác) | Người thao tác lấy từ JWT Admin/khách; chỉ để kiểm toán |
| `payment_db.refunds.completed_by` | `auth_db.users.id` | 0..1 users — 0..N refunds | không (người thao tác) | Người thao tác lấy từ JWT Admin/khách; chỉ để kiểm toán |
| `payment_db.payment_logs.actor_id` | `auth_db.users.id` | 0..1 users — 0..N payment_logs | không (người thao tác) | Người thao tác lấy từ JWT Admin/khách; chỉ để kiểm toán |
| `shipping_db.shipments.order_id` | `order_db.orders.id` | 1 orders — 0..1 shipments | có | Outbox Order (tạo, hủy); bàn giao: Shipping hỏi Order đồng bộ trước khi ghi |
| `shipping_db.shipments.user_id` | `auth_db.users.id` | 0..1 users — 0..N shipments | không (người thao tác) | Chụp từ lệnh tạo vận đơn; chủ đơn xem đầy đủ |
| `shipping_db.tracking_events.actor_id` | `auth_db.users.id` | 0..1 users — 0..N tracking_events | không (người thao tác) | Người thao tác lấy từ JWT Admin/khách; chỉ để kiểm toán |
| `notification_db.notifications.resent_by` | `auth_db.users.id` | 0..1 users — 0..N notifications | không (người thao tác) | Người thao tác lấy từ JWT Admin/khách; chỉ để kiểm toán |

---

## 7. Kiểm tra toàn vẹn (danh sách của Architect)

| # | Yêu cầu | Cơ chế | Mức | Ràng buộc / chỉ mục |
|---|---|---|---|---|
| I-01 | ISBN chuẩn hóa và duy nhất | Ứng dụng chuẩn hóa (bỏ gạch, ISBN-10 → 13); database kiểm định dạng + checksum và duy nhất | DB | `books.isbn13 UQ`, `ck_books_isbn13` |
| I-02 | Một khách tối đa một giỏ | UNIQUE trên chủ giỏ | DB | `carts.user_id UQ` |
| I-03 | Đúng một địa chỉ mặc định khi có địa chỉ | **Tối đa một**: UNIQUE một phần. **Ít nhất một** khi có địa chỉ: transaction thêm/xóa/đặt mặc định (khóa dòng `users`) — database không tự bảo đảm vế này | DB + TX | `uq_addresses_one_default` |
| I-04 | Tiền VND số nguyên | `BIGINT` đồng VND ở mọi cột tiền; không kiểu số thực | DB | Mọi cột tiền |
| I-05 | Tổng tiền và ảnh chụp đơn | `CHECK` tổng = tạm tính − giảm + phí > 0; thành tiền dòng = giá × số lượng. **Tạm tính = Σ thành tiền** là ràng buộc nhiều dòng → transaction tạo đơn (bước 6 Saga). Ảnh chụp không sửa sau khi tạo: ứng dụng không có thao tác sửa | DB + TX | `ck_orders_total`, `ck_order_items_price`, `ck_orders_amounts_present` |
| I-06 | Voucher không vượt giới hạn khi đồng thời | Tổng lượt: bộ đếm + `CHECK` + cập nhật có điều kiện. Lượt mỗi khách: đếm trong cùng transaction **sau khi** khóa dòng voucher (cập nhật bộ đếm khóa dòng) | DB (tổng) + TX (mỗi khách) | `ck_vouchers_redeemed`, `ix_redemptions_user` |
| I-07 | Không bán quá tồn | Giữ kho: khóa dòng sách theo thứ tự mã, `UPDATE … SET stock_quantity = stock_quantity − q WHERE stock_quantity >= q`; `CHECK ≥ 0` là lớp cuối | DB + TX | `ck_books_stock`, `ck_inv_balance` |
| I-08 | Phiếu `RELEASED` không dòng chặn lệnh giữ đến muộn | PK `order_id`: lệnh giữ đến sau đụng PK, thấy phiếu `RELEASED` → `409 RESERVATION_CLOSED`. Dòng 0..N cho phép phiếu rỗng | DB + TX | `stock_reservations` PK, `ck_resv_tombstone` |
| I-09 | Không giữ/trả/tiêu thụ/nhập lại trùng | Chuyển trạng thái phiếu bằng cập nhật có điều kiện `WHERE status = 'HELD'`; trigger chặn quay lại `HELD`; biến động theo đơn UNIQUE theo (đơn, sách, loại) | DB + DB-TRG + TX | `uq_inv_once_per_order_line`, `ck_resv_times`, `trg_reservation_no_reopen` |
| I-10 | Tối đa một lần thử `PENDING`/`UNCERTAIN` mỗi đơn | UNIQUE một phần | DB | `uq_attempts_one_open` |
| I-11 | Tối đa một lần thanh toán được tính mỗi đơn; một lần thử không được tính cho nhiều đơn; đúng đơn, đúng số tiền | Một cột (tối đa một mỗi đơn) + UNIQUE (một lần thử – một đơn) + `CHECK` số tiền = tổng đơn. Đặt bằng `UPDATE … WHERE id = :order_id_trong_sự_kiện AND counted_attempt_id IS NULL AND status = 'PENDING_PAYMENT'`. "Lần thử thuộc đúng đơn" là xuyên database → TX dựa trên `order_id` trong sự kiện có chữ ký nội bộ | DB + TX | `uq_orders_counted_attempt_id`, `ck_orders_counted` |
| I-12 | Một lần thử tối đa một yêu cầu hoàn | UNIQUE; yêu cầu lặp `ON CONFLICT DO NOTHING` rồi trả bản ghi cũ | DB | `refunds.attempt_id UQ`, `fk_refunds_attempt_amount` |
| I-13 | Hoàn khoản dư không làm sai trạng thái thanh toán chính; nhiều khoản dư | `order_refund_requests` trong order_db: mỗi yêu cầu hoàn Order phát ra là một dòng (PK `attempt_id`), ghi cùng transaction với lệnh outbox. Đơn **có** lần được tính: chỉ hoàn lần được tính mới đổi `payment_status`. Đơn **không có** lần được tính: `REFUND_PENDING` khi còn dòng `REQUESTED`, `REFUNDED` khi mọi dòng `COMPLETED`; `REFUND_COMPLETED` chuyển đúng dòng bằng `WHERE status = 'REQUESTED'` (BR-PAY-11) | DB + TX | `order_refund_requests` PK, `ck_orr_status`, `ix_orr_open`, `refunds.attempt_id UQ` |
| I-14 | Một đơn tối đa một vận đơn (và một bản ghi COD) | UNIQUE `order_id` | DB | `shipments.order_id UQ`, `cod_records.order_id UQ` |
| I-15 | Một khách tối đa một đánh giá chưa xóa mỗi sách | UNIQUE một phần trên `VISIBLE` + `HIDDEN` | DB | `uq_reviews_one_active` |
| I-16 | Không né kiểm duyệt đánh giá | Đánh giá `HIDDEN` vẫn chiếm chỗ trong UNIQUE → không viết mới được; khách xóa bằng `UPDATE … WHERE status = 'VISIBLE'` → không xóa được đánh giá đang ẩn | DB + TX | `uq_reviews_one_active`, `ck_reviews_deleted` |
| I-17 | Idempotency và outbox có khóa duy nhất; thứ tự outbox | UNIQUE (khách, khóa); `event_id` duy nhất; UNIQUE `(aggregate_type, aggregate_id, aggregate_seq)`; thư UNIQUE `event_key` | DB | `uq_idem_user_key`, `outbox_events.event_id UQ`, `uq_outbox_aggregate_seq`, `notifications.event_key UQ` |
| I-18 | Bảo vệ token | `account_tokens`, `refresh_sessions` **chỉ lưu hash**. Liên kết chứa token gốc **vẫn tồn tại tạm thời** ở hai nơi: payload outbox của Auth (đến khi gửi xong) và `notifications.secret_link` (đến khi thư kết thúc) — xem mục 7.1 | DB + TX | `uq_account_tokens_token_hash`, `uq_refresh_sessions_token_hash`, `ck_ntf_secret_link`, `ck_ntf_token_resend` |
| I-19 | Bảo vệ dữ liệu cá nhân | Role database riêng mỗi service; tra vận đơn và đánh giá chỉ trả cột công khai (API); `tracking_events.public_description` không chứa PII; `login_attempts` chỉ lưu hash; sao lưu cùng mức bảo mật | APP + triển khai | `ix_login_attempts_lookup` |
| I-20 | Số tiền lần thử/COD = tổng đơn | Payment nhận số tiền từ Order (Saga, outbox), không tự tính; tổng đơn bất biến sau tạo. **Không** có ràng buộc xuyên database | APP + REC | `ck_attempts_amount` |
| I-21 | Đơn `DELIVERED` ⇒ COD `COLLECTED` | Hai database: outbox Order → Payment | REC | `ck_cod_collected` (phần trong payment_db) |
| I-22 | Lịch sử chỉ thêm | Trigger chặn `UPDATE`/`DELETE` | DB-TRG | `trg_reject_modification` (5 bảng) |
| I-23 | Hoàn tiền `COMPLETED` không sửa được | Trigger chặn cập nhật khi `OLD.status = 'COMPLETED'` | DB-TRG | `trg_refund_completed_immutable` |
| I-24 | Số lượng trả kho, nhập lại, ghi hỏng không vượt số đã giữ/tiêu thụ | Trả kho: số lượng lấy từ `stock_reservation_items` (bên gọi không gửi số lượng, BR-INV-08). Hàng hoàn: `CHECK` nhập lại + hỏng = số lượng dòng (cả Catalog và Order); biến động ghi cùng transaction từ chính dòng đó; mỗi (đơn, sách, loại) một lần | DB + TX | `ck_resv_items_return`, `ck_order_items_return`, `uq_inv_once_per_order_line` |
| I-25 | Nhật ký hành trình đúng dữ liệu | Trạng thái thuộc danh sách; lần giao bắt buộc và chỉ có ở bước đi giao/giao thất bại; lý do bắt buộc và chỉ có khi giao thất bại; Admin phải có mã người thao tác | DB | `ck_tracking_status`, `ck_tracking_attempt`, `ck_tracking_failed`, `ck_tracking_actor`, `uq_tracking_once` |
| I-26 | Mã giao dịch VNPay không bị ghi nhận cho hai lần thử | Ràng buộc UNIQUE và khóa theo mã trước khi ghi; phát hiện mâu thuẫn vào hàng đợi đối soát | DB + APP | `uq_attempts_vnp_txn` |
| I-27 | Voucher mức giảm 0 không tiêu hao lượt | Không tạo lượt dùng khi mức giảm sau làm tròn = 0; lượt dùng luôn > 0 | DB + APP | `ck_redemptions_amount` |
| I-28 | Worker outbox chết không làm kẹt sự kiện; kết quả cũ không ghi đè | Lease có hạn; ghi kết quả `WHERE claim_token = :mã`; lease chỉ tồn tại khi `PENDING` (BR-OBX-08) | DB + TX | `ck_outbox_lease`, `ck_outbox_completed`, `ix_outbox_pending_aggregate` |
| I-29 | Mỗi service kiểm chủ sở hữu trong database của mình | Cột `user_id` trên mọi bảng có API khách hàng: `carts`, `orders`, `reviews`, `payment_attempts`, `cod_records`, `shipments`; tài nguyên của người khác → `404` (INV-A-01) | APP + DB | `ck_cod_amount` (bản ghi thật phải có `user_id`), cột `user_id NOT NULL` |

### 7.1. Dữ liệu token nhạy cảm: vòng đời và rủi ro

| Nơi lưu | Lưu gì | Tồn tại đến khi | Rủi ro nếu database bị lộ |
|---|---|---|---|
| `auth_db.account_tokens` | SHA-256 của token | Mãi mãi (đánh dấu đã dùng/bị thay thế) | Không suy ra được token gốc |
| `auth_db.refresh_sessions` | SHA-256 của refresh token | Hết hạn rồi được dọn | Không suy ra được token gốc |
| `auth_db.outbox_events.payload` (sự kiện thư xác minh/đặt lại) | **Liên kết chứa token gốc** | Khi sự kiện rời hàng đợi (BR-OBX-07: xóa khóa `link` khỏi payload trong cùng transaction đánh dấu `DISPATCHED`, hoặc `SKIPPED` khi token đã hết hạn trước khi gửi được) | Kẻ có bản sao auth_db **trong khoảng thời gian này** dùng được liên kết đến khi token hết hạn (24 giờ / 30 phút) hoặc bị thay thế |
| `notification_db.notifications.secret_link` | **Liên kết chứa token gốc** | Thư `SENT`, `FAILED`, `CANCELLED` (`CHECK ck_ntf_secret_link`) hoặc token hết hạn | Như trên, giới hạn trong thư đang `PENDING` |
| Log ứng dụng, log SMTP, metrics | **Không** có token, liên kết | — | — |
| Access log Nginx/ngrok, header `Referer` | **Không** có token: token nằm ở fragment `#token=…` (trình duyệt không gửi lên máy chủ), trang gửi token trong thân `POST`; Nginx ghi `$uri` không có query | — | — |

**Giảm rủi ro:** thời gian sống ngắn của token; xóa ngay khi không cần; không ghi log; role database riêng; bản sao lưu được bảo vệ như dữ liệu đang chạy. Mã hóa liên kết ở mức ứng dụng (khóa trong `.env`) là **COULD**, không đưa vào phạm vi.

**Thứ tự và sự kiện đến muộn** (BR-NTF-15):
1. Gửi lại thư (UC02 A1) / yêu cầu đặt lại mới: trong **một** transaction Auth: vô hiệu token cũ → ghi sự kiện **hủy thư cũ** → tạo token mới → ghi sự kiện thư mới. Outbox gửi FIFO theo người dùng nên lệnh hủy luôn đến Notification **trước** thư mới.
2. Notification nhận lệnh hủy: thư cũ `PENDING` → `CANCELLED`, xóa `secret_link`; chưa có thư cũ → tạo bản ghi `CANCELLED` (dấu đã hủy) để thư cũ đến sau bị bỏ qua; thư cũ đã `SENT` → không làm gì (liên kết trong thư đã vô hiệu ở Auth).
3. Ngay trước khi gửi SMTP, worker khóa dòng thư và kiểm lại: còn `PENDING`, `token_expires_at` chưa qua → mới gửi; ngược lại `CANCELLED`.
4. **Giới hạn:** lệnh hủy đi qua outbox nên có thể tới Notification **sau** lần gửi của thư cũ (outbox Auth chậm, Notification gửi lại đúng lúc đó). Khi đó thư cũ có thể vẫn tới hộp thư — thiết kế **không** cam kết điều ngược lại. Điều được bảo đảm: token cũ đã bị Auth vô hiệu trong cùng transaction cấp token mới, nên liên kết cũ không dùng được.
5. SMTP giao **ít nhất một lần**, không cam kết đúng một lần (BR-NTF-09): có thể trùng thư nếu service chết sau khi Gmail nhận và trước khi ghi `SENT`; `Message-ID` cố định theo `event_key` giúp nhận diện trùng.

**Làm mới phiên và đặt lại mật khẩu** (BR-AUTH-14): cả hai khóa dòng `users` trước (đặt lại: `FOR UPDATE`; làm mới: `FOR SHARE`), sau đó mới tới `refresh_sessions` — cùng thứ tự khóa nên không deadlock và hai thao tác được tuần tự hóa. Làm mới kiểm: phiên chưa thu hồi, chưa hết hạn, và `refresh_sessions.created_at > users.password_changed_at`. Nếu làm mới commit trước: phiên mới bị lệnh "thu hồi mọi phiên" của đặt lại thu hồi. Nếu đặt lại commit trước: làm mới thấy phiên đã thu hồi → `401`. Không có phiên mới nào sống sót sau đặt lại mật khẩu.

---

## 8. Chuẩn hóa theo phụ thuộc hàm

Phân tích theo **phụ thuộc hàm (FD)** trên từng bảng. Ký hiệu `X → Y`: biết X thì xác định duy nhất Y.

**1NF.** Mọi cột nguyên tử. Chuỗi tác giả của baseline (`books.author`) vi phạm 1NF khi một sách có nhiều tác giả → tách `authors` + `book_authors`. `JSONB` chỉ dùng cho dữ liệu không truy vấn theo trường và không tham gia ràng buộc: nội dung outbox, phản hồi idempotency, tham số VNPay gốc trong nhật ký, biến mẫu thư.

**2NF** (không có thuộc tính không khóa phụ thuộc một phần khóa ghép):

| Bảng | Khóa | FD kiểm tra | Kết luận |
|---|---|---|---|
| `book_authors` | (book_id, role, position) | (book_id, role, position) → author_id; không có thuộc tính nào chỉ phụ thuộc `book_id` | Đạt |
| `stock_reservation_items` | (order_id, book_id) | (order_id, book_id) → quantity, unit_price, return_*_qty. Thời điểm giao chỉ phụ thuộc `order_id` → **đặt trên đầu phiếu** (E-06), không trên dòng | Đạt |
| `inventory_logs`, `tracking_events`, … | khóa đơn | — | Đạt hiển nhiên |

**3NF** (không có phụ thuộc bắc cầu từ khóa qua thuộc tính không khóa). Các FD được rà soát:

| FD | Ở đâu | Đánh giá |
|---|---|---|
| `category_id → tên thể loại` | `books` chỉ lưu `category_id` | Đạt: tên ở `categories` |
| `book_id → title, giá hiện hành` | `order_items` lưu `title_snapshot`, `unit_price` | **Không phải** phụ thuộc bắc cầu: `order_items.id → title_snapshot` là **sự thật lịch sử** "tên sách tại thời điểm đặt", không được suy ra từ `books.title` hiện tại và không đổi theo nó. Đây là **ảnh chụp**, không phải dư thừa |
| `order_id → user_id` | `voucher_redemptions.user_id` (`order_id` là UNIQUE → khóa ứng viên) | **Dư thừa có chủ đích**: `redemption.order_id → orders.user_id` bắc cầu. Giữ để đếm lượt mỗi khách bằng chỉ mục, ghi một lần cùng transaction tạo đơn |
| `(subtotal, discount_amount, shipping_fee) → total_amount` | `orders` | **Dư thừa có chủ đích** (thuộc tính suy ra); `CHECK` bảo đảm luôn đúng trong cùng dòng |
| `(unit_price, quantity) → line_total` | `order_items` | Như trên; `CHECK` |
| `order_id → discount_amount` (qua lượt voucher) | `orders.discount_amount` và `voucher_redemptions.discount_amount` | Dư thừa có chủ đích; ghi cùng transaction (E-13) |
| `book_id → Σ sao, số lượt` | `books.rating_sum`, `rating_count` | Dư thừa có chủ đích (tổng hợp); cập nhật cùng transaction đánh giá |
| `book_id → chuỗi tìm kiếm` | `books.search_text` | Dư thừa có chủ đích (tính từ tên, tác giả, NXB) |
| `voucher_id → số lượt đang giữ/đã dùng` | `vouchers.redeemed_count` | Dư thừa có chủ đích; cập nhật có điều kiện cùng transaction (E-12) |
| `status → mốc thời gian` | `delivered_at`, `settled_at`, … | Không bắc cầu (mốc là sự kiện riêng); `CHECK` chỉ ràng buộc tính nhất quán |

**Phân biệt ảnh chụp lịch sử và dư thừa.** *Ảnh chụp* (tên, ISBN, ảnh, giá, địa chỉ, email, phí, voucher trên đơn; `order_code` chép sang Payment/Shipping) ghi lại giá trị **tại một thời điểm** và **không bao giờ đồng bộ lại** — nguồn đổi thì ảnh chụp vẫn đúng với ý nghĩa của nó (INV-H-01). *Dư thừa có chủ đích* là giá trị suy ra **phải luôn bằng** nguồn, nên mỗi chỗ có cơ chế giữ nhất quán (CHECK trong dòng, hoặc cập nhật cùng transaction).

**Bản sao giữa các service** (`order_code`, `user_id` ở Payment/Shipping) là dữ liệu tham chiếu ổn định (mã bất biến), không phải dư thừa trong một database.

---

## 9. Ma trận truy vết UC → BR → Entity → Constraint → AC

Tên ràng buộc theo mục 5 (UQ cột đơn đặt tên `uq_<bảng>_<cột>`, PK `pk_<bảng>`). Kiểm tra tự động: mọi tên trong bảng đều tồn tại trong mô hình.

| Use Case | Quy tắc | Thực thể | Ràng buộc / chỉ mục / trigger | AC |
|---|---|---|---|---|
| UC01, UC02 | BR-AUTH-01/03/04 | users, account_tokens | `uq_users_email`, `ck_users_email_lower`, `uq_account_tokens_token_hash`, `uq_tokens_one_active`, `ix_tokens_rate` | AC-AUTH-01, AC-AUTH-06, AC-NTF-04 |
| UC03, UC04, UC05 | BR-AUTH-05/07/08/09/10 | refresh_sessions, account_tokens, login_attempts | `uq_refresh_sessions_token_hash`, `uq_refresh_sessions_previous_session_id`, `ix_sessions_active_user`, `ck_sessions_revoked`, `ix_login_attempts_lookup` | AC-AUTH-02/03/04/07/09 |
| UC06 | BR-AUTH-01/11/12 | users, addresses | `uq_addresses_one_default`, `ck_addresses_phone`, `ck_users_phone` | AC-AUTH-05, AC-AUTH-08 |
| UC07 | BR-SRC-01…07, BR-CAT-11 | books, authors, book_authors, reviews | `ix_books_category`, `ix_books_new`, `ix_books_price`, `ix_authors_search_name`, `ix_reviews_book_visible` | AC-SRC-01/02/03/04, AC-CAT-04 |
| UC17 | BR-CAT-01…08, BR-CAT-05 | books, categories, publishers, authors, book_authors | uq_books_isbn13, ck_books_isbn13, `uq_books_slug`, `ck_books_prices`, `uq_categories_name_ci`, `uq_publishers_name_ci`, `ck_book_authors_position`, `uq_book_authors_person` | AC-CAT-01/02/03, AC-SRC-03 |
| UC18, UC19 | BR-INV-01…05/13/15 | books, inventory_logs | `ck_books_stock`, `ck_inv_balance`, `ck_inv_sign`, `ck_inv_receipt_doc`, `ck_inv_adjust_reason`, `ck_inv_actor` | AC-INV-05, AC-INV-10, AC-INV-11 |
| UC09 | BR-CART-01…03 | carts, cart_items | `uq_carts_user_id`, `uq_cart_items_cart_book`, `ck_cart_items_qty` | AC-CART-01, AC-CART-02 |
| UC10 | BR-CHK-01…06/10, BR-INV-17, REC-01 | carts, idempotency_keys, orders, outbox_events | `ck_carts_lock`, `uq_carts_checkout_order_id`, `uq_idem_user_key`, `ck_idem_completed`, `ck_orders_status` | AC-CHK-02, AC-CHK-05, AC-CHK-06, AC-INV-08 |
| UC10 | BR-ORD-01/02, BR-PRC-01, BR-VOU-06 | orders, order_items | `ck_orders_total`, `ck_orders_amounts_present`, `ck_orders_vnpay_min`, `ck_order_items_price` | AC-CHK-01, AC-CHK-03 |
| UC10, UC14, UC21, UC22, UC30 | BR-INV-06…10/16/17 | stock_reservations, stock_reservation_items, inventory_logs | `pk_stock_reservations`, `ck_resv_times`, `ck_resv_tombstone`, `ck_resv_delivered`, `uq_inv_once_per_order_line`, `trg_reservation_no_reopen` | AC-INV-01/02/03/06/07/08/09 |
| UC10, UC11, UC27 | BR-VOU-01…10 | vouchers, voucher_redemptions | `ck_vouchers_value`, `ck_vouchers_min_amount`, `ck_vouchers_fixed_min`, `ck_vouchers_redeemed`, `ck_redemptions_amount`, `uq_voucher_redemptions_order_id`, `ix_redemptions_user` | AC-VOU-01, AC-VOU-04, AC-VOU-06, AC-VOU-08 |
| UC14, UC21, UC23, UC30 | BR-VOU-11/12 | voucher_redemptions, vouchers | `ck_redemptions_times`, `ck_vouchers_redeemed` | AC-VOU-02/03/05/07 |
| UC12 | BR-PAY-01/02/03, BR-RCN-05 | payment_attempts | `uq_payment_attempts_txn_ref`, `uq_attempts_one_open`, `ck_attempts_amount`, `ck_attempts_expiry` | AC-PAY-09, AC-CHK-04 |
| UC12, UC24 | BR-PAY-06…09/12/13 | payment_attempts, payment_logs, orders | `uq_orders_counted_attempt_id`, `ck_orders_counted`, `ck_attempts_paid`, `ck_attempts_flag`, `uq_attempts_vnp_txn`, `trg_reject_modification` | AC-PAY-01…08, AC-PAY-10 |
| UC24, UC30, UC31 | BR-RCN-01…08 | payment_attempts, payment_logs | `ix_attempts_pending_due`, `ix_attempts_uncertain_due`, `ix_attempts_review`, `ck_paylogs_manual` | AC-RCN-01…05 |
| UC14, UC23, UC26, UC30 | BR-REF-01…07, BR-PAY-11/13/15 | refunds, payment_attempts, order_refund_requests | `uq_refunds_attempt_id`, `fk_refunds_attempt_amount`, `uq_attempts_id_amount`, `ck_refunds_completed`, `trg_refund_completed_immutable`, `ck_orr_status`, `ix_orr_open` | AC-REF-01/02, AC-PAY-05, AC-PAY-10, AC-PAY-11 |
| UC13, UC22, UC25 | BR-COD-01…06, INV-A-01 | cod_records | `uq_cod_records_order_id`, `ck_cod_amount`, `ck_cod_collected`, `ck_cod_settled`, `ck_cod_tombstone` | AC-COD-01/02, AC-PAY-12 |
| UC22 | BR-SHP-02…08/11 | shipments, tracking_events | `uq_shipments_order_id`, `uq_shipments_tracking_code`, `ck_shipments_failures`, `ck_shipments_failed`, `uq_tracking_once`, `ck_tracking_attempt`, `ck_tracking_failed`, `ck_tracking_actor` | AC-SHP-01/02/03/06 |
| UC08 | BR-SHP-12 | shipments, tracking_events | uq_shipments_tracking_code (tra cứu); chỉ trả cột công khai (APP) | AC-SHP-04 |
| UC23 | BR-INV-11/12, BR-SHP-09 | order_items, inventory_logs, shipments | `ck_order_items_return`, `ck_resv_items_return`, `uq_inv_once_per_order_line` | AC-INV-04 |
| UC13, UC14, UC21 | BR-ORD-03/04, BR-CAN-01…04 | orders, order_status_history | `ck_orders_cancel`, `ck_history_actor`, `ck_history_admin_cancel`, `trg_reject_modification` | AC-ORD-01/02/03, AC-CAN-01/02/03 |
| UC15, UC20 | BR-REV-01…08 | reviews, review_moderations, books | `uq_reviews_one_active`, `ck_reviews_rating`, `ck_reviews_deleted`, `ck_moderations_reason`, `ck_books_rating` | AC-REV-01…07 |
| UC01, UC02, UC04, UC29 | BR-NTF-04/07/15, BR-OBX-04 | notifications | `uq_notifications_event_key`, `ck_ntf_secret_link`, `ck_ntf_token_resend`, `ck_ntf_attempts`, `ck_ntf_tombstone` | AC-NTF-01…08 |
| UC01, UC02, UC04, UC10, UC12, UC14, UC22, UC23 | BR-OBX-01…08 | outbox_events (auth_db, order_db, payment_db) | `uq_outbox_events_event_id`, `uq_outbox_aggregate_seq`, `ix_outbox_pending_aggregate`, `ck_outbox_status`, `ck_outbox_completed`, `ck_outbox_lease` | AC-OBX-01/02/03, AC-NTF-08 |
| UC28 | BR-RPT-02…07, BR-INV-15 | orders, payment_attempts, cod_records, refunds, books | `ix_orders_status`, `ck_orders_delivered`, `ix_cod_status`, `ix_refunds_pending` | AC-RPT-01/02, AC-INV-11 |
| UC16 | BR-ORD-07 | orders, order_items, cart_items | uq_cart_items_cart_book (đọc đơn cũ, ghi giỏ) | AC-ORD-04 |

---

## 10. Kế hoạch migration (chỉ thiết kế, **chưa thực thi**)

### 10.1. Nguyên tắc

- Không xóa volume, không `docker compose down -v` (BR-MIG-01).
- Mỗi database một lịch sử Alembic (BR-MIG-02). Bản đầu (`0001_baseline`) mô tả **đúng** schema hiện tại do `Base.metadata.create_all` tạo; database đang chạy được `alembic stamp 0001_baseline` (không chạy lại DDL).
- **Mở rộng → chuyển dữ liệu → siết ràng buộc → thu gọn** (expand/contract): thêm bảng/cột cho phép NULL trước; chạy script chuyển dữ liệu (idempotent, theo lô); thêm `CHECK`/`FK` ở dạng `NOT VALID` rồi `VALIDATE CONSTRAINT` sau khi sửa dữ liệu; chỉ xóa cột cũ ở bản phát hành sau.
- Dữ liệu cần từ database khác (email khách, mã đơn ↔ `order_id`, thời điểm giao) lấy bằng **script chuyển đổi một lần** đọc bản xuất (export) của database nguồn — không thêm truy vấn xuyên database vào mã service.

### 10.2. Đối chiếu bảng hiện tại → mục tiêu

| Database | Bảng [HT] | Bảng [MT] | Thay đổi |
|---|---|---|---|
| `auth_db` | users | users | Thêm `email_verified_at`, `password_changed_at`; `CHECK` email chữ thường, SĐT (`NOT VALID`) |
| `auth_db` | addresses | addresses | `district` → `legacy_district` (cho phép NULL); UNIQUE một phần mặc định sau khi làm sạch |
| `auth_db` | — | account_tokens, refresh_sessions, login_attempts, outbox_events | Mới |
| `catalog_db` | categories, publishers | categories, publishers | Thêm `updated_at`; UNIQUE `lower(name)` (kiểm trùng trước) |
| `catalog_db` | books | books + authors + book_authors | `isbn` → `isbn13 CHAR(13)` chuẩn hóa; `author` (chuỗi) → `authors`/`book_authors`; tiền `INTEGER` → `BIGINT`; thêm `low_stock_threshold`, `search_text`, `rating_*`; `slug` tạo lại |
| `catalog_db` | inventory_logs | inventory_logs | `action_type` → `movement_type`; thêm `quantity`, `reason_code`, `document_no`, `order_id`, `actor_*`; đối chiếu trước khi chuyển (10.4); `RECEIPT` tồn đầu kỳ chỉ cho sách chưa từng có biến động |
| `catalog_db` | — | reviews, review_moderations, stock_reservations, stock_reservation_items | Mới; phiếu giữ kho tạo lại cho đơn đang hiệu lực |
| `order_db` | carts, cart_items | carts, cart_items | Thêm cột khóa checkout; `CHECK` số lượng 1–99 |
| `order_db` | orders | orders | Thêm 4 trạng thái (`CREATING`, `FAILED`, `RETURNING`, `RETURNED`), `payment_status` mới, `customer_email`, `discount_amount`, `payment_deadline_at`, `counted_attempt_id`, lý do hủy, `delivered_at`; `district` → `legacy_district`; bỏ `inventory_released` (bước thu gọn) |
| `order_db` | order_items | order_items | Đổi tên cột ảnh chụp; thêm `authors_snapshot`, kết quả hàng hoàn; `CHECK` thành tiền |
| `order_db` | idempotency_keys | idempotency_keys | Thêm `updated_at`; FK `order_id` |
| `order_db` | — | order_status_history, vouchers, voucher_redemptions, outbox_events | Mới |
| `payment_db` | payments | payment_attempts + cod_records | Tách theo `method`, giữ UUID; trạng thái theo mục 10.4. Bảng gốc đổi tên thành `legacy_payments` chỉ đọc (5.4.1) |
| `payment_db` | payment_logs | payment_logs (mới) + `legacy_payment_logs` | Bảng gốc đổi tên thành `legacy_payment_logs` chỉ đọc, không ánh xạ lại `event_type` cũ; `payment_logs` mục tiêu tạo mới với `attempt_id`/`cod_record_id`/`refund_id`, `response_code`, `actor_id`, `note` (5.4.1, D-52). Bước mở rộng `0002_expand` đã thêm các cột này vào bảng gốc; chúng ở lại trong lưu trữ |
| `payment_db` | — | refunds, outbox_events | Mới; hoàn tiền cho đơn đã hủy có tiền (`REPRO-06/07`) |
| `shipping_db` | shipments | shipments | Thêm `DELIVERY_FAILED`, `RETURNING`, số lần giao, lý do, mốc thời gian, `is_tombstone`; tiền `BIGINT` |
| `shipping_db` | tracking_events | tracking_events | `description` → `public_description`; `created_by` → `actor_*`; `delivery_attempt_no`; UNIQUE mỗi bước |
| `notification_db` | — | notifications | Database mới, role mới |

### 10.3. Xử lý ISBN (quyết định D-02)

1. Chuẩn hóa: bỏ gạch/khoảng trắng; ISBN-10 hợp lệ → quy đổi ISBN-13.
2. **Ưu tiên ISBN thật đúng ấn bản**: tra ISBN của chính ấn bản (bìa sách, NXB, thư viện quốc gia) và thay vào.
3. Không tìm được ISBN thật: dùng ISBN minh họa (12 số đầu + chữ số kiểm tra tính lại) và **ghi rõ "minh họa"** trong README và bảng đối chiếu.
4. Lập **bảng đối chiếu** trước migration: mã sách, tên, ISBN cũ, ISBN mới, nguồn (thật/minh họa), người duyệt. Architect duyệt trước khi áp dụng.
5. Trùng ISBN sau khi sửa: dừng, xử lý thủ công.
6. `order_items.isbn_snapshot` của đơn cũ **giữ nguyên** (ảnh chụp lịch sử).
7. `slug` tạo lại; `ck_books_isbn13` tạo `NOT VALID`, sửa dữ liệu, rồi `VALIDATE CONSTRAINT`.

### 10.4. Chuyển dữ liệu đơn, kho, thanh toán cũ — đối chiếu trước, không suy diễn

**Nguyên tắc:** chỉ chuyển trạng thái khi có **bằng chứng** trong dữ liệu. Mọi trường hợp không đủ bằng chứng đưa vào **danh sách kiểm tra thủ công** (báo cáo migration), giữ ở trạng thái an toàn, không tự cộng/trừ kho, không tự kết luận đã thu hay chưa thu tiền. Không dùng điều chỉnh số dư để che sai lệch chưa rõ nguyên nhân.

**Bước 0 — Đối chiếu kho** (chạy trên bản chụp nhất quán, chỉ đọc): với mỗi sách, so sánh tồn hiện tại với Σ biến động; với mỗi mã đơn trong `inventory_logs.reference_code`, ghép với `orders`/`order_items` (qua bản xuất order_db) và trạng thái đơn. Kết quả phân loại:

| Trường hợp | Bằng chứng | Xử lý |
|---|---|---|
| Đơn còn hiệu lực chưa bàn giao (`PENDING_PAYMENT`, `CONFIRMED`, `PROCESSING`), có `RESERVE` khớp `order_items` (đúng sách, đúng số lượng), không có `RELEASE` | Đủ | Tạo phiếu `HELD` + dòng từ `order_items` |
| Đơn `SHIPPING`/`DELIVERED`, có `RESERVE` khớp | Đủ | Phiếu `CONSUMED` (+ `delivered_at` từ vận đơn nếu đã giao) |
| Đơn `CANCELLED`, có `RESERVE` và `RELEASE` khớp | Đủ | Phiếu `RELEASED` |
| Đơn `CANCELLED`, có `RESERVE` khớp nhưng **không** có `RELEASE` | Có dấu hiệu chưa trả kho, nhưng chưa chắc (có thể đã chỉnh tay) | **Danh sách thủ công**; Admin kiểm đếm thực tế rồi quyết định trả kho bằng một biến động có người duyệt. **Không** tự tạo `HELD` rồi trả |
| `inventory_released = false` nhưng **không** có `RESERVE` tương ứng | Không đủ | Danh sách thủ công |
| `RESERVE` có `reference_code` **không** khớp đơn nào (`REPRO-11`: tồn bị trừ, không có đơn) | Không có `order_items` để tái tạo | Danh sách thủ công; **không** tạo phiếu, **không** tự cộng kho. Admin kiểm kê (UC19) và điều chỉnh với lý do, ghi chú tham chiếu mã lỗi |
| `RESERVE`/`RELEASE` lặp cho cùng (đơn, sách) | Lỗi cũ | Giữ nguyên trong sổ (sổ chỉ thêm); đánh dấu trong báo cáo; UNIQUE mới chỉ áp cho biến động **sau** chuyển đổi (biến động cũ chuyển sang `ADJUSTMENT`/`CORRECTION` có ghi chú "biến động trùng trước chuyển đổi", giữ nguyên `available_change` để sổ vẫn cân) |
| Tồn hiện tại ≠ Σ biến động | Sai lệch chưa rõ | Danh sách thủ công; **không** tự thêm dòng số dư. Chỉ sau khi Admin kiểm kê thực tế mới ghi điều chỉnh `STOCKTAKE` có người duyệt |

Riêng sách **chưa có biến động nào** từ trước (tồn mẫu nạp bằng seed): ghi một dòng `RECEIPT` "tồn đầu kỳ" với số chứng từ `OPENING-BALANCE` — đây là sự thật đã biết (seed), không phải che sai lệch.

**Đơn và thanh toán:**

| Dữ liệu cũ | Xử lý | Bằng chứng / ghi chú |
|---|---|---|
| Đơn VNPay `PENDING_PAYMENT` chưa có hạn | Giữ; `payment_deadline_at = created_at + 30 phút` (D-48) | Đối soát lần thử chưa rõ kết quả trước khi kích hoạt job UC30. Hạn đã có được giữ nguyên. |
| Đơn `CONFIRMED`…`DELIVERED` | Giữ; `delivered_at` từ vận đơn | — |
| Đơn `CANCELLED` | `cancel_reason_code = 'LEGACY_UNKNOWN'` khi không biết tác nhân; `cancel_note` = lý do cũ | Không gán `ADMIN_REQUEST`/`CUSTOMER_REQUEST` khi không có bằng chứng |
| VNPay `PAID` có `vnp_transaction_no` **và** nhật ký IPN chữ ký hợp lệ | `PAID` **chỉ khi** chứng minh được chữ ký được tạo bằng secret Sandbox của merchant; không chứng minh được → `UNCERTAIN` + danh sách đối soát (D-57) | Chữ ký tạo bằng secret test/giả lập không phải bằng chứng có giao dịch tiền thật |
| VNPay `PAID` thiếu bằng chứng trên | `UNCERTAIN` → đối soát `querydr` (UC31); không có kết quả → Admin chốt thủ công (BR-RCN-07) | Không suy diễn đã thu |
| VNPay `PENDING`/`FAILED`/`CANCELLED` | `UNCERTAIN` nếu chưa có kết quả xác định từ VNPay; `FAILED` chỉ khi nhật ký IPN/truy vấn ghi thất bại hợp lệ **và** chữ ký thỏa điều kiện secret như dòng `PAID` (D-57) | Lần thử cũ chưa chốt đi qua đối soát như mọi lần thử |
| VNPay thiếu `payment_url` hoặc không đọc được `vnp_CreateDate`/`vnp_ExpireDate` đã ký; số tiền < 5.000; `vnp_transaction_no` > 20 ký tự; sau ánh xạ có > 1 lần thử mở mỗi đơn; COD thiếu chủ đơn hoặc trùng đơn; COD `PAID` thiếu bản xuất Shipping | **Dừng migration có kiểm soát**, không đổi dữ liệu, báo số lượng từng loại (D-57) | `vnp_create_date`, `expires_at` phải là giá trị đã gửi VNPay; không tự tính lại, không tạo lịch sử giả |
| Đơn `PAID` có đúng một lần thử `PAID` (đủ bằng chứng) | `counted_attempt_id`, `counted_attempt_amount` | Số tiền khác tổng đơn → danh sách thủ công |
| Đơn có nhiều lần `PAID` đủ bằng chứng | Lần sớm nhất là lần được tính; lần khác `refunds` `REQUESTED` (`DUPLICATE_PAYMENT`) | Admin duyệt danh sách trước khi tạo hoàn tiền |
| Đơn `CANCELLED` có lần `PAID` đủ bằng chứng (`REPRO-06/07`) | `refunds` `REQUESTED` (`ORDER_CANCELLED`) | Như trên |
| COD `COD_PENDING` / `CANCELLED` | Giữ. `COD_PENDING` giữ, `cancelled_at` rỗng. `CANCELLED`: `cancelled_at` = `created_at` của **đúng một** log legacy `CANCEL` cùng `payment_id`, `raw_payload.reason = order_cancelled`, không mang cột của bộ ghi mới; log này là sự kiện cuối, không có `COD_CONFIRM`, không sớm hơn `created_at` của thanh toán và cách `updated_at` (≤) tối đa 5 giây (cùng commit legacy). Thiếu log → dừng "COD CANCELLED without legacy CANCEL evidence"; vi phạm điều kiện → dừng "COD CANCELLED with conflicting CANCEL evidence". Không dùng `updated_at` làm thời điểm hủy. Downgrade dựng lại giá trị từ `legacy_payment_logs` và từ chối nếu lệch (Architect, 02/12/2026) | — |
| COD `PAID` (xác nhận trước giao, `REPRO-05`) | Vận đơn `DELIVERED` → `COLLECTED` (giao thành công là bằng chứng thu theo BR-COD-02); chưa giao → `COD_PENDING`; không rõ trạng thái giao → danh sách thủ công | Không kết luận đã thu khi chưa giao |
| `orders.payment_status` cũ | Tính lại từ dữ liệu đã chuyển theo BR-PAY-11 | Không chép mù |
| Khách cũ chưa xác minh email | `email_verified_at = NULL` → phải xác minh trước checkout (D-03); tài khoản demo do seed tạo được đánh dấu đã xác minh, ghi rõ trong README | — |
| `addresses` | `district` → `legacy_district`; nhiều mặc định → giữ mặc định mới nhất, báo cáo; có địa chỉ mà không có mặc định → đặt địa chỉ mới nhất | Rồi tạo `uq_addresses_one_default` |
| `tracking_events` | `created_by` → `actor_type`/`actor_id`; mô tả → `public_description` sau khi rà PII; `delivery_attempt_no` cho `OUT_FOR_DELIVERY` cũ = thứ tự xuất hiện | Không xác định được → danh sách thủ công |
| Lịch sử trạng thái đơn | Một dòng `NULL → trạng thái hiện tại`, `SYSTEM`, lý do `MIGRATION` | Lịch sử trước chuyển đổi không tái tạo — ghi rõ |

### 10.5. Thứ tự, sao lưu và phục hồi

1. **Dừng ghi:** bật chế độ bảo trì ở Gateway (chặn API ghi), chờ outbox/worker rỗng; mọi bước sau chạy trên dữ liệu tĩnh.
2. **Sao lưu và chụp nhất quán:** `pg_dump -Fc` từng database (5 database hiện có) trong lúc dừng ghi; lưu kèm checksum.
3. **Kiểm tra khả năng phục hồi:** `pg_restore` vào database tạm, chạy bộ test E2E hiện có và các truy vấn đếm (số đơn, tổng tiền, tồn kho) — khớp bản gốc mới tiếp tục.
4. **Diễn tập** toàn bộ trên bản phục hồi (BR-MIG-03); xuất báo cáo đối chiếu và **danh sách kiểm tra thủ công**; Architect/Admin duyệt.
5. Tạo `notification_db` và role (script quản trị, vì `init-databases.sh` chỉ chạy khi volume mới).
6. Alembic theo thứ tự: auth → catalog → payment → shipping → order → notification; ràng buộc mới `NOT VALID` rồi `VALIDATE` sau khi xử lý danh sách thủ công.
7. Bật lại ghi với phiên bản mới; theo dõi outbox, đối soát.
8. **Lỗi:** bước mở rộng có `downgrade`; script chuyển dữ liệu idempotent; lỗi nghiêm trọng → khôi phục bản sao lưu bước 2. Không bao giờ `down -v`.

**Phase này không chạy migration** — mục 10 chỉ là thiết kế.

---

## 11. Câu hỏi phản biện

| # | Câu hỏi | Trả lời ngắn |
|---|---|---|
| Q1 | Vì sao không có khóa ngoại giữa `orders` và `users`? | Hai bảng ở hai database của hai service; PostgreSQL không có FK xuyên database và FK như vậy sẽ buộc hai service triển khai cùng nhau. `user_id` lấy từ JWT đã ký, người dùng không bị xóa, email được chụp vào đơn. |
| Q2 | Vậy làm sao bảo đảm `order_items.book_id` trỏ tới sách có thật? | Đơn giá lấy từ phiếu giữ kho mà Catalog chỉ tạo cho sách tồn tại, đang bán (Saga đồng bộ); dòng đơn chụp lại tên, ISBN, giá. Sách không bao giờ bị xóa cứng (BR-CAT-12). |
| Q3 | Sao tách `authors` thành bảng riêng, có quá mức với đồ án không? | Đề yêu cầu tìm theo tác giả; sách nhiều tác giả và người dịch là thực tế nhà sách. Chuỗi tác giả vi phạm 1NF và không tìm theo từng người. Chi phí: 2 bảng nhỏ. |
| Q4 | Hai tác giả trùng tên xử lý thế nào? | Không UNIQUE theo tên; `disambiguation` để Admin phân biệt. Gộp tự động theo tên là sai dữ liệu. |
| Q5 | Bảng có ở 3NF không? Có chỗ nào cố ý dư thừa? | Có (mục 8). Dư thừa có chủ đích: ảnh chụp trên đơn, tổng tiền, bộ đếm voucher, tổng sao — mỗi chỗ có cơ chế giữ nhất quán và lý do nghiệp vụ. |
| Q6 | Sao lưu giá trong `order_items` khi đã có giá trong `books`? | Giá đổi theo thời gian; đơn phải giữ đúng số tiền khách đồng ý (INV-H-01). Đây là dữ liệu lịch sử, không phải bản sao. |
| Q7 | Làm sao không bán quá tồn khi hai khách mua cuốn cuối cùng cùng lúc? | `UPDATE … WHERE stock_quantity >= q` dưới khóa dòng, thứ tự khóa theo mã sách; người thứ hai thấy không đủ → `409`. `CHECK stock_quantity >= 0` là lớp chặn cuối. |
| Q8 | Lệnh giữ kho bị timeout rồi đến sau lệnh trả thì sao? | Lệnh trả tạo phiếu `RELEASED` không dòng (dấu đã hủy). Lệnh giữ đến sau đụng khóa chính `order_id`, thấy phiếu đã đóng → `409`, không trừ kho. |
| Q9 | Đơn có thể bị tính tiền hai lần không? | Database chặn hai lần thử đang mở cùng đơn (UNIQUE một phần). Nếu VNPay vẫn báo hai lần `PAID`, chỉ một lần được ghi vào `counted_attempt_id` (một cột, cập nhật có điều kiện); lần kia là khoản dư và có đúng một yêu cầu hoàn (UNIQUE `attempt_id`). |
| Q10 | Sao `counted_attempt_id` nằm ở Order chứ không ở Payment? | Chỉ Order biết đơn đang chờ, đã hủy hay đã có lần được tính (BR-PAY-12). Payment chỉ ghi nhận sự thật về tiền. |
| Q11 | Hoàn tiền có thể sai số tiền không? | Khóa ngoại kép `(attempt_id, amount) → payment_attempts (id, amount)`: database từ chối số tiền khác số tiền lần thử. |
| Q12 | Voucher giới hạn 100 lượt, 101 người bấm đặt hàng cùng giây? | Tăng `redeemed_count` bằng cập nhật có điều kiện; `CHECK redeemed_count <= usage_limit_total`. Người thứ 101 nhận `409 VOUCHER_INVALID`, đơn không được tạo, kho được trả. |
| Q13 | Khách xóa đánh giá bị ẩn để đăng lại? | Không được: đánh giá `HIDDEN` vẫn nằm trong UNIQUE một phần và lệnh xóa chỉ áp cho `VISIBLE`. |
| Q14 | Đơn bị tạo hai lần khi khách bấm hai lần? | `UNIQUE (user_id, idempotency_key)` + khóa checkout trên giỏ (cập nhật có điều kiện) — chỉ một yêu cầu chạy. |
| Q15 | Nhất quán giữa 6 database bằng cách nào khi không có transaction phân tán? | Saga đồng bộ cho bước cần trả lời ngay (giữ kho, phí); transactional outbox cho lệnh sau commit; bên nhận idempotent theo khóa tự nhiên; dấu đã hủy cho lệnh đến trễ; worker phục hồi trạng thái treo. Bất biến liên database là loại "Sau phục hồi". |
| Q16 | Outbox có làm trùng lệnh không? | Có thể gửi lại (ít nhất một lần). Bên nhận chống trùng bằng khóa tự nhiên: PK phiếu giữ kho, UNIQUE `order_id`, UNIQUE `attempt_id`, UNIQUE `event_key`. |
| Q17 | Token đặt lại mật khẩu lộ khi lộ database? | Chỉ lưu SHA-256; liên kết chứa token chỉ nằm trong thư đang chờ và bị xóa khi thư kết thúc (`CHECK` database). |
| Q18 | Service khác có đọc được dữ liệu cá nhân trong auth_db? | Không: mỗi database một role, service chỉ có chuỗi kết nối của mình. Dashboard lấy số liệu qua API tóm tắt (BR-RPT-07). |
| Q19 | Sao dùng UUID mà không dùng số tự tăng? | Sinh được ở mọi service trước khi lưu (Saga cần mã đơn từ bước 1), không lộ số lượng đơn/khách qua URL. Bảng chỉ thêm dùng `BIGINT IDENTITY` để có thứ tự. |
| Q20 | Sao không lưu tồn đang giữ trong `books`? | Giá trị suy ra (Σ phiếu `HELD`); lưu thêm là vi phạm 3NF và dễ lệch. Truy vấn có chỉ mục khi cần kiểm kê. |
| Q21 | Migration dữ liệu cũ có mất gì không? | Không xóa dữ liệu; sao lưu và diễn tập trước; ràng buộc mới tạo `NOT VALID` rồi xác thực sau khi sửa dữ liệu. Phần không tái tạo được (lịch sử trạng thái trước chuyển đổi) được ghi rõ. |

---

## 12. Quyết định của Architect và vấn đề còn mở

| Mã | Nội dung | Quyết định / trạng thái |
|---|---|---|
| D-01 | DDL, hàm `is_valid_isbn13`, trigger chưa chạy trên PostgreSQL | **Chấp nhận ở mức thiết kế**; kiểm bằng PostgreSQL tạm ở Phase 06 |
| D-02 | ISBN 51 sách mẫu | **Ưu tiên ISBN thật đúng ấn bản**; ISBN minh họa ghi rõ; bảng đối chiếu trước migration (10.3) |
| D-03 | Khách cũ chưa xác minh email | **Phải xác minh trước checkout**; tài khoản seed demo có thể đánh dấu đã xác minh và ghi rõ |
| D-04 | Lượt voucher mỗi khách | **Duyệt** cơ chế transaction (khóa dòng voucher bằng cập nhật có điều kiện rồi đếm) |
| D-05 | `pg_trgm` | **Không triển khai** trong phạm vi hiện tại |
| E-28 | Tính duy nhất của `vnp_transaction_no` | Chặn ghi trùng trong BookStore3P theo D-58. Phạm vi duy nhất phía VNPay chờ V-10 |
| D-52 | Lưu trữ legacy `payment_db` | **APPROVED WITH CONDITIONS** (01/12/2026): 5.4.1 |
| D-54 | Ánh xạ `request_key` của S4 | **APPROVED**: 5.4.2 |
| D-57 | Bằng chứng thanh toán legacy | **APPROVED WITH CONDITIONS** (01/12/2026): 10.4 |
| O-06 | Chữ ký `querydr` | **NOT VERIFIED** nếu chưa gọi được VNPay Sandbox thật |
| O-04 | Tài khoản Gmail | Chuẩn bị ở giai đoạn tích hợp |
| O-05 | Công nghệ seminar | **Đã xác nhận:** VNPay Sandbox với Python/FastAPI (human operator xác nhận; tham khảo `FogzxJE/vnpay-sandbox-python`); hiệu lực credentials và cấu hình provider **NOT VERIFIED** |

---

## Phụ lục A. Hàm và trigger dùng chung (phác thảo, **chưa chạy**)

```sql
-- catalog_db: kiểm định dạng và checksum ISBN-13
CREATE FUNCTION is_valid_isbn13(s text) RETURNS boolean
LANGUAGE sql IMMUTABLE STRICT AS $$
  SELECT CASE WHEN s ~ '^97[89][0-9]{10}$' THEN
    (SELECT sum(substr(s, i, 1)::int * CASE WHEN i % 2 = 1 THEN 1 ELSE 3 END)
       FROM generate_series(1, 13) AS i) % 10 = 0
  ELSE false END
$$;

-- mọi database có bảng chỉ thêm
CREATE FUNCTION reject_modification() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
END $$;
CREATE TRIGGER trg_reject_modification BEFORE UPDATE OR DELETE ON order_status_history
  FOR EACH ROW EXECUTE FUNCTION reject_modification();
-- tương tự: inventory_logs, review_moderations (catalog_db), payment_logs (payment_db), tracking_events (shipping_db)

-- catalog_db: phiếu đã đóng không quay lại HELD
CREATE FUNCTION reservation_no_reopen() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.status <> 'HELD' AND NEW.status IS DISTINCT FROM OLD.status THEN
    RAISE EXCEPTION 'reservation % is closed', OLD.order_id;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_reservation_no_reopen BEFORE UPDATE ON stock_reservations
  FOR EACH ROW EXECUTE FUNCTION reservation_no_reopen();

-- payment_db: hoàn tiền đã hoàn tất không sửa được
CREATE FUNCTION refund_completed_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.status = 'COMPLETED' THEN
    RAISE EXCEPTION 'refund % is completed', OLD.id;
  END IF;
  RETURN COALESCE(NEW, OLD);
END $$;
CREATE TRIGGER trg_refund_completed_immutable BEFORE UPDATE OR DELETE ON refunds
  FOR EACH ROW EXECUTE FUNCTION refund_completed_immutable();
```

Cập nhật có điều kiện tiêu biểu (TX):

```sql
-- giữ kho từng dòng, khóa theo thứ tự book_id (BR-INV-13)
UPDATE books SET stock_quantity = stock_quantity - :q, updated_at = now()
 WHERE id = :book_id AND is_active AND stock_quantity >= :q;          -- 0 dòng → 409 INSUFFICIENT_STOCK

-- giữ lượt voucher (E-12)
UPDATE vouchers SET redeemed_count = redeemed_count + 1
 WHERE id = :v AND is_active AND now() >= starts_at AND now() < ends_at
   AND (usage_limit_total IS NULL OR redeemed_count < usage_limit_total);

-- lần thử được tính (E-09)
UPDATE orders SET counted_attempt_id = :attempt, status = 'CONFIRMED', payment_status = 'PAID'
 WHERE id = :order AND status = 'PENDING_PAYMENT' AND counted_attempt_id IS NULL;
```
