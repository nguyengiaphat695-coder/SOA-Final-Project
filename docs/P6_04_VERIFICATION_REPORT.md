# BookStore3P — Báo cáo kiểm chứng P6-04: Cart, Voucher và Order Saga

Ngày nghiệm thu: 01/12/2026. Software Architect chấp thuận **CONDITIONAL PASS — DEVELOPMENT PHASE CLOSED**.
Kiểm thử trên PostgreSQL 16.16, stack `bs3p-p604` với Mailpit, cờ mô phỏng lỗi và checkout VNPay bật để kiểm thử nguồn phát Order. Bộ test migration và Outbox dùng các database mới trên `bs3p-p600-scratch`. Hồ sơ legacy dựa trên bản sao `bs3p-p600-legacy-copy`.

## 1. Đóng P6-03 và SHA

- Architect: **P6-03 PASS** (dev/demo), legacy **PARTIAL**.
- Đồng bộ `GET /api/v1/admin/authors` vào `API_SPECIFICATION.md` 2.2 (106 endpoint). Test Gateway đổi kỳ vọng 105/82 → 106/83, có log trước khi đổi.
- Khóa đổi ISBN: khóa khi sách có dòng phiếu giữ kho ở **bất kỳ** trạng thái nào, có dòng sổ kho gắn với đơn, hoặc là sách chuyển từ baseline. Không chỉ dựa vào phiếu `HELD`.
- Git xác nhận P6-03 ở `1766d8b4d02914c3abf7377908ae3e2120285aa1`. `main` đi trước `origin/main` 5 commit. Các mốc trước đó là `dc88e72` (baseline), `0716afa` (design freeze), `eeec1d2` (P6-00), `1f3ad8e` (P6-01), `b6fc42f` (P6-02).
- P6-03 ghi 267 PASS trong hồi quy đóng, 1 lỗi số lượng endpoint, sau đó Gateway 10/10 sau đồng bộ hợp đồng. Tổng 268 test được ghi nhận khi đóng từ hai lượt chạy.
- Khi tiếp quản có 68 mục trong `git status --porcelain`: 43 file sửa chưa stage, 7 mục xóa đã stage từ refactor Order và 18 mục untracked (tính `tests/p604/` là một mục). `app/clients.py` vừa có mục xóa đã stage vừa có bản thay thế untracked. Ở lần đóng, Architect cho phép tạo checkpoint cục bộ sau khi đối chiếu các file thay thế.
- Không tự duyệt 4 ISBN ứng viên; không tạo ISBN giả.

## 2. Migration `order_db` và đối soát Catalog legacy

### 2.1 Revision `0003_contract` (Backfill + Contract, N-09)
File: `services/order-service/migrations/versions/0003_contract.py`, `sql/0003_contract.sql`, `sql/0003_contract_down.sql`. Một transaction.

1. **Kiểm tra trước — dừng, không tự sửa** (thông báo nêu đủ số lượng từng loại):
   - Đơn thiếu email khách (cần bản xuất Auth).
   - Đơn `DELIVERED` thiếu thời điểm giao (cần bản xuất Shipping).
   - Đơn VNPay không phải `PENDING_PAYMENT`/`UNPAID` (cần bằng chứng Payment, P6-05). **Không suy ra thanh toán thành công.**
   - COD có `payment_status` mâu thuẫn trạng thái đơn (REPRO-05: `PAID` trước khi giao).
   - Tiền không khớp; dòng sai; dòng trùng; giỏ ngoài 1..99; khóa idempotency `COMPLETED` thiếu kết quả hoặc trỏ đơn không tồn tại.
2. **Backfill** (chỉ bằng dữ liệu trong order_db):
   - `discount_amount = 0`; `legacy_district` ← `district`.
   - Đơn hủy cũ: `cancel_reason_code = LEGACY_UNKNOWN` + `cancel_note` = lý do cũ. **Không đoán Admin hay Khách.**
   - VNPay đang chờ: hạn = `created_at + 30 phút` (ERD 10.4).
   - COD đã hủy → `VOID` (chưa thu gì). Chạy **sau** khi bỏ CHECK cũ (xem 2.3).
   - Snapshot dòng đơn chép sang cột mới; mỗi đơn một dòng lịch sử `MIGRATION` (không tái tạo lịch sử cũ).
3. **Contract:** tiền `BIGINT`; CHECK mục tiêu thêm `NOT VALID` rồi `VALIDATE`; đổi tên khóa theo ERD.
   - Giữ 6 cột deprecated (nullable, có COMMENT): `orders.district`, `cancel_reason`, `inventory_released`; `order_items.book_*_snapshot`.

### 2.2 Kết quả trên PostgreSQL 16 thật

| Trường hợp | Kết quả |
|---|---|
| DB mới → `head` | Khớp `infra/db/target/order_db.sql` trừ đúng 6 cột deprecated; downgrade → upgrade chạy lại được |
| Bộ dữ liệu legacy **hợp lệ** (4 đơn: COD xác nhận / COD hủy / đã giao / VNPay chờ; giỏ; khóa idempotency) | Hash id, mã đơn, số tiền, người nhận, snapshot **trùng trước/sau**; hủy cũ → `LEGACY_UNKNOWN` + ghi chú cũ; COD hủy → `VOID`; VNPay có hạn; 4 dòng `MIGRATION`; tiền `bigint` |
| 6 loại dữ liệu xấu (thiếu email, giao không có thời điểm, VNPay `PAID`, COD `PAID` trước khi giao, sai tiền, dòng trùng) | Dừng với "order_db contract stopped (no change made)"; vẫn `0002_expand`; hash không đổi; 0 dòng lịch sử |
| Migrator khi khởi động gặp baseline chưa stamp | Từ chối (exit 3) |
| **Bản sao legacy** (chạy lại sau khi sửa 2.3) | **Dừng có kiểm soát:** 16 đơn thiếu email, 2 đơn giao thiếu thời điểm, 4 đơn VNPay cần đối soát. Hash `orders`/`order_items` trùng trước/sau, vẫn `0002_expand` → **PARTIAL** |

### 2.3 Lỗi thật test phát hiện trong migration
Backfill `payment_status = 'VOID'` chạy **trước** khi bỏ CHECK baseline (vốn chỉ cho `UNPAID/PAID/FAILED/CANCELLED`). Mọi DB có COD đã hủy sẽ hỏng migration.
- Lỗi không lộ trên bản sao legacy vì migration dừng ngay ở pre-check.
- Đã chuyển câu lệnh xuống sau `DROP CONSTRAINT`; test dữ liệu hợp lệ bắt được lỗi này và nay đạt.

### 2.4 Đối soát 23 biến động RESERVE/RELEASE (chỉ đọc)
Tool: `infra/db/reconcile_reservations.py`. Kết quả tổng hợp ở `docs/P6_04_LEGACY_RECONCILIATION.md`. Chi tiết từng mã giữ trong hồ sơ cục bộ. Không có truy vấn chéo database lúc chạy.
- Đầu vào: CSV xuất từ bản sao legacy, có `SHA256SUMS` trong evidence.
  - Thêm ở P6-04: `shipping_shipments.csv` (chỉ cột trạng thái và thời điểm, không có dữ liệu cá nhân). Container bản sao được bật để xuất rồi tắt lại.
- 23 biến động trong nhóm RESERVE/RELEASE quy về **18 mã tham chiếu**. Có 16 đơn có thật, đủ bằng chứng để đề xuất trạng thái phiếu giữ kho. Hai mã còn lại không có đơn tương ứng.
  - 2 mã thủ công là orphan REPRO-11: có RESERVE + RELEASE nhưng không có đơn.
  - Giữ nguyên: không tạo phiếu, không cộng kho, không tạo chứng từ hay lý do.
