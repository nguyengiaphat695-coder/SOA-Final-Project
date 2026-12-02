# BookStore3P — Kế hoạch triển khai Phase 06

> **Ngày lập:** 01/12/2026. **Trạng thái:** Software Architect đã phê duyệt [`DESIGN_REVIEW_GATE.md`](DESIGN_REVIEW_GATE.md) ngày 01/12/2026 — được phép làm **P6-00**; mỗi giai đoạn sau chỉ bắt đầu khi giai đoạn trước được nghiệm thu. Tiến độ: [`PROGRESS.md`](PROGRESS.md).
> **Căn cứ:** [`BUSINESS_RULES.md`](BUSINESS_RULES.md), [`USE_CASE_SPECIFICATION.md`](USE_CASE_SPECIFICATION.md), [`ERD_SPECIFICATION.md`](ERD_SPECIFICATION.md), [`MICROSERVICES_ARCHITECTURE.md`](MICROSERVICES_ARCHITECTURE.md), [`API_SPECIFICATION.md`](API_SPECIFICATION.md). **Baseline:** commit `dc88e72`.
> Kế hoạch **không** cấp quyền chạy migration trên dữ liệu thật, xóa volume, cấu hình credentials thật, commit hay push. Mỗi việc đó cần chủ dự án đồng ý riêng tại thời điểm làm.

## 1. Nguyên tắc

| # | Nguyên tắc |
|---|---|
| N-01 | **Từng giai đoạn nhỏ, theo thứ tự.** Một giai đoạn chỉ bắt đầu khi mọi giai đoạn nó phụ thuộc đã đạt tiêu chí thoát. Không triển khai tất cả cùng lúc |
| N-02 | **MUST trước SHOULD trước COULD** trong mọi giai đoạn. Phần SHOULD/COULD của một giai đoạn được tách thành bước cuối, bỏ qua được mà không ảnh hưởng giai đoạn sau |
| N-03 | **Hệ thống luôn chạy được.** Cuối mỗi giai đoạn: `docker compose up` thành công, healthcheck xanh, bộ test hồi quy tích lũy đều qua (giữ điều kiện trần 4.0 của phiếu chấm) |
| N-04 | **Thiết kế trước, mã sau.** Phát hiện cần đổi quy tắc/dữ liệu/API → sửa tài liệu thiết kế trước (BR → UC → ERD → kiến trúc → API), được duyệt rồi mới sửa mã |
| N-05 | **Migration an toàn:** chỉ mở rộng (thêm bảng/cột cho phép NULL, thêm ràng buộc `NOT VALID` rồi `VALIDATE`), không xóa/đổi tên cột đang dùng trong cùng bước; không tự sửa dữ liệu lệch — chỉ báo cáo (`ERD_SPECIFICATION.md` mục 10) |
| N-06 | **Không giả kết quả tích hợp.** VNPay, Gmail, ngrok chỉ được ghi VERIFIED khi có bằng chứng chạy thật (log, ảnh chụp, mã giao dịch sandbox). Test tự động dùng bộ ký giả lập với secret **test**, không thay thế V-xx/G-xx |
| N-07 | **Không có secret trong repo.** Mọi giá trị nhạy cảm chỉ ở `.env` (đã bỏ qua trong git); tài liệu và log chỉ nêu tên biến |
| N-08 | Mỗi giai đoạn gói trong một nhánh riêng; commit, push, mở PR chỉ khi chủ dự án đồng ý |
| N-09 | Từ P6-02, mỗi giai đoạn có thay đổi dữ liệu phải kèm revision Backfill + Contract cho database của mình, kiểm trên PostgreSQL thật (database phát triển và bản sao legacy) trước khi thoát giai đoạn (quyết định sau P6-00) |

## 2. Tổng quan giai đoạn và phụ thuộc

| Giai đoạn | Tên | Phụ thuộc | Use Case | Mức chủ yếu |
|---|---|---|---|---|
| P6-00 | An toàn database và migration | Gate được xác nhận | — | MUST |
| P6-01 | Nền tảng dùng chung tối thiểu (outbox lease, gọi nội bộ, lỗi chuẩn) | P6-00 | — | MUST |
| P6-02 | Auth & User, Notification | P6-01 | UC01 … UC06, UC29 | MUST (+ SHOULD: UC05, UC29) |
| P6-03 | Catalog & Inventory | P6-01 | UC07, UC17, UC18, UC19 | MUST |
| P6-04 | Cart, Voucher, Order Saga | P6-02, P6-03 | UC09, UC10, UC11, UC13, UC14, UC21, UC27 | MUST |
| P6-05 | Payment và VNPay | P6-04 | UC12, UC24, UC30, UC31 | MUST |
| P6-06 | Shipping, COD, Refund | P6-04 (P6-05 cho hoàn tiền VNPay) | UC08, UC22, UC23, UC25, UC26 | MUST |
| P6-07 | Review | P6-06 (cần đơn `DELIVERED`) | UC15, UC20 | MUST |
| P6-08 | Frontend và Admin | Lần lượt theo P6-02 … P6-07 | Giao diện của mọi UC; UC16 | MUST (+ SHOULD giao diện, COULD UC16) |
| P6-09 | Observability | P6-01 (khung), P6-04 … P6-06 (chỉ số nghiệp vụ) | UC28 | MUST kỹ thuật, SHOULD nghiệp vụ |
| P6-10 | Tích hợp và kiểm thử đầu-cuối | P6-02 … P6-09 | Toàn bộ | MUST |

