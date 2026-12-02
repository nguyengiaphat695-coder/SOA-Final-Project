# BookStore3P — Design Review Gate: kiểm tra chéo thiết kế cuối cùng

> **Ngày:** 01/12/2026. **Baseline mã nguồn:** commit `dc88e72` (không đổi). **Người lập:** nhóm dự án (hỗ trợ bởi Claude). **Software Architect đã phê duyệt ngày 01/12/2026** (mục 0).
> **Phạm vi tài liệu:** thiết kế. Gate này **không** sửa mã nguồn nghiệp vụ, **không** chạy migration, **không** xóa volume, **không** cấu hình credentials thật, **không** commit/push.
> Phê duyệt ngày 01/12/2026 áp dụng cho baseline thiết kế. Trạng thái bằng chứng tích hợp ngày 02/12/2026 nằm trong [báo cáo nghiệm thu P6-05](P6_05_FINAL_ACCEPTANCE_REPORT.md). Chưa có xác nhận phạm vi của giảng viên.
> **Tài liệu được kiểm:** [`BUSINESS_RULES.md`](BUSINESS_RULES.md) → [`USE_CASE_SPECIFICATION.md`](USE_CASE_SPECIFICATION.md) → [`ERD_SPECIFICATION.md`](ERD_SPECIFICATION.md) → [`MICROSERVICES_ARCHITECTURE.md`](MICROSERVICES_ARCHITECTURE.md) → [`API_SPECIFICATION.md`](API_SPECIFICATION.md) → tiêu chí nghiệm thu. **Kế hoạch triển khai:** [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md).

## 0. Quyết định của Software Architect (01/12/2026)

Architect đã kiểm tra trực tiếp tám tài liệu bàn giao, tính toàn vẹn gói sơ đồ, XML draw.io và bản render 24 trang PDF.

| Phase | Kết luận |
|---|---|
| Phase 00 | **PASS** |
| Phase 01 | **PASS** |
| Phase 02 — Business Rules | **PASS** |
| Phase 03 — Use Case | **PASS ở mức thiết kế** |
| Phase 04 — ERD | **PASS ở mức thiết kế** |
| Phase 05 — Microservices Architecture | **PASS ở mức thiết kế** |
| Design Review Gate | **PASS để bắt đầu P6-00** |

**Baseline thiết kế được chấp thuận:** 6 microservice · 6 logical database · 34 bảng nghiệp vụ mục tiêu · 31 Use Case · 202 Business Rules · 61 FR · 18 NFR · 104 Acceptance Criteria · 105 endpoint theo đặc tả hiện hành · 19 luồng giao tiếp.

**Đóng băng phạm vi sản phẩm:** không bổ sung chức năng kinh doanh mới hoặc microservice mới. Không tuyên bố giảng viên đã duyệt. Không tuyên bố DDL, VNPay, Gmail hoặc ngrok đã VERIFIED. Phase 06 chỉ được làm **P6-00**; P6-01 trở đi cần nghiệm thu P6-00 trước.

### 0.1. Quyết định bổ sung P6-04 theo N-04 (01/12/2026)

- **D-47 – FIFO của Order trong triển khai chuyển tiếp.** Duyệt opt-in `ORDER_OUTBOX_ALLOW_DISABLED_CONSUMERS=true` cho môi trường chuyển tiếp/test/demo có kiểm soát. Danh sách `ORDER_OUTBOX_DESTINATIONS` xác định consumer bật. Trong số Payment và Shipping, chỉ đích bị tắt rõ ràng do consumer chưa triển khai được loại khỏi tập chọn head. Các đích đang bật dùng chung một FIFO theo đơn. Lỗi mạng, 5xx, backoff hoặc lease ở head đang bật vẫn chặn sự kiện sau. Giữ nguyên hàng, `aggregate_seq`, fencing và alert. Auth giữ FIFO toàn người dùng. Tắt opt-in khi đủ consumer và bắt buộc tắt ở P6-10.
- **D-48 – Hạn thanh toán legacy.** Dùng `created_at + 30 phút` khi chưa có hạn, theo ERD 10.4. Trước khi kích hoạt job hết hạn, đối soát lần thử chưa rõ bằng chứng theo BR-RCN. Chưa duyệt nâng cấp volume gốc. AC-MIG-01 tiếp tục NOT PASSED.
- **Áp dụng quyết định G-05/D-45 cho Order.** Chi tiết và hủy đơn của khách trả cùng `404 ORDER_NOT_FOUND` cho ID không tồn tại và ID thuộc khách khác. Đồng bộ các mô tả còn ghi `403` vì §1.1 API và G-05 yêu cầu che sự tồn tại của tài nguyên. `403` của xác thực phân quyền ở vai trò và tài khoản vẫn theo quy tắc từng endpoint.
- **Nghiệm thu cuối P6-04 (01/12/2026): CONDITIONAL PASS — DEVELOPMENT PHASE CLOSED.** Architect chấp thuận D-47, D-48, G-05, AC-OBX-02/03 trong phạm vi consumer đã kiểm và bằng chứng kết hợp của bản đóng. Hồi quy tích lũy ghi 337 PASS, 1 FAIL, 0 SKIP, 6 XFAIL. Ca Cart từng lỗi đã đạt trong lượt chạy riêng sau sửa đồng bộ test. Theo dõi tích hợp ở các phase đã giao và tạo checkpoint Git cục bộ. [Báo cáo nghiệm thu P6-04](P6_04_VERIFICATION_REPORT.md)

### 0.2. Quyết định P6-05 theo N-04 (Architect review, 01/12/2026)

Architect phê duyệt triển khai P6-05 theo bản sửa 2 và văn bản ủy quyền cuối ngày 01/12/2026. D-49…D-60 có hiệu lực cùng các điều kiện dưới đây.

| Mã | Blocker | Trạng thái | Nội dung đã đưa vào thiết kế |
|---|---|---|---|
| D-49 | B-01 | **APPROVED WITH CORRECTIONS** | Hợp đồng S5 hợp nhất dùng `attempt_id`, `amount`, `evidence`, `money_received`, `countable`, `paid_attempt_id`, `open_count`, `snapshot_at`, `querydr`. Lần thử đang/đã hoàn không bao giờ được dùng để xác nhận đơn. Phản hồi lấy từ một snapshot. Lỗi S5 khác danh sách rỗng. S5 và `ATTEMPT_PAID` dùng chung một thủ tục dưới khóa dòng đơn. API 2.4 + mục 3, ARCH 5.4 + P1, SEQ-04 (nhãn trong draw.io; PNG/PDF chưa xuất lại) |
| D-50 | B-02 | **APPROVED** | `CREATE_COD`, `CANCEL_COD` (idempotent, dấu đã hủy) chuyển từ P6-06 sang P6-05. Chỉ bật đích `payment` khi `CREATE_COD`, `CANCEL_COD`, `REQUEST_REFUND` đều được kiểm chứng. D-47 giữ đúng phạm vi: không bỏ qua consumer đang lỗi, ngừng hoặc đang backoff. Thu COD khi giao, đối soát và UI COD ở P6-06/P6-08 |
| D-51 | B-03 | **APPROVED** | Notification hỗ trợ `PAYMENT_CONFIRMED`, `REFUND_REQUESTED`, idempotent theo `event_key`, không chặn FIFO. Thư hoàn tiền chỉ báo đã ghi nhận yêu cầu (mô phỏng), BR-REF-08 |
| D-52 | B-04 | **APPROVED WITH CONDITIONS** | `legacy_payments`, `legacy_payment_logs` chỉ đọc, ngoài 35 bảng nghiệp vụ. Bảo toàn dữ liệu, UUID, liên kết, hash, số dòng. Downgrade từ chối khi có dữ liệu nghiệp vụ mới hoặc bất kỳ dòng backfill nào khác bản chiếu gốc; khi đó chỉ dùng quy trình backup/restore đã duyệt. ERD 5.4.1, 10.2 |
| D-53 | B-05 | **APPROVED** | Payment bỏ `create_all`, dùng Alembic và migration guard theo mẫu Order. Chỉ thử trên volume mới của P6-05; không tác động volume demo Gmail, volume P6-04, dữ liệu legacy |
| D-54 | B-06 | **APPROVED** | Ánh xạ bền vững `(order_id, request_key)` → `attempt_id` kèm hash nội dung, bảng `payment_attempt_requests`. Cùng khóa luôn trả cùng lần thử; khóa mới mới được tạo lần thử mới; không tạo lần thử khi đã có tiền hoặc còn lần thử chưa đối soát. FK kép bảo đảm cùng đơn. Replay kiểm trạng thái hiện tại của đơn, lần thử và bằng chứng thu tiền trên toàn đơn. ERD 5.4.2, BR-PAY-02, API S4. Phân tích phương án: báo cáo P6-05 mục 6.2 |
| D-55 | B-07, B-09 | **APPROVED WITH CONDITIONS** | `VNPAY_QUERYDR_TRUSTED` mặc định `false`. QueryDR chỉ đổi trạng thái tiền khi khớp chữ ký, merchant, `vnp_TxnRef`, số tiền và điều kiện nghiệp vụ. Mock ký bằng secret test không phải bằng chứng VNPay. Giới hạn tần suất an toàn khi đồng thời, không gọi mạng khi giữ khóa. Kiểm V-11 (mã `94`). Ngân sách QueryDR ≤ 6 s trong S5, kiểm deadline tổng của S5. Ưu tiên dùng lại credentials Sandbox sẵn có |
| D-56 | B-08 | **APPROVED WITH CONDITIONS** | Trong ân hạn, S5 lỗi không đổi đơn. Từ T0+35 không xác nhận được thanh toán → `PAYMENT_UNCONFIRMED`, trả kho/voucher đúng một lần; tiền đến sau thành khoản dư được hoàn, không hồi sinh đơn. `PAYMENT_EXPIRED` chỉ khi không có lần thử (đơn không phải legacy) hoặc mọi lần thử `FAILED`/`EXPIRED`. BR-RCN-06, ARCH P13 |
| D-57 | B-10, B-11 | **APPROVED WITH CONDITIONS** | Giữ D-48 và cờ `PAYMENT_EXPIRY_ENABLED`. Không bật job hết hạn trên dữ liệu legacy trước khi migration và đối soát được duyệt. Chữ ký tạo bằng secret test không phải bằng chứng tiền thật; giao dịch legacy thiếu bằng chứng tin cậy → `UNCERTAIN`/danh sách đối soát. Dữ liệu vi phạm ràng buộc → dừng có kiểm soát. BR-MIG-04, ERD 10.4 |
| D-58 | B-13, B-14, B-15, mục C | **APPROVED** | Phân tích tham số một lần, từ chối tên trùng. Sai `vnp_TmnCode` → từ chối, không đổi trạng thái tiền. Một `vnp_TransactionNo` không được ghi nhận `PAID` cho hai lần thử. Dữ liệu thiếu, mã không nhận diện, mâu thuẫn → không tự thành `PAID`/`FAILED`. `paid_at` chỉ theo thời điểm VNPay. Tin muộn/sai thứ tự không làm lùi trạng thái đã xác minh. `vnp_TxnRef` có tiền tố `BS3P`. PAY so khớp chính xác hai URL Sandbox trong BR-PAY-04. QueryDR giữ một URL Sandbox riêng theo D-55. Cấu hình merchant do human operator quản lý. Mã 99 là chính sách BookStore3P cho dữ liệu trùng tên, sai merchant, thiếu hoặc không hợp lệ và chưa hoàn tất; 02 chỉ dùng cho tin lặp hợp lệ. IPN, QueryDR và Admin dùng chung ràng buộc chống trùng giao dịch. BR-PAY-06/07/08, ARCH 7.1, P10–P12 |
| D-59 | B-12, B-18 | **APPROVED** | Chỉ đổi kỳ vọng test baseline khi có căn cứ từ thiết kế đã duyệt, lưu kết quả trước/sau, không xóa test, không nới khẳng định tiền và tồn. Điều khiển mốc thời gian chỉ trên stack test, không đổi mốc 15/28/30/35 phút, hạn chế `sleep`. Vector chữ ký cố định tính độc lập với mã triển khai. Mock provider chỉ dành cho test |
| D-60 | B-16, B-17 | **APPROVED** | Bên nhận không đòi `aggregate_seq` liên tục; idempotency theo khóa tự nhiên và chuyển trạng thái có điều kiện. Sửa tối thiểu frontend bị ảnh hưởng bởi API Payment mới, không gọi endpoint đã xóa, không hiển thị chức năng chưa hỗ trợ như đã hoạt động, không mở rộng UI ngoài P6-05 |

