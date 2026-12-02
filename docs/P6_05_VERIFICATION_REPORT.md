# BookStore3P — Báo cáo kiểm chứng P6-05

Ngày 01/12/2026 · Closure 02/12/2026 · Payment và VNPay Sandbox · Chờ Architect review

Bằng chứng merchant mới và kết quả nghiệm thu trên working tree hiện tại nằm trong [báo cáo nghiệm thu P6-05](P6_05_FINAL_ACCEPTANCE_REPORT.md). Các bảng kiểm và kết quả dưới đây thuộc những lượt triển khai và closure trước.

## 1. Baseline Git và thay đổi

- Nhánh `main`, HEAD `e453b4aeee07d3c7272eddbf508b56e6f2faf4f0`. Workspace lúc nhận có các sửa đổi thiết kế, tài liệu Gmail, sơ đồ SEQ-04 và evidence cục bộ. Giữ các sửa đổi đó.
- Thay đổi của P6-05 gồm Payment migration, cổng VNPay, Order, Notification, cấu hình test, frontend và kiểm thử. Nguồn ERD-00/04 cập nhật cùng quyết định thiết kế. Không stage, commit hoặc push.
- PostgreSQL contract, bản sao legacy, stack đối chiếu P6-04 và stack P6-05 dùng volume riêng. Volume evidence legacy chỉ được mount đọc để tạo bản sao. Bộ chạy dùng Mailpit, merchant và khóa `TESTONLY`. Gmail thật vẫn thuộc kết quả localhost của P6-02.
- Lượt pytest DB đầu dùng fixture cũ có mặc định đọc tệp `.env`. Kiểm Order chạy trực tiếp ban đầu cũng kế thừa cấu hình đọc file của Order. Đã bỏ mặc định đó ở fixture chung và các lượt tiếp theo dùng file test riêng. Không in giá trị, sửa file cấu hình của người vận hành hay dùng dữ liệu đó để gọi VNPay.

## 2. Quyết định đã triển khai

| Quyết định | Phạm vi thay đổi |
|---|---|
| D-49, D-56, D-57 | S5 đọc một snapshot, chỉ chọn lần thử PAID có căn cứ. UC30 khóa lại Order trước khi xác nhận hoặc hủy và tái dùng thủ tục xử lý ATTEMPT_PAID. Cờ hết hạn mặc định tắt. |
| D-50, D-47 | Tạo/hủy COD và yêu cầu hoàn tiền idempotent. Payment được bật trên stack test sau khi ba tuyến được kiểm tập trung. Shipping tiếp tục để hàng đợi hoãn. |
| D-51 | Hai template thư, khóa thư hoàn tiền theo đơn và attempt để retry không gửi trùng và nhiều khoản hoàn vẫn có thông báo riêng. |
| D-52, D-53 | Alembic 0003, guard đúng database và không tự stamp DB baseline. Hai archive chỉ đọc. Downgrade so sánh đầy đủ các dòng backfill. |
| D-54 | Ánh xạ S4 theo đơn, FK kép, fingerprint không gồm IP, replay trạng thái hiện tại, không trả URL khi cửa sổ đã đóng hoặc toàn đơn đã có tiền. |
| D-55 | QueryDR ký và diễn giải riêng, một claim bền vững cho bốn luồng, lỗi 94 hoãn ít nhất 5 phút, mặc định chưa tin kết quả. |
| D-58, D-59 | Quy tắc xác minh/bằng chứng, chống trùng số giao dịch, URL Sandbox được giới hạn, cập nhật kế hoạch test và bằng chứng trước/sau. |
| D-60 | FIFO ở bên gửi. Order chấp nhận số thứ tự có khoảng trống. Frontend dùng API thử lại, kết quả và hàng đợi mới. |

## 3. Ma trận yêu cầu, code và bằng chứng

| Yêu cầu / AC | Code | Kiểm thử và bằng chứng |
|---|---|---|
| T-M01–09, T-D01–06, D-52/53/54/57 | `services/payment-service/migrations/`, `app/migrate.py`, `infra/db/target/` | `tests/db/test_payment_migration.py`, `test_target_schema.py`, `test_migrations.py`, mục 4 và 9 |
| T-U01–12, D-58 | `services/payment-service/app/vnpay.py` | `tests/p605/test_vnpay_vectors.py`, vector OpenSSL và mục 5 |
| AC-PAY-01/03/07/08/09/13/14/15, T-C01–09, T-I01–16/30/31 | `app/attempts.py`, `app/routers/payments.py`, `app/routers/internal.py` | `tests/test_04_vnpay_flow.py` và `tests/p605/test_payment_e2e.py`, mục 5 và 6 |
| AC-PAY-04/06/11, AC-RCN-06, AC-VOU-02 | `services/order-service/app/payments.py`, `orders.py`, `events.py` | `tests/p605/test_payment_e2e.py`, `tests/p604/test_orders.py`, mục 5, 6 và 8 |
| AC-RCN-01–04/07, T-I21–24/32 | `services/payment-service/app/reconcile.py`, `vnpay.py`, `services/order-service/app/payments.py` | Claim/rate limit, 91, 94, chữ ký sai, phản hồi muộn và hết hạn ở `tests/p605/test_payment_e2e.py` |
| UC24, T-I25–28 | `services/payment-service/app/routers/admin.py` | Kiểm tập trung UC24, xung đột với IPN/QueryDR ở `tests/p605/test_payment_e2e.py` |
| AC-COD-03, AC-NTF-09, yêu cầu hoàn và D-47 | `app/consumers.py`, `services/order-service/app/events.py`, `orders.py`, `services/notification-service/app/templates.py` | Kiểm ba tuyến, tombstone, số tiền hoàn, thư và thứ tự trong `tests/p605/test_payment_e2e.py`, `tests/test_05_cancel_idor.py` |
| T-F01–03, AC-PAY-12, T-S01–04 | `frontend/js/{orders,payment-result,admin}.js`, `infra/nginx/nginx.conf`, `app/config.py` | Kiểm cú pháp JS, API qua Gateway, IDOR và log. Bằng chứng trực quan theo mục 12. |

## 4. Migration database

- Lượt DB tập trung ban đầu trên PostgreSQL 16.16 đạt **108 PASS**. Bao gồm database mới, upgrade–downgrade–upgrade, FK khóa yêu cầu với đúng đơn, unique lần thử mở, unique số giao dịch, các archive chỉ đọc, giữ nội dung fixture legacy và từ chối downgrade khi dòng backfill cùng UUID đã lệch, bị xóa hoặc đã phát sinh dữ liệu.
- Backfill bảo toàn UUID và thời gian CreateDate/ExpireDate đọc được từ URL đã lưu. Chữ ký cũ chưa có bằng chứng về merchant nên các lần thử VNPay đi vào UNCERTAIN, không sinh ATTEMPT_PAID. COD CANCELLED chỉ được backfill khi có đúng một log legacy `CANCEL` hợp lệ; `cancelled_at` lấy từ thời điểm của log đó, không dùng `updated_at` (quyết định Architect 02/12/2026, mục 14, C03-R). Thiếu hoặc mâu thuẫn bằng chứng thì migration dừng, không thay đổi gì. COD PAID đòi bản xuất Shipping đã duyệt. Có thể truyền file JSON export vào Alembic bằng `-x payment_shipping_evidence=<path>`. Mỗi dòng gồm `order_id`, `status` và `delivered_at` có múi giờ khi DELIVERED. Downgrade có COD backfill từ export cần chính dữ liệu đó để so khớp.
- Bản sao `bs3p-p605-legacy-rehearsal-postgres` dừng ở 0002_expand do **2 COD PAID thiếu bằng chứng Shipping**. Không tạo dòng trong `payment_attempts` hoặc `cod_records`. Cùng hàm băm SHA-256 theo từng dòng JSONB, sắp UUID, múi giờ UTC. Giá trị sau được đọc lại độc lập trên bản sao.