```text
P6-00 → P6-01 ─┬─ P6-02 ─┐
               └─ P6-03 ─┴─ P6-04 ─┬─ P6-05 ─┐
                                   └─ P6-06 ─┴─ P6-07 ─ P6-08 ─ P6-09 ─ P6-10
```

P6-02 và P6-03 độc lập, làm song song được (khác service, khác database). P6-05 và P6-06 có thể chồng lấn một phần (COD không cần VNPay), nhưng phần hoàn tiền VNPay của P6-06 chờ P6-05. P6-08 làm dần theo từng giai đoạn nghiệp vụ, không dồn cuối.

## 3. Chiến lược kiểm thử chung

| Tầng | Công cụ | Phạm vi | Chạy khi |
|---|---|---|---|
| Đơn vị | `pytest` | Quy tắc thuần: tính tiền, voucher, chuyển trạng thái, ánh xạ mã VNPay, chữ ký HMAC với secret test | Mỗi lần sửa mã |
| Database | `pytest` + PostgreSQL 16 tạm (profile `test`, volume riêng) | DDL, CHECK (ca ở `erd/check_cases.py` chuyển sang PostgreSQL), UNIQUE một phần, trigger, cập nhật có điều kiện đồng thời | Mỗi giai đoạn có thay đổi dữ liệu |
| Hợp đồng nội bộ | `pytest` + `httpx` | Mỗi endpoint `/internal/*`: thân request/response, mã lỗi, gửi lặp trả cùng kết quả | Khi service nhận được thêm/sửa endpoint |
| Tích hợp | Docker Compose profile `test` + Mailpit | Luồng nhiều service qua Gateway; dừng/bật service để kiểm phục hồi | Cuối mỗi giai đoạn |
| Đầu-cuối | Compose đầy đủ + ngrok + VNPay Sandbox + Gmail | Kịch bản demo, V-01 … V-10, G-01 … G-03 | P6-10 (và sớm hơn khi có credentials) |

**Bộ hồi quy tích lũy:** bộ test baseline (`TESTING.md`, 14 test) + test của mọi giai đoạn đã xong. Một giai đoạn chỉ thoát khi toàn bộ bộ tích lũy qua. Mỗi `REPRO-xx` có một test tái hiện lỗi (đỏ trên baseline, xanh sau khi sửa).

## 4. Chi tiết từng giai đoạn

### P6-00. An toàn database và migration

| Mục | Nội dung |
|---|---|
| Mục tiêu | Có đường lui trước mọi thay đổi dữ liệu; chứng minh DDL thiết kế chạy được trên PostgreSQL 16 |
| Phụ thuộc | EC-01, EC-02 |
| Việc làm (theo thứ tự) | 1. Sao lưu từng database của volume hiện tại (`pg_dump` dạng custom) + checksum, lưu ngoài repo; **không xóa volume**. 2. Khôi phục bản sao lưu vào PostgreSQL tạm và so số dòng từng bảng. 3. Thêm Alembic cho từng service; `stamp` revision `0001_baseline` mô tả đúng schema hiện tại (không đổi DDL). 4. Viết DDL mục tiêu thành các revision mở rộng; chạy trên PostgreSQL tạm **trống**: 34 bảng, CHECK, chỉ mục một phần, trigger. 5. Chuyển 42 ca kiểm CHECK sang test trên PostgreSQL. 6. Chạy migration trên **bản sao** dữ liệu baseline: báo cáo lệch (ERD mục 10: ISBN, địa chỉ 3 cấp, đơn lệch trạng thái → `LEGACY_UNKNOWN`, tồn kho) — chỉ báo cáo, không tự sửa. 7. Viết quy trình đóng băng ghi và khôi phục |
| AC | AC-MIG-01 (trên bản sao); DDL chạy sạch trên PostgreSQL 16; 42/42 ca CHECK đúng trên PostgreSQL; khôi phục bản sao lưu khớp số dòng |
| Test hồi quy | Bộ baseline 14 test vẫn qua (chưa đổi mã nghiệp vụ) |
| Tiêu chí thoát | Có bản sao lưu đã kiểm khôi phục; báo cáo lệch dữ liệu được chủ dự án xem; Architect đồng ý thời điểm chạy migration thật |
| Không làm | Chạy migration trên volume đang dùng khi chưa có đồng ý; xóa/đổi tên cột cũ |

**Kết quả P6-00 (Architect, 01/12/2026): CONDITIONAL PASS** cho nền tảng database; **AC-MIG-01 NOT PASSED**. Bằng chứng: [`P6_00_VERIFICATION_REPORT.md`](P6_00_VERIFICATION_REPORT.md).

**Quyết định về dữ liệu legacy (bắt buộc cho mọi revision chuyển dữ liệu sau này):**