**Tiêu chí nghiệm thu bổ sung đã được duyệt** (Business Rules §11.1): AC-PAY-13/14/15, AC-RCN-06/07, AC-COD-03, AC-NTF-09. Mục tiêu hiện hành là 111 AC và 35 bảng nghiệp vụ, cùng hai bảng lưu trữ riêng. Các số liệu baseline 104 AC và 34 bảng được giữ ở các mục mô tả lần chốt ban đầu. Các AC mới chờ bằng chứng kiểm thử.

**Bằng chứng Gmail:** Architect chấp thuận giữ hai file `evidence/gmail-smtp/*.txt` cục bộ, chưa commit. Gmail thật **PASS trong phạm vi localhost**; P6-02 giữ **CONDITIONAL PASS**.

**VNPay Sandbox:** human operator xác nhận đang giữ `VNPAY_TMN_CODE`/`VNPAY_HASH_SECRET` đăng ký cho bài Seminar. Hiệu lực, Return URL localhost, QueryDR và IPN cho BookStore3P vẫn **NOT VERIFIED**. Chưa thực hiện giao dịch Sandbox nào.

**Cập nhật tích hợp 02/12/2026 (D-51, D-55, D-56, D-58).** V00–V03 và luồng Gmail xác thực/xác nhận thanh toán qua HTTPS có bằng chứng thật. QueryDR V05/V06/V11 còn BLOCKED, giữ trust tắt. V10 có hai mẫu hợp lệ và E-28 ở phạm vi provider còn mở. AC-MIG-01 vẫn NOT PASSED. [Ma trận V00–V11 và bằng chứng nghiệm thu](P6_05_FINAL_ACCEPTANCE_REPORT.md)

## 1. Tóm tắt điều hành

| Hạng mục | Kết quả |
|---|---|
| Blocker thiết kế của Architect (mục 2.1–2.6) | **6/6 đã giải quyết** ở mức thiết kế (mục 4.1) |
| Lỗi phát hiện thêm khi kiểm tra chéo | **8**, đã sửa hết (mục 4.2) |
| Kiểm tra chéo | 15 nhóm kiểm tra (mục 6): **0 sai lệch nội dung** còn lại; riêng UC-00 có 2 điểm hai đường nối giao nhau (không chồng chữ, không cắt hộp — mục 9) |
| Phạm vi | **Không đổi.** Không thêm chức năng, không thêm service. Thay đổi chỉ ở cơ chế: 1 API nội bộ, 1 bảng, 1 cột, 2 cột + 1 trạng thái outbox |
| Quy mô thiết kế (đếm thực tế) | 31 Use Case · 202 quy tắc BR (21 nhóm) · 61 FR · 18 NFR · 104 AC · 46 quyết định · 34 bảng / 6 database · 123 CHECK · 105 endpoint · 19 luồng giao tiếp · 7 sơ đồ tuần tự |
| Còn NOT VERIFIED | VNPay Sandbox (V-01…V-10, gồm chữ ký QueryDR O-06), Gmail SMTP (G-01…G-03), ngrok, DDL trên PostgreSQL 16, diễn tập migration (mục 11) |
| **Kết luận** | **PASS ở cấp thiết kế** — không còn blocker P0. **Architect đã phê duyệt ngày 01/12/2026** (mục 0); được phép bắt đầu **P6-00** |

Điểm mấu chốt của gate: bốn cơ chế trước đây chỉ "đúng khi mọi thứ chạy bình thường" nay đúng cả khi service ngừng, worker chết hoặc sự kiện đến sai lúc:

1. **Checkout không tin dữ liệu trình duyệt:** Order lấy trạng thái tài khoản, xác minh email và địa chỉ **thuộc chính khách** từ Auth qua API nội bộ (S9), không đọc auth_db.
2. **Bù trừ Saga bền vững:** ghi `FAILED`, khóa idempotency, gỡ khóa giỏ và **lệnh trả kho trong outbox** trong một transaction (TX-F), loại trừ với TX2 bằng cùng điều kiện `WHERE status = 'CREATING'`.
3. **Outbox nhận việc bằng lease:** không giữ khóa khi gọi mạng, không bỏ qua sự kiện đầu hàng đợi, worker chết không làm kẹt, gửi trùng không gây tác động trùng.
4. **Thanh toán đồng thời:** chín tình huống (P1–P9) được chốt bằng khóa dòng đơn, cập nhật có điều kiện, FIFO theo đơn và bảng `order_refund_requests` của Order.

## 2. Phạm vi tại baseline đóng băng

**Hệ thống:** nhà sách trực tuyến bán sách giấy cho khách lẻ tại Việt Nam, một kho, thanh toán COD và VNPay Sandbox, vận chuyển mô phỏng, hoàn tiền thủ công mô phỏng.

| Thành phần | Chốt |
|---|---|
| Service | 6: Auth & User (8001), Catalog & Inventory (8002), Cart & Order (8003), Shipping (8004), Payment (8005), Notification (8006, **mới**) |
| Dữ liệu | Một PostgreSQL 16, **6 database, 6 role**, không truy cập chéo; 34 bảng (auth_db 6, catalog_db 10, notification_db 1, order_db 10, payment_db 5, shipping_db 2) |
| Hạ tầng | Nginx Gateway (chặn `/internal/*`), Docker Compose (profile `test`, `public`), Prometheus + nginx-exporter + Grafana, ngrok (profile `public`), Mailpit chỉ cho test |
| Tích hợp ngoài | VNPay Sandbox (PAY, IPN, Return, QueryDR), Gmail SMTP (STARTTLS 587, App Password) |
| Tác nhân | 6: Khách vãng lai, Khách hàng, Quản trị viên (người); VNPay Sandbox, Gmail SMTP (hệ thống ngoài); Thời gian (tác nhân thời gian khái niệm, worker trong Order thực thi) — `BUSINESS_RULES.md` mục 1.4 |
| Use Case | 31: 27 MUST, 3 SHOULD, 1 COULD (mục 7) |
| Ngoài phạm vi | Ebook, sách cũ, đặt trước, combo; nhiều kho, nhà cung cấp; khuyến mãi tự động, flash sale, điểm thưởng, mã freeship; hoàn tiền qua API VNPay; ví khác, trả góp; GHN/GHTK; hỏi đáp, wishlist; đăng nhập Google, OTP, SMS; kế toán, hóa đơn VAT; đổi trả sau giao (D-11); marketplace, Kafka, Kubernetes (`BUSINESS_RULES.md` mục 1.3, 15.1) |