| Bảng | Trước và sau | SHA-256 trùng trước/sau |
|---|---:|---|
| payments | 16 | `1a2a8210a4f88e57bc5c549967da78e052bf7920880b15a40d1372fa700a28c9` |
| payment_logs | 34 | `f760552057c88098faeb90442cdcc488d20ea6fe2d5f1148c0c320585652ab23` |

**AC-MIG-01 NOT PASSED.** Bản sao Payment dừng đúng precondition. Nghiệm thu migration liên service cần bản xuất và đối soát được duyệt.

## 5. S4, IPN, Return, QueryDR và S5

- S4 lưu và đọc khóa trong cùng transaction với attempt. Lần thử FAILED, EXPIRED, PAID, REFUND_PENDING và REFUNDED trả trạng thái hiện tại khi replay. Khóa mới cùng order dùng chung lần thử PENDING trong hạn.
- IPN xác minh tham số, chữ ký, merchant, tham chiếu và số tiền trước khi áp kết quả. Chính sách 99 của BookStore3P giữ các kết quả thiếu căn cứ trong đối soát. Thời điểm PAID lấy từ provider hoặc bằng chứng Admin. Trạng thái thu tiền và outbox commit trước khi trả 00. Return đọc trạng thái và ghi audit.
- HMAC SHA-512 được đối chiếu với ba chuỗi chuẩn hóa độc lập qua OpenSSL. Bộ test vector đạt 32 PASS. PAY dùng URL Sandbox quy định và namespace BS3P.
- QueryDR dùng định dạng và bộ diễn giải riêng. 91 chỉ làm EXPIRED sau hạn khi xác minh được các trường ràng buộc. Phản hồi đến muộn được đối chiếu với dữ liệu hiện tại khi lấy lại khóa. S5 giữ ngân sách 8 giây và trả snapshot nhất quán.
- VNPAY_QUERYDR_TRUSTED mặc định false. Stack test bật với mock ký TESTONLY. Mã, chữ ký và khả năng tin phản hồi VNPay thật chờ V-05.

## 6. Đồng thời và recovery

- Kiểm tập trung trên PostgreSQL thật cho hai request S4 song song, mười IPN song song và replay PAID. Bộ kiểm Gateway còn đối chiếu khi hai lần thử cùng nhận một số giao dịch và khi QueryDR/Admin đưa ra cùng số đó.
- Payment thử khả năng phục hồi từ commit IPN trước khi gửi phản hồi, và Order unavailable lúc gửi outbox. Một nghĩa vụ hoàn và một lần ghi nhận tiền theo khóa nghiệp vụ. Kết quả từng lượt nằm ở mục 9.
- Bài thử phản hồi QueryDR âm đến sau IPN ban đầu dùng cửa sổ 2 giây. SQL audit cho thấy QueryDR thực tế về trước IPN 122 ms. Fixture đã đổi sang giữ phản hồi đến khi IPN commit để kiểm đúng thứ tự yêu cầu.

## 7. COD, hoàn tiền và Notification

- Ba route nội bộ đã qua smoke trên PostgreSQL. COD hủy trước tạo để lại tombstone giữ nguyên sau lệnh tạo muộn. Yêu cầu hoàn lấy toàn bộ amount từ attempt và trả lại cùng refund ID khi lặp.
- Order lưu lần được tính riêng với các khoản thu dư. Hủy đơn VNPay đã trả trước đóng gói sinh một yêu cầu hoàn. Thử hủy khi PROCESSING tiếp tục bị từ chối.
- Kiểm tập trung hai template xác nhận HTML, plain text và Message-ID ổn định. Thư hoàn tiền ghi đã tiếp nhận yêu cầu mô phỏng. Kiểm Gateway và Mailpit theo mục 9.

## 8. REPRO-06 và REPRO-12

### REPRO-06

Kiểm hủy đơn rồi nhận IPN thành công cùng chín bản lặp. Kiểm đơn CANCELLED, một refund LATE_PAYMENT, tồn giữ nguyên sau khi đã trả và thư mô phỏng.
### REPRO-12

Kiểm liên kết Sandbox từ lần thử sau FAILED, từ chối khóa mới khi hết cửa sổ và hủy khi qua ân hạn với mọi lần thử đã chốt thất bại/hết hạn, phát đúng một sự kiện trả kho.
Hai kịch bản có test định danh `test_repro_06_late_receipt_refunds_once_and_keeps_inventory_released` và `test_repro_12_repayment_window_and_expiry` trong `tests/p605/test_payment_e2e.py`.

## 9. Kết quả theo lượt

| Lượt | PASS | FAIL | SKIP | XFAIL | Bằng chứng |
|---|---:|---:|---:|---:|---|
| Database tập trung ban đầu | 108 | 0 | 0 | 0 | pytest `tests/db` trên volume contract |
| VNPay vectors | 32 | 0 | 0 | 0 | pytest `tests/p605/test_vnpay_vectors.py` và OpenSSL |
| Baseline P6-04 trước đổi kỳ vọng | 3 | 0 | 0 | 6 | `evidence/p6-05/before_payment_regression.log` |
| Gateway tập trung đầu | 62 | 1 | 0 | 2 | `evidence/p6-05/focused_gateway.log` |
| Recovery và race sau sửa | 6 | 0 | 0 | 0 | `evidence/p6-05/focused_recovery.log` |
| Gateway, hai ca đọc log chạy riêng | 2 | 0 | 0 | 0 | `evidence/p6-05/gateway_diagnostic.log` |
| Hồi quy bị dừng, số ca đã hoàn tất trước khi dừng | 130 | 2 | 1 | 0 | `evidence/p6-05/regression_interrupted.log` |
| Hồi quy trước sửa, 415 ca | 407 | 6 | 0 | 2 | `evidence/p6-05/regression_before_repairs.log` |
| Kiểm tập trung sau sửa, gồm cả hai ca bổ sung | 8 | 0 | 0 | 0 | `evidence/p6-05/regression_repairs_focused.log` |
| **Toàn bộ hồi quy tích lũy, một lượt, 417 ca** | **415** | **0** | **0** | **2** | `evidence/p6-05/final_regression.log`, 2029.08 s (33:49) |

Lượt cuối thu thập 417 ca và kết thúc `415 passed, 2 xfailed in 2029.08s (0:33:49)` trên stack `bs3p-p605-finalpass` (merchant, khóa và mật khẩu đều là giá trị `TESTONLY`, QueryDR mock, Mailpit). Đây là kết quả của **một lượt chạy**. Các dòng khác trong bảng là lượt riêng, không cộng vào kết quả này. Lượt 415 ca trước sửa (6 FAIL) và lượt bị dừng được giữ nguyên làm lịch sử.

Lượt 417 ca này là **bằng chứng lịch sử của revision trước closure lần 2**. Closure lần 2 (02/12/2026) đổi migration 0003 (C03-R), test và sơ đồ. Code runtime không đổi, nên chỉ chạy lại các nhóm test liên quan (mục 14, "Kiểm thử closure lần 2"). Không có full regression cho revision mới.

| Lượt closure lần 2 | PASS | FAIL | SKIP | XFAIL | Bằng chứng |
|---|---:|---:|---:|---:|---|
| Migration DB tập trung, lần 1 (assertion cũ đọc `fetchone()` trên bảng nhiều dòng) | 21 | 1 | 0 | 0 | `evidence/p6-05/closure2_migration_focused_attempt1.log` |
| Migration DB tập trung sau sửa assertion: `test_payment_migration.py` + `test_migrations.py` | 35 | 0 | 0 | 0 | `evidence/p6-05/closure2_migration_focused.log` |
| Bản sao legacy `payment_db` mới (pg_dump từ bản rehearsal) | dừng đúng precondition | | | | `evidence/p6-05/closure2_legacy_copy_migration.log` |
| REPRO-03 đồng thời, lần đầu (điều kiện quan sát khóa sai) | 1 | 1 | 0 | 0 | ghi ở mục 14, không có log riêng |
| `tests/p604/test_saga.py` toàn file + lặp ca mới 3 lần | 9 + 3 | 0 | 0 | 0 | `evidence/p6-05/closure2_repro03_focused.log` |