| Chủ đề | Quyết định |
|---|---|
| ISBN | Dữ liệu demo **mới**: ưu tiên ISBN thật khớp tên sách, tác giả, NXB, ấn bản; dữ liệu minh họa phải ghi rõ; **không** gán ISBN tự tạo cho sách có thật. 64 ISBN legacy sai checksum: **chưa** sửa |
| Hai biến động giữ kho mồ côi (REPRO-11) | Bảo tồn; không tự cộng tồn; chỉ điều chỉnh sau kiểm kê, có căn cứ, lý do, chứng từ |
| Hai đơn VNPay `PAID` chỉ có bằng chứng Return URL | Khi chuyển dữ liệu: `UNCERTAIN`; không tự chốt `PAID`/`FAILED`; bảo tồn bằng chứng lịch sử |
| 19 điều chỉnh tồn thiếu lý do | Không tự tạo lý do |
| Tồn đầu kỳ của 59 sách | Dòng số dư mở đầu migration phải **phân biệt rõ** với chứng từ nhập hàng thực tế (mã chứng từ riêng, ví dụ `MIGRATION-OPENING-BALANCE`, ghi chú nguồn) |

**Chiến lược migration: Expand → Backfill → Contract**

| Database | Backfill + Contract làm cùng giai đoạn | Kiểm |
|---|---|---|
| auth_db | P6-02 | Revision chạy trên PostgreSQL thật, trên database phát triển **và** bản sao legacy, ngay trong giai đoạn |
| catalog_db | P6-03 (phiếu giữ kho tái tạo từ đơn: P6-04) | Như trên |
| order_db | P6-04 | Như trên |
| payment_db | P6-05 | Như trên |
| shipping_db | P6-06 | Như trên |
| Toàn bộ | P6-10: diễn tập migration tổng thể + kiểm phục hồi | AC-MIG-01 chỉ PASS khi đủ bằng chứng |

Không dồn kiểm thử migration đến cuối dự án.

**Môi trường:** *legacy* = volume dữ liệu cũ (`bs3p-sectest_postgres_data` và bản sao `bs3p-p600-legacy-copy`) — chỉ dùng để diễn tập và audit, **không** xóa, **không** ghi đè. *Development/demo* = database/volume **mới, riêng biệt**, dựng bằng `alembic upgrade head` + seed chuẩn hóa — được phép tạo để phát triển các giai đoạn tiếp theo.

### P6-01. Nền tảng dùng chung tối thiểu

| Mục | Nội dung |
|---|---|
| Mục tiêu | Thành phần mà mọi service dùng lại, làm một lần, kiểm kỹ một lần |
| Phụ thuộc | P6-00 |
| Việc làm | 1. Định dạng lỗi chuẩn (`API_SPECIFICATION.md` mục 1), `X-Request-ID` (nhận từ Gateway, truyền tiếp). 2. Kiểm token nội bộ (`X-Internal-Token` so sánh thời gian hằng) + danh sách bên gọi theo endpoint; kiểm JWT + vai trò. 3. Thư viện outbox: ghi sự kiện với `aggregate_seq = MAX + 1` dưới khóa đối tượng; worker **lease** đúng ARCH §6.2 (nhận việc đầu hàng đợi, gửi ngoài transaction, ghi kết quả theo `claim_token`, lùi dần, `SKIPPED` cho thư token hết hạn, xóa dữ liệu nhạy cảm). 4. Khung metric Prometheus (HTTP, outbox tồn đọng, tuổi sự kiện `PENDING` lâu nhất). 5. Gateway: chặn `/internal/*`, ghi access log bằng `$uri` (không query string), tuyến theo ARCH §4.2 |
| AC | AC-OBX-02, AC-OBX-03 (trên service mẫu); `/internal/*` qua Gateway → `403`; access log không có query string |
| Test hồi quy | Test đồng thời: 2 worker, 1 000 sự kiện trên 50 đối tượng → mỗi sự kiện gửi ≥ 1 lần, thứ tự theo `aggregate_seq` giữ trong từng đối tượng; giết worker giữa lúc gửi → sự kiện được gửi lại sau khi lease hết hạn; kết quả của worker cũ không ghi đè |
| Điểm phải kiểm thêm (Architect, 01/12/2026) | Lease của **một lô** sự kiện có thể hết hạn trước khi worker gửi hết lô → lease theo từng sự kiện hoặc gia hạn, kiểm bằng worker chậm; nhiều worker; request trùng đến **muộn** (sau khi sự kiện kế tiếp đã được xử lý) và thứ tự tác động tại bên nhận; không giữ khóa khi gọi mạng; nêu rõ giới hạn xác thực service khi dùng chung một token nội bộ (không phân biệt được bên gọi nếu token lộ) |
| Tiêu chí thoát | Thư viện có test riêng; bộ tích lũy qua |

### P6-02. Auth & User, Notification