**Thay đổi trong gate (không mở rộng phạm vi):** API nội bộ `POST /internal/users/{user_id}/checkout-profile` (Auth), bảng `order_db.order_refund_requests`, cột `payment_db.cod_records.user_id`, cột `claim_token`, `locked_until`, `completed_at` (thay `dispatched_at`) và trạng thái `SKIPPED` của `outbox_events`. Quyết định D-40 … D-46 (`BUSINESS_RULES.md` mục 2.2).

## 3. Kết quả nghiệm thu Phase 02–05

| Phase | Sản phẩm | Kết luận vòng review trước | Điều kiện đã đóng | Kết luận cuối của Architect (01/12/2026) |
|---|---|---|---|---|
| 00 | Chuẩn bị dự án, an toàn baseline | — | — | **PASS** |
| 01 | `BUSINESS_DOMAIN_AUDIT.md` | — | — | **PASS** |
| 02 | `BUSINESS_RULES.md` | CONDITIONAL PASS | Part A: lần thử được tính/khoản dư, bằng chứng thanh toán muộn, phân quyền, quyết định O-xx | **PASS** (cập nhật theo gate: BR-CHK-01/02/05/06/10, BR-PAY-11/15, BR-OBX-07/08, BR-NTF-15, REC-01/02, D-40…D-46, AC mới) |
| 03 | `USE_CASE_SPECIFICATION.md`, sơ đồ Use Case | CONDITIONAL PASS | Kế thừa tác nhân, điểm mở rộng UC12, UC30/UC31, tác nhân Thời gian, phân quyền, AC cho FR thiếu, đồng bộ sơ đồ | **PASS ở mức thiết kế** (cập nhật UC10, UC30, tham chiếu AC mới ở UC02/04/12/13) |
| 04 | `ERD_SPECIFICATION.md`, sơ đồ ERD | CONDITIONAL PASS | A1 toàn vẹn (CHECK hai trị, unique index vs constraint, …), A2 an toàn migration, A3 bảo mật/nhất quán, A4 quyết định | **PASS ở mức thiết kế** (34 bảng, E-30…E-33, I-13/17/28/29, mục 7.1) |
| 05 | `MICROSERVICES_ARCHITECTURE.md`, `API_SPECIFICATION.md`, sơ đồ kiến trúc + tuần tự | CONDITIONAL PASS tại Design Review Gate (blocker 2.1–2.6) | Toàn bộ mục 4.1 của tài liệu này | **PASS ở mức thiết kế**; gate **PASS để bắt đầu P6-00** |

## 4. Vấn đề phát hiện và cách giải quyết

### 4.1. Blocker của Architect (mục 2.1–2.6)

| # | Mức | Vấn đề | Giải quyết | Cập nhật ở |
|---|---|---|---|---|
| G-01 (2.1) | P0 | Order cần biết địa chỉ thuộc khách, tài khoản còn hoạt động, email đã xác minh nhưng không được đọc auth_db; claim JWT có thể cũ 15 phút; địa chỉ có thể bị sửa/xóa giữa xem trước và đặt hàng | API nội bộ `POST /internal/users/{user_id}/checkout-profile` (S9, 2 s, thử lại 1 lần, chỉ đọc). Checkout chỉ nhận `address_id` + `address_version` (= `updated_at` lúc xem trước). Bước 0 của Saga, **trước** TX1 → lỗi ở đây không cần bù trừ. Bị khóa → `403 ACCOUNT_LOCKED`; chưa xác minh → `403 EMAIL_NOT_VERIFIED`; địa chỉ không có/đã xóa/của người khác → `422 ADDRESS_NOT_FOUND`; địa chỉ đã sửa → `409 CHECKOUT_CHANGED` kèm địa chỉ mới; Auth ngừng → `503`. Ảnh chụp địa chỉ và email lưu vào đơn ở TX1; sửa địa chỉ sau đó không ảnh hưởng đơn. Ngân sách thời gian tính lại: ≈ 22,6 s mỗi request, ≈ 14 s ở `CREATING` ≪ 2 phút (REC-01) | BR-CHK-01/02/05, D-41; UC10 (C3–C4, E1–E1c); API Auth nội bộ, xem trước, đặt hàng; COMM S9; ARCH §5.2, §5.3, §6.1, §8, AD-13, R-10, Q19; ARCH-02; SEQ-02; ERD `orders.customer_email`/`recipient_*`, E-33; AC-CHK-05 |
| G-02 (2.2) | P0 | Outbox "chọn `FOR UPDATE SKIP LOCKED` rồi gửi": giữ khóa khi gọi mạng, có thể bỏ qua sự kiện đầu hàng đợi đang bị khóa và gửi sự kiện sau; worker chết giữa chừng không rõ cách phục hồi | **Lease:** (1) transaction ngắn chọn sự kiện đầu hàng đợi trên **mọi** sự kiện `PENDING` của đối tượng; đầu bị khóa/chưa đến hạn → bỏ qua cả đối tượng; nhận bằng cập nhật có điều kiện (`claim_token`, `locked_until` +30 s), commit; (2) gửi HTTP ngoài transaction (timeout 3–5 s); (3) ghi kết quả `WHERE claim_token = :mã`. Worker chết → lease hết hạn → worker khác gửi lại; bên nhận idempotent. Sự kiện không bao giờ bị xóa → `aggregate_seq` không bị dùng lại. Không broker | BR-OBX-07/08, D-42, BR mục 6.10; ERD `outbox_events` (`claim_token`, `locked_until`, `completed_at`, `SKIPPED`, `ck_outbox_lease`, `ck_outbox_completed`), E-15, E-32, I-28; ARCH §6.2 (SQL), §6.3, §6.4, AD-14, R-11, Q20; SEQ-01/02; AC-OBX-03 |
| G-03 (2.3) | P0 | Bù trừ "gọi trả kho rồi ghi `FAILED`": mất lệnh khi Catalog ngừng hoặc Order chết sau khi ghi `FAILED`; chưa chứng minh TX2 không thể thành công sau nhánh thất bại; khung UML không có toán hạng `else` | **TX-F** — một transaction order_db `WHERE status = 'CREATING'`: đơn `FAILED`, idempotency `FAILED`, gỡ khóa giỏ, outbox `RELEASE_RESERVATION` theo mã đơn. TX2 dùng cùng điều kiện → TX2 và TX-F loại trừ nhau (bảng trong ARCH §6.1). Worker REC-01 chạy đúng TX-F. Không còn lời gọi trả kho đồng bộ. Lệnh giữ đến muộn bị dấu đã hủy chặn (BR-INV-08). Sơ đồ: `break` cho lỗi trước TX1, `alt [thành công] / [thất bại]` cho TX2/TX-F, `alt` cho nhánh outbox | BR-CHK-05/06/10, REC-01/02, BR-PRC-02, BR-VOU-14, BR mục 6.1, DQ-04, D-43; UC10 (hậu điều kiện, E4–E8); COMM S2/S3/A2; ARCH §6.1, §6.3, §6.4, AD-15, Q6; SEQ-02/03/04 (toán hạng `else`); AC-CHK-06 |
| G-04 (2.4) | P0 | Chưa chốt: IPN khi Order ngừng, IPN lặp sau khi đổi trạng thái, QueryDR xác nhận đúng lúc worker hết hạn chốt, tạo lần thử song song với hủy, nhiều khoản dư/nhiều hoàn tiền, `REFUND_COMPLETED` đến khi khoản dư khác chưa có yêu cầu, sự kiện cũ ghi đè, thành công sau `FAILED`/`EXPIRED`; sự kiện mang `open_refunds` phụ thuộc thứ tự | ARCH §6.5 bảng P1–P9 + BR-PAY-15. Nguyên tắc: chỉ bằng chứng đã xác minh (IPN chữ ký đúng, QueryDR chữ ký đúng khớp `txn_ref`/số tiền, Admin kèm bằng chứng); Order khóa dòng đơn trước mọi quyết định, không gọi mạng khi giữ khóa; cập nhật có điều kiện, không trình xử lý nào đưa trạng thái lùi; FIFO theo đơn. **`order_refund_requests`** (PK `attempt_id`) ghi cùng transaction với lệnh hoàn → `payment_status` tính trong order_db; bỏ `open_refunds`. Hoàn tiền vẫn **mô phỏng** | BR-PAY-11/15, D-44; ERD `order_refund_requests`, E-30, I-13; API `payment-events` (`evidence`, `refund_id`); ARCH §6.5, AD-16; UC30 A2; SEQ-03/04/05; AC-PAY-11 |
| G-05 (2.5) | P0 | `cod_records` không có `user_id` nên Payment không tự kiểm được chủ đơn cho `GET /api/v1/payments/orders/{order_id}` | Thêm `cod_records.user_id` (chép từ lệnh tạo COD; `ck_cod_amount` bắt buộc với bản ghi thật). Mỗi service kiểm chủ sở hữu **trong database của mình**; tài nguyên của người khác → `404`. Bảng kiểm quyền cho mọi API khách hàng: `API_SPECIFICATION.md` mục 1.1. Đã kiểm: 27/27 endpoint khách hàng có bảng mang `user_id` ở đúng database | ERD `cod_records.user_id`, E-31, I-29; API §1.1, endpoint Payment; ARCH §8; D-45; AC-PAY-12 |
| G-06 (2.6) | P1 | Thư chứa token: tuyên bố quá mức "thư cũ không bao giờ đi"; liên kết có thể lộ qua access log, `Referer`, query string; sự kiện hết hạn còn giữ liên kết | Nêu rõ **giới hạn**: lệnh hủy có thể đến sau khi thư cũ đã gửi — điều được bảo đảm là token cũ đã bị Auth vô hiệu. Token đặt trong **fragment** `#token=…` (không tới máy chủ, không vào `Referer`), trang gửi token trong thân `POST`, `Referrer-Policy: no-referrer`; Nginx ghi `$uri` không query; tắt trang inspect của ngrok khi demo. Xóa liên kết khi sự kiện `DISPATCHED`/`SKIPPED` và khi thư `SENT`/`FAILED`/`CANCELLED`. SMTP: ít nhất một lần | BR-NTF-15, BR-OBX-07, D-46; ERD mục 7.1; ARCH §8, AD-17, R-12, Q21; SEQ-01; AC-NTF-07 (viết lại), AC-NTF-08 |