- 0 biến động lặp; 0 sách lệch tồn.
- **Phiếu `HELD` của đơn baseline đã giao — không tự consume:**
  - Đơn `SHIPPING`/`DELIVERED` chỉ được xếp "đủ bằng chứng" khi bản xuất Shipping chứng minh bàn giao hoặc đã giao. Không có bằng chứng → danh sách thủ công.
  - 2 đơn đã giao có vận đơn `DELIVERED` kèm thời điểm. Tool chỉ **đề xuất** bước tái tạo đã duyệt (CONSUMED + `delivered_at`); không ghi gì.
  - Đơn đã xác nhận mà vận đơn đã bàn giao → mâu thuẫn → danh sách thủ công.
- **Chuyển khóa phiếu `uuid5(order_code)` → `order_id`:**
  - Đơn baseline được nhận diện bằng dòng lịch sử `MIGRATION` và luôn dùng `uuid5(LEGACY_RESERVATION_NS, order_code)`.
  - Đơn tạo bởi Saga dùng `order_id`.
  - Test trên stack: hủy một đơn "chuyển đổi" → trả kho theo khóa uuid5; **không** có phiếu nào theo `order_id`.
  - Adapter Catalog chuyển tiếp (`/internal/books/batch`, `/internal/inventory/*`) đã gỡ.
- **AC-MIG-01: NOT PASSED.** Cần bước tái tạo có duyệt với bản xuất Auth (email), Shipping (thời điểm giao) và Payment (VNPay, P6-05).
- Codex kiểm SHA-256 của 5 CSV và chạy lại công cụ ở chế độ đọc. Bản tái tạo chi tiết được giữ cục bộ, còn repository lưu bản tổng hợp. Hai snapshot trước/sau có cùng 16 dòng `orders`, 16 dòng `order_items`, 0 dòng lịch sử và cùng hash. Xem `codex_legacy_readonly.log`, `legacy_order_before_rerun.log`, `legacy_order_after_rerun.log` và `legacy_order_upgrade_rerun.log` trong thư mục bằng chứng.
- Architect đã chọn `created_at + 30 phút` theo D-48. SQL hiện có giữ đúng mốc này; BR-MIG-04 và ERD 10.4 đã đồng bộ. Test tạo đơn legacy đã quá hạn, kiểm chính xác mốc thời gian và giữ trạng thái `PENDING_PAYMENT`/`UNPAID`. Phải đối soát trường hợp chưa rõ kết quả trước khi bật job hết hạn.

## 3. Cart (UC09) và Voucher (UC11, UC27)

**Giỏ hàng**
- Mỗi khách một giỏ, chủ sở hữu lấy từ JWT. Backend là nguồn giá và tồn (S1 mỗi lần xem).
- Dòng `INACTIVE` / `OUT_OF_STOCK` / `INSUFFICIENT` **vẫn hiển thị** kèm lý do, không cộng tiền, `checkout_ready = false`.
- Preview trả `409 CART_NOT_READY` liệt kê dòng lỗi. Catalog ngừng → `503 CATALOG_UNAVAILABLE` kèm dòng không giá.
- Thêm lại cộng dồn và kiểm lại giới hạn `min(available, 99)`.
- Đặt hỏng → giỏ giữ nguyên, khóa giỏ được gỡ. Đặt thành công → chỉ trừ đúng số đã đặt (`DELETE … quantity <= q` rồi `UPDATE quantity - q`).
- Dòng thêm hoặc tăng trong lúc Saga chạy được giữ lại (BR-CART-04, có test).

**Voucher**
- Loại `FIXED`/`PERCENT` (1–90%), có mức tối đa; khoảng hiệu lực; đơn tối thiểu (`FIXED` < tối thiểu); giới hạn tổng và theo khách.
- Mỗi đơn một mã; chỉ giảm tiền sách, **không** giảm phí; tổng không âm (giảm < tạm tính, CHECK DB).
- Miễn phí ship 300k tính **sau** giảm.
- COD: lượt `USED` trong TX2. VNPay: `RESERVED`.
- Hủy → `RELEASED` đúng một lần (cập nhật có điều kiện).
- `ZERO_DISCOUNT` không chặn: đơn đặt được, **không** có lượt dùng.
- Kiểm lại dưới khóa dòng voucher trong TX2 (BR-VOU-09).
- Admin:
  - Mã không đổi được.
  - Sau khi đã có lượt dùng: không đổi loại, giá trị, mức tối đa, đơn tối thiểu (`409 VOUCHER_IN_USE`).
  - Giới hạn không thấp hơn số đã dùng (`422`).
  - Không xóa voucher, chỉ tắt.

**Lỗi thật test phát hiện (P0):** câu `INSERT voucher_redemptions` dùng một tham số vừa là `varchar` vừa so với `'USED'`. PostgreSQL báo `inconsistent types deduced for parameter`.
- Hậu quả: **mọi đơn có voucher** trả `503 DATABASE_UNAVAILABLE` và đơn kẹt `CREATING` đến khi REC-01 dọn.
- Kèm theo, handler lỗi DB nuốt lỗi không ghi log.
- Đã sửa:
  - Ép kiểu tham số.
  - Handler ghi log lớp lỗi, SQLSTATE và dòng đầu thông báo — không ghi câu lệnh hay tham số, vì có thể chứa dữ liệu khách.
  - Saga chạy **TX-F ngay** khi gặp lỗi bất ngờ sau TX1, không chờ REC-01.

## 4. Checkout profile (S9) và báo phí vận chuyển (S3)

**S9 (bước 0, chưa ghi gì)**
- Kiểm `is_active` (`403 ACCOUNT_LOCKED`) và `email_verified` (`403 EMAIL_NOT_VERIFIED`).
- Địa chỉ phải thuộc khách (`422 ADDRESS_NOT_FOUND`). So `address_version` (`409 CHECKOUT_CHANGED` kèm địa chỉ mới).
- Snapshot người nhận lấy từ sổ địa chỉ. Trường người nhận do trình duyệt gửi bị bỏ qua (có test gửi giả `recipient_name`/`shipping_address`).

**Địa chỉ**
- Địa chỉ 2 cấp; bỏ quận/huyện giả.
- Tên tỉnh cũ (vd. "Bình Dương") **không đoán** → `422 ADDRESS_NEEDS_UPDATE`; S3 trả `422 PROVINCE_UNKNOWN`.

**S3**
- `POST /internal/shipping-quotes` (chỉ order-service) và `GET /api/v1/shipping/quote` (ước tính hiển thị).
- Bảng phí theo `DESIGN_DECISIONS` §6, trên 34 đơn vị:
  - Vùng 1: 18.000 + 2.000/cuốn từ cuốn thứ 4.
  - Vùng 2: 28.000 + 3.000.
  - Vùng 3: 35.000 + 4.000.
  - Miễn phí từ 300.000 sau giảm.
- Không triển khai vòng đời Shipping.

## 5. Preview, xác nhận lại giá, và TX1 / TX2 / TX-F thực tế

**Preview**
- Không giữ gì (giữ kho/voucher không đổi sau nhiều lần preview).
- Tiền `BIGINT`.
- Trả `address_version`, dòng, tạm tính, giảm, phí, tổng, phương thức hợp lệ.

**Đặt đơn** nhận `seen` = đúng những gì khách đã thấy. Giá, giảm, phí hoặc số lượng khác máy chủ → `409 CHECKOUT_CHANGED` kèm giá trị mới; tăng hay giảm đều vậy.
- Đơn giá do client sửa không bao giờ được dùng (có test).
- VNPay:
  - Dưới 5.000đ → `422 PAYMENT_METHOD_NOT_ALLOWED`.
  - Tắt mặc định tới P6-05 (`VNPAY_CHECKOUT_ENABLED=false`); preview báo lý do.

**Trình tự thực tế** (`services/order-service/app/saga.py`)