| Mục | Nội dung |
|---|---|
| Mục tiêu | Tài khoản an toàn; thư đi qua outbox → Notification → SMTP; API hồ sơ checkout cho Order |
| Phụ thuộc | P6-01 |
| Việc làm (MUST) | 1. Đăng ký chưa xác minh + token chỉ lưu hash + outbox thư (UC01). 2. Trang `verify-email.html` đọc token từ **fragment**, gửi trong thân `POST`, `Referrer-Policy: no-referrer` (UC02). 3. Gửi lại thư: vô hiệu token cũ → sự kiện hủy → token mới → thư mới trong một transaction. 4. Đăng nhập, khóa tài khoản, giới hạn tần suất; refresh xoay vòng (UNIQUE `previous_session_id`), đăng xuất (UC03). 5. Quên/đặt lại mật khẩu, thu hồi mọi phiên, thứ tự khóa `users` → `refresh_sessions` (UC04). 6. Hồ sơ, sổ địa chỉ ≤ 10, đúng một mặc định (UC06). 7. `POST /internal/users/{user_id}/checkout-profile` (S9). 8. Notification service mới: nhận thư (UNIQUE `event_key`), lệnh hủy + dấu đã hủy, worker SMTP thử lại 1/5/15/30/60 phút, kiểm lại token trước khi gửi, xóa `secret_link`, `Message-ID` theo `event_key`; Mailpit ở profile `test` |
| Việc làm (SHOULD) | 9. Đổi mật khẩu (UC05). 10. Admin xem và gửi lại thư lỗi (UC29) |
| AC | AC-AUTH-01 … 09, AC-NTF-01 … 08 (AC-NTF-03 cần Gmail thật — NOT VERIFIED nếu chưa có), AC-OBX-01 (dấu đã hủy ở Notification), AC-CHK-05 (phần Auth: hồ sơ checkout trả đúng/sai chủ) |
| Test hồi quy | TC-02, TC-03 baseline; quét log + access log + payload outbox sau đăng ký/đặt lại → không có token (AC-NTF-08); làm mới song song với đặt lại mật khẩu (AC-AUTH-09) |
| Điểm phải kiểm thêm (Architect, 01/12/2026) | Cạnh tranh giữa worker SMTP và lệnh hủy thư; không giữ transaction dài qua lời gọi SMTP; token bị thay thế không dùng được; không log token hay thân request nhạy cảm; cookie refresh hoạt động trên localhost (HTTP) và URL công khai HTTPS (thuộc tính `Secure`, `SameSite`) |
| Tiêu chí thoát | Đăng ký → thư trong Mailpit → xác minh qua Gateway chạy được; G-01 … G-03 chạy nếu đã có tài khoản Gmail, nếu chưa ghi NOT VERIFIED |

### P6-03. Catalog & Inventory

| Mục | Nội dung |
|---|---|
| Mục tiêu | Danh mục đúng dữ liệu; tồn kho không bao giờ âm; giữ kho theo mã đơn idempotent |
| Phụ thuộc | P6-01 (song song được với P6-02) |
| Việc làm (MUST) | 1. ISBN chuẩn hóa + checksum + duy nhất (D-02, migration ISBN theo ERD mục 10.3). 2. Tác giả/người dịch `authors` + `book_authors`, thể loại/NXB duy nhất không phân biệt hoa thường. 3. Ngừng/mở bán; danh sách, tìm, lọc, sắp xếp ≤ 50/trang chỉ sách `ACTIVE` (UC07, UC17). 4. Nhập kho có chứng từ (UC18); điều chỉnh có mã lý do + ghi chú, kiểm kê (UC19). 5. API nội bộ: tra cứu nhiều sách (S1); giữ kho tất cả-hoặc-không, khóa sách theo thứ tự mã (S2); trả (dấu đã hủy), tiêu thụ, đã giao, nhập lại hàng hoàn (A2) |
| Việc làm (SHOULD) | 6. Sách mới/nổi bật/bán chạy; cảnh báo tồn thấp; tìm mở rộng |
| AC | AC-CAT-01 … 04, AC-SRC-01 … 04, AC-INV-01 … 03, AC-INV-05, AC-INV-06, AC-INV-10, AC-INV-11 (AC-INV-04, 07, 08, 09 hoàn tất ở P6-04/P6-06 khi có bên gọi) |
| Test hồi quy | REPRO-09 (chuỗi tồn kho đúng `[10, 8, 8, 8, 10]`); 20 lệnh giữ đồng thời cho 1 sách tồn 5 → đúng 5 thành công, tồn không âm; lệnh trả đến trước lệnh giữ → lệnh giữ bị từ chối; TC-05 baseline |
| Tiêu chí thoát | Bộ tích lũy qua; số liệu tồn khớp sổ biến động |

### P6-04. Cart, Voucher, Order Saga