### 4.2. Lỗi phát hiện thêm khi kiểm tra chéo (đã sửa)

| # | Phát hiện | Nguồn phát hiện | Sửa |
|---|---|---|---|
| X-01 | Mẫu định tuyến Gateway `/api/v1/admin/{…}/*` **không** khớp đường dẫn gốc của tập hợp (`/api/v1/admin/books`, `/api/v1/admin/orders`, … — 13 endpoint Admin) | Kiểm tra định tuyến tự động | Mẫu `…*` + dòng quy ước ký hiệu (`location ^~`) ở ARCH §4.2 |
| X-02 | Ví dụ dữ liệu API còn trường `open_refunds` đã bỏ | Kiểm tra văn bản cũ | Thay bằng `evidence`, `occurred_at` |
| X-03 | Bảng đối chiếu phiếu chấm trong tài liệu kiến trúc còn "98 tiêu chí" | Kiểm tra văn bản cũ | 104 |
| X-04 | BR mục 6.1, REC-02, BR-PRC-02, BR-VOU-14, DQ-04 còn mô tả "trả giữ kho" như lời gọi trực tiếp | Đọc nội dung, không chỉ tham chiếu | Dẫn về TX-F (BR-CHK-06) |
| X-05 | Trạng thái outbox ở BR mục 6.10 chưa có `SKIPPED` | So BR mục 6 với CHECK của ERD | Bổ sung, dẫn BR-OBX-07/08 |
| X-06 | ARCH §8: "khác chủ → `403` (không tiết lộ tồn tại)" tự mâu thuẫn | Đọc nội dung | `404` |
| X-07 | SEQ-04: thông điệp trả kho nằm ngoài toán hạng `[không có PAID]` mà nó thuộc về | Xem sơ đồ đã dựng | Đưa vào đúng toán hạng |
| X-08 | AC-NTF-08, AC-PAY-11, AC-PAY-12 chưa được Use Case nào dẫn | Kiểm AC ↔ UC | Thêm vào UC02, UC04, UC12, UC13, UC30. (AC-API-01, AC-MIG-01 là tiêu chí kỹ thuật xuyên suốt, chủ ý không gắn Use Case) |

## 5. Ma trận truy vết tổng

Sinh tự động từ đặc tả Use Case, ma trận UC → bảng của ERD (mục 9), mô hình endpoint và ma trận giao tiếp. Cột "Phase 06" là giai đoạn triển khai trong `IMPLEMENTATION_PLAN.md`.

