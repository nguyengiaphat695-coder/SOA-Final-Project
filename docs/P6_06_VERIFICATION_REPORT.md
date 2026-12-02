# P6-06 — Kiểm chứng Shipping, COD và Refund

Ngày 02/12/2026. Baseline `main` tại `ad4557786718ca426410d7b56576e1531890d3a2`. P6-05 đã **CONDITIONAL PASS — DEVELOPMENT/DEMO CLOSED** theo quyết định Architect. [Nghiệm thu P6-05](P6_05_FINAL_ACCEPTANCE_REPORT.md)

## 1. Phạm vi và chức năng

- UC08, UC22, UC23, UC25 và UC26 trong phạm vi thiết kế 6 service, 31 use case và 35 bảng nghiệp vụ.
- Shipping tạo đúng một vận đơn mỗi đơn, xử lý hủy trước tạo bằng dấu hủy và ghi lịch sử chỉ thêm. S7 kiểm điều kiện bàn giao dưới khóa dòng Order. S8 đồng bộ giao thành công và chuyển hoàn. Lần thất bại thứ ba hoặc khách từ chối chuyển `RETURNING`. Số lần giao cho phép nhận diện bản lặp đến muộn.
- Catalog tiêu thụ phiếu giữ khi bàn giao. Admin kiểm từng dòng sách sau khi hàng hoàn đến kho. Catalog chỉ nhập lại sách còn bán được và ghi riêng sách hỏng.
- COD thu khi giao thành công. Admin đối soát các bản ghi `COLLECTED`, lưu tham chiếu, người thao tác và thời điểm. Refund mô phỏng dùng yêu cầu có sẵn, lưu dấu vết Admin và đồng bộ về Order qua `REFUND_COMPLETED`.
- Gateway công khai đúng danh sách trường BR-SHP-12. Hai đường dẫn tra cứu dùng chung giới hạn theo IP kết nối, 60 yêu cầu/phút với burst 12. Thông tin Admin nhập về vị trí chỉ có ở chi tiết đã phân quyền.
- Notification dùng Durable Outbox cho thư bàn giao, thông báo yêu cầu và hoàn tất hoàn tiền. UI Customer hiển thị hành trình, thanh toán và hoàn tiền. UI Admin xử lý vận đơn, kiểm hàng hoàn, đối soát COD và xác nhận hoàn tiền mô phỏng. [Hợp đồng API](API_SPECIFICATION.md)

## 2. Ma trận kiểm chứng

| UC / AC / REPRO | Kết quả | Bằng chứng |
|---|---|---|
| UC08 · AC-SHP-04 · REPRO-10 · AC-PAY-12 (phạm vi vận đơn) | **PASS QA** | Tập trường và mô tả công khai, bí danh an toàn, hai endpoint giới hạn chung trả `429`, khách khác `404`, Admin và nội bộ được bảo vệ. Chrome kiểm giao diện công khai và chủ đơn |
| UC22 · AC-SHP-03/06 | **PASS QA** | Bàn giao đơn chưa đóng gói hoặc đã hủy bị từ chối. Bỏ qua chặng bị từ chối. Lặp bàn giao/chặng giữ một sự kiện mỗi bước và có actor Admin |
| UC22 · AC-SHP-01/02 | **PASS QA** | VNPay thất bại 3 lần `ABSENT` và COD bị `REFUSED` lần đầu đều về `RETURNING`. Lệnh cũ có số lần giao giữ nguyên chặng hiện hành |
| UC22/25 · AC-COD-01/02 · REPRO-05 | **PASS QA** | COD chỉ `COLLECTED` khi giao. Lô chỉ có COD chưa thu trả `409`. Lô kết hợp đối soát bản ghi đủ điều kiện, trả bản ghi bỏ qua, lưu tham chiếu và người xử lý. Chrome kiểm chuỗi giao và đối soát |
| UC23 · AC-INV-04 · REPRO-07 | **PASS QA** | Kho giảm một lần khi giữ, tiêu thụ tại bàn giao, chờ kiểm mới nhập lại. Một fixture trả 2 sách bán được và 1 sách hỏng. Đơn COD về `RETURNED/VOID`, VNPay về `RETURNED/REFUND_PENDING` trước khi hoàn |
| UC26 · AC-REF-01/02 | **PASS QA/VNPay test** | Hoàn khi hủy trước bàn giao và khi nhận lại hàng. Một yêu cầu mỗi attempt, thiếu mã `422`, hoàn lại `409`, Order nhận đúng sự kiện. Mailpit có thư yêu cầu và hoàn tất, nội dung xác nhận mô phỏng |
| UC26 · AC-PAY-05/10 | **PASS QA/VNPay test** | Hoàn khoản dư giữ đơn đã được tính là `PAID`. Đơn hủy nhận hai khoản muộn chỉ chuyển `REFUNDED` sau khi cả hai hoàn tất |
| UC22 · AC-OBX-01 · REPRO-08 | **PASS QA/VNPay test** | Tombstone chặn lệnh tạo muộn. Dừng Shipping sau checkout, IPN hợp lệ vẫn ghi `PAID` và Order xác nhận. Lệnh và thư chờ theo FIFO. Shipping lên lại tạo đúng một vận đơn và hai sự kiện chuyển `DISPATCHED` |
| Schema và migration Shipping · AC-MIG-01 | **PASS kiểm tra schema/guard QA** · **AC-MIG-01 NOT PASSED** | PostgreSQL 16 kiểm upgrade/downgrade/upgrade, ràng buộc và lịch sử chỉ thêm. Bản sao legacy tạm giữ revision `0002_expand`, 13 vận đơn và 23 sự kiện, băm nội dung hai bảng giữ nguyên |