| Bước | Transaction | Nội dung |
|---|---|---|
| Replay nhanh | đọc | Khóa đã `COMPLETED` cùng hash → trả **kết quả cũ** (201 + body); khác hash → `409 IDEMPOTENCY_CONFLICT`; đang chạy → `409 CHECKOUT_IN_PROGRESS` |
| 0 | không | S9, so phiên bản địa chỉ, S1 tra sách. Lỗi ở đây không cần bù trừ |
| **TX1** | ngắn | Chèn khóa idempotency + hash (hoặc chiếm khóa `FAILED` dưới `FOR UPDATE` — chỉ một request); khóa giỏ `FOR UPDATE`; giỏ phải đúng như đã thấy; đơn `CREATING` + snapshot địa chỉ; lịch sử; gắn khóa giỏ; commit |
| 2–5 | **không** | S2 giữ kho theo `order_id` (giá chính thức), voucher, S3 (phí sau giảm), so với `seen`, quy tắc phương thức, hạn tổng 25 s. Không giữ khóa DB qua HTTP |
| **TX2** | ngắn | Chỉ khi vẫn `CREATING` (`UPDATE … WHERE status = 'CREATING'`): tiền, dòng đơn snapshot, lịch sử, lượt voucher (kiểm lại dưới khóa), trừ giỏ, gỡ khóa giỏ, khóa idempotency `COMPLETED`, outbox |
| **TX-F** | ngắn | Có điều kiện `CREATING → FAILED`; khóa `FAILED`; gỡ khóa giỏ; sự kiện trả giữ kho vào outbox (an toàn kể cả khi chưa chắc đã giữ) |

**Outbox của đơn thành công**
- COD: `CREATE_COD` → `CREATE_SHIPMENT` → `ORDER_PLACED`.
- VNPay: `ORDER_PLACED`, rồi gọi S4 **sau commit**. Payment chưa có (P6-05) → đơn vẫn `PENDING_PAYMENT`, không có link (BR-CHK-07).
- Không có lời gọi HTTP "trả kho cho chắc" nào ngoài outbox.

**Thời gian**
- Đơn COD đầu-cuối 0,06–0,11 s.
- Trường hợp xấu nhất S2 đo được 11,7 s (gồm 2 s cờ chờ) khi Catalog bị pause. S3 < 10 s khi Shipping bị pause.
- Ngân sách tính được: S9 4,2 + S1 4,2 + S2 9,6 + S3 4,2 ≈ 22,2 s < hạn 25 s < ngưỡng REC-01 (120 s; 40 s ở stack thử).

## 6. Recovery (REC-01) và bù trừ

- Worker REC-01 mỗi 15 s: đơn `CREATING` quá ngưỡng → **cùng** chuyển trạng thái có điều kiện như TX-F. Metric `order_recovered_creating_total`; alert `OrderCreatingRecovered`.
- Chỉ một bên thắng:
  - Saga chờ 60 s trước TX2 → worker thắng; Saga trả `503`; đúng 1 dòng `FAILED`, 1 sự kiện trả kho, 0 dòng đơn.
  - Mô phỏng worker thắng ngay trước TX2 → `503 CHECKOUT_ABORTED`; không dòng đơn, không lượt voucher, không thư.
- Timeout ≠ Catalog chưa commit: phản hồi giữ kho bị mất → `503`; phiếu ở Catalog vẫn được trả qua outbox (`RELEASED`). Cùng khóa chạy lại → đơn mới, mã mới; phiếu cũ vẫn `RELEASED` (AC-INV-08).
- Trả trước khi giữ: Catalog tạo tombstone; lệnh giữ đến muộn bị từ chối (`409 RESERVATION_CLOSED`, P6-03). Không mở lại phiếu `RELEASED`, không trả hai lần.
- **Phân loại lỗi outbox:**

| Loại | Xử lý |
|---|---|
| Thử lại | Mạng hoặc 5xx → backoff 2/10/60/120/300/600 s, không bao giờ bỏ (BR-OBX-05); alert theo tuổi sự kiện chờ |
| Kết thúc | `409 RESERVATION_CONSUMED` → `SKIPPED` kèm lý do, `outbox_dispatch_total{outcome="terminal"}`, alert `OutboxTerminalRefusal`. Không thử lại mãi, không coi là thành công, kho không tự cộng; sự kiện sau vẫn đi |
| Chờ consumer | Đích chưa triển khai (payment, shipping) → không claim, `PENDING` + `last_error = AWAITING_CONSUMER…`; alert `OutboxEventsWaiting`. Không giả `DISPATCHED` |

## 7. Lịch sử và hủy đơn (UC13, UC14, UC21 một phần)

**Xem đơn**
- Danh sách và chi tiết chỉ của chính khách.
  - Chi tiết và hủy đơn của người khác trả cùng `404 ORDER_NOT_FOUND` như ID không tồn tại, theo Design Review Gate G-05 và API §1.1. Hồi quy kiểm cùng nội dung `error` và đơn thật giữ nguyên trạng thái.
  - Đơn `FAILED`/`CREATING` của chính mình bị ẩn (404, BR-CHK-08).
- Chi tiết có: snapshot, dòng thời gian (tác nhân, thời điểm, lý do), voucher, yêu cầu hoàn tiền, trạng thái thanh toán. Outbox chỉ Admin thấy.

**Hủy đơn**

| Người hủy | Được hủy ở trạng thái | Lý do |
|---|---|---|
| Khách | `PENDING_PAYMENT`, `CONFIRMED` | `reason_code` + ghi chú |
| Admin | thêm `PROCESSING` | Bắt buộc, 5–500 ký tự |

- Hủy lặp → `409 ALREADY_CANCELLED`; không được hủy → `409 NOT_CANCELLABLE`.
- Trong **một** transaction: trạng thái + lịch sử + `payment_status` + trả lượt voucher + outbox theo thứ tự thiết kế: `RELEASE_RESERVATION` → `CANCEL_SHIPMENT` (nếu đã xác nhận) → `CANCEL_COD` / `REQUEST_REFUND` → `ORDER_CANCELLED`.
- Đơn VNPay đã trả: `REFUND_PENDING` + dòng `order_refund_requests` (`REQUESTED`, số tiền sau giảm) + lệnh `REQUEST_REFUND` chờ Payment.
  - **Không bao giờ ghi hoàn tiền đã xong.**
  - Trạng thái `PAID` được giả lập bằng SQL trên stack thử, vì Payment là P6-05.
- Admin: bắt đầu đóng gói (`409 NOT_PAID` cho VNPay chưa trả); hàng đợi `to_pack` / `failed`; tổng quan có backlog outbox.

## 8. Ranh giới Payment / Shipping / Notification

- Đơn COD được tạo bình thường.
- Sự kiện cho Payment và Shipping (chưa triển khai) **được lưu bền** và đánh dấu chờ; không gửi, không giả `DISPATCHED`, có alert.
- `ORDER_PLACED` / `ORDER_CANCELLED`:
  - `event_key = TYPE:order_code` (BR-NTF-04).
  - Không có thư cho đơn `FAILED`.
  - Gửi lại cùng sự kiện (worker chết sau HTTP, hoặc bản trùng đến muộn sau `SENT`) → `200`, vẫn một thư.