| Mục | Nội dung |
|---|---|
| Mục tiêu | Đặt hàng COD đúng số tiền khách đồng ý; bù trừ bền vững; hủy đơn đúng thứ tự |
| Phụ thuộc | P6-02 (S9), P6-03 (S1, S2) |
| Việc làm (MUST) | 1. Giỏ hàng, trạng thái dòng qua S1 (UC09). 2. Voucher: Admin tạo/sửa (UC27), áp mã (UC11), bộ đếm + cập nhật có điều kiện, mức giảm 0 không tạo lượt. 3. `POST /internal/shipping-quotes` ở Shipping (S3, chỉ đọc cấu hình — phần còn lại của Shipping ở P6-06). 4. Xem trước checkout (gọi S9, trả `address_version`). 5. `POST /api/v1/orders`: bước 0 S9 → TX1 → S2 → voucher → S3 → so sánh → **TX2 hoặc TX-F** (cùng `WHERE status = 'CREATING'`), `Idempotency-Key`. 6. Worker REC-01 thực hiện đúng TX-F. 7. Đơn của tôi, chi tiết, lịch sử (UC13). 8. Hủy đơn: khóa dòng đơn, outbox trả kho → hủy vận đơn → hủy COD/yêu cầu hoàn → thư (UC14); Admin xử lý/hủy đơn (UC21). 9. Bảng `order_refund_requests` và việc ghi yêu cầu hoàn cùng transaction với outbox |
| AC | AC-CART-01/02, AC-CHK-01 … 06, AC-VOU-01 … 08, AC-ORD-01 … 03, AC-CAN-01 … 03, AC-INV-07, AC-INV-08, AC-INV-09, AC-SHP-05, AC-OBX-01 (phía Order), AC-OBX-02 (chuỗi sự kiện hủy) |
| Test hồi quy | REPRO-01 (giá đổi → `409`), REPRO-02 (sách ngừng bán hiển thị trong giỏ), REPRO-03 (hai checkout đồng thời → 1 đơn), REPRO-04 (cùng khóa sau `FAILED` → 1 Saga), REPRO-11 (Order chết sau giữ kho → `FAILED`, tồn trở lại); dừng Catalog khi đặt hàng → `503`, lệnh trả kho chờ trong outbox rồi được gửi (AC-CHK-06); ép Saga và worker cùng chạy → không bao giờ vừa `FAILED` vừa `CONFIRMED`; TC-06, TC-13, TC-14 baseline |
| Tiêu chí thoát | Đơn COD tạo được qua Gateway; sự kiện tạo COD/vận đơn nằm `PENDING` trong outbox chờ P6-06 mà không mất; đo thời gian request xấu nhất ≤ 30 s |

**Đóng P6-04 theo N-04.** Áp dụng D-47 và D-48 trong Design Review Gate §0.1. Kiểm FIFO theo đơn giữa các đích đang bật, khi lỗi/retry/lease, khi bật lại đích, khi hai worker tranh claim và khi Order chết sau HTTP đến consumer thật. Phần tích hợp chưa có consumer dùng test phía phát và giữ trạng thái chưa kiểm chứng phía nhận. Dữ liệu legacy tiếp tục đối soát trước khi bật job hết hạn. P6-10 phải tắt `ORDER_OUTBOX_ALLOW_DISABLED_CONSUMERS` và bật mọi consumer theo thiết kế.

**Architect, 01/12/2026 — CONDITIONAL PASS — DEVELOPMENT PHASE CLOSED.** AC-CHK-05 **PASS** hoàn chỉnh tại P6-04 (Auth S9 và kiểm trước TX1 của Order). AC-OBX-02/03 đạt với consumer đang hoạt động đã kiểm chứng. Hồi quy 337 PASS, 1 FAIL, 0 SKIP, 6 XFAIL được chấp thuận cùng kiểm tập trung 42/42, Cart sau đồng bộ test 7/7, ca đồng thời lặp 3/3, Gateway 10/10 và Outbox 24/24. [Báo cáo nghiệm thu](P6_04_VERIFICATION_REPORT.md)

P6-05/06 chịu trách nhiệm triển khai và kiểm consumer Payment/Shipping, các AC phụ thuộc, cùng FIFO toàn aggregate khi đủ consumer. P6-02 tiếp tục theo dõi Gmail thật và ngrok. Migration Catalog legacy P6-03 giữ **PARTIAL**. AC-MIG-01 của P6-00 giữ **NOT PASSED** đến khi có bằng chứng nghiệm thu tổng thể ở P6-10.

| Test `XFAIL(strict)` tạm giữ | Phase chịu trách nhiệm và kỳ vọng khi gỡ |
|---|---|
| `test_cod_delivery_lifecycle_after_shipping` | P6-06. Shipping tiêu thụ `CREATE_SHIPMENT`, bàn giao và giao hàng theo trạng thái; xác minh COD và tồn thực tế. |
| `test_vnpay_invalid_signature_rejected` | P6-05. IPN sai chữ ký bị từ chối, không ghi tác động. |
| `test_vnpay_ipn_success_creates_shipment_and_is_idempotent` | P6-05 kiểm IPN lặp và phát đúng một lệnh vận đơn. P6-06 kiểm lệnh tạo vận đơn có đúng một tác động. |
| `test_vnpay_return_url_success_confirms_order` | P6-05 thay kỳ vọng baseline. Return chỉ đọc, không tự chuyển trạng thái thanh toán hoặc đơn. |
| `test_vnpay_failed_callback_cancels_order_and_releases_stock` | P6-05 kiểm riêng kết quả lần thử, trạng thái đơn, ân hạn và kết quả QueryDR theo BR-PAY/RCN. IPN thất bại không tự hủy đơn. |
| `test_customer_cannot_cancel_paid_vnpay` | P6-05 kiểm quy tắc cho phép khách hủy đơn đã trả khi `CONFIRMED` trước `PROCESSING`, ghi đúng một yêu cầu hoàn. P6-06 kiểm tác động hoàn tiền ở consumer. |