Hai XFAIL là `XFAIL(strict=True)` thuộc P6-06 (kiểm lại decorator ngày 02/12/2026): `tests/test_03_order_cod_lifecycle.py::test_cod_delivery_lifecycle_after_shipping` và `tests/test_04_vnpay_flow.py::test_vnpay_shipping_consumer_creates_ready_to_ship`. Nếu P6-06 vô tình làm chúng PASS, pytest sẽ báo XPASS thành lỗi.

Hai thử nghiệm khởi động bộ hồi quy kết thúc trước khi thu thập test. Lần đầu Compose định pull image mock chưa build. Lần sau thư mục dependency của pytest bị ghi sai trong biến môi trường. Hai log được lưu riêng, không tính vào kết quả pytest. Sau đó một lần pytest được dừng ở nhóm Outbox vì hai lỗi chờ log và healthcheck dùng sai tên project. Hai ca Gateway tái hiện riêng đều qua. Bộ kiểm cuối dùng polling theo request ID, nhãn Compose của stack và virtualenv chứa dependency cho cả tiến trình con.

Kiểm frontend dùng mô phỏng DOM trên Node, đạt ba ca T-F01–03 trong `evidence/p6-05/frontend_contract.log`. Kiểm bổ sung trên PostgreSQL cho guard, cờ trusted=false, 91 thiếu amount và tiến trình chết sau claim nằm trong `evidence/p6-05/provider_safety.log`. `evidence/p6-05/order_edges.log` ghi các phép kiểm S5 danh sách rỗng cho đơn mới và legacy, PAID trong ân hạn, race hết hạn và xử lý ATTEMPT_PAID, sai amount và S4 đến sau hủy.

Sáu lỗi của lượt 415 ca đã được xử lý như sau:

- QueryDR đã giữ đúng ràng buộc số giao dịch trên PostgreSQL, nhưng báo có kết quả xác minh khi thủ tục áp bằng chứng trả 99. API Admin giờ trả VNPAY_NO_RESULT cho tình huống đó. Log ghi TRANSACTION_CONFLICT. Kiểm lại cả ba nguồn ghi nhận chạy đồng thời.
- Ca S5 đến sau hủy đọc Payment ngay khi Order vừa ghi yêu cầu hoàn. Bộ kiểm giờ đợi Payment nhận outbox rồi so đúng một dòng với lý do, số tiền và trạng thái.
- Ca REPRO-03 đôi lúc gửi yêu cầu thứ hai sau khi giỏ đã bị checkout thứ nhất làm rỗng. Bộ kiểm giờ quan sát khóa giỏ sau TX1 trước khi gửi yêu cầu cạnh tranh, và vẫn yêu cầu đúng một đơn, mã CHECKOUT_IN_PROGRESS và số tồn chính xác.
- Bộ đọc Docker log trên Windows dùng UTF-8 để giữ nguyên nội dung log tiếng Việt.
- Ca Notification cập nhật kỳ vọng D-51 cho hai template đã duyệt. REFUND_COMPLETED vẫn kiểm từ chối đến P6-06. Ca RBAC gọi endpoint Admin Payment hiện hành và tiếp tục yêu cầu 403 cho khách.

Hai ca thêm sau lượt trước kiểm (a) Payment gián đoạn khi đặt đơn và khi đang đẩy yêu cầu hoàn, giữ FIFO đến khi hồi phục, (b) hết hạn giải phóng một lượt voucher cho khách khác, sau đó QueryDR ghi tiền muộn và chỉ tạo một yêu cầu hoàn.

`evidence/p6-05/ac_pay_13.log` có đủ năm loại callback sai theo AC-PAY-13. `evidence/p6-05/ac_ntf_09.log` ghi gửi ba HTTP trùng mỗi khóa và đọc một thư mỗi loại trong Mailpit.

## 10. XFAIL còn lại

- `test_vnpay_shipping_consumer_creates_ready_to_ship` giữ `XFAIL(strict)` cho phần vận đơn thật của T-G02. Phần IPN và tạo lệnh CREATE_SHIPMENT có ca chạy riêng.
- `test_cod_delivery_lifecycle_after_shipping` giữ `XFAIL(strict)` cho vòng đời giao và thu COD P6-06.

## 11. Bảo mật

- Gateway chặn namespace nội bộ và loại bỏ token nội bộ từ request công khai. Payment kiểm chủ lần thử và đơn. Endpoint thao tác Admin xác thực vai trò.
- Hash, query string có chữ ký và URL PAY không nằm trong access log. Nhật ký Payment giữ các trường trạng thái đã lọc. Mã transaction được chuẩn hóa và bảo vệ bởi UNIQUE cũng như khóa khi áp bằng chứng.
- PAY và QueryDR chỉ chấp nhận URL Sandbox đã duyệt. Test profile yêu cầu khóa test và chỉ dùng mock nội bộ. Kết quả kiểm thực tế theo mục 9.

## 12. Các mục chưa kiểm chứng

- Hiệu lực credentials thật, Return localhost do VNPay thật thực hiện, khả năng kiểm chữ ký QueryDR thật (O-06, AC-RCN-05), phạm vi 94 và IPN của merchant Seminar. IPN công khai và V-10 để P6-10.
- ERD-00, ERD-04, SEQ-04 cùng hai PDF nguồn **chưa xuất lại và chưa kiểm trực quan**. Máy closure không có draw.io Desktop hoặc CLI xuất hình. XML ERD-04 đã sửa và kiểm bằng parser, ID, nguồn/đích cạnh và hình học tọa độ (mục 14, C04-R); chưa render.
- G-01–G-05 localhost thuộc bằng chứng P6-02 hiện có. P6-02 giữ CONDITIONAL PASS. AC-MIG-01 chờ đối soát liên service.

## 13. Hướng dẫn human operator kiểm Sandbox

> Kịch bản localhost dưới đây thuộc vòng closure trước. Dùng [Báo cáo tương thích endpoint và hướng dẫn merchant mới](P6_05_ENDPOINT_COMPATIBILITY_REPORT.md) cho merchant mới và IPN qua HTTPS. Kết quả 415 PASS giữ giá trị lịch sử.

Chỉ chạy sau khi Architect cho phép. Human operator tự thực hiện mọi bước có credentials và giao dịch. Không dán credentials, JWT hoặc URL có chữ ký vào chat, terminal hay file evidence. Các lệnh dưới đây dùng Windows PowerShell 5.1, chạy từ thư mục repository.

### 13.1. Chuẩn bị cấu hình riêng ngoài repository (V-00)

~~~powershell
Set-Location 'C:\Nam3 HK1\Kien Truc Huong Vu\SOA-Final-Project'
$reviewDir = Join-Path $env:USERPROFILE 'bs3p-sandbox-review'
New-Item -ItemType Directory -Force $reviewDir | Out-Null
$reviewConfig = Join-Path $reviewDir 'p605-sandbox.env'
powershell -NoProfile -ExecutionPolicy Bypass -File infra\scripts\generate-env.ps1 -OutputPath $reviewConfig
~~~

Script sinh mật khẩu ngẫu nhiên mới cho stack review và không đụng tới `.env` hoặc `.env.demo`. Đặt các giá trị không bí mật:

~~~powershell
function Set-ReviewValue([string]$Key, [string]$Value) {
    $kept = @([IO.File]::ReadAllLines($reviewConfig) | Where-Object { $_ -notmatch "^$Key=" })
    $kept += "$Key=$Value"
    [IO.File]::WriteAllLines($reviewConfig, [string[]]$kept, (New-Object Text.UTF8Encoding($false)))
}
$values = [ordered]@{
    P605_STACK_PREFIX = 'bs3p-p605-sandbox-review'; GATEWAY_PORT = '8080'; PUBLIC_BASE_URL = 'http://localhost:8080'
    VNPAY_CHECKOUT_ENABLED = 'true'; VNPAY_QUERYDR_TRUSTED = 'false'; PAYMENT_EXPIRY_ENABLED = 'true'
    VNPAY_PAYMENT_URL = 'https://sandbox.vnpayment.vn/paymentv2/vpcpay.html'
    VNPAY_QUERY_URL = 'https://sandbox.vnpayment.vn/merchant_webapi/api/transaction'
    VNPAY_RETURN_URL = 'http://localhost:8080/payment-result.html'
    ORDER_OUTBOX_DESTINATIONS = 'catalog,notification,payment'; ORDER_OUTBOX_ALLOW_DISABLED_CONSUMERS = 'true'
    SMTP_HOST = 'mailpit'; SMTP_PORT = '1025'; SMTP_STARTTLS = 'false'; SMTP_USERNAME = ''; SMTP_PASSWORD = ''
    SMTP_FROM = 'review@bookstore3p.test'; SMTP_ALLOWED_RECIPIENTS = ''
}
foreach ($k in $values.Keys) { Set-ReviewValue $k $values[$k] }
notepad $reviewConfig
~~~