- Bản 329 PASS dùng FIFO theo đích. Architect duyệt thay thế theo N-04/D-47. Order vẫn cấp một `aggregate_seq` chung. Opt-in `ORDER_OUTBOX_ALLOW_DISABLED_CONSUMERS=true` chỉ loại Payment/Shipping bị tắt rõ ràng khỏi tập chọn head. Mọi đích đang bật dùng chung FIFO theo đơn. Head đang giữ lease, chờ retry, lỗi mạng hoặc nhận 5xx vẫn chặn các đích đang bật phía sau. Auth giữ FIFO toàn người dùng.
- Hàng hoãn giữ `PENDING`, `attempts = 0` nếu chưa được claim và giữ `aggregate_seq` gốc. Test bật lại consumer mô phỏng xác nhận trình tự còn lại là `CREATE_COD` → `CREATE_SHIPMENT` → `CANCEL_SHIPMENT` → `CANCEL_COD`. Thư đã gửi trong giai đoạn chuyển tiếp giữ nguyên lịch sử. Consumer thật ở P6-05/06 phải bảo vệ khóa nghiệp vụ, trạng thái và tombstone trước bản trùng hoặc bản đến muộn. Chỉ bật đích đã đủ tuyến Order đang phát. P6-10 tắt opt-in và bật toàn bộ consumer.
- Phụ thuộc đã kiểm đóng: `RELEASE_RESERVATION` đi trước `ORDER_CANCELLED` giữa hai đích đang bật. `ORDER_PLACED` có thể đi khi tạo COD/vận đơn đang chờ theo D-47. Từ chối `RESERVATION_CONSUMED` là terminal có cảnh báo, không xác nhận luồng tranh chấp hủy/bàn giao đúng end-to-end. Các chuỗi thanh toán, giao hàng và trả hàng vẫn cần điều kiện trạng thái ở bên nhận, kể cả sau khi khôi phục FIFO toàn đơn.
- **Notification ngừng rồi hồi phục:** đặt hàng vẫn `201` < 5 s; sự kiện thư thử lại; sau khi bật lại → `DISPATCHED` và một thư.
- **Order khởi động lại giữa chuỗi hủy:** khi Notification ngừng, `ORDER_PLACED` chặn cả trả kho. Sau restart và phục hồi Notification, kiểm thứ tự `ORDER_PLACED` → `RELEASE_RESERVATION` → `ORDER_CANCELLED`, kho về đủ và bốn lệnh Payment/Shipping vẫn `PENDING`.
- **Admin gửi lại thư đơn `FAILED`** (Mailpit tắt tới khi hết 6 lần thử): thư `FAILED` có `resendable`; gửi lại → `SENT`, đúng một thư.
- **Chốt chặn `SMTP_ALLOWED_RECIPIENTS` đã được Architect duyệt.** Gmail yêu cầu danh sách hộp thư cụ thể của nhóm, loại địa chỉ seed, cổng 587 và STARTTLS. Test mô phỏng chứng chỉ không hợp lệ kiểm rằng không đăng nhập hoặc gửi thư. Trên Mailpit, allowlist rỗng vẫn hỗ trợ test.

## 9. Kết quả REPRO

| Mã | Baseline | P6-04 |
|---|---|---|
| REPRO-01 | Thấy 100.000, đơn ghi 180.000, không báo | `409 CHECKOUT_CHANGED` kèm giá mới (tăng **và** giảm); đơn `FAILED`, kho trả, giỏ giữ; xác nhận lại → đặt đúng giá mới |
| REPRO-02 | Dòng ngừng bán bị ẩn, đặt hàng `409 BOOK_INACTIVE` | Dòng hiện `INACTIVE`, không cộng tiền, checkout bị chặn có danh sách; xóa dòng → đặt được |
| REPRO-03 | 6/6 vòng tạo 2 đơn, trừ 4 cuốn | 6/6 vòng: đúng 1 `201` + 1 `409 CHECKOUT_IN_PROGRESS`; kho trừ 2/vòng |
| REPRO-04 | 4/6 vòng tạo 2 đơn | 3/3 vòng: khóa `FAILED` chỉ một request chiếm được; đúng 1 đơn; kho trừ một lần |
| REPRO-11 | Kho 10 → 7, 0 đơn, cùng khóa `409` mãi | Order chết ngay sau khi giữ kho: đơn `CREATING` → REC-01 `FAILED` → kho về 10 → cùng khóa tạo đơn mới (kho 7). Trước khi REC-01 chạy: `409 CHECKOUT_IN_PROGRESS` |

## 10. Kiểm thử đồng thời và lỗi

Tất cả nằm trong `tests/p604`. Lỗi mức container (pause, stop, restart, process exit) nằm ở `test_zz_faults.py`, chạy cuối; mỗi test tự khôi phục.

| Tình huống | Kết quả |
|---|---|
| Giá tăng / giảm | 409 kèm giá mới (2 hướng) |
| Phí đổi (qua ngưỡng 300k) | 409 `changes = [price, shipping_fee]`, phí 18.000 |
| Địa chỉ sửa / xóa / của khách khác | 409 kèm địa chỉ mới / 422 / 422 |
| Email chưa xác minh / tài khoản bị khóa | 403 / 403 |
| Voucher hết hạn (preview; giữa preview và đặt) | 422 `EXPIRED` / 409 `VOUCHER_INVALID`, kho trả, giỏ giữ, 0 lượt |
| Lượt voucher cuối: 5 khách đồng thời | 1 × 201, 4 × 409 `USAGE_LIMIT_REACHED`; kho của họ được trả; `redeemed_count = 1` |
| Giới hạn theo khách: 2 checkout đồng thời | 1 × 201, 1 × 409 `CHECKOUT_IN_PROGRESS`; lần sau 422 `USER_LIMIT_REACHED` |
| Giảm 0đ | Đặt được, không có lượt |
| 2 checkout khác khóa | REPRO-03 |
| Cùng khóa khác hash / đang chạy / sau `FAILED` | 409 `IDEMPOTENCY_CONFLICT` / 409 `CHECKOUT_IN_PROGRESS` / chạy lại một lần |
| Catalog commit nhưng mất phản hồi | 503; phiếu `RELEASED` qua outbox; kho đúng |
| Order chết sau khi giữ kho | REPRO-11 |
| Recovery ∥ Saga | Đúng một bên kết thúc đơn |
| Catalog treo trong lúc giữ kho | 503 trong 11,7 s; sự kiện trả kho `PENDING` tới khi Catalog sống lại, rồi `DISPATCHED` |
| Shipping treo trong S3 | 503 `SHIPPING_UNAVAILABLE` < 10 s; đơn `FAILED`, kho trả, giỏ giữ |
| Trả kho bị từ chối do đã bàn giao | Sự kiện `SKIPPED` + metric terminal + không cộng kho; `ORDER_CANCELLED` vẫn gửi |
| Notification ngừng / Order restart giữa chuỗi hủy / bản trùng / gửi lại thư lỗi | Mục 8 |
| Sửa giỏ trong lúc Saga chạy | Dòng thêm/tăng được giữ, chỉ trừ phần đã đặt |
| Mua tranh cuốn cuối (6 khách) | 1 đơn; bên thua `CART_NOT_READY` (bước 0) hoặc `INSUFFICIENT_STOCK` (S2); kho 0, không âm |

## 11. Tiêu chí nghiệm thu (phạm vi P6-04)