## 3. Bằng chứng chạy kiểm thử

Stack `bs3p-p606-qa`. Gateway loopback cổng `18480`, PostgreSQL 16 và Mailpit riêng. Lúc kiểm tra có 13 container healthy, kể cả QueryDR mock và Mailpit. Bốn đích Order outbox bật và ngoại lệ D-47 tắt trong QA. IPN/Return được ký bằng secret dành cho test. Không có giao dịch thật trong kết quả P6-06.

| Lần chạy | Kết quả và exit code | Log cục bộ ở thư mục gốc, Git ignore |
|---|---|---|
| Lên stack riêng, build và health check | 13 healthy, exit 0 | `.env.p606.build.log` |
| Chẩn đoán hai ca Shipping trước khi bỏ strict XFAIL | 1 PASS, 1 FAIL, exit 1. Sửa kiểu tham số câu SQL cập nhật Shipping | `.env.p606.xfail-check.log` |
| Kiểm Gateway trong lúc triển khai | 14 PASS, 2 FAIL, exit 1. Sửa harness để kiểm mã chặn Gateway và tạo lần thử VNPay trước lúc dừng Shipping, vì báo giá checkout cần S3 | `.env.p606.gateway-tests.log` |
| Hồi quy tập trung Order, Catalog, Payment, Notification, RBAC, Shipping và Durable Outbox | 59 collected, 58 PASS, 1 FAIL, exit 1. Ca COD sắp xếp nhật ký tồn theo UUID. Rerun dùng thứ tự thời điểm nghiệp vụ, giữ kỳ vọng một lần giữ và một lần tiêu thụ | `.env.p606.focused.log` |
| Rerun mới P6-06 và hai ca Shipping từ P6-05 | 13 collected, 13 PASS, exit 0. Lô COD chốt hai bản ghi đủ điều kiện và bỏ qua bản ghi chưa thu. Hai ca Shipping cũ PASS dưới dạng test thường | `.env.p606.fulfillment-final.log` |
| Tương thích D-47 với Shipping tạm tắt riêng ở QA | 2 PASS, exit 0. Dấu hủy COD, FIFO khi Payment lỗi và backlog Shipping tiếp tục đúng kỳ vọng của cấu hình chuyển tiếp. Khôi phục đủ bốn đích sau kiểm thử | `.env.p606.parked.log`, `.env.p606.parked-restore.log` |
| PostgreSQL 16, Shipping migration/schema | 5 PASS, exit 0 | `.env.p606.schema.log` |
| Kiểm guard trên bản sao legacy trong RAM với volume nguồn chỉ đọc, mạng tắt | psql exit 3 đúng kỳ vọng, kiểm tra bất biến exit 0. So revision, số dòng và băm nội dung, lưu số dòng | `.env.p606.legacy-guard.log` |
| Chrome headless qua Gateway và `node --check` ba module JS | Chrome 3 luồng PASS, exit 0. Admin COD, Admin hoàn hàng/hoàn tiền VNPay mô phỏng và Customer xem chi tiết/tra mã. Ba module JS hợp lệ | `.env.p606.browser.log` |

Chrome xác nhận chức năng tại localhost với yêu cầu tài nguyên ngoài bị chặn. Trong lúc kiểm, phát hiện link thư dùng `?id=` còn trang đơn đọc `?order_id=`. Trang hiện hỗ trợ cả hai tham số để thư mở đúng đơn. Kiểm đa thiết bị và hiển thị với CSS từ CDN còn **NOT VERIFIED**.

## 4. Demo trên stack QA đang chạy