| UC | Tên | Mức | Quy tắc | FR | AC | Bảng | API (số, service) | Giao tiếp | Tuần tự | Phase 06 |
|---|---|---|---|---|---|---|---|---|---|---|
| UC01 | Đăng ký tài khoản | MUST | BR-AUTH-01/02, BR-NTF-05/06/15, BR-OBX-01 | FR-AUTH-01 | AC-AUTH-06 | account_tokens, notifications, outbox_events, users | 2 (Auth, Notification) | A1 | SEQ-01 | P6-02 |
| UC02 | Xác minh email | MUST | BR-AUTH-02/03/04, BR-NTF-06/15 | FR-AUTH-02, FR-AUTH-03 | AC-AUTH-01, AC-NTF-04, AC-NTF-05, AC-NTF-07, AC-NTF-08 | account_tokens, notifications, outbox_events, users | 4 (Auth, Notification) | A1 | SEQ-01 | P6-02 |
| UC03 | Đăng nhập | MUST | BR-AUTH-05/06/07/13/14 | FR-AUTH-04 | AC-AUTH-07, AC-AUTH-03, AC-AUTH-09 | account_tokens, login_attempts, refresh_sessions | 3 (Auth) | — | — | P6-02 |
| UC04 | Đặt lại mật khẩu | MUST | BR-AUTH-07/08/09, BR-NTF-15 | FR-AUTH-05 | AC-AUTH-02, AC-AUTH-03, AC-NTF-05, AC-NTF-08 | account_tokens, login_attempts, notifications, outbox_events, refresh_sessions | 4 (Auth, Notification) | A1 | — | P6-02 |
| UC05 | Đổi mật khẩu | SHOULD | BR-AUTH-10 | FR-AUTH-06 | AC-AUTH-04 | account_tokens, login_attempts, refresh_sessions | 1 (Auth) | — | — | P6-02 |
| UC06 | Quản lý hồ sơ và sổ địa chỉ | MUST | BR-AUTH-01/11/12 | FR-AUTH-07, FR-AUTH-08 | AC-AUTH-05, AC-AUTH-08 | addresses, users | 7 (Auth) | — | — | P6-02 |
| UC07 | Tìm kiếm và xem sách | MUST | BR-CAT-05/11, BR-SRC-01…07, BR-REV-04/08/09 | FR-CAT-01…05, FR-CAT-08, FR-REV-03 | AC-SRC-01/02/03/04, AC-CAT-04, AC-REV-03, AC-REV-07 | authors, book_authors, books, reviews | 6 (Catalog) | — | — | P6-03 |
| UC08 | Tra cứu vận đơn | MUST | BR-SHP-12, INV-A-04 | FR-SHP-07 | AC-SHP-04 | shipments, tracking_events | 1 (Shipping) | — | — | P6-06 |
| UC09 | Quản lý giỏ hàng | MUST | BR-CART-01…05 | FR-CART-01, FR-CART-02 | AC-CART-01, AC-CART-02 | cart_items, carts | 5 (Catalog, Order) | S1 | — | P6-04 |
| UC10 | Đặt hàng | MUST | BR-CHK-01…10, BR-PRC-01…03, BR-ORD-01…03, BR-INV-06…08/17, BR-VOU-03…09, BR-SHP-01, BR-OBX-01…08, REC-01 | FR-ORD-01…04, FR-INV-03, FR-VOU-03, FR-SHP-01, FR-SHP-02 | AC-CHK-01…06, AC-INV-01/07/08/09, AC-VOU-01, AC-SHP-05, AC-OBX-01/03 | carts, idempotency_keys, inventory_logs, order_items, orders, outbox_events, stock_reservation_items, stock_reservations, voucher_redemptions, vouchers | 12 (Auth, Catalog, Notification, Order, Payment, Shipping) | S1, S2, S3, S4, S9, A2, A3, A4, A5 | SEQ-02, SEQ-03 | P6-04 |
| UC11 | Áp dụng mã giảm giá | MUST | BR-VOU-03…08, 14, 17 | FR-VOU-02 | AC-VOU-04, AC-VOU-08, AC-SHP-05 | voucher_redemptions, vouchers | 3 (Auth, Order) | S9 | SEQ-02 | P6-04 |
| UC12 | Thanh toán đơn hàng qua VNPay | MUST | BR-PAY-01…15, BR-RCN-01/05, BR-CHK-07/09, BR-REF-02 | FR-PAY-01…04, FR-ORD-03 | AC-PAY-01…09, AC-PAY-13…15, AC-CHK-04, AC-OPS-01 | orders, outbox_events, payment_attempts, payment_attempt_requests, payment_logs | 9 (Notification, Order, Payment, Shipping) | S4, A3, A5, A6, X1, X2 | SEQ-03, SEQ-04 | P6-05 |
| UC13 | Theo dõi đơn hàng | MUST | BR-ORD-03/06, BR-CHK-08, BR-PAY-11, INV-A-01 | FR-ORD-05, FR-ORD-08, FR-SHP-07 | AC-ORD-01, AC-ORD-02, AC-PAY-12 | cod_records, order_status_history, orders | 4 (Order, Payment, Shipping) | — | — | P6-04 |
| UC14 | Hủy đơn hàng | MUST | BR-CAN-01…04, BR-VOU-11, BR-REF-02, BR-OBX-02 | FR-ORD-06, FR-INV-03, FR-VOU-03 | AC-CAN-01/02/03, AC-VOU-02/05/07, AC-OBX-02 | inventory_logs, order_refund_requests, order_status_history, orders, outbox_events, payment_attempts, refunds, stock_reservation_items, stock_reservations, voucher_redemptions, vouchers | 6 (Catalog, Notification, Order, Payment, Shipping) | A2, A3, A4, A5 | SEQ-05 | P6-04 |
| UC15 | Đánh giá sách đã mua | MUST | BR-REV-01…13 | FR-REV-01, FR-REV-02 | AC-REV-01/02/04/05/06/07 | books, review_moderations, reviews | 4 (Catalog, Order) | S6 | — | P6-07 |
| UC16 | Mua lại đơn hàng | COULD | BR-ORD-07 | FR-ORD-10 | AC-ORD-04 | cart_items, order_items, orders | 2 (Catalog, Order) | S1 | — | P6-08 |
| UC17 | Quản lý danh mục sách | MUST | BR-CAT-01…15 | FR-CAT-06, FR-CAT-07, FR-CAT-08 | AC-CAT-01/02/03, AC-SRC-03 | authors, book_authors, books, categories, publishers | 7 (Catalog) | — | — | P6-03 |
| UC18 | Nhập kho | MUST | BR-INV-01…03, 13 | FR-INV-01, FR-INV-05 | AC-INV-10 | books, inventory_logs | 1 (Catalog) | — | — | P6-03 |
| UC19 | Điều chỉnh và kiểm kê tồn kho | MUST | BR-INV-01/02/04/05/13/15 | FR-INV-02, FR-INV-05, FR-INV-06 | AC-INV-05, AC-INV-11 | books, inventory_logs | 4 (Catalog) | — | — | P6-03 |
| UC20 | Kiểm duyệt đánh giá | MUST | BR-REV-07/08, BR-ADM-01/02 | FR-REV-04 | AC-REV-03 | books, review_moderations, reviews | 3 (Catalog) | — | — | P6-07 |
| UC21 | Xử lý đơn hàng | MUST | BR-ORD-03/04/05, BR-CAN-01…04, BR-ADM-01/02 | FR-ORD-07, FR-ORD-08, FR-ADM-01 | AC-ORD-03, AC-CAN-03, AC-ADM-01 | inventory_logs, order_status_history, orders, stock_reservation_items, stock_reservations, voucher_redemptions, vouchers | 8 (Catalog, Order, Payment, Shipping) | A2 | SEQ-05, SEQ-06 | P6-04 |
| UC22 | Cập nhật vận chuyển | MUST | BR-SHP-03…08/11/13, BR-INV-09/16, BR-COD-02 | FR-SHP-03/04/05, FR-INV-03, FR-PAY-06 | AC-SHP-01/02/03/06, AC-INV-03/06 | cod_records, inventory_logs, outbox_events, shipments, stock_reservation_items, stock_reservations, tracking_events | 9 (Catalog, Notification, Order, Payment, Shipping) | S7, S8, A2, A4, A5 | SEQ-06, SEQ-07 | P6-06 |
| UC23 | Nhận và kiểm tra hàng hoàn | MUST | BR-SHP-09, BR-INV-11/12, BR-REF-02/04, BR-VOU-12, BR-COD-04 | FR-INV-04, FR-SHP-06 | AC-INV-04, AC-VOU-03 | inventory_logs, order_items, order_refund_requests, outbox_events, payment_attempts, refunds, shipments, voucher_redemptions, vouchers | 6 (Catalog, Order, Payment, Shipping) | A2, A3, A4 | SEQ-07 | P6-06 |
| UC24 | Đối soát giao dịch VNPay | MUST | BR-RCN-01…09, BR-PAY-08 | FR-PAY-05, FR-PAY-08, FR-ADM-01 | AC-RCN-01/05/07, AC-PAY-07/08/14, AC-ADM-01 | orders, payment_attempts, payment_logs | 5 (Order, Payment) | A6 | SEQ-04 | P6-05 |
| UC25 | Đối soát tiền COD | MUST | BR-COD-01…06 | FR-PAY-06, FR-PAY-08 | AC-COD-01, AC-COD-02 | cod_records | 2 (Payment) | — | SEQ-06 | P6-06 |
| UC26 | Xử lý hoàn tiền | MUST | BR-REF-01…08, BR-PAY-11/12 | FR-PAY-07, FR-PAY-08 | AC-REF-01/02, AC-PAY-05, AC-PAY-10 | order_refund_requests, payment_attempts, refunds | 4 (Notification, Order, Payment) | A5, A6 | SEQ-05, SEQ-07 | P6-06 |
| UC27 | Quản lý voucher | MUST | BR-VOU-01/02/10/15, BR-ADM-01 | FR-VOU-01 | AC-VOU-06 | voucher_redemptions, vouchers | 3 (Order) | — | — | P6-04 |
| UC28 | Xem dashboard kinh doanh | SHOULD | BR-RPT-01…07, BR-INV-15 | FR-RPT-01, FR-INV-06 | AC-RPT-01, AC-RPT-02, AC-INV-11 | books, cod_records, orders, payment_attempts, refunds | 3 (Catalog, Order, Payment) | — | — | P6-09 |
| UC29 | Theo dõi và gửi lại thư lỗi | SHOULD | BR-NTF-07/14/15 | FR-NTF-08 | AC-NTF-06 | notifications | 2 (Notification) | X4 | — | P6-02 |
| UC30 | Hủy đơn quá hạn thanh toán | MUST | BR-PAY-03/13/15, BR-RCN-06, BR-VOU-11, INV-S-09, REC-09/16 | FR-ORD-09, FR-PAY-05, FR-VOU-03, FR-INV-03 | AC-RCN-02/03/04/06, AC-VOU-02, AC-PAY-11 | inventory_logs, order_refund_requests, payment_attempts, payment_logs, refunds, stock_reservation_items, stock_reservations, voucher_redemptions, vouchers | 4 (Catalog, Order, Payment) | S5, A2, A4, A6 | SEQ-04 | P6-05 |
| UC31 | Xác minh kết quả thanh toán với VNPay | MUST | BR-RCN-01…09 | FR-PAY-05 | AC-RCN-01, AC-RCN-05, AC-PAY-08 | payment_attempts, payment_logs | 2 (Payment) | X3 | SEQ-04 | P6-05 |

Các AC bổ sung của D-50/D-51: UC10/UC14 → AC-COD-03 (cod_records), UC12/UC14 → AC-NTF-09 (notifications, outbox_events).

## 6. Kết quả kiểm tra chéo (baseline)

Kiểm bằng script đọc trực tiếp tài liệu và mô hình (`gate_xcheck.py`, `trace.py`, `ucs_build.py`, `erd/doc.py`, `erd/null_audit.py`, `erd/check_cases.py`, `arch/doc.py`, `arch/build.py`), sau đó đọc lại nội dung các điểm giao nhau. Kết quả **sau** khi sửa mục 4:

| # | Nhóm kiểm tra | Cách kiểm | Kết quả |
|---|---|---|---|
| V-01 | Quyền sở hữu dữ liệu | Mỗi bảng thuộc đúng một database; 30 tham chiếu logic liên database đều có cơ chế nhất quán (ERD mục 6); không service nào truy cập database khác | Đạt |
| V-02 | Trạng thái nghiệp vụ | Tập trạng thái trong bảng chuyển trạng thái BR mục 6 so với CHECK của ERD, 12 thực thể | 12/12 khớp (bảng dưới) |
| V-03 | Định tuyến API | Mọi endpoint công khai/khách hàng/Admin/callback khớp đúng một tuyến Gateway của đúng service; mọi `/internal/*` bị chặn | 82 endpoint định tuyến đúng; 23 endpoint nội bộ bị chặn; 0 lỗi |
| V-04 | Mã lỗi | Mã lỗi (`4xx/5xx CODE`) trong đặc tả Use Case và BR phải có trong đặc tả API | 0 thiếu. Mã chỉ có trong mô tả lỗi baseline (REPRO): `BOOK_INACTIVE`, `CHECKOUT_CHANGED`, `CHECKOUT_IN_PROGRESS`, `ORDER_IN_PROGRESS` |
| V-05 | Sơ đồ tuần tự ↔ API | 41 đường dẫn trong 7 sơ đồ phải là endpoint có thật; lời gọi nội bộ phải có trong ma trận giao tiếp | 0 lỗi |
| V-06 | Use Case ↔ dữ liệu ↔ API | 31/31 Use Case có trong ma trận UC → bảng; 34/34 bảng được ít nhất một Use Case dùng; mọi Use Case có endpoint hoặc worker | Đạt |
| V-07 | Xác thực, phân quyền | 27 endpoint khách hàng có cột `user_id` ở đúng database; 39 endpoint Admin dưới `/api/v1/admin/`; nội bộ dùng token + danh sách bên gọi | Đạt |
| V-08 | Idempotency, đồng thời | 22/22 endpoint ghi nội bộ khai báo khóa idempotency; 6/6 luồng outbox có khóa chống trùng; ghi của khách/Admin chống trùng bằng trạng thái, UNIQUE hoặc `Idempotency-Key` (đặt hàng, thanh toán) | Đạt |
| V-09 | Ranh giới transaction cục bộ | ARCH §6.1: mỗi transaction gói trong một database; TX2/TX-F loại trừ; không gọi mạng khi giữ khóa | Đạt (đọc nội dung) |
| V-10 | Retry, timeout, bù trừ, khởi động lại | 9/9 luồng đồng bộ có timeout, retry, xử lý lỗi; ngân sách 22,6 s; ARCH §6.3 (8 tình huống commit rồi mất phản hồi), §6.4 (worker theo trạng thái đã lưu) | Đạt |
| V-11 | Tiêu chí nghiệm thu | 104 AC, mọi AC được ma trận BR mục 14 truy vết; mọi AC dẫn quy tắc có thật; mọi FR MUST có AC | Đạt |
| V-12 | Ràng buộc dữ liệu | 123 CHECK (113 tên) kiểm bằng bộ đánh giá ba trị: 0 CHECK có thể ra UNKNOWN; 42/42 ca chấp nhận/từ chối đúng | Đạt (SQLite khi duyệt gate; P6-00 kiểm lại trên PostgreSQL 16.16: 123 CHECK và 27 FK khớp từng tên với ERD — `P6_00_VERIFICATION_REPORT.md`) |
| V-13 | REPRO-01…12 | Mỗi lỗi baseline có quy tắc sửa, AC và giai đoạn Phase 06 (mục 8) | 12/12 |
| V-14 | Văn bản cũ, dữ liệu nhạy cảm | Tìm số liệu cũ (33 bảng, 98 AC, `open_refunds`, S1–S8…) và chuỗi nhạy cảm (mật khẩu, secret, email cá nhân) trong mọi tài liệu | 0 |
| V-15 | Sơ đồ | Bố cục tự kiểm (chồng chữ, cạnh cắt hộp, chú giải đè, đường giao nhau), XML draw.io parse được, PDF đủ trang | ERD, kiến trúc: 0 lỗi. UC-00: 2 điểm hai đường giao nhau, không chồng chữ/cắt hộp (mục 9) |