Gỡ `XFAIL` khi nghiệp vụ và bằng chứng tương ứng hoàn tất. Trong P6-04 giữ đủ sáu test, không tính vào PASS.

### P6-05. Payment và VNPay

Bằng chứng và quyết định của Architect ngày 02/12/2026 thuộc [báo cáo nghiệm thu P6-05](P6_05_FINAL_ACCEPTANCE_REPORT.md). P6-10 kiểm tiếp QueryDR với VNPay, phạm vi E-28, các ca Sandbox còn mở và AC-MIG-01.

| Mục | Nội dung |
|---|---|
| Mục tiêu | Thanh toán VNPay chỉ ghi nhận bằng bằng chứng đã xác minh; không bao giờ vừa hủy vừa xác nhận; không thu trùng |
| Phụ thuộc | P6-04 |
| Việc làm (MUST) | 1. Lần thử: một lần thử mở mỗi đơn, `txn_ref` mới, hạn = min(+15 phút, T0+30), ký URL PAY (HMAC-SHA512), allowlist URL PAY chính xác theo BR-PAY-04 (S4, X1). 2. IPN: `97/01/04/02/00/99`, ánh xạ BR-PAY-07 (mã `07` → `UNCERTAIN`), ghi lần thử + outbox trong một transaction (X2). 3. Return URL chỉ kiểm chữ ký và đọc. 4. QueryDR + worker đối soát (REC-07/08) — chữ ký phản hồi chỉ dùng khi kiểm được (O-06). 5. Sự kiện `payment-events` → Order: lần được tính / khoản dư / `order_refund_requests`, khóa dòng đơn, các tình huống P1 … P9 (ARCH §6.5). 6. Worker hết hạn T0+30/T0+35 + S5 (UC30, UC31). 7. Admin đối soát, chốt thủ công kèm bằng chứng, xác nhận cờ (UC24). 8. `POST /internal/refunds` (UNIQUE `attempt_id`). **Bổ sung theo Design Review Gate §0.2:** 9. `payment_db` `0003_contract`: lưu trữ legacy chỉ đọc, downgrade an toàn, migration guard, bỏ `create_all` (D-52, D-53, D-57). 10. Consumer `CREATE_COD`/`CANCEL_COD` idempotent, dấu đã hủy (D-50; chuyển từ P6-06). 11. Thư `PAYMENT_CONFIRMED`, `REFUND_REQUESTED` ở Notification (D-51). 12. Quy tắc bằng chứng thanh toán D-58 và QueryDR D-55 (cờ `VNPAY_QUERYDR_TRUSTED`). 13. Idempotency S4 theo D-54 (**APPROVED**). 14. Sửa tối thiểu frontend bị ảnh hưởng: nút "Thanh toán", trang kết quả chỉ đọc, tab Admin không gọi API đã xóa (D-60) |
| AC | AC-PAY-01 … 04, AC-PAY-06 … 09, AC-PAY-11, AC-PAY-12 (phía Payment), AC-PAY-13, AC-PAY-14, AC-PAY-15 (theo D-54), AC-RCN-01 … 07 (AC-RCN-05 cần sandbox thật), AC-CHK-04, AC-VOU-02 (chuyển từ P6-04), AC-COD-03, AC-NTF-09 |
| Test hồi quy | REPRO-06 (hủy rồi IPN thành công → khoản dư, hoàn đúng một lần), REPRO-12 (nút "Thanh toán", domain đúng, đơn hết hạn trả kho); P1 … P13 bằng IPN/QueryDR giả lập ký bằng secret **test**; gửi IPN lặp 10 lần → một tác động; dừng Order khi IPN → IPN vẫn `00`, đơn cập nhật sau khi Order chạy lại; năm `XFAIL(strict)` của P6-05 xử lý theo D-59. Ma trận đầy đủ: `P6_05_PRE_IMPLEMENTATION_REVIEW.md` mục 10 |
| Điểm phải kiểm thêm (Architect, 01/12/2026) | Hợp đồng S5 đã thống nhất theo D-49 (API 2.4, ARCH 5.4, SEQ-04 trong draw.io; PNG/PDF của SEQ-04 cần xuất lại). Kết quả đối soát có `attempt_id`, trạng thái, số tiền và căn cứ. QueryDR Sandbox phải kiểm chứng thật trước khi đánh dấu VERIFIED. Ưu tiên kiểm lại credentials Sandbox human operator đang giữ từ bài Seminar trước khi nghĩ tới đăng ký mới |
| Tiêu chí thoát | Luồng VNPay chạy với bộ ký giả lập; V-00 … V-11 chạy nếu credentials Sandbox còn hiệu lực, nếu chưa ghi **NOT VERIFIED**. Điều kiện PASS / CONDITIONAL PASS: `P6_05_PRE_IMPLEMENTATION_REVIEW.md` mục 12 |