| AC | Kết quả | Bằng chứng |
|---|---|---|
| AC-CART-01 | **PASS** | `test_cart.py` REPRO-02. Dòng `INACTIVE` hiện, loại khỏi tổng và chặn checkout. |
| AC-CART-02 | **PASS** | `test_ac_cart_02_auth_validation_and_accumulation`. Kiểm đăng nhập, giới hạn, tồn và cộng dồn. |
| AC-CHK-01 | **PASS** | `test_ac_chk_01_unverified_email` qua Gateway trả `403 EMAIL_NOT_VERIFIED`. |
| AC-CHK-02 | **PASS** | REPRO-03 qua Gateway. Một `201`, một `409`, chỉ một lần giữ kho. |
| AC-CHK-03 | **PASS** | REPRO-01 qua Gateway. Cả tăng và giảm giá đều yêu cầu xác nhận lại. |
| AC-CHK-04 | **PASS mức quy tắc** | Test trực tiếp hàm dùng chung tại 4.000 và 5.000 đồng, cùng CHECK `ck_orders_vnpay_min`. Phí đã duyệt khiến tổng 4.000 đồng không thể tạo qua Gateway. |
| AC-CHK-05 | **PASS** | `test_ac_chk_05_address_and_account_checks`. Sai chủ, sửa, xóa địa chỉ và khóa tài khoản đều bị chặn trước TX1. |
| AC-CHK-06 | **PASS** | `test_ac_chk_06_catalog_hangs_during_reserve`. `503`, TX-F, lệnh trả kho gửi sau phục hồi, tồn trở lại. |
| AC-VOU-01 | **PASS** | `test_ac_vou_01_last_slot_race`. Một lượt, bốn `409` với `USAGE_LIMIT_REACHED`, tồn khôi phục cho bên thua. |
| AC-VOU-02 | **NOT VERIFIED** | Hủy đơn VNPay chưa trả giải phóng lượt và khách khác dùng được. Kịch bản hết hạn chờ job thanh toán P6-05. |
| AC-VOU-03 | **NOT VERIFIED** | Chờ luồng hàng hoàn P6-06. |
| AC-VOU-04 | **PASS** | `test_ac_vou_04_percent_with_cap_and_never_on_shipping`. Giới hạn giảm 30.000 đồng và phí tính riêng. |
| AC-VOU-05 | **PARTIAL** | Yêu cầu hoàn đúng tổng sau giảm trên đơn `PAID` mô phỏng. Lệnh `REQUEST_REFUND` chờ Payment. |
| AC-VOU-06 | **PASS** | `test_ac_vou_06_admin_validation_and_locking`. Voucher FIXED bằng mức tối thiểu trả `422`. |
| AC-VOU-07 | **PASS phần Order** | `test_ac_vou_07_cancel_releases_slot_exactly_once`. Order trả lượt trong giao dịch hủy, ba yêu cầu hủy lặp trả `409` và bộ đếm vẫn bằng 0. |
| AC-VOU-08 | **PASS** | `test_ac_vou_08_zero_discount_places_order_without_redemption`. Đặt được với giảm 0, không phát sinh lượt. |
| AC-ORD-01 | **PASS** | `test_orders.py`. Có lịch sử và tác nhân cho các bước tạo, thành công, thất bại, đóng gói và hủy đã thử. |
| AC-ORD-02 | **PARTIAL** | Kiểm danh sách và chi tiết theo chủ đơn, cùng `404` cho ID không tồn tại và đơn của khách khác. Order có lịch sử, thanh toán và yêu cầu hoàn nhưng trả `shipment: null`. Vận đơn thật chờ P6-06. |
| AC-ORD-03 | **PASS** | `test_ac_ord_03_and_unpaid_vnpay_cancel`. Đóng gói VNPay chưa trả nhận `409 NOT_PAID`. |
| AC-ORD-04 | **Ngoài phạm vi** | Mua lại (COULD, UC16) thuộc P6-08. |
| AC-CAN-01 | **PASS** | Khách hủy đơn `PROCESSING` nhận `409 NOT_CANCELLABLE`. |
| AC-CAN-02 | **PASS phía Order** | `test_ac_can_02_paid_vnpay_cancel_requests_refund_only`. Dùng `PAID` mô phỏng. Order hủy, ghi yêu cầu hoàn, trả kho và voucher. |
| AC-CAN-03 | **PARTIAL** | Catalog từ chối trả kho đã bàn giao, Order ghi terminal. Chưa chạy hủy đồng thời với bàn giao Shipping thật. |
| AC-INV-07 | **PASS phía Catalog** | `test_release_before_reserve_leaves_tombstone` qua API. Giữ muộn trả `409 RESERVATION_CLOSED`, tồn không đổi. |
| AC-INV-08 | **PASS** | REPRO-11 và `test_catalog_committed_but_response_lost_then_same_key`. Mã đơn mới, phiếu cũ vẫn `RELEASED`. |
| AC-INV-09 | **PASS** | `test_ac_inv_09_recovery_worker_races_the_saga`. REC-01 và TX2 chỉ có một nhánh thắng. |
| AC-SHP-05 | **PASS** | `test_ac_vou_04_percent_with_cap_and_never_on_shipping`. 320.000 − 30.000 = 290.000 đồng, phí 18.000 đồng. |
| AC-OBX-01 | **PARTIAL phía Order, NOT VERIFIED phía Shipping** | Lệnh tạo/hủy đều được lưu bền. Test reactivation kiểm tạo trước hủy ở sender. Tombstone khi bản hủy đến trước bản tạo chờ consumer thật. |
| AC-OBX-02 | **PASS với đích đang bật theo D-47** | Order restart giữ đủ 7 hàng, đúng thứ tự `ORDER_PLACED` → trả kho → `ORDER_CANCELLED`. Cả 4 hàng Payment/Shipping vẫn `PENDING`, chưa claim. Luồng đầy đủ qua consumer thật vẫn PARTIAL. |
| AC-OBX-03 | **PASS với Order → Catalog → Notification thật trên stack test** | Order chết sau HTTP 200, Catalog đã trả kho, thư hủy còn chờ. Hết lease, Order replay, Catalog vẫn chỉ có một biến động. Bản trùng đến muộn không đổi tồn. Mức kiểm chứng Payment/Shipping vẫn giới hạn phía phát. |
| AC-NTF-01 | **PASS trên Mailpit** | `test_ac_ntf_01_duplicate_and_late_delivery_one_mail`. Phát lại hai lần, vẫn một thư. |
| AC-NTF-02 | **PASS trên Mailpit** | `test_ac_ntf_02_notification_down_then_back`. Đặt được và thư đến sau phục hồi. |
| AC-NTF-03 | **NOT VERIFIED** | Gmail thật chưa chạy. |
| AC-NTF-04 | **PASS trên Mailpit** | Hồi quy P6-02 kiểm hủy thư cũ, gửi đúng một thư mới và từ chối token cũ. Kiểm rollback ở mục 12.2. |
| AC-NTF-05 | **PASS trên stack test** | `test_zz_no_secrets.py` kiểm log Gateway/Auth/Notification và xóa link khỏi các dòng đã kết thúc. |
| AC-NTF-06 | **PASS trên Mailpit** | `test_ac_ntf_06_admin_resends_failed_order_mail` đưa thư lỗi về luồng gửi và nhận đúng một thư. Hồi quy P6-02 kiểm loại thư token không được gửi lại. |
| AC-NTF-07 | **PASS trên Mailpit** | Kịch bản tạm dừng SMTP, gửi lại, chỉ thư mới đến. Kiểm log của P6-02. |
| AC-NTF-08 | **PARTIAL** | Kiểm log và link trên môi trường cục bộ. Kịch bản qua ngrok chưa chạy. |
| AC-MIG-01 | **NOT PASSED** | Mục 2 |

## 12. Hồi quy tích lũy và test baseline thay đổi

### 12.1. Kết quả từng lần chạy

| Lần chạy | PASS | FAIL | SKIP | XFAIL | Log trong `evidence/p6-04/` |
|---|---:|---:|---:|---:|---|
| Claude 1 | 323 | 2 | 1 | 6 | `regression_full_run1_concurrent_load.log` |
| Claude 2 | 326 | 1 | 0 | 6 | `regression_full_run2.log` |
| Claude 3 | 327 | 0 | 0 | 6 | `regression_full_run3.log` |
| Codex, kiểm thử tập trung sau sửa | 18 | 0 | 0 | 0 | `codex_focused.log` |
| Codex, hồi quy đầu trên stack mới, lỗi cấu hình runner | 241 | 8 + 80 lỗi thiết lập | 0 | 6 | `codex_regression_env_mismatch.log` |
| Codex, hồi quy trước quyết định D-47 (Architect chấp thuận bằng chứng) | **329** | **0** | **0** | **6** | `codex_regression_final.log` |