| Thực thể | Trạng thái trong BR | Giá trị trong CHECK | So sánh |
|---|---|---|---|
| orders | 10 | 10 | khớp |
| payment_attempts | 7 | 7 | khớp |
| cod_records | 4 | 4 | khớp |
| refunds | 2 | 2 | khớp |
| stock_reservations | 3 | 3 | khớp |
| shipments | 9 | 9 | khớp |
| notifications | 5 | 5 | khớp |
| voucher_redemptions | 3 | 3 | khớp |
| reviews | 3 | 3 | khớp |
| orders.payment_status | 5 | 5 | khớp |
| outbox_events.status | 3 | 3 | khớp |
| order_refund_requests.status | 2 | 2 | khớp |

**Số đếm thực tế sau khi sửa:**

| Hạng mục | Số lượng |
|---|---|
| Use Case | 31 (27 MUST, 3 SHOULD, 1 COULD) |
| Quy tắc BR / nhóm | 202 / 21 |
| FR / NFR | 61 / 18 |
| Bất biến INV / phục hồi REC | 46 / 16 |
| Tiêu chí nghiệm thu AC | 104 |
| Quyết định D-xx | 46 |
| Lỗi baseline REPRO | 12 |
| Bảng (theo database) | 34 — auth_db 6, catalog_db 10, notification_db 1, order_db 10, payment_db 5, shipping_db 2 |
| Khóa ngoại vật lý trong database (một cột + kép) / tham chiếu logic liên database | 27 (26 + 1) / 30 |
| CHECK (tổng / tên khác nhau) | 123 / 113 |
| Endpoint (theo phạm vi) | 105 — PUBLIC 15, CUSTOMER 27, INTERNAL 23, ADMIN 39, CALLBACK 1 |
| Luồng giao tiếp | 19 — đồng bộ 9, outbox 6, ngoài 4 |
| Sơ đồ tuần tự | 7 |
| Số dòng tài liệu | BR 1508, UCS 923, ERD 1526, ARCH 605, API 233 |

## 7. Danh sách MUST / SHOULD / COULD / OUT OF SCOPE

Nguồn: mức ưu tiên Architect đã duyệt (`BUSINESS_RULES.md` mục 3, 15.1; O-10, O-12). Không có mục nào thay đổi mức trong gate.

| Mức | Use Case | FR | Ghi chú |
|---|---|---|---|
| **MUST** | UC01, UC02, UC03, UC04, UC06, UC07, UC08, UC09, UC10, UC11, UC12, UC13, UC14, UC15, UC17, UC18, UC19, UC20, UC21, UC22, UC23, UC24, UC25, UC26, UC27, UC30, UC31 | 51 FR | Gồm Gmail SMTP thật và VNPay Sandbox thật khi nghiệm thu; gửi lại thư xác minh; nhập kho có chứng từ |
| **SHOULD** | UC05, UC28, UC29 | 9 FR | Dashboard quản trị, cảnh báo tồn thấp, sách mới/nổi bật/bán chạy, tìm mở rộng, sách nhiều tác giả, đổi mật khẩu, chỉ số nghiệp vụ Grafana, gửi lại thư lỗi, giao diện responsive |
| **COULD** | UC16 | 1 FR | Mua lại đơn cũ; hình thức bìa/ngôn ngữ/kích thước |
| **OUT OF SCOPE** | — | — | Hoàn tiền qua API VNPay; wishlist, hỏi đáp, điểm thưởng, flash sale, mã freeship; và toàn bộ cột "Ngoài phạm vi" ở mục 2 |

<details><summary>Danh sách FR theo mức</summary>

**MUST:** FR-AUTH-01 Đăng ký tài khoản khách hàng; FR-AUTH-02 Xác minh email qua liên kết; FR-AUTH-03 Gửi lại email xác minh; FR-AUTH-04 Đăng nhập, đăng xuất, duy trì phiên; FR-AUTH-05 Quên và đặt lại mật khẩu; FR-AUTH-07 Xem, sửa hồ sơ; FR-AUTH-08 Sổ địa chỉ 2 cấp, một địa chỉ mặc định; FR-CAT-01 Xem danh sách, chi tiết sách; FR-CAT-02 Tìm cơ bản theo tên, tác giả, ISBN; FR-CAT-04 Lọc theo thể loại, NXB, khoảng giá, còn hàng; sắp xếp; FR-CAT-06 Admin thêm, sửa, ngừng/mở bán sách; nhiều ấn bản cùng tên; FR-CAT-07 Admin quản lý thể loại, NXB (thêm, sửa, xóa khi chưa dùng); FR-INV-01 Nhập kho có số chứng từ; FR-INV-02 Điều chỉnh tồn có lý do; kiểm kê; FR-INV-03 Giữ, trả, tiêu thụ giữ kho theo đơn; FR-INV-04 Nhận và kiểm tra hàng hoàn, nhập lại phần bán được; FR-INV-05 Sổ biến động tồn kho; FR-REV-01 Khách đã nhận hàng viết đánh giá 1–5 sao kèm nhận xét; FR-REV-02 Sửa, xóa đánh giá của mình; FR-REV-03 Xem đánh giá, điểm trung bình, số lượt; FR-REV-04 Admin ẩn/hiện đánh giá vi phạm; FR-CART-01 Thêm, sửa số lượng, xóa, xem giỏ; FR-CART-02 Hiển thị dòng không mua được (ngừng bán, hết hàng, vượt tồn); FR-VOU-01 Admin tạo, sửa, tắt voucher; FR-VOU-02 Khách áp mã, xem trước mức giảm; FR-VOU-03 Giữ, dùng, trả lượt voucher theo vòng đời đơn; FR-ORD-01 Checkout có xác nhận lại giá, phí, voucher; FR-ORD-02 Đặt hàng COD; FR-ORD-03 Đặt hàng VNPay; FR-ORD-04 Chống đặt trùng; FR-ORD-05 Xem lịch sử, chi tiết đơn, dòng thời gian trạng thái; FR-ORD-06 Khách hủy đơn; FR-ORD-07 Admin đóng gói, hủy đơn có lý do; FR-ORD-08 Lịch sử trạng thái đơn (ai, khi nào, lý do); FR-ORD-09 Tự hủy đơn quá hạn thanh toán; FR-PAY-01 Tạo lần thanh toán VNPay; FR-PAY-02 Thanh toán lại trong hạn; FR-PAY-03 Nhận IPN; FR-PAY-04 Trang kết quả từ Return URL, chỉ hiển thị; FR-PAY-05 Truy vấn `querydr` và đối soát giao dịch chưa rõ; FR-PAY-06 COD: thu khi giao, đối soát về nhà sách; FR-PAY-07 Hoàn tiền thủ công mô phỏng; FR-PAY-08 Admin tra cứu giao dịch; FR-SHP-01 Tính phí theo vùng, miễn phí từ ngưỡng; FR-SHP-02 Tạo vận đơn khi đơn được xác nhận; FR-SHP-03 Bàn giao cho đơn vị vận chuyển; FR-SHP-04 Cập nhật hành trình; FR-SHP-05 Giao thất bại, giao lại (tối đa 3 lần); FR-SHP-06 Chuyển hoàn và nhận hàng hoàn; FR-SHP-07 Khách theo dõi vận đơn; tra mã công khai không lộ dữ liệu cá nhân; FR-ADM-01 Hàng đợi việc: đơn cần đóng gói, giao dịch chưa rõ, hoàn tiền chờ xử lý, COD cần đối soát, hàng hoàn cần kiểm

**SHOULD:** FR-AUTH-06 Đổi mật khẩu khi đã đăng nhập; FR-CAT-03 Tìm theo tên NXB; tìm không dấu; FR-CAT-05 Khu vực sách mới, nổi bật, bán chạy (đơn đã giao); FR-CAT-08 Sách nhiều tác giả, người dịch; FR-INV-06 Cảnh báo sách sắp hết hàng; FR-NTF-08 Admin theo dõi thư lỗi, yêu cầu gửi lại; FR-RPT-01 Dashboard: doanh thu, tổng tiền đã thu, tiền thu ròng, COD đã/chưa đối soát, hoàn tiền đang chờ/đã hoàn, đơn hàng, tồn kho; FR-OPS-01 Chỉ số nghiệp vụ trên Grafana; FR-UX-01 Giao diện responsive, chuyên nghiệp, thông báo lỗi tiếng Việt rõ ràng