### P6-06. Shipping, COD, Refund

| Mục | Nội dung |
|---|---|
| Mục tiêu | Vòng đời giao hàng mô phỏng đầy đủ; COD chỉ thu khi giao; hoàn tiền mô phỏng đúng một lần |
| Phụ thuộc | P6-04; P6-05 cho hoàn tiền đơn VNPay |
| Việc làm (MUST) | 1. Vận đơn: tạo/hủy (dấu đã hủy), bàn giao hỏi Order (S7), hành trình, giao thất bại tối đa 3 lần/`REFUSED`, chuyển hoàn (S8), `RETURNED` (UC22). 2. Tra vận đơn công khai chỉ cột công khai, giới hạn tần suất (UC08). 3. COD: thu khi `DELIVERED`, đối soát, UI (UC25). Consumer tạo/hủy COD đã chuyển sang P6-05 (D-50). 4. Nhận hàng hoàn: kiểm từng dòng nhập lại/ghi hỏng → Catalog, vận đơn, hoàn tiền hoặc hủy COD (UC23). 5. Admin ghi nhận hoàn tất hoàn tiền (mô phỏng) → `REFUND_COMPLETED` → `order_refund_requests` (UC26) |
| AC | AC-SHP-01 … 04, AC-SHP-06, AC-COD-01/02, AC-REF-01/02, AC-PAY-05, AC-PAY-10, AC-INV-04, AC-OBX-01 (hủy trước tạo vận đơn) |
| Test hồi quy | REPRO-05 (không xác nhận COD trước giao), REPRO-07 (đơn VNPay đã trả bị hoàn → `RETURNED`, hoàn tiền, nhập kho sau kiểm), REPRO-08 (Shipping ngừng khi IPN → vận đơn được tạo khi Shipping sống lại), REPRO-10 (tra vận đơn không lộ dữ liệu cá nhân); gửi lặp mọi lệnh outbox → không nhập kho hai lần, không hoàn hai lần |
| Tiêu chí thoát | Chuỗi COD: đặt → bàn giao → giao → thu → đối soát chạy qua Gateway; chuỗi hoàn hàng chạy đủ |

[Báo cáo kiểm chứng P6-06](P6_06_VERIFICATION_REPORT.md) ghi kết quả development/demo. Việc chạy full regression, kiểm toàn bộ hợp đồng FIFO ở môi trường nghiệm thu và diễn tập migration trên bản sao legacy tiếp tục ở P6-10.

### P6-07. Review

| Mục | Nội dung |
|---|---|
| Mục tiêu | Chỉ người đã nhận sách mới đánh giá; kiểm duyệt không bị né |
| Phụ thuộc | P6-06 (đơn `DELIVERED`) |
| Việc làm (MUST) | 1. Viết/sửa/xóa mềm đánh giá, quyền qua S6 (Order ngừng → `503`) (UC15). 2. Admin ẩn (bắt buộc lý do)/hiện lại (UC20). 3. Điểm trung bình, chỉ dữ liệu công khai |
| AC | AC-REV-01 … 07 |
| Test hồi quy | Khách chưa nhận hàng → `403`; đánh giá đang ẩn không xóa/viết mới được |
| Tiêu chí thoát | AC-REV-01…07 và hồi quy trực tiếp qua. Full regression liên phase ở P6-10 |

[Báo cáo kiểm chứng P6-07](P6_07_VERIFICATION_REPORT.md) ghi bằng chứng QA và các điều kiện còn mở.

### P6-08. Frontend và Admin

| Mục | Nội dung |
|---|---|
| Mục tiêu | Mọi luồng MUST làm được trên giao diện; Admin có hàng đợi việc |
| Phụ thuộc | Làm dần theo P6-02 … P6-07 |
| Việc làm | MUST: 1. Trang tài khoản, xác minh/đặt lại mật khẩu (token ở fragment). 2. Danh mục, giỏ, thanh toán (hiển thị lại giá/phí/địa chỉ khi `409`), đơn của tôi, thanh toán lại. 3. Trang kết quả VNPay chỉ đọc trạng thái. 4. Admin: sách, kho, đơn, vận đơn, COD, hoàn tiền, đối soát, voucher, đánh giá; hàng đợi việc (BR-ADM-03). SHOULD: 5. Giao diện responsive. COULD: 6. Mua lại đơn cũ (UC16) |
| AC | AC-ADM-01, AC-UX-01, AC-ORD-04 (COULD) |
| Test hồi quy | Kịch bản giao diện chính (thủ công có checklist hoặc tự động nếu kịp); không có token trong URL query |
| Tiêu chí thoát | Kịch bản demo chạy hết trên giao diện |

### P6-09. Observability