- Khi tìm thấy log lần 3, pytest đã kết thúc với exit 0. Kiểm tiến trình Windows không thấy pytest, receiver hay worker test còn chạy trước khi khởi động lượt mới. Python trong venv bàn giao là 3.13.15, pytest 8.3.4. Cấu hình project test dùng port Gateway 18080, Mailpit 18025, Prometheus 19090 và Postgres 55441.
- Codex rebuild project `bs3p-p604`. Lượt đầu trên `bs3p-p604-codex-postgres` dùng profile bàn giao, trong đó biến môi trường mật khẩu seed và token nội bộ cũ ghi đè `test.env`. So sánh giá trị trong tiến trình với container xác nhận lệch cấu hình. Lượt này không dùng để nghiệm thu.
- Lượt chạy lại bỏ biến ghi đè và dùng volume `bs3p-p604-codex-final-postgres`. Khi chỉ thay container PostgreSQL, các service cũ vẫn báo khỏe trong khi schema còn trống. Tiền kiểm phát hiện `500/503`; Codex tái tạo sáu service và Gateway để migration và seed chạy trên volume mới. Sau đó tiền kiểm xác thực Admin, quyền gọi nội bộ và S9 đạt 3/3 (`codex_test_env_preflight.log`). Các volume của hai lượt trước được giữ.
- Migration và Outbox tạo database riêng trên PostgreSQL test. Cờ `GATEWAY_DISRUPTIVE_TESTS=1` chạy kiểm header ở runtime với Catalog của stack test. Kiểm thử fault của P6-04 chạy cuối.
- Sáu `XFAIL(strict)` tương ứng một vòng đời giao hàng, bốn kịch bản VNPay link/Return/IPN và một kịch bản hủy đơn VNPay đã trả phụ thuộc ứng dụng Payment thật. `XFAIL` không tính là PASS.
- Lượt trước D-47 thu thập **335 test**, exit 0 sau **18 phút 51 giây**. Gateway 10/10, Outbox 24/24, `tests/p604` 58/58 (gồm 10 bài migration và 7 bài fault). REPRO-01/02/03/04/11 đều đạt kiểm thử. Kịch bản Catalog treo đáp ứng điều kiện request dưới 25 giây, trong giới hạn thoát 30 giây của P6-04.

### 12.2. Phân tích lỗi và kiểm bằng chứng trước/sau

| Lỗi | Kết luận và khắc phục |
|---|---|
| Backoff lần 1 đo `0.0` | Test cũ đo `next_attempt_at - now()` trên kết nối đọc mở sau lượt thử, nên kết quả là thời gian **còn lại**, có tính cả độ trễ của test. Claude đổi mốc đầu sang đồng hồ DB ngay trước khi sender trả kết quả, giữ kỳ vọng 0,2/0,5/1,0 giây và dung sai ±0,15. Log cũ không ghi thời điểm kết nối để định lượng phần trễ lần đó. |
| Thử lại claim sau khi worker chết, lần 1 ghi `attempts = 3` | Log worker phục hồi cho thấy `early` claim 0, `rescue` claim 2 với 1 retry và 1 dispatch. Cụ thể lần gửi của claim thứ hai gặp `UPSTREAM_TIMEOUT` với ngân sách 1 giây của test. Điều này giải thích claim thứ ba. Log chưa phân rã độ trễ trong HTTP giữa receiver, DB và lịch chạy hệ điều hành. Codex dùng deadline 5 giây ở worker cứu hộ và lease 7 giây tương ứng với ngân sách, giữ nguyên lease 3 giây của worker chết, kỳ vọng `attempts = 2`, đúng một delivery và một tác động. Bài timeout/mất phản hồi độc lập vẫn chạy với deadline 1 giây. Xem `run1_claim_fault_workers.log`. |
| Race riêng của SQL claim khi retry cùng lúc | PostgreSQL có thể chọn một dòng đã đến hạn rồi chờ khóa. Nếu transaction kia ghi lịch retry mới và gỡ lease, `UPDATE` cũ chỉ kiểm lại trạng thái và lease, nên chiếm dòng trước hạn. Test dùng hai backend và `pg_blocking_pids` để chứng minh phiên claim thực sự chờ. Trước sửa, claim lấy được dòng đã dời một phút. Sau sửa, `UPDATE` kiểm lại `o.next_attempt_at` và bỏ qua. Head chưa đến hạn vẫn chặn dòng kế của luồng. Xem `codex_outbox_before_fix.log` và `codex_focused.log`. |
| Gateway bị skip ở lần 1 | Thiếu opt-in cho bài tạm dừng Catalog. Lần 2 và 3 có `GATEWAY_DISRUPTIVE_TESTS=1`. Lần Codex bật cờ trên stack thử và chạy đủ 10 bài Gateway. |
| Auth gửi lại ở lần 2 | Log của hồi quy lần 2 dừng ở `httpx.RemoteProtocolError: Server disconnected` trong lúc Mailpit khởi động lại. `Mailpit.wait()` coi lỗi transport trong lúc thăm dò là chưa sẵn sàng và giữ deadline. `xmin` là lỗi đo độc lập do worker cập nhật phiên bản dòng sau commit. Log full lần 2 không chứa failure `xmin`. |

**Auth atomicity.** `resend_verification` mở `async with db.begin()`, khóa dòng user, kiểm rate limit rồi gọi `issue_token` trong cùng session. Thứ tự ghi là vô hiệu token cũ → `NOTIFICATION_CANCEL` của token cũ còn hiệu lực → tạo token mới → `NOTIFICATION_REQUEST` của token mới. `account_tokens.created_at` và `outbox_events.created_at` lấy `DEFAULT now()` từ thời điểm bắt đầu transaction; worker chỉ cập nhật trạng thái và payload, không đổi giá trị này. Test Mailpit kiểm thống nhất mốc thời gian của token mới và hai sự kiện mới, đồng thời kiểm mốc của thư ban đầu khác chúng. Khẳng định ngược kiểm một giao dịch khác trong fixture.

Test rollback mới đặt trigger theo đúng ID user thử nghiệm để từ chối lượt `INSERT` thư mới sau ba bước ghi đầu. Gateway trả `503 DATABASE_UNAVAILABLE`; DB giữ token cũ khả dụng với `used_at` và `superseded_at` rỗng, không có token mới hoặc sự kiện hủy/gửi mới. Sau khi gỡ trigger, retry trả `202` và ghi đúng cặp sự kiện theo thứ tự, đúng khóa của token cũ và mới. Test độc lập kiểm token đã supersede phải trả `TOKEN_SUPERSEDED`. Hai test gửi lại có trong `codex_focused.log`.

**Lease và idempotency.** Các bài Outbox giữ nguyên kiểm fencing bằng `claim_token`, hết lease, chết sau HTTP, bản trùng đến muộn, một tác động mỗi sự kiện và FIFO trong cấu hình toàn aggregate. Trường hợp chết trước HTTP giữ đúng hai claim và một lần giao. Trường hợp mất phản hồi sau commit kiểm lại bản trùng có một tác động. Mục 8 ghi phạm vi khác biệt của Order multi-destination.

### 12.3. Thay đổi bài test từ baseline

**Test baseline đổi kỳ vọng.** Bằng chứng trước khi đổi: `evidence/p6-04/baseline_tests_before_update.log` (10 failed / 4 passed với API P6-04, do thân request và đường dẫn đã đổi). Không xóa test nào.

| Test | Thay đổi | Lý do |
|---|---|---|
| `conftest.customer_factory` | Xác minh email qua Mailpit + tạo địa chỉ mặc định | BR-CHK-01/02 |
| `place_order` | Thêm mới: preview rồi đặt với `seen` | |
| `test_01` | Danh sách đơn Admin chuyển sang `/api/v1/admin/orders`; thêm kiểm `/admin/vouchers` | Spec 2.3 |
| `test_03` | Phần đến `CONFIRMED` giữ và kiểm chặt hơn (lịch sử, snapshot). Phần giao hàng → `xfail(strict)` | P6-06 |
| `test_04` | VNPay → `xfail(strict)` cả module | P6-05 |
| `test_05` | `reason_code`; COD hủy → `VOID`; kho về qua outbox; kiểm 7 sự kiện theo thứ tự. Bản đóng kiểm IDOR `404 ORDER_NOT_FOUND` theo G-05. VNPay đã trả → `xfail(strict)` | |
| `test_06` | Replay trả kết quả cũ (`201` + body giống hệt, baseline kỳ vọng `200`). Cuốn cuối: bên thua có thể bị chặn ở bước 0 | BR-CHK-04 |
| `p602/test_notification_api` | `ORDER_PLACED` nay được hỗ trợ; loại thư thanh toán vẫn `TYPE_NOT_SUPPORTED` | |
| `tests/db/test_migrations` | Head `order-service` = `0003_contract` | |

### 12.4. Kiểm bản đóng sau Architect review