**COULD:** FR-ORD-10 Mua lại đơn cũ

</details>

## 8. Lỗi baseline REPRO-01…12: thiết kế sửa và giai đoạn kiểm

| Mã | Hiện trạng baseline | Kỳ vọng sau sửa | Quy tắc | Phase 06 |
|---|---|---|---|---|
| REPRO-01 | Giá tăng 100.000 → 180.000 giữa lúc xem và đặt; đơn tạo với 180.000 | `409 CHECKOUT_CHANGED` kèm giá mới; không tạo đơn; tồn kho trả lại | BR-PRC-02 | P6-04 |
| REPRO-02 | Sách ngừng bán bị ẩn khỏi giỏ; checkout `409 BOOK_INACTIVE` | Giỏ hiển thị dòng `INACTIVE`; checkout bị chặn với danh sách dòng cần xử lý; sau khi xóa dòng, đặt được | BR-CART-03 | P6-04 |
| REPRO-03 | Hai checkout đồng thời khác khóa tạo 2 đơn (6/6 lần) | Đúng 1 đơn; yêu cầu còn lại `409 CHECKOUT_IN_PROGRESS`; tồn trừ một lần | BR-CHK-03 | P6-04 |
| REPRO-04 | Hai yêu cầu cùng khóa `FAILED` tạo 2 đơn (4/6 lần) | Đúng 1 yêu cầu chạy; 20/20 lần không tạo đơn thứ hai | BR-CHK-04 | P6-04 |
| REPRO-05 | Xác nhận COD trước giao rồi hủy → `CANCELLED/PAID` | Không xác nhận được trước giao; hủy → COD `CANCELLED`, `payment_status` `VOID` | BR-COD-05 | P6-06 |
| REPRO-06 | Hủy rồi IPN thành công → `RspCode 02`, tiền không ghi nhận | IPN `00`; lần thử `PAID` → `REFUND_PENDING`; hoàn tiền `LATE_PAYMENT`; đơn giữ `CANCELLED`; thư hoàn tiền | BR-PAY-13 | P6-05 |
| REPRO-07 | Đơn VNPay đã trả bị hoàn → `CANCELLED/PAID`, cộng kho ngay | Đơn `RETURNED` sau khi Admin kiểm hàng; hoàn toàn bộ; tồn chỉ tăng phần bán được | BR-SHP-09, BR-INV-11 | P6-06 |
| REPRO-08 | Shipping ngừng khi IPN → đơn `CONFIRMED/PAID` không có vận đơn vĩnh viễn | IPN `00`; vận đơn tự được tạo sau khi Shipping hồi phục | BR-PAY-07, REC-04 | P6-01 (outbox) → P6-05/06 |
| REPRO-09 | Tồn: `[10, 8, 6, 11, 61]` | Tồn: `[10, 8, 8, 8, 10]` | BR-INV-07, BR-INV-08 | P6-03 |
| REPRO-10 | Tra mã vận đơn công khai trả tên, SĐT, địa chỉ, mã khách, mã đơn | Chỉ mã vận đơn, trạng thái, dòng thời gian, tỉnh/thành, ngày giao dự kiến; không có tên người nhận | BR-SHP-12 | P6-06 |
| REPRO-11 | Order chết sau giữ kho: tồn 10 → 7, không có đơn, gửi lại `409 ORDER_IN_PROGRESS` mãi | Sau khi Order khởi động lại, ở lần quét phục hồi đầu tiên (mục tiêu ≤ 3 phút): tồn về 10, đơn `FAILED` (ẩn); gửi lại cùng khóa → `201` với **mã đơn mới**; lệnh giữ đến muộn của mã cũ bị từ chối | REC-01, BR-CHK-04, BR-INV-17 | P6-04 |
| REPRO-12 | Đơn VNPay chưa trả giữ kho vô thời hạn; không có liên kết ở chi tiết đơn; domain `sandbox.vnpaytest.vn` | Chi tiết đơn có nút "Thanh toán" (tạo/lấy lần thử); URL PAY theo allowlist của BR-PAY-04; quá 30 + 5 phút → `CANCELLED`, tồn trả lại. Giỏ vẫn được xóa khi tạo đơn (D-09) | BR-PAY-02/04, BR-RCN-06 | P6-05 |

## 9. Ba sơ đồ chính thức và bộ sơ đồ chi tiết

Ba sơ đồ **chính thức** dùng để trình bày trước giảng viên:

| Sơ đồ | Tệp | Nội dung |
|---|---|---|
| **UC-00** Tổng quan Use Case | [`diagrams/usecase/UC-00_TongQuan.png`](diagrams/usecase/UC-00_TongQuan.png) | 31 Use Case, 6 tác nhân, quan hệ include/extend |
| **ERD-00** Tổng quan dữ liệu | [Nguồn draw.io](diagrams/erd/BookStore3P_ERD.drawio) | 6 vùng sở hữu, 35 bảng nghiệp vụ và 2 bảng lưu trữ. Bản xuất ERD-00/04 cần cập nhật sau D-54. |
| **ARCH-01** Tổng quan kiến trúc | [`diagrams/architecture/ARCH-01_TongQuan.png`](diagrams/architecture/ARCH-01_TongQuan.png) | Gateway, 6 service, 6 database, giám sát, ngrok, VNPay, Gmail |

![UC-00](diagrams/usecase/UC-00_TongQuan.png)

![ERD-00](diagrams/erd/ERD-00_TongQuan.png)

![ARCH-01](diagrams/architecture/ARCH-01_TongQuan.png)

| Bộ | draw.io | PNG (nhúng dữ liệu draw.io, mở lại sửa được) | PDF | Thay đổi trong gate |
|---|---|---|---|---|
| Use Case | `BookStore3P_UseCase.drawio` — 7 trang | UC-00 … UC-06 | A3, 7 trang | Không (Use Case và quan hệ không đổi) |
| ERD | `BookStore3P_ERD.drawio` — 7 trang | ERD-00 … ERD-06 | A3, 7 trang | ERD-00, ERD-03 (`order_refund_requests`, cột outbox), ERD-04 (`cod_records.user_id`), outbox ở ERD-01/03/04 |
| Kiến trúc | `BookStore3P_Architecture.drawio` — 10 trang | ARCH-01 … ARCH-03, SEQ-01 … SEQ-07 | A3, 10 trang | ARCH-02 (S9), SEQ-01 … SEQ-05, SEQ-07 |

**Kiểm sơ đồ:** bố cục tự kiểm ERD và kiến trúc 0 lỗi. UC-00 còn **2 điểm hai đường giao nhau** (Khách vãng lai → UC08 × Khách hàng → UC07; Khách hàng → UC05 × «extend» UC11 → UC10), không có chữ chồng hay đường cắt qua hộp; nguyên nhân do cấu trúc (hai tác nhân cùng dùng UC07/UC08; UC05 dùng chung cho Khách hàng và Admin đặt ở giữa), giữ nguyên như bản đã nghiệm thu ở Phase 03; XML draw.io parse được (ElementTree); PDF dựng lại từ cùng hình học và kiểm bằng pdf.js đủ trang; trang SEQ-02 mở được trong trình xem draw.io chính thức (`app.diagrams.net`, chế độ lightbox) với khung `break`/`alt`/toán hạng `else`. Sơ đồ tuần tự dùng ký hiệu UML 2: `break` (thoát sớm trước khi ghi dữ liệu), `alt` với guard và đường phân cách toán hạng nét đứt, `opt` (điểm mở rộng UC31).

## 10. Đối chiếu phiếu chấm

### 10.1. Chín tiêu chí

| Tiêu chí (điểm) | Bằng chứng thiết kế | Cần ở Phase 06 | Đánh giá ở cấp thiết kế |
|---|---|---|---|
| TC1 Phân tích và thiết kế (1.5) | BR, 31 Use Case + đặc tả, ERD 35 bảng nghiệp vụ + từ điển + ràng buộc, kiến trúc, 7 sơ đồ tuần tự, API, gate này | Cập nhật README/báo cáo theo thiết kế | Đáp ứng ở thiết kế |
| TC2 Kiến trúc Microservices (1.5) | 6 service theo năng lực, database-per-service, Gateway, Saga điều phối, outbox lease, phân tích coupling/autonomy (ARCH §3) | Mã đúng ranh giới; thêm Notification | Đáp ứng |
| TC3 Chức năng và nghiệp vụ (1.5) | 111 AC mục tiêu, luồng ngoại lệ, REPRO-01…12 | Triển khai, chạy AC | Đối chiếu báo cáo kiểm chứng từng phase |
| TC4 Giao tiếp và tích hợp (1.0) | 19 luồng có timeout/retry/idempotency/xử lý lỗi và hợp đồng tích hợp | [Ma trận V00–V11 và Gmail](P6_05_FINAL_ACCEPTANCE_REPORT.md) | PAY, IPN, Return và một luồng Gmail qua HTTPS **PASS thực tế**. QueryDR **BLOCKED** |
| TC5 Dữ liệu và bảo mật (1.0) | CHECK hai trị, JWT + refresh xoay vòng, RBAC, kiểm chủ sở hữu từng service, token nội bộ, token trong fragment, PII | Triển khai, test phân quyền (AC-PAY-12, AC-ORD-02) | Đáp ứng |
| TC6 Đóng gói và triển khai (1.0) | Compose 6 service + hạ tầng, profile, healthcheck, thứ tự khởi động, kế hoạch migration an toàn | Container Notification, Alembic, profile `public` | Thiết kế đủ |
| TC7 Giám sát (1.0) | Chỉ số kỹ thuật + nghiệp vụ (đơn treo, outbox tồn đọng, UNCERTAIN, thư lỗi, hoàn tiền chờ, COD chưa đối soát), log có `request_id` | Metric, dashboard | Thiết kế đủ |
| TC8 Kiểm thử và chất lượng mã (0.5) | AC đo được, ca kiểm CHECK, kiểm thử hồi quy theo giai đoạn (IMPLEMENTATION_PLAN) | Bộ test tự động mới | Chưa đánh giá được |
| TC9 Báo cáo, demo, hỏi đáp (1.0) | Câu hỏi phản biện ở BR, ERD, kiến trúc; ba sơ đồ chính thức; gate này | Slide, kịch bản demo | Chuẩn bị tốt; chưa đánh giá |