Trong Notepad, chỉ điền hai dòng `VNPAY_TMN_CODE=` và `VNPAY_HASH_SECRET=` bằng giá trị Sandbox đang giữ, lưu và đóng. Thư đi Mailpit cục bộ, không dùng Gmail. `VNPAY_QUERYDR_TRUSTED` phải giữ `false` đến khi V-05 được Architect duyệt. `PAYMENT_EXPIRY_ENABLED=true` chỉ dùng cho stack mới này.

Kiểm cấu hình, cổng và volume trước khi chạy. Lệnh `config` phải có `--quiet` để không in giá trị:

~~~powershell
$dc = @('compose', '--env-file', $reviewConfig, '-p', 'bs3p-p605-sandbox-review', '-f', 'docker-compose.yml', '-f', 'infra/testing/compose.p605-local.yml', '--profile', 'test')
docker @dc config --quiet; if ($?) { 'config OK' }
Get-NetTCPConnection -LocalPort 8080, 8025 -State Listen -ErrorAction SilentlyContinue
docker volume ls --filter name=bs3p-p605-sandbox-review --format '{{.Name}}'
~~~

Kỳ vọng: `config OK`, không có tiến trình nghe 8080/8025, không có volume nào (stack mới hoàn toàn). Overlay `compose.p605-local.yml` đổi tên container, network và gắn Gateway vào `127.0.0.1:8080`. Volume mang tiền tố project `bs3p-p605-sandbox-review_`, không chạm `bs3p-demo_postgres_data`, `bs3p-p604-closure-final-postgres`, `bs3p-sectest_postgres_data`, `bs3p-p600-legacy-copy`. Không dùng `compose.p605.yml` (mock QueryDR) cho buổi này.

~~~powershell
docker @dc up -d --build --wait api-gateway notification-service mailpit
docker @dc ps --format 'table {{.Name}}\t{{.Status}}'
~~~

Mọi container phải `healthy`. Payment khởi động bị từ chối nếu URL PAY/QueryDR khác URL Sandbox đã duyệt hoặc secret có tiền tố `TESTONLY`.

### 13.2. Đăng nhập và lệnh thu evidence

Tài khoản demo: khách `khachhang@bookstore3p.vn`, Admin `admin@bookstore3p.vn`. Mật khẩu là `SEED_CUSTOMER_PASSWORD`/`SEED_ADMIN_PASSWORD` vừa sinh trong file cấu hình riêng, đọc trong Notepad. Catalog tự seed sách demo. Khách cần thêm địa chỉ giao hàng ở trang tài khoản trước khi checkout.

Phiên Admin cho V-05/V-06/V-11. Mật khẩu được đọc thẳng từ file, không in ra màn hình. Access token hết hạn sau 15 phút, khi đó chạy lại khối này.

~~~powershell
$base = 'http://localhost:8080'
$adminPw = ((Get-Content $reviewConfig | Where-Object { $_ -like 'SEED_ADMIN_PASSWORD=*' }) -split '=', 2)[1]
$login = Invoke-RestMethod -Method Post -Uri "$base/api/v1/auth/login" -ContentType 'application/json' -Body (@{ email = 'admin@bookstore3p.vn'; password = $adminPw } | ConvertTo-Json)
$adminHeaders = @{ Authorization = "Bearer $($login.access_token)" }
Remove-Variable adminPw, login
function Invoke-Reconcile([string]$AttemptId) {
    try { Invoke-RestMethod -Method Post -Uri "$base/api/v1/admin/payments/attempts/$AttemptId/reconcile" -Headers $adminHeaders | ConvertTo-Json -Compress }
    catch { "HTTP $([int]$_.Exception.Response.StatusCode) $($_.ErrorDetails.Message)" }
}
~~~

Lệnh thu evidence an toàn (không có URL, chữ ký hay credentials). Ghi kết quả vào thư mục review ngoài repository. Với `RETURN`/`IPN`, cột `bs3p_code` là kết quả xác minh của BookStore3P (`00` hợp lệ, `97` sai chữ ký); mã của VNPay nằm ở `vnp_code`/`vnp_status`. Với `QUERYDR`, `bs3p_code` là mã phản hồi VNPay khi chữ ký phản hồi hợp lệ. Callback sai chữ ký không gắn được lần thử nên `attempt_id` rỗng:

~~~powershell
$paymentAudit = @'
SELECT p.id AS attempt_id, p.txn_ref, p.status, p.expires_at, p.next_query_at,
       l.event_type, l.signature_valid, l.response_code AS bs3p_code,
       l.raw_payload->>'vnp_ResponseCode' AS vnp_code, l.raw_payload->>'vnp_TransactionStatus' AS vnp_status,
       l.result_status, l.note, l.created_at
FROM payment_logs l LEFT JOIN payment_attempts p ON p.id = l.attempt_id
WHERE p.txn_ref LIKE 'BS3P%' OR (l.attempt_id IS NULL AND l.event_type = 'RETURN')
ORDER BY l.id DESC LIMIT 30;
'@
$orderAudit = @'
SELECT order_code, status, payment_status, cancel_reason_code, payment_deadline_at, updated_at
FROM orders WHERE payment_method = 'VNPAY' ORDER BY created_at DESC LIMIT 10;
'@
function Save-Evidence([string]$Name) {
    $file = Join-Path $reviewDir "$Name.txt"
    $paymentAudit | docker @dc exec -T postgres psql -U bookstore_admin -d payment_db -X -v ON_ERROR_STOP=1 | Out-File -Encoding utf8 $file
    $orderAudit | docker @dc exec -T postgres psql -U bookstore_admin -d order_db -X -v ON_ERROR_STOP=1 | Out-File -Encoding utf8 -Append $file
    Get-Content $file
}
~~~

### 13.3. Từng ca kiểm