Kiểm tập trung **42 PASS, 0 FAIL, 0 SKIP** trong 5 phút 02 giây (`closure_focused.log`). Hồi quy tích lũy riêng lưu ở `closure_regression.log`. Sáu `XFAIL(strict)` được giữ nguyên. Từng test, kỳ vọng mới và phase chịu trách nhiệm ghi trong [Implementation Plan P6-04](IMPLEMENTATION_PLAN.md).

Hồi quy đầu sau D-47 ghi **335 PASS, 3 FAIL, 0 SKIP, 6 XFAIL**, lưu ở `closure_regression_timing_failure.log`. Ba thay đổi sau đó chỉ thuộc bộ kiểm thử. Mã chạy trong Auth, Order và Notification giữ nguyên.

| Lỗi lần đầu | Điều chỉnh bộ kiểm thử |
|---|---|
| Worker kiểm tra sớm khởi động sau lease 3 giây, claim 1 lần và retry. Log worker ghi cửa sổ khoảng 9 giây từ kill đến log của worker sớm. | Probe dùng kết nối DB riêng từ tiến trình kiểm thử đang chạy và gọi `OutboxWorker.claim()`. Xác nhận lease còn hiệu lực cả sau probe. Chờ hết lease theo đồng hồ DB, giữ kỳ vọng đúng hai claim và một lần giao. |
| Bài batch gửi chậm gặp hai `UPSTREAM_TIMEOUT` với deadline HTTP 1 giây, tạo 32 lần giao và 30 tác động. Không có `lease_lost`. | Dùng deadline HTTP chuẩn 5 giây, thêm chậm bằng 90% deadline như cấu hình cũ, tính lease theo ngân sách batch. Kiểm đúng 30 claim, 30 lần giao, 30 tác động và 0 `lease_lost`. |
| Bài giỏ riêng theo khách bị `httpx.ReadTimeout` khi fixture đọc Mailpit trong bước xác minh email. Các khẳng định giỏ chưa chạy. | Retry lỗi transport trong helper đọc list thư, giữ cửa sổ chờ 20 giây và vẫn yêu cầu thư cùng phản hồi xác minh thành công. Giữ các khẳng định về chủ giỏ. |

Chẩn đoán riêng worker nằm trong `closure_outbox_timing_diagnostics.log`. Chạy lại ba bài đạt **3/3** trong 1 phút 55 giây (`closure_timing_recheck.log`). Sau đó chạy hồi quy tích lũy trên bản test cuối. Hai lượt không chạy song song.

Lượt tích lũy cuối `closure_regression.log` thu thập 344 test, kết thúc sau **22 phút 10 giây** với **337 PASS, 1 FAIL, 0 SKIP, 6 XFAIL**. Gateway 10/10, Outbox 24/24; `tests/p604` 59 PASS và một lỗi ở bài sửa giỏ trong Saga. Bằng chứng lần chạy và kết quả chạy lại được ghi riêng.

Lệnh thêm sách trong ca đã lỗi mất 3,4 giây. TX2 trả `201` trước khi lệnh tăng số lượng tới và nhận `404` do dòng cũ đã được xóa đúng nghiệp vụ (`closure_cart_timing.log`). Bộ kiểm thử thay giấc chờ cố định 1 giây bằng việc chờ TX1 công bố dòng `CREATING` và giữ khóa dòng đơn cho tới khi cả hai thao tác giỏ hoàn tất. Các khẳng định về số lượng còn lại và tồn giữ nguyên. Nhóm Cart sau sửa đạt **7/7**, ca đồng thời đạt thêm **3/3** lần lặp (`closure_cart_recheck.log`). Thay đổi cuối chỉ sửa cách đồng bộ một test. Bằng chứng các nhóm khác đến từ lượt tích lũy trên cùng mã ứng dụng. Không ghi lại lượt `337 PASS, 1 FAIL` thành một lượt đạt 338/338.

| Hạng mục | Bằng chứng bản đóng |
|---|---|
| Ba đích cùng bật, không có hàng hoãn | `test_multi_destination_keeps_global_fifo_and_receivers_accept_seq_gaps` kiểm FIFO xuyên đích với hai worker và HTTP receiver mô phỏng. |
| Payment tắt, Catalog và Notification bật | `test_active_catalog_503_backoff_and_lease_block_later_notification`: ở chế độ mặc định head Payment vẫn chặn. Bật ngoại lệ thì lần lượt nhận Catalog `503`, chặn Notification trong backoff và lease, rồi ghi Catalog thành công trước Notification. Payment giữ `PENDING`, 0 claim. |
| Bật lại Payment và Shipping | `test_disabled_destinations_stay_pending_and_create_precedes_cancel_on_reactivation`: 4 hàng chờ vẫn `PENDING`, attempts 0. Bật toàn bộ đích, sender mô phỏng xử lý theo thứ tự còn lại `[1, 2, 4, 5]` sau khi thư `seq=3` đã được giao trong giai đoạn chuyển tiếp. Tạo trước hủy trong cả hai đích. |
| Tranh chấp claim và backoff | `test_two_workers_race_for_the_same_event_only_one_wins` và `test_claim_rechecks_backoff_after_waiting_for_concurrent_retry` giữ kiểm hai kết nối đua claim và kiểm lại `next_attempt_at` sau khi chờ khóa. |
| Order restart, AC-OBX-02 | `test_ac_obx_02_cancel_chain_survives_order_restart` kiểm Notification lỗi chặn Catalog, phục hồi giữ đủ chuỗi và phát theo thứ tự giữa hai đích đang bật. |
| Order chết sau HTTP, AC-OBX-03 | `test_ac_obx_03_order_dies_after_catalog_http_and_replays_once`. Sau HTTP đầu, Catalog đã commit nhưng Order còn `PENDING`, attempts 1 và lease còn hiệu lực. Sau khoảng 31 giây, Catalog trả HTTP 200 lần thứ hai với cùng lệnh. Thư hủy chỉ đến sau replay. Một biến động `RELEASE` kể cả sau bản trùng muộn. Trích log `closure_order_after_http.log`. |
| TX2 đã commit | `test_error_after_tx2_preserves_order_and_replays_without_compensation`: lỗi trả `500`, đơn vẫn `CONFIRMED`, phiếu giữ kho vẫn `HELD`, retry trả nguyên body `201`, không có sự kiện bù trừ. |
| Hợp đồng 404 và D-48 | So cùng nội dung `error` của ID không tồn tại và đơn của khách khác khi GET và POST hủy. Migration fixture kiểm hạn đúng `created_at + 30 phút`, không đẩy đơn đã quá hạn sang hạn tương lai và giữ `PENDING_PAYMENT`/`UNPAID`. |
| Gmail | 7 bài kiểm local cho allowlist, seed, STARTTLS, cấu hình thiếu và chứng chỉ không hợp lệ. `closure_gmail_guide.log` kiểm 13 đoạn PowerShell, nhãn Compose với 3 file cấu hình, đường dẫn script và Git ignore. Không tạo `.env.demo` hoặc kết nối Gmail. |

## 13. Frontend (đã thử trong trình duyệt thật trên stack thử)

**Khách hàng**
- Giỏ hàng: trạng thái dòng, không cộng tiền dòng lỗi.
- Checkout:
  - Chỉ địa chỉ trong sổ, 2 cấp.
  - Voucher và trạng thái voucher.
  - Phương thức theo preview.
  - Banner "đã thay đổi … tổng mới" + nút xác nhận lại, kèm khóa idempotency mới.
  - Chống bấm nhiều lần: cờ `placing` + nút bị khóa.
- Đặt thành công: thử với giá bị đổi giữa chừng, banner báo 800.000 ₫, xác nhận lại rồi đặt được.
- Lịch sử, chi tiết đơn (snapshot, dòng thời gian, voucher, hoàn tiền).
- Hủy bằng `reason_code` (thử thật: `CANCELLED` / `VOID`).

**Admin**
- Tab đơn hàng: lọc trạng thái, hàng đợi đóng gói / tạo thất bại; chi tiết có lịch sử và outbox; bắt đầu đóng gói; hủy có lý do.
- Tab mã giảm giá: danh sách, tạo (thử thật), sửa.