### 10.2. Bảy mức trần điểm

| Điều kiện bị giới hạn | Trần | Thiết kế tránh bằng | Trạng thái |
|---|---|---|---|
| Không có sản phẩm chạy/demo được | 4.0 | Baseline đang chạy được (theo `TESTING.md`: 14/14 test qua ở `dc88e72`; gate này **không** chạy lại). Phase 06 giữ hệ thống chạy được sau **mỗi** giai đoạn (tiêu chí thoát gồm `docker compose up` + smoke test) | Baseline: có ghi nhận; Phase 06: chưa |
| Chỉ là monolith | 6.5 | 6 service, 6 database, 19 luồng giao tiếp thật (HTTP + outbox) | Thiết kế đáp ứng |
| Chưa làm chức năng nghiệp vụ chính | 7.0 | Mọi MUST có Use Case, AC, giai đoạn Phase 06 (P6-02 … P6-06) | Chưa triển khai |
| Không có Docker/Compose | 7.5 | Compose baseline + Notification + profile | Baseline có; thiết kế đáp ứng |
| Không có Prometheus + Grafana | 8.0 | Baseline có Prometheus, nginx-exporter, Grafana; thêm chỉ số nghiệp vụ (P6-09) | Baseline có; nghiệp vụ chưa |
| Không có sơ đồ kiến trúc hoặc tài liệu phân tích (Use Case, Database) | 8.0 | UC-00, ERD-00, ARCH-01 + bộ chi tiết + 5 tài liệu đặc tả | Đáp ứng |
| Không truy cập được từ Internet (ngrok hoặc tương đương) | 8.5 | ngrok profile `public`, `PUBLIC_BASE_URL`, IPN qua URL công khai | **NOT VERIFIED** (P6-10) |

**Seminar (O-05):** VNPay Sandbox với Python/FastAPI (human operator xác nhận; tham khảo `FogzxJE/vnpay-sandbox-python`). Credentials do operator giữ cục bộ; hiệu lực credentials và cấu hình provider **NOT VERIFIED**. Không ảnh hưởng thứ tự P6-00 … P6-04.

## 11. Rủi ro còn lại và mục NOT VERIFIED

### 11.1. Rủi ro còn lại (chấp nhận có kiểm soát)

| # | Rủi ro | Ảnh hưởng | Kiểm soát |
|---|---|---|---|
| RR-01 | Checkout phụ thuộc Auth (S9) | Auth ngừng → không đặt hàng được (`503`), không giữ gì | Chấp nhận: không đặt hàng khi không kiểm được tài khoản/địa chỉ (R-10) |
| RR-02 | Gửi trùng khi lease hết hạn giữa lúc gửi | Bên nhận nhận hai lần | Timeout 3–5 s ≪ lease 30 s; mọi bên nhận idempotent (R-11, AC-OBX-03) |
| RR-03 | Thư chứa token cũ vẫn có thể được gửi nếu lệnh hủy đến muộn | Khách nhận hai thư | Token cũ đã vô hiệu ở Auth; nêu rõ giới hạn (R-12, BR-NTF-15) |
| RR-04 | Bảng outbox không xóa sự kiện | Lớn dần theo thời gian | Chỉ mục một phần `WHERE status = 'PENDING'`; nội dung nhạy cảm đã xóa; lưu trữ/dọn bảng ngoài phạm vi đồ án |
| RR-05 | Một PostgreSQL instance | Điểm lỗi chung | Chấp nhận ở quy mô đồ án (AD-08, R-04) |
| RR-06 | Token nội bộ và khóa JWT HS256 dùng chung (baseline) | Lộ một service ảnh hưởng service khác | Mạng nội bộ không mở ra host; token theo cặp gọi và RS256 là SHOULD (R-05, R-06) |
| RR-07 | URL ngrok miễn phí đổi mỗi lần chạy | IPN gửi tới URL cũ | Cập nhật `PUBLIC_BASE_URL`/IPN URL trước demo (R-03) |
| RR-08 | Worker dựa trên đồng hồ máy chủ | Hết hạn lệch vài giây | Đồng bộ giờ hệ điều hành (R-08) |
| RR-09 | Thiết kế chưa chạy | Lỗi phát hiện muộn | Phase 06 chia giai đoạn nhỏ, mỗi giai đoạn có test hồi quy (R-09) |

### 11.2. Bằng chứng tích hợp và hạng mục còn mở

| Mục | Trạng thái bằng chứng | Kiểm ở |
|---|---|---|
| VNPay Sandbox PAY, IPN, Return, hủy | **PASS thực tế** trên merchant mới, V00–V03 | P6-05 |
| Chữ ký và phản hồi QueryDR (O-06, AC-RCN-05) | **BLOCKED**. API 502, phản hồi unsigned 99, nguyên nhân chưa xác định | V05/V06/V11, P6-10 |
| Phạm vi duy nhất của `vnp_TransactionNo` (E-28) | Hai giao dịch khác số. Phạm vi provider **NOT VERIFIED** | V10, P6-10 |
| Gmail SMTP | **PASS thực tế** cho xác thực qua HTTPS và xác nhận thanh toán của một khách hàng | P6-05. Thiết bị và ca còn lại theo P6-10 |
| ngrok và IPN HTTPS | **PASS thực tế** cho truy cập công khai và IPN. Kiểm vận hành đầy đủ tại P6-10 | P6-05, P6-10 |
| DDL trên PostgreSQL 16 | **PASS tự động** trên database mới theo các test schema và migration | P6-00, P6-05 |
| Migration trên dữ liệu baseline, khôi phục | Bước mở rộng đã diễn tập. **AC-MIG-01 NOT PASSED**, hai COD PAID thiếu bằng chứng Shipping | P6-10 |
| Ngân sách thời gian 22,6 s và lease 30 s | Số liệu thiết kế, chưa đo | P6-04, P6-10 |
| Giảng viên duyệt phạm vi | **Chưa có xác nhận** | — |
| Công nghệ seminar (O-05) | Đã xác nhận: VNPay Sandbox, Python/FastAPI; credentials NOT VERIFIED | — |

## 12. Điều kiện bắt đầu triển khai (Phase 06)

| # | Điều kiện | Trạng thái |
|---|---|---|
| EC-01 | Software Architect xác nhận gate này | **Đạt** (01/12/2026) |
| EC-02 | Chủ dự án quyết định commit bộ tài liệu thiết kế | **Đạt**: chủ dự án đồng ý một commit cục bộ mốc thiết kế; **chưa push** |
| EC-03 | Sao lưu volume PostgreSQL hiện tại và kiểm tra khôi phục **trước** bất kỳ migration nào; không xóa volume | Làm ở P6-00 |
| EC-04 | Credentials thật (VNPay Sandbox, Gmail App Password, ngrok) chỉ đưa vào `.env` (không commit), do chủ dự án cung cấp ngoài kênh này | Trước P6-05 / G-01 |
| EC-05 | Triển khai theo thứ tự `IMPLEMENTATION_PLAN.md`; MUST trước SHOULD, COULD; mỗi giai đoạn chỉ bắt đầu khi giai đoạn phụ thuộc đã đạt tiêu chí thoát | Áp dụng suốt Phase 06 |
| EC-06 | Mọi thay đổi thiết kế phát sinh khi triển khai phải sửa tài liệu thiết kế trước (BR → UC → ERD → kiến trúc → API), không sửa ngược | Áp dụng suốt Phase 06 |

## 13. Kết luận

**PASS ở cấp thiết kế.** Sáu blocker của Architect đã được giải quyết bằng thay đổi có căn cứ và được đồng bộ qua BR, Use Case, ERD, kiến trúc, API, tiêu chí nghiệm thu và sơ đồ; kiểm tra chéo không còn sai lệch; không còn blocker P0. Phạm vi không mở rộng.

Kết luận ngày 01/12/2026 áp dụng cho cấp thiết kế. Bằng chứng runtime và hạng mục còn mở được cập nhật ở mục 11.2.

**Quyết định của Software Architect (01/12/2026):** PASS — thiết kế đóng băng, gate PASS để bắt đầu **P6-00** (mục 0). Tiến độ triển khai theo dõi ở [`PROGRESS.md`](PROGRESS.md).