| Mã | Thao tác của operator | Bằng chứng và kỳ vọng | Phạm vi |
|---|---|---|---|
| V-00 | Đăng nhập khách ở `http://localhost:8080`, mở DevTools (F12) → Network → bật Preserve log. Thêm sách, checkout VNPay. Trang VNPay mở được | Trang PAY không báo sai chữ ký/merchant. Chạy `Save-Evidence 'v00'`: có `CREATE_URL` cho `BS3P…` | Credentials và PAY |
| V-01 PAY/Return | Trả bằng thẻ test NCB mục Thành công của [trang demo VNPay](https://sandbox.vnpayment.vn/apis/vnpay-demo/). Giữ trang kết quả mở ít nhất 10 giây | Trình duyệt quay về `localhost:8080/payment-result.html`; giao diện "đang xác nhận" (chưa có IPN, trusted=false). `Save-Evidence 'v01'`: dòng `RETURN` có `signature_valid = t`, `bs3p_code = 00`, `vnp_code = 00`. Đơn vẫn `PENDING_PAYMENT` | Return localhost. **IPN và đơn `CONFIRMED` thuộc P6-10** |
| V-02 | Không thao tác riêng | Dùng `signature_valid = t` của `RETURN` ở V-01 như bằng chứng gián tiếp cho thuật toán ký SHA-512 | **PARTIAL**: chữ ký IPN thật thuộc P6-10 |
| V-05 | Ngay sau V-01 (trước `expires_at` của attempt), trang kết quả đã tự gọi QueryDR một lần. Lấy `attempt_id` từ `v01.txt` | `Save-Evidence 'v05'`: dòng `QUERYDR` có `signature_valid = t`, `bs3p_code = 00`, `vnp_status = 00`, ghi chú `UNTRUSTED` (khớp merchant, TxnRef, số tiền nhưng chưa được tin). `UNVERIFIED` hoặc `signature_valid` rỗng = chữ ký/ràng buộc không khớp, báo Architect (O-06) | Quyết định bật trusted thuộc Architect |
| V-11 | Sau QueryDR đầu ít nhất 30 giây và dưới 5 phút: `Invoke-Reconcile '<attempt_id của V-01>'` | Kết quả `502 VNPAY_NO_RESULT` hoặc `RESULT`. `Save-Evidence 'v11'`: nếu `bs3p_code = 94` thì `next_query_at` lùi ít nhất 5 phút và trạng thái không đổi. Ghi rõ mã thực tế nếu khác 94 | Phạm vi 94 theo giao dịch hay RequestId |
| V-03 | Tạo đơn VNPay khác, ở trang VNPay chọn Hủy giao dịch | Return về localhost. `Save-Evidence 'v03'`: `RETURN` có `signature_valid = t`, `bs3p_code = 00`, `vnp_code = 24`. Attempt vẫn `PENDING` vì chưa có IPN và trusted=false | **PARTIAL**: `FAILED` qua IPN thuộc P6-10 |
| V-06 | Trước checkout, trong DevTools mở Network request blocking (Ctrl+Shift+P → "Show Network request blocking") và chặn mẫu `sandbox.vnpayment.vn/paymentv2`. Tạo đơn VNPay thứ ba để trang PAY không được tải, sau đó bỏ chặn. Lấy `attempt_id` bằng `Save-Evidence 'v06-before'`, rồi `Invoke-Reconcile '<attempt_id>'` | Kỳ vọng `502 VNPAY_NO_RESULT`. `Save-Evidence 'v06'`: `QUERYDR` có `bs3p_code = 91` nếu chữ ký phản hồi hợp lệ; attempt vẫn `PENDING` trước hạn | Hành vi 91 của provider |
| V-08 | Trong DevTools Network của V-01, tìm request `vnpay/return?…`, Copy URL, sửa giá trị `vnp_Amount` (thêm `00`) rồi mở ở tab mới | Trình duyệt hiện JSON lỗi `400 INVALID_SIGNATURE`. `Save-Evidence 'v08'`: thêm một dòng `RETURN` có `attempt_id` rỗng, `signature_valid = f`, `bs3p_code = 97`, ghi chú `BAD_SIGNATURE`; trạng thái không đổi. Không lưu URL đã copy | Return localhost |
| V-09 | Không thao tác UI | Bảng phí giao hàng (tối thiểu 18.000 đ) không tạo được tổng < 5.000 đ qua UI. Quy tắc đã kiểm ở `tests/p604/test_checkout.py::test_ac_chk_04_vnpay_minimum_and_availability_rule` (PASS trong lượt 417) | **PARTIAL**: UI và provider không kiểm được |
| V-01 IPN / V-04 / V-07 / V-10 | Không thực hiện | Cần IPN HTTPS công khai cấu hình cho merchant | **P6-10** |

Lưu ý khi kiểm:

- Merchant Seminar đã đăng ký IPN URL riêng. VNPay có thể gửi IPN của giao dịch `BS3P…` tới URL đó. Không đổi IPN URL, không bật ngrok trong buổi này. Ứng dụng Seminar sẽ thấy mã tham chiếu lạ và không ảnh hưởng BookStore3P.
- Với trusted=false, đơn V-01 sẽ bị hủy `PAYMENT_UNCONFIRMED` sau hạn thanh toán + 5 phút ân hạn. Đây là hành vi đúng của D-56 khi chưa có IPN. Ghi nhận trạng thái, không coi là lỗi.
- Chỉ dùng thẻ Sandbox từ danh sách VNPay, không dùng thẻ và tiền thật.

Kiểm log không chứa chữ ký, URL PAY hoặc secret. Lệnh chỉ in số lần xuất hiện, kỳ vọng tất cả bằng 0:

~~~powershell
$logs = docker @dc logs --no-color 2>&1 | ForEach-Object { "$_" }
'vnp_SecureHash=', 'vpcpay.html?', 'Bearer ey' | ForEach-Object { "{0}: {1}" -f $_, @($logs | Select-String -SimpleMatch $_).Count }
$secret = ((Get-Content $reviewConfig | Where-Object { $_ -like 'VNPAY_HASH_SECRET=*' }) -split '=', 2)[1]
if ($secret.Length -ge 16) { "hash secret: {0}" -f @($logs | Select-String -SimpleMatch $secret).Count }
Remove-Variable secret, logs
~~~

Kết thúc: `docker @dc stop`. Không `down -v`, không prune. Gửi reviewer các file `v*.txt` trong thư mục review, kết quả lệnh kiểm log và mô tả quan sát giao diện. Không gửi file cấu hình.

## 14. Closure 02/12/2026

### C01 — Đồng bộ kết quả kiểm thử

- HEAD `e453b4aeee07d3c7272eddbf508b56e6f2faf4f0`, nhánh `main`. Không có pytest hoặc Codex đang chạy kiểm thử. Stack `bs3p-p605-finalpass` còn chạy, các stack P6-05 trước đã dừng. Volume được bảo vệ vẫn còn.
- `final_regression.log` được đọc trực tiếp: 417 collected, 415 passed, 2 xfailed, 2029.08 s. Hai XFAIL `strict=True` thuộc P6-06. Không có SKIP: fixture `vnpay_secret` giờ **fail** thay cho skip nếu secret không phải `TESTONLY`.
- Rà diff test so với HEAD. Các thay đổi kỳ vọng đều theo quyết định đã duyệt: S4 trả liên kết (BR-CHK-07, D-54), IPN thất bại giữ đơn và giữ kho để thanh toán lại (REPRO-12), khách hủy được đơn VNPay đã trả trước khi đóng gói và sinh đúng một yêu cầu hoàn (bảng hủy P6-04), `CREATE_COD`/`CANCEL_COD` được Payment tiêu thụ (D-50), Notification hai template mới (D-51), RBAC dùng endpoint Admin Payment hiện hành. Ca PAID trước đây giả lập bằng SQL nay đi qua IPN có chữ ký thật của stack test, nên chặt hơn. Kiểm bảo mật (log, IDOR, chặn `/internal`) không bị bỏ assertion. Gateway đổi `sleep(1)` thành polling theo request ID và bổ sung assert có log.
- Một điểm cần Architect lưu ý: `test_repro_03_two_checkouts_different_keys` trước đây gửi hai request đồng thời. Bản mới chờ TX1 khóa giỏ rồi mới gửi request thứ hai, nên kiểm xác định nhánh "khóa đang giữ" và vẫn đòi đúng một đơn, `CHECKOUT_IN_PROGRESS`, tồn chính xác qua 6 vòng. Nhánh hai request vào TX1 cùng lúc không còn được ca này tái hiện. Code TX1 dùng `SELECT … FOR UPDATE` trên dòng giỏ (`services/order-service/app/saga.py:244`), nên an toàn vẫn do PostgreSQL bảo đảm. Kiểm last-copy và REPRO-04 vẫn gửi song song. **Đã bổ sung ở closure lần 2 (C01-R).**
- Bảy AC mới đối chiếu với lượt 417 ca và log tập trung:

| AC | Bằng chứng | Kết luận |
|---|---|---|
| AC-PAY-13 | `test_ipn_validation_read_only_and_idor` (lặp tên tham số, merchant khác, thiếu TransactionStatus, `00/00` thiếu PayDate) trong lượt 417; đủ năm loại ở `ac_pay_13.log` (lượt riêng) | PASS trên stack test |
| AC-PAY-14 | `test_concurrent_ipn_one_transaction_number_then_query_and_admin_conflicts`, `test_three_verified_money_sources_race_for_same_number` | PASS trên stack test |
| AC-PAY-15 | `test_s4_replay_current_state_without_link` ×5 trạng thái, gồm hai S4 song song, khác nội dung, khóa mới khi đã có tiền | PASS trên stack test |
| AC-RCN-06 | `test_s5_unavailable_grace_then_expiry_and_late_money`, `test_s5_refunding_attempt_is_never_countable`, `test_s5_paid_reply_after_order_cancel_keeps_late_refund_semantics`; code `services/order-service/app/payments.py:115` khớp D-56 | PASS trên stack test |
| AC-RCN-07 | `test_query_94_shared_between_result_s5_admin_and_worker` trong lượt 417; trusted=false ở `provider_safety.log` (lượt riêng) | PASS với mock; VNPay thật NOT VERIFIED |
| AC-COD-03 | `test_cod_tombstone_and_enabled_payment_backoff_blocks_fifo` | PASS trên stack test |
| AC-NTF-09 | Template D-51 ở `tests/p602/test_notification_api.py`, thư hoàn trong `test_repro_06…`; ba lần gửi lặp/khóa ở `ac_ntf_09.log` (Mailpit) | PASS với Mailpit; Gmail NOT VERIFIED |

### C02 — An toàn credentials

- Fixture chung `tests/conftest.py` chỉ đọc file khi `TEST_ENV_FILE` được đặt và từ chối tên `.env`/`.env.demo`. `tests/p602` và `tests/p603` chỉ đọc `TEST_ENV_FILE`. Payment bỏ `env_file`. Container chỉ copy `app`, `migrations`, `alembic.ini`, không chứa `.env`.
- Cấu hình test `bs3p-p605-final.test` và `bs3p-p605-finalpass.test` (trong `%TEMP%`, ngoài repo) được kiểm theo tên khóa: 14 giá trị bí mật đều có tiền tố test, không có khóa SMTP. Overlay ép Notification dùng Mailpit. Payment từ chối secret `TESTONLY` ngoài test profile và từ chối test profile nếu thiếu merchant/secret/QueryDR mock.
- Docker Compose chỉ đọc file truyền qua `--env-file` khi tham số này có mặt, nên stack test không nạp `.env` của operator.
- Quét `evidence/p6-05`, `docs`, `infra`, `tests`, `services`, `shared`, `frontend`: không có secret `TESTONLY`, địa chỉ Gmail, URL PAY đầy đủ hoặc `vnp_SecureHash` thật. Các mẫu trong tài liệu là placeholder.
- **Phát hiện (rủi ro thấp):** `evidence/p6-05/regression_before_repairs.log` dòng 470 chứa một JWT đầy đủ trong phần pytest in header khi assertion RBAC thất bại. Token ký bằng `JWT_SECRET_KEY` test của stack dùng một lần, thời hạn 15 phút đã qua, file không được Git theo dõi (`*.log` bị ignore). Xử lý theo quyết định Architect ở C02-R.
- Quan sát ngoài phạm vi P6-05: Auth, Catalog, Order, Shipping, Notification vẫn khai báo `env_file=".env"` tương đối theo thư mục làm việc. Không ảnh hưởng container hay bộ test hiện tại, nhưng nếu chạy service từ thư mục có `.env` thì sẽ nạp file đó.

### C03 — Migration legacy Payment

- Archive, UUID, số dòng và SHA-256 được kiểm trước/sau trong cùng transaction, khóa `ACCESS EXCLUSIVE`. Downgrade từ chối khi bảng mới có dữ liệu hoặc dòng backfill lệch. Test DB trong lượt 417 PASS cho các precondition và downgrade guard.
- Bản sao `bs3p-p605-legacy-rehearsal-postgres` (đọc bằng transaction READ ONLY ngày 02/12/2026, sau đó dừng lại) vẫn ở `0002_expand`: COD CANCELLED 2, COD_PENDING 6, COD PAID 2, VNPAY FAILED 1, PAID 3, PENDING 2. Hai COD PAID thiếu bằng chứng Shipping tiếp tục chặn migration.
- **Xung đột cần Architect quyết định:** `migrations/versions/0003_contract.py` gán `cancelled_at = updated_at` cho COD CANCELLED. Kế hoạch đã duyệt yêu cầu ghi rõ đây là "cập nhật cuối", nhưng `cod_records` không có trường hoặc chú thích lưu nhãn đó, nên sau migration giá trị sẽ trông như thời điểm hủy đã xác minh. Trên bản sao, cả hai dòng có log `CANCEL` cũ trễ hơn `updated_at` 1,71 ms và 3,13 ms, tức `updated_at` gần nhưng không phải thời điểm hủy được ghi. Các phương án đã trình: (a) dùng `created_at` của log `CANCEL` cũ và dừng migration nếu thiếu log; (b) giữ `updated_at` và ghi nhãn; (c) để `cancelled_at` rỗng. Architect chọn hướng (a) có kiểm bằng chứng, triển khai ở C03-R. **AC-MIG-01 giữ NOT PASSED**, nghiệm thu tổng thể ở P6-10.

### C04 — Sơ đồ

- XML draw.io: ERD-04 có 6 bảng nghiệp vụ và 2 bảng lưu trữ, `payment_attempt_requests` với PK `(order_id, request_key)` và FK kép ghi bằng chữ. ERD-00 ghi 35 bảng nghiệp vụ + 2 lưu trữ. SEQ-04 có S4 (giữ liên kết PENDING, `409 PAYMENT_UNDER_RECONCILIATION`, ≥ 2 phút), QueryDR (lịch 5 phút → mỗi giờ đến 7 ngày, chỉ áp kết quả đã xác minh), S5 10 s với `paid_attempt_id`, hết hạn T0+30 → T0+35. Khớp `shared/bookstore_shared/contracts.py` (S5 10 s phía Order, ngân sách Payment 8 s) và code.
- **ERD-04 lệch ERD_SPECIFICATION ở hai điểm**: ghi chú của `payment_attempts` thiếu `UQ vnp_transaction_no` (khi có giá trị) và `UQ (order_id, id)`; FK `fk_par_order_attempt` chỉ có chữ, không có đường quan hệ.
- Hai điểm lệch này đã được sửa trong XML ở closure lần 2 (C04-R). Máy closure không có draw.io Desktop/CLI, nên human operator xuất và kiểm hình trong draw.io Desktop:
  1. Mở `docs/diagrams/erd/BookStore3P_ERD.drawio`, trang ERD-04. Kiểm ghi chú ba dòng cuối bảng `payment_attempts` không bị cắt, nhãn `UQ` ở dòng `vnp_transaction_no`, cạnh `fk_par_order_attempt` từ `payment_attempt_requests` lên đỉnh `payment_attempts` và nhãn cạnh không đè bảng `refunds`.
  2. Nếu cần chỉnh vị trí, chỉ kéo điểm gấp hoặc nhãn; không đổi nguồn/đích và kiểu đầu mũi tên.
  3. Xuất trang ERD-00 → `docs/diagrams/erd/ERD-00_TongQuan.png`, ERD-04 → `ERD-04_payment_db.png` (File → Export as → PNG, Selection/Page hiện tại, nền trắng, zoom 100%). Xuất All Pages → `BookStore3P_ERD.pdf`.
  4. Mở `docs/diagrams/architecture/BookStore3P_Architecture.drawio`, xuất SEQ-04 → `SEQ-04_ThanhToanLai_DoiSoat_HetHan.png`, All Pages → `BookStore3P_Architecture.pdf`.
  5. Kiểm từng file: nhãn cột, hộp ghi chú không bị cắt, đầu mũi tên quan hệ, các khung `alt`/`opt` của SEQ-04, lề trang PDF.

### C05 — Công nghệ Seminar

O-05 đã đồng bộ: Seminar dùng VNPay Sandbox với Python/FastAPI, tham khảo `FogzxJE/vnpay-sandbox-python`. Cập nhật ở `BUSINESS_RULES.md`, `DESIGN_REVIEW_GATE.md`, `ERD_SPECIFICATION.md`, `IMPLEMENTATION_PLAN.md`, `MICROSERVICES_ARCHITECTURE.md`. `BUSINESS_DOMAIN_AUDIT.md` giữ nguyên vì là ảnh chụp khảo sát ban đầu. Credentials do operator giữ cục bộ; hiệu lực credentials và cấu hình provider **NOT VERIFIED**.

### C06 — Chuẩn bị Sandbox thật

Hướng dẫn mục 13 được viết lại sau khi kiểm: overlay đổi tên container/network và gắn Gateway vào `127.0.0.1`; volume mới theo tên project; cổng 8080 và 8025 đang trống; `generate-env.ps1 -OutputPath` sinh cấu hình ngoài repo; Payment khởi động chỉ với URL Sandbox đã duyệt; Admin UI chỉ liệt kê lần thử `UNCERTAIN`/cần review, nên V-05/V-06/V-11 gọi API Admin bằng phiên đăng nhập trong PowerShell; trang kết quả xóa query string ngay khi mở, nên V-08 lấy URL từ DevTools; QueryDR giới hạn 30 giây mỗi lần thử, 94 hoãn 5 phút. Không gọi VNPay thật, Gmail thật, ngrok hay đổi IPN trong closure.

### Kiểm thử bổ sung

Không sửa code sản phẩm trong closure lần 1, nên không chạy lại pytest. Review tập trung `attempts.py`, `reconcile.py`, `consumers.py`, `services/order-service/app/payments.py`, migration 0003: không phát hiện lỗi nghiệp vụ mới ngoài xung đột C03.

## 14b. Closure lần 2 theo quyết định Architect (02/12/2026)

Phạm vi thay đổi: migration `0003_contract` (chỉ chạy khi nâng cấp/hạ cấp `payment_db`), test, tài liệu và XML sơ đồ. Không đổi code runtime của service nào, không đổi image đang chạy. Stack test `bs3p-p605-finalpass` vẫn chạy code runtime giống lượt 417 ca.

### C03-R — COD CANCELLED legacy

- Legacy chỉ ghi COD `CANCELLED` qua `POST /internal/order/{order_id}/cancel` (mã nguồn tại HEAD `e453b4a`, `services/payment-service/app/routers/internal.py`): đổi trạng thái và thêm **một** log `CANCEL` với `raw_payload = {"reason": "order_cancelled"}` trong cùng commit. Handler từ chối hủy khi đã `PAID`.
- `services/payment-service/migrations/versions/0003_contract.py`, hàm `_cancel_evidence`: `cancelled_at` = `created_at` của log `CANCEL` chỉ khi đủ mọi điều kiện:
  - **Đúng payment/order:** log có cùng `payment_id`, payment là `COD`/`CANCELLED`; log không mang `attempt_id`/`cod_record_id`/`refund_id` của bộ ghi mới.
  - **Ý nghĩa nghiệp vụ:** `reason = order_cancelled`; không có `COD_CONFIRM`, vì legacy không thể hủy sau khi đã thu.
  - **Duy nhất:** đúng một log `CANCEL`.
  - **Trình tự:** log không sớm hơn `created_at` của payment; là sự kiện cuối của payment; `updated_at` ≤ thời điểm log và cách tối đa 5 giây (`CANCEL_COMMIT_WINDOW`, cùng commit legacy).
- Thiếu log → dừng `COD CANCELLED without legacy CANCEL evidence`. Vi phạm điều kiện → dừng `COD CANCELLED with conflicting CANCEL evidence`. Cả hai đều "no change made", giữ `0002_expand`. Không dùng `updated_at`, không tạo timestamp hay lịch sử.
- Downgrade guard: `_project` dựng lại backfill từ `legacy_payments` + `legacy_payment_logs` rồi so `EXCEPT ALL` hai chiều; lệch hoặc thiếu bằng chứng thì từ chối, dùng backup/restore.
- Tài liệu đồng bộ: `P6_05_PRE_IMPLEMENTATION_REVIEW.md` mục 9 (bảng backfill), `ERD_SPECIFICATION.md` mục 10.4.
- Test mới trong `tests/db/test_payment_migration.py`:
  - `test_payment_cod_cancel_time_comes_only_from_verified_legacy_cancel_log`: bằng chứng hợp lệ; `cancelled_at` = thời điểm log và khác `updated_at`; downgrade thành công.
  - `test_payment_cod_cancel_evidence_missing_or_conflicting_stops_without_change`, 10 ca: thiếu log; chỉ có log khác; hai `CANCEL`; lý do khác; `CANCEL` trước khi tạo; có `COD_CONFIRM`; có sự kiện sau `CANCEL`; `updated_at` sau `CANCEL`; `CANCEL` ngoài cửa sổ commit; log mang cột của bộ ghi mới. Mỗi ca kiểm dừng đúng thông báo, `payments`/`payment_logs` giữ nguyên, `cod_records` rỗng.
  - Ca hồi quy cũ đổi từ kỳ vọng `cancelled_at = updated_at` sang thời điểm log hợp lệ.
- PostgreSQL 16.16 tạm trên tmpfs (`bs3p-p605-closure2-db`, mật khẩu `TESTONLY` sinh ngẫu nhiên, không volume): **35/35 PASS** sau khi sửa một assertion cũ đọc `fetchone()` trên bảng nhiều dòng (lần 1: 21 PASS, 1 FAIL, log giữ riêng).
- Bản sao legacy mới: `pg_dump` `payment_db` từ `bs3p-p605-legacy-rehearsal` (chỉ đọc), restore vào DB tạm. Trước/sau: `payments` 16 dòng `1a2a8210…a28c9`, `payment_logs` 34 dòng `f7605520…ab23`, trùng số liệu mục 4. Migration dừng với **duy nhất** lý do `2 COD PAID without approved Shipping evidence`, nên hai COD CANCELLED đã qua kiểm bằng chứng. Vẫn ở `0002_expand`, không có dòng đích. Container rehearsal được dừng lại.
- **AC-MIG-01 vẫn NOT PASSED.**

### C02-R — JWT trong evidence

- Bản gốc giữ nguyên cục bộ (SHA-256 không đổi). Bản che JWT dùng khi chia sẻ, chỉ khác đúng các dòng chứa token, giữ nguyên byte và kết thúc dòng:

| Bản gốc (không chia sẻ) | Bản đã che | Số token |
|---|---|---:|
| `evidence/p6-05/regression_before_repairs.log` | `evidence/p6-05/regression_before_repairs.redacted.log` | 1 (dòng 470) |
| `evidence/p6-04/baseline_tests_before_update.log` | `evidence/p6-04/baseline_tests_before_update.redacted.log` | 8 |
| `evidence/p6-04/closure_regression.log` | `evidence/p6-04/closure_regression.redacted.log` | 2 |

- Git: `git ls-files evidence` = 0, `git diff --cached` = 0. Các file `*.log` bị `.gitignore` bỏ qua. **Lưu ý:** `evidence/` vẫn hiện là untracked và các file không phải `.log` (ví dụ `evidence/gmail-smtp/*.txt`) **không** bị ignore. Không dùng `git add evidence/` hay `git add -A`.
- Quét toàn bộ `evidence/` theo loại, không in giá trị:
  - JWT/Bearer: chỉ ba file gốc ở bảng trên.
  - Mật khẩu: 4 literal trong `p6-04/baseline_tests_before_update.log`, đều là giá trị có sẵn trong source test được Git theo dõi.
  - Mẫu "4 nhóm 4 chữ" trong `p6-04/regression_full_run2.log`: dương tính giả (chữ tiếng Anh thường).
  - Email: chỉ miền `example.test` và `legacy.bookstore3p.vn` (dữ liệu test/legacy).
  - Không có `vnp_SecureHash`, URL PAY có query, giá trị `TESTONLY`, chữ ký 128 hex hay `X-Internal-Token`.
- Lịch sử đọc `.env`, phân biệt theo lượt:
  - **Lượt ban đầu của P6-05:** lượt pytest DB đầu dùng fixture cũ (mặc định đọc `.env` gốc khi không đặt `TEST_ENV_FILE`). Một kiểm Order chạy trực tiếp kế thừa `env_file=".env"` của Order. Không thể khẳng định lịch sử chưa từng đọc `.env`.
  - Các evidence P6-04 sinh ra khi fixture cũ còn hiệu lực, nên cấu hình mà chúng đã đọc không xác định được từ log.
  - **Cấu hình lượt cuối và closure:** fixture chỉ đọc `TEST_ENV_FILE`, từ chối `.env`/`.env.demo`, `VNPAY_HASH_SECRET` phải là `TESTONLY`. Các lượt closure lần 2 dùng `bs3p-p605-finalpass.test` (mọi bí mật có tiền tố test) và DB tạm tự sinh.
- Không đọc hay thay đổi `.env`, `.env.demo` hoặc credentials Seminar.

### C01-R — REPRO-03 cạnh tranh thật

- Giữ `test_repro_03_two_checkouts_different_keys` (nhánh khóa đang giữ). Thêm `tests/p604/test_saga.py::test_repro_03_simultaneous_tx1_on_same_cart`, 3 vòng trên cùng giỏ, hai `Idempotency-Key` khác nhau.
- Cơ chế đồng bộ:
  1. Test giữ `SELECT … FROM carts … FOR UPDATE` trên dòng giỏ trong một transaction riêng.
  2. Gửi hai checkout song song, rồi chờ đến khi `pg_stat_activity` cho thấy **đúng hai** backend đang `wait_event_type = Lock` ở câu `SELECT … FROM carts WHERE user_id … FOR UPDATE` của TX1, trong đó một backend bị transaction của test chặn trực tiếp. Backend còn lại xếp hàng sau backend thứ nhất trên cùng tuple lock.
  3. Commit transaction của test để hai TX1 thực sự tranh nhau.
  - Không dựa vào sleep. Fault `delay_before_tx2:3` có sẵn ở stack test (`ORDER_TEST_FAULTS_ENABLED`, không bật ở dev/demo) chỉ giữ khóa checkout của bên thắng hiển thị sau TX1. Không thêm hook mới vào code vận hành.
- Mỗi vòng kiểm:
  - Đúng `201` + `409 CHECKOUT_IN_PROGRESS`.
  - Idempotency bên thắng `COMPLETED` gắn đúng đơn và `201`; bên thua không còn bản ghi vì TX1 rollback (gửi lại cùng khóa sẽ được xử lý như yêu cầu mới; hành vi này có từ P6-04, không đổi).
  - `carts.checkout_order_id` rỗng, giỏ không còn dòng đã đặt.
  - Đơn của khách chỉ có `CONFIRMED`, số đơn tăng đúng 1 mỗi vòng, không còn `CREATING`.
  - Reservation `HELD` của đơn thắng; tồn giảm đúng `2 × số vòng`.
- Lần chạy đầu FAIL do điều kiện quan sát đòi cả hai backend cùng bị transaction của test chặn trực tiếp. Chẩn đoán `pg_stat_activity` cho thấy backend thứ hai chờ tuple lock của backend thứ nhất. Đã sửa điều kiện. Không đổi kỳ vọng nghiệp vụ.
- Kết quả trên stack `bs3p-p605-finalpass`: `tests/p604/test_saga.py` **9/9 PASS** (gồm ca REPRO-03 cũ và mới), lặp riêng ca mới **3/3 PASS**.

### C04-R — Sửa XML ERD-04

- `docs/diagrams/erd/BookStore3P_ERD.drawio`, chỉ trang ERD-04:
  - Thêm nhãn `UQ` cho dòng `vnp_transaction_no` (`tb1k10`), ứng với `uq_attempts_vnp_txn`, partial `WHERE vnp_transaction_no IS NOT NULL`.
  - Ghi chú cuối bảng thành ba dòng: `UQ (order_id) WHERE PENDING/UNCERTAIN` · `UQ (order_id, id) · UQ txn_ref` · `UQ vnp_transaction_no khi có · amount ≥ 5.000`. Ghi chú cao 40 → 54 px, bảng 510 → 524 px, vẫn cách `cod_records` 56 px.
  - Thêm cạnh `e6` `payment_attempt_requests` → `payment_attempts`: đầu nhiều-không-bắt-buộc ở bảng ánh xạ, một-bắt-buộc ở `payment_attempts`, nhãn `fk_par_order_attempt (order_id, attempt_id)`. Đi theo hành lang x = 1072 và y = 95, không cắt bảng nào.
  - Neo của ba cạnh cũ vào `payment_attempts` (`e0`, `e1`, `e4`) được tính lại theo chiều cao mới để giữ nguyên vị trí tuyệt đối.
- Đối chiếu: `services/payment-service/migrations/sql/0003_contract.sql` (`uq_attempts_order_id_id`, `uq_attempts_vnp_txn`, `fk_par_order_attempt … ON DELETE RESTRICT`) và `ERD_SPECIFICATION.md` 5.4.1/5.4.2.
- Kiểm tự động (`evidence/p6-05/closure2_erd04_xml_check.log`):
  - 7 trang parse được, ID trong từng trang duy nhất, không có cạnh treo.
  - `e0`, `e1`, `e4`, `e6` không cắt bảng nào ngoài nguồn/đích. Các đoạn bị cờ "không vuông góc" chỉ lệch dưới 0,1 px do neo làm tròn 4 chữ số như file gốc.
  - Bản gốc trước sửa lưu ở thư mục scratchpad của phiên.
- **Chưa render, chưa kiểm trực quan.** File cần operator xuất lại theo C04 bước 3–5: `ERD-00_TongQuan.png`, `ERD-04_payment_db.png`, `BookStore3P_ERD.pdf`, `SEQ-04_ThanhToanLai_DoiSoat_HetHan.png`, `BookStore3P_Architecture.pdf`.

### Phạm vi bằng chứng closure lần 2

- Chạy lại: migration DB (35), `test_saga.py` (9 + 3 lặp), migration trên bản sao legacy mới.
- Không chạy lại full regression vì không có thay đổi runtime. Migration 0003 chỉ chạy khi nâng cấp; stack test đã ở head, nên migration đã sửa **chưa** được chạy lại trong quy trình khởi động container.
- Lượt 415 PASS/417 là bằng chứng lịch sử của revision trước, không phải full regression của revision hiện tại.

## 15. Đề xuất nghiệm thu

Không tự phê duyệt phase. Đề xuất Architect xem xét **CONDITIONAL PASS** cho P6-05 ở phạm vi stack test, với các điều kiện:

| Mục | Trạng thái |
|---|---|
| Hồi quy 417 ca (revision trước closure lần 2), 7 AC mới trên stack test | PASS, bằng chứng lịch sử |
| Focused tests closure lần 2: migration 35/35, `test_saga.py` 9/9 + 3/3 | PASS |
| An toàn credentials của bộ test | PASS; bản che JWT đã tạo, bản gốc giữ cục bộ, không stage (C02-R) |
| `cancelled_at` COD CANCELLED legacy | PASS theo quyết định Architect (C03-R) |
| Migration legacy Payment, AC-MIG-01 | NOT PASSED (2 COD PAID thiếu bằng chứng Shipping; nghiệm thu P6-10) |
| REPRO-03 cạnh tranh thật | PASS (C01-R) |
| ERD-04 XML | PASS ở mức XML/tọa độ (C04-R) |
| ERD-00/04, SEQ-04 bản xuất PNG/PDF | NOT VERIFIED: chưa render, operator xuất và kiểm hình |
| O-05 | Đã đồng bộ; credentials NOT VERIFIED |
| V-00, V-01 PAY/Return, V-03, V-05, V-06, V-08, V-11 | NOT VERIFIED, chờ operator theo mục 13 |
| V-02, V-09 | PARTIAL theo phạm vi ghi ở mục 13 |
| V-01 IPN, V-04, V-07, V-10, O-06, AC-RCN-05 | NOT VERIFIED, P6-10 |
| `VNPAY_QUERYDR_TRUSTED` | Giữ `false` đến khi V-05 được Architect duyệt |