**Khác**
- Trang sách: báo phí qua `GET /api/v1/shipping/quote`, danh sách 34 tỉnh/thành.
- Sửa thêm: phân trang trang chủ (Catalog trả `total`, không có `total_pages` — lỗi sót từ P6-03); nhãn trạng thái `VOID`, `REFUND_PENDING`…
- Tab Vận đơn / Thanh toán vẫn đọc service baseline tới P6-05/06; một tab lỗi không làm hỏng các tab khác.

## 14. Gmail cho môi trường demo riêng

`GMAIL_SMTP_SETUP.md` đã đối chiếu với Compose và viết lại.

**Lỗi trong hướng dẫn cũ:** lệnh `docker compose up -d notification-service` không có `-p`. Lệnh này dùng project mặc định, và `depends_on` sẽ khởi động `postgres` trên volume của project đó (có thể là volume gốc).

**Hướng dẫn mới**
- Project riêng `-p bs3p-demo` với volume riêng.
- `.env.demo` sinh bằng `infra/scripts/generate-env.ps1 -OutputPath .env.demo`, đã nằm trong `.gitignore` (`.env.*`).
- Chủ dự án tự nhập `SMTP_*` và **`SMTP_ALLOWED_RECIPIENTS`** (hộp thư của nhóm).
- Không có biến của stack test, không `--profile test`.
- Kiểm env PowerShell chỉ hiện tên biến. `config --services` chỉ hiện tên service. Đã đối chiếu đường dẫn script và `git check-ignore -v -- .env.demo`.
- Dùng `docker ps -a` và nhãn Compose để xác định project, file env, danh sách Compose/override thực tế. `down` đúng stack giải phóng tên container, giữ volume. `stop` không giải phóng tên.
- Runtime Gmail yêu cầu cổng 587, STARTTLS, allowlist cụ thể không chứa seed. TLS xác minh chứng chỉ và hostname trước khi gửi thông tin đăng nhập. G-05 kiểm bộ lọc seed mà không phát thư.
- Kịch bản G-01 … G-05 (G-04 = AC-NTF-03).
- Không ngrok; không regression bằng Gmail thật.

**AC-NTF-03 vẫn NOT VERIFIED.**

## 15. Blocker, giới hạn, NOT VERIFIED

**Quyết định đã được Architect duyệt và phạm vi áp dụng**
1. D-47 thay FIFO theo `(đơn, đích)` bằng FIFO theo đơn giữa mọi đích đang bật. Ngoại lệ chuyển tiếp áp dụng theo mục 8.
2. Đích chưa triển khai → `PENDING` + `AWAITING_CONSUMER` + alert.
3. `RESERVATION_CONSUMED` = terminal `SKIPPED`.
4. VNPay checkout tắt mặc định tới P6-05.
5. Tỉnh cũ bị từ chối, không đoán.
6. Đơn baseline dùng khóa phiếu uuid5, nhận diện qua lịch sử `MIGRATION`.
7. Cờ lỗi giả lập chỉ hoạt động khi `ORDER_TEST_FAULTS_ENABLED=true` trên stack test, gồm lỗi sau TX2 và dừng worker sau HTTP.
8. Danh sách đơn của khách ẩn cả `CREATING`.
9. `ZERO_DISCOUNT` không chặn đặt hàng.
10. Replay idempotency trả `201` cũ.
11. `SMTP_ALLOWED_RECIPIENTS` và kiểm cấu hình Gmail.
12. Saga gọi TX-F khi lỗi bất ngờ. `WHERE status = 'CREATING'` loại trừ đơn đã commit TX2. Test hậu commit kiểm replay nguyên kết quả, tồn vẫn giữ và không có lệnh trả kho.
13. D-48 chốt `created_at + 30 phút` và đối soát trước job hết hạn.
14. G-05 chốt `404 ORDER_NOT_FOUND` khi khách đọc hoặc hủy đơn của người khác.

**NOT VERIFIED**
- VNPay (link, return, IPN, hết hạn) — P6-05.
- AC-VOU-02/03, AC-ORD-02 (vận đơn), AC-OBX-01/02/03 đầy đủ, AC-CAN-03 (bàn giao thật) và hoàn tiền thật chờ consumer cùng các kiểm thử P6-05/06.
- Gmail thật (AC-NTF-03, G-01…G-05); ngrok.
- AC-MIG-01: legacy `order_db` dừng có kiểm soát → PARTIAL.

**Giới hạn**
- Chưa có API Admin khóa tài khoản; test khóa dùng SQL trên stack thử.
- Mua lại (UC16, COULD) chưa làm.
- Tab Vận đơn / Thanh toán của Admin còn dùng service baseline.
- 6 cột deprecated còn trong `order_db`.

**Môi trường**
- `bs3p-p604` dùng volume kiểm sạch mới, test Mailpit trên 18025, Gateway 18080 và Prometheus 19090. Log khởi động trong `evidence/p6-04/codex_clean_stack.log` và `codex_clean_stack_final.log`.
- Bản đóng chạy trên `bs3p-p604-closure-postgres` rồi `bs3p-p604-closure-final-postgres`, opt-in D-47 và Mailpit. Xem `closure_stack.log` và `closure_final_stack.log`. Sau lượt cuối, 12 container healthy; SHA-256 khớp mã nguồn đang chạy; bật đủ bốn đích trong probe cấu hình cho tập hoãn rỗng. Xem `closure_runtime.log` và `closure_verified_files.log`.
- `bs3p-p600-legacy` đã dừng. Bản sao `order_db` ở `0002_expand`. Giữ volume gốc và volume lần thử trước.
- Bằng chứng cục bộ trong `evidence/p6-04/`. Các log hồi quy, log worker lần 1, kiểm checksum và snapshot legacy nằm ở các mục 2 và 12. Bằng chứng frontend ở mục 13 kế thừa từ lần thử trước.
- Sau hồi quy 329 PASS, cả 12 container test đều healthy. SHA-256 của mã Outbox bản đó trong Auth và Order trùng file được kiểm thử. Xem `codex_final_runtime.log` và `codex_verified_files.log`.
- Checkpoint cục bộ P6-04 nối trực tiếp từ P6-03 `1766d8b4d02914c3abf7377908ae3e2120285aa1`, gồm các file thay thế của refactor. Giữ log gốc trong thư mục bằng chứng bị Git ignore. Traceback có thể chứa thông tin xác thực. Repository lưu số liệu tổng hợp và bản đối soát đã bỏ định danh đơn/phiếu.

## Final Verdict P6-04

**CONDITIONAL PASS — DEVELOPMENT PHASE CLOSED** theo phê duyệt cuối của Software Architect ngày 01/12/2026. Phạm vi triển khai P6-04 đã được nghiệm thu, gồm D-47, D-48, G-05, Auth rollback, sửa race backoff, Order Saga, REC-01, idempotency, bảo vệ TX2 và cơ chế bảo vệ Gmail. AC-OBX-02/03 đạt trong phạm vi consumer đang hoạt động đã kiểm. AC-CHK-05 **PASS**.

Architect chấp thuận bằng chứng kết hợp: hồi quy **337 PASS, 1 FAIL, 0 SKIP, 6 XFAIL**, kiểm tập trung **42/42**, Cart **7/7**, lần lặp ca đồng thời **3/3**, Gateway **10/10** và Outbox **24/24**. Đối chiếu checksum với bằng chứng chốt xác nhận mã ứng dụng giữ nguyên, thay đổi cuối chỉ đồng bộ ca Cart trong bộ test. Giữ nguyên số liệu từng lượt chạy.

P6-00 giữ **AC-MIG-01 NOT PASSED** đến nghiệm thu tổng thể P6-10. P6-02 tiếp tục theo dõi Gmail thật và ngrok. Migration legacy P6-03 giữ **PARTIAL**. P6-05/06 hoàn tất consumer Payment/Shipping, các AC phụ thuộc và sáu XFAIL theo đặc tả. P6-10 tắt D-47, bật toàn bộ consumer và kiểm FIFO toàn aggregate trên tích hợp đầy đủ.