| Mục | Nội dung |
|---|---|
| Mục tiêu | Người vận hành thấy ngay chỗ cần can thiệp |
| Phụ thuộc | P6-01 (khung), P6-04 … P6-06 (chỉ số nghiệp vụ) |
| Việc làm | MUST: 1. Metric kỹ thuật mọi service (yêu cầu, lỗi, độ trễ), scrape qua Prometheus. 2. Log JSON có `request_id`, không PII/token. SHOULD: 3. Chỉ số nghiệp vụ: đơn `CREATING` treo, outbox tồn đọng và tuổi sự kiện lâu nhất, lần thử `UNCERTAIN`, thư `FAILED`, hoàn tiền chờ, COD chưa đối soát. 4. Dashboard Grafana kỹ thuật + nghiệp vụ. 5. Dashboard quản trị (UC28) từ API tóm tắt của từng service |
| AC | AC-OBS-01, AC-RPT-01/02 |
| Test hồi quy | Dừng Catalog → chỉ số outbox tồn đọng tăng và về 0 sau khi Catalog sống lại |
| Tiêu chí thoát | Dashboard hiển thị số liệu thật từ kịch bản P6-10 |

### P6-10. Tích hợp và kiểm thử đầu-cuối

| Mục | Nội dung |
|---|---|
| Mục tiêu | Chứng minh hệ thống chạy thật từ Internet, với VNPay Sandbox và Gmail thật; chuẩn bị demo |
| Phụ thuộc | P6-02 … P6-09 |
| Việc làm | 1. Profile `public`: ngrok → Gateway; tắt trang inspect của ngrok; cập nhật `PUBLIC_BASE_URL` và IPN URL. 2. V-01 … V-10 với credentials sandbox (đóng O-06, E-28 nếu có bằng chứng). 3. G-01 … G-03 với Gmail thật. 4. Kịch bản đầu-cuối: COD trọn vòng; VNPay trọn vòng; hủy và hoàn tiền; giao thất bại và hoàn hàng. 5. Kiểm thử sự cố: dừng Catalog khi đặt hàng, dừng Order khi IPN, giết worker outbox khi đang gửi, dừng Notification. 6. Diễn tập migration trên bản sao dữ liệu baseline + khôi phục. 7. Cập nhật README, tài liệu triển khai, kịch bản demo |
| AC | AC-OPS-01, AC-API-01, AC-NTF-03, AC-RCN-05, AC-MIG-01 (diễn tập), cùng toàn bộ AC của P6-02 … P6-09 chạy lại trên môi trường đầy đủ |
| Test hồi quy | REPRO-01 … REPRO-12 toàn bộ; bộ tích lũy đầy đủ |
| Tiêu chí thoát | Mọi AC MUST qua; mọi mục NOT VERIFIED hoặc đã có bằng chứng, hoặc được ghi rõ lý do chưa kiểm; chủ dự án duyệt trước demo |

**Điều kiện nghiệm thu tích hợp:** tắt `ORDER_OUTBOX_ALLOW_DISABLED_CONSUMERS`, bật toàn bộ consumer theo thiết kế và kiểm FIFO toàn aggregate trên các luồng thật. Xác minh AC-MIG-01 trên bản sao legacy và ghi bằng chứng Gmail thật, ngrok, Payment và Shipping.

## 5. Bảng REPRO → giai đoạn

| REPRO | Giai đoạn sửa | Kiểm lại ở |
|---|---|---|
| REPRO-01 | P6-04 | P6-10 |
| REPRO-02 | P6-04 | P6-10 |
| REPRO-03 | P6-04 | P6-10 |
| REPRO-04 | P6-04 | P6-10 |
| REPRO-05 | P6-06 | P6-10 |
| REPRO-06 | P6-05 | P6-10 |
| REPRO-07 | P6-06 | P6-10 |
| REPRO-08 | P6-01 (outbox) → P6-06 | P6-10 |
| REPRO-09 | P6-03 | P6-10 |
| REPRO-10 | P6-06 | P6-10 |
| REPRO-11 | P6-04 | P6-10 |
| REPRO-12 | P6-05 | P6-10 |

## 6. Điều chưa quyết và cách xử lý trong Phase 06

| Mục | Ảnh hưởng | Xử lý |
|---|---|---|
| O-05 công nghệ seminar: VNPay Sandbox, Python/FastAPI (đã xác nhận; tham khảo `FogzxJE/vnpay-sandbox-python`) | Không chặn P6-00 … P6-05 | Credentials do operator giữ, NOT VERIFIED; kiểm thật theo V-xx (P6-05 mục 13), IPN công khai ở P6-10 |
| O-06 chữ ký QueryDR | Đối soát tự động có thể phải giữ `UNCERTAIN` lâu hơn | Đóng bằng V-05; trước đó không ghi nhận tiền dựa trên QueryDR chưa kiểm được chữ ký |
| E-28 tính duy nhất `vnp_TransactionNo` | Chỉ mục thường + cờ `CONFLICT` | Đóng bằng V-10 |
| Credentials VNPay, Gmail, ngrok | V-xx, G-xx, AC-NTF-03, AC-RCN-05, AC-OPS-01 | Chủ dự án cung cấp vào `.env`; chưa có thì ghi NOT VERIFIED |
| Xác nhận phạm vi của giảng viên | Chưa có | Không tuyên bố đã duyệt; điều chỉnh tài liệu thiết kế trước nếu có phản hồi |