Mở [Gateway QA](http://127.0.0.1:18480). Dùng tài khoản test và hộp thư [Mailpit QA](http://127.0.0.1:18425). Để dựng lại, truyền cấu hình test riêng với `--env-file`, project riêng và dùng ba overlay `infra/testing/compose.p605-local.yml`, `infra/testing/compose.p605.yml`, `infra/testing/compose.p606.yml` sau Compose chính, kèm `--profile test`. Để cấu hình dựa trên stack đã kiểm, giữ mọi thông tin xác thực giả trong tệp cục bộ Git ignore.

1. Khách tạo đơn COD. Admin vào **Đơn hàng → Bắt đầu đóng gói**. Trong **Vận đơn & Giao hàng**, chọn lần lượt bàn giao, trung chuyển, đang giao và giao thành công. Trong **Thanh toán & Đối soát COD**, chọn bản ghi đã thu, nhập mã và đối soát. Khách mở chi tiết và dùng mã vận đơn để tra cứu công khai.
2. Dùng lần thử VNPay đã xác nhận qua callback test. Admin đóng gói và đưa vận đơn đến chặng đang giao. Chọn **Giao thất bại** và nhập lý do. Thử các lần tiếp theo đến lần 3, hoặc chọn **Khách từ chối nhận hàng** để chuyển hoàn ngay.
3. Mở **Đơn hàng → Hàng hoàn chờ kiểm tra → Xem**. Nhập số lượng còn bán được từng dòng và xác nhận. Sau khi consumer xử lý, vận đơn `RETURNED`. Đơn COD kết thúc với `VOID`. Với VNPay, chọn yêu cầu trong **Hoàn tiền mô phỏng**, nhập mã tham chiếu và xác nhận. Khách thấy trạng thái hoàn tiền và Mailpit nhận thông báo.

Chạy demo tự động tạo dữ liệu, ký callback giả và kiểm cả hai nhánh giao thất bại trong PowerShell.

```powershell
$env:TEST_ENV_FILE = (Resolve-Path .env.p606.test).Path
$env:PYTHONPATH = (Resolve-Path shared).Path
python -m pytest -q tests/p606/test_fulfillment.py -k test_return_after_delivery_failure
```

## 5. Điều kiện còn mở

- **AC-MIG-01 NOT PASSED.** Shipping chạy được trên database mới. Với dữ liệu legacy, cần duyệt cách ánh xạ sự kiện, người thao tác và bằng chứng liên quan Shipping/Order/COD, kể cả hai COD `PAID` còn thiếu bằng chứng. P6-10 diễn tập upgrade và phục hồi trên bản sao được duyệt.
- **QueryDR thực tế BLOCKED.** Giữ `VNPAY_QUERYDR_TRUSTED=false` ở Sandbox thật. O-06 và AC-RCN-05 mở, chờ xác nhận endpoint/quyền merchant, IP máy chủ và phản hồi ký hợp lệ đủ binding tại P6-10.
- Full regression và nghiệm thu bỏ ngoại lệ D-47 ở môi trường tích hợp thuộc P6-10. Bản xuất ERD-00/ERD-04, SEQ-04 và hai PDF của P6-05 còn **NOT VERIFIED**. Gmail thực tế cho hai mẫu mới chưa được kiểm trong P6-06. Bằng chứng Gmail/PAY thật thuộc P6-05.
- Vận chuyển, ghi nhận thu/đối soát COD và hoàn tiền là các thao tác mô phỏng. P6-06 dùng trạng thái, API, dữ liệu PostgreSQL và liên lạc giữa các service thật.

## 6. Tệp đã được review cho commit local

47 đường dẫn. Các tệp cấu hình QA và log thuộc Git ignore. `docs.zip`, `evidence/` và tệp lạc có từ trước nằm ngoài danh sách.

- `docker-compose.yml`, `infra/testing/compose.p606.yml`, `infra/nginx/nginx.conf`, `infra/db/README.md`
- `docs/PROGRESS.md`, `docs/API_SPECIFICATION.md`, `docs/MICROSERVICES_ARCHITECTURE.md`, `docs/IMPLEMENTATION_PLAN.md`, `docs/P6_06_VERIFICATION_REPORT.md`
- `frontend/admin.html`, `frontend/orders.html`, `frontend/js/admin.js`, `frontend/js/orders.js`, `frontend/js/ui.js`
- `services/notification-service/app/templates.py`
- Trong `services/order-service/app/`: `events.py`, `fulfillment.py`, `orders.py`, `payments.py`, `routers/admin.py`, `routers/internal.py`
- Trong `services/payment-service/app/`: `attempts.py`, `consumers.py`, `main.py`, `routers/fulfillment.py`, `routers/internal.py`
- Trong `services/shipping-service/`: `Dockerfile`, `requirements.txt`, `app/clients.py`, `app/database.py`, `app/exceptions.py`, `app/main.py`, `app/migrate.py`, `app/models.py` (xóa), `app/pricing.py`, `app/schemas.py`, `app/shipments.py`, `app/routers/admin_shipments.py`, `app/routers/internal.py`, `app/routers/quotes.py`, `app/routers/shipping.py`, `migrations/sql/0003_contract.sql`, `migrations/versions/0003_contract.py`
- `tests/db/test_migrations.py`, `tests/p606/test_fulfillment.py`, `tests/test_03_order_cod_lifecycle.py`, `tests/test_04_vnpay_flow.py`

## 7. Quyết định của Architect

Ngày 02/12/2026, Architect chấp thuận **CONDITIONAL PASS — DEVELOPMENT/DEMO CLOSED** và cho phép commit local. Kết quả từng lần chạy được ghi ở mục 3. Các điều kiện ở mục 5 tiếp tục được theo dõi tại P6-10. P6-07 là giai đoạn tiếp theo.
