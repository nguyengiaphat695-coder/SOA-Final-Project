# P6-10 — Kiểm chứng tích hợp và nghiệm thu hệ thống

## 1. Baseline và môi trường

- Baseline P6-09 `6d57c3a46a192aa269996b9670ee2f71e38b45d4`, nhánh `main`. Stack tích hợp riêng `bs3p-p610-qa`, Docker Engine 29.9.2, PostgreSQL 16, Gateway `http://127.0.0.1:19380`.
- QA dùng Mailpit, VNPay test keys và QueryDR mock có chữ ký. Trust bật trong cấu hình QA dành riêng cho mock để kiểm chuỗi chuyển trạng thái, trust mặc định và cấu hình merchant thật giữ `false`. Không chia sẻ credential hoặc dữ liệu đơn hàng giữa các profile.
- Người vận hành đã cho phép dừng bảy stack QA cũ để giải phóng tài nguyên. Giữ stack merchant, Sandbox và demo cuối cùng. Bảo toàn các volume.
- Trước lượt chốt ngày 03/12/2026, Docker Engine phản hồi, RAM khả dụng 2.118 MiB và đĩa trống 36,2 GiB. Lượt chốt dùng volume `bs3p-p610-qa-final-postgres-data`. Volume `bs3p-p610-qa_postgres_data` của lượt đầu được giữ cùng các bản sao phục hồi. Kiểm trực tiếp Order runtime có `OUTBOX_DESTINATIONS=catalog,notification,payment,shipping` và `OUTBOX_ALLOW_DISABLED_CONSUMERS=false`.

## 2. Full regression và các lượt kiểm riêng

| Lượt | Collected | PASS | FAIL | ERROR | SKIP | XFAIL | Exit | Phạm vi |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Full QA 1 | 488 | 434 | 52 | 2 | 0 | 0 | 1 | 28 phút 31 giây trên stack mới với cả bốn consumer |
| Swagger chẩn đoán | 1 | 0 | 1 | 0 | 0 | 0 | 1 | Sandbox lệnh không cho phép kết nối localhost (`WinError 10013`) |
| Swagger chẩn đoán có quyền loopback | 1 | 0 | 1 | 0 | 0 | 0 | 1 | Assertion cũ đòi route Auth nội bộ trong Swagger dù được cấu hình ẩn |
| Đối chiếu sau khi sửa phép kiểm | 1 | 1 | 0 | 0 | 0 | 0 | 0 | Đủ sáu Swagger, route đăng ký thật khớp 107 API triển khai |
| Hồi quy tập trung | 8 | 8 | 0 | 0 | 0 | 0 | 0 | 1 phút 28 giây. Bao phủ cả năm nhóm lỗi bên dưới |
| Full QA chốt | 488 | 486 | 2 | 0 | 0 | 0 | 1 | 35 phút 21 giây trên volume QA mới, đủ bốn consumer |
| Hồi quy Dashboard và hủy COD | 5 | 5 | 0 | 0 | 0 | 0 | 0 | 2 phút 10 giây. Bốn ca P6-09 và một ca hủy COD trên volume QA riêng tiếp theo |

Timeout runtime giữ theo thiết kế. P6-09 đã tăng riêng timeout HTTP client QA từ mặc định 12 giây lên 35 giây để xác minh hai ca Admin dưới tải máy kiểm thử. P6-05 ghi riêng lượt full 450 PASS, 7 FAIL, 2 strict XFAIL và rerun 7/7. Các lượt lịch sử giữ nguyên kết quả gốc.

### Phân loại toàn bộ 54 ca lỗi ở lượt full 1

| Nguyên nhân đã đối chiếu từ JUnit | FAIL | ERROR | Xử lý và bằng chứng tập trung |
|---|---:|---:|---|
| Token Admin dùng chung cả session vượt hạn 15 phút | 48 | 2 | 49 ca có `INVALID_TOKEN`, ca RBAC còn lại trả 401 ở endpoint Admin. Hai ERROR xảy ra ở setup `paid_vnpay`. Kiểm `exp − iat` của token test trong JUnit bằng 900 giây. Fixture đăng nhập theo module, không đổi JWT runtime. Rerun IPN/IDOR, COD, Review và RBAC đạt. |
| Assertion Swagger bao gồm route được ẩn theo `include_in_schema` | 1 | 0 | Registry thực tế đối chiếu với danh mục và schema khớp phạm vi công bố. Rerun đủ sáu Swagger đạt. |
| Kỳ vọng lịch sử `REFUND_COMPLETED` bị từ chối lỗi thời từ P6-06 | 1 | 0 | Dùng BR-NTF-01 đã duyệt. Rerun xác nhận Order được phép gửi thư hoàn tất hoàn và bàn giao, Auth bị từ chối, loại lạ trả 422. |
| Process pytest mang cấu hình retry Mailpit của container | 1 | 0 | Lượt đầu đọc `2/4/6/8/10` giây thay vì giá trị mặc định. Lượt kiểm lại giữ biến SMTP/Notification trong Compose và bỏ khỏi process host, test mặc định đạt. |
| Test backlog giả định Shipping vẫn bị trì hoãn | 1 | 0 | `KeyError: 'shipping'` vì consumer đã chạy. Rerun tạo backlog bằng outage Shipping có kiểm soát, kiểm hiển thị và dispatch sau khôi phục. |
| **Tổng** | **52** | **2** | Danh sách đủ 54 ID ca và phân loại trong `.env.p610.full1-classification.tsv`, không chứa payload hay credential. |

Nhóm token gồm P6-05 Payment 21 FAIL, P6-06 Fulfillment 10, P6-07 Review 5, hồi quy gốc Auth/RBAC 1, Catalog 1, COD 2, VNPay 3 FAIL và 2 ERROR, Cancel/IDOR 3, idempotency/concurrency 2.

Đối chiếu hai JUnit theo test ID cho thấy 53/54 ca lỗi của lượt đầu đã PASS ở lượt chốt. Hai FAIL ở lượt chốt được giữ nguyên với nguyên nhân riêng.

| Ca FAIL ở lượt chốt | Kết quả và xử lý |
|---|---|
| `test_report_receipts_refunds_and_catalog_outage` | `httpx.ReadTimeout` tại lần gọi Catalog summary sau `docker stop`. Gateway ghi 499 sau 34,995 giây, không có upstream status. Các bước xác thực trước outage trả mã dự kiến. Nguyên nhân khiến Gateway chưa nhận phản hồi upstream trong 35 giây chưa xác định. Lượt tập trung dùng lại phép kiểm và timeout hiện có. |
| `test_customer_cancel_cod_confirmed_releases_stock` | Token đã hợp lệ và kho đã trả. Ca này tiến đến một assertion cũ ở lượt chốt. `CREATE_SHIPMENT`/`CANCEL_SHIPMENT` có trạng thái `DISPATCHED` vì D-47 đã bật Shipping. Cập nhật phép kiểm để xác nhận cả hai lệnh đã dispatch và vận đơn `CANCELLED` trên profile tích hợp. Điều kiện kiểm profile chuyển tiếp vẫn giữ nguyên. |

Lượt kiểm lại trên `bs3p-p610-qa-dashboard-postgres-data` đạt cả hai ca lỗi và ba ca hỗ trợ. Khi Catalog ngừng, backlog lên 2 và tuổi sự kiện cũ nhất 13,2 giây. Sau khi Catalog lên lại, cả hai chỉ số về 0. Báo cáo xác thực doanh thu 136.000 VND, tổng thu 204.000 VND, COD chưa đối soát 68.000 VND, hoàn mô phỏng 68.000 VND và tiền thu ròng 136.000 VND. Lượt này giữ timeout client 35 giây và timeout runtime hiện hành. Cả hai volume full trước đó được giữ.

Chrome smoke độc lập với pytest. Lượt đầu, trang chủ, tìm/lọc và chi tiết sách đạt. Script chọn tab Dashboard trước khi phiên Admin khôi phục xong và hết thời gian chờ, exit 1. Lượt sau chờ phiên Admin sẵn sàng rồi kiểm cả ba nhóm số liệu qua Gateway, exit 0. Đã chụp sáu ảnh sau khi phần ảnh trong viewport tải xong. Việc chờ phiên nằm trong script QA.

## 3. Ma trận REPRO-01…12

Các tình huống gốc lấy từ Business Domain Audit. Cả 12 tình huống dưới đây có ca kiểm **PASS trên lượt full QA chốt**. [Business Domain Audit](BUSINESS_DOMAIN_AUDIT.md)

| Mã | Kết quả đúng cần chứng minh | Ca hồi quy |
|---|---|---|
| REPRO-01 | Báo đổi giá tăng/giảm và yêu cầu xác nhận lại | P6-04 `test_repro_01_price_up_and_down_need_reconfirmation` |
| REPRO-02 | Dòng ngừng bán vẫn nhìn thấy và chặn checkout rõ lý do | P6-04 `test_repro_02_inactive_line_stays_visible_and_blocks_checkout` |
| REPRO-03 | Khác idempotency key vẫn chỉ một đơn cho cùng giỏ | P6-04 `test_repro_03_two_checkouts_different_keys` |
| REPRO-04 | Hai yêu cầu cùng key FAILED chỉ có một lần phục hồi | P6-04 `test_repro_04_same_failed_key_twice_concurrently` |
| REPRO-05 | Chặn thu COD sớm, thu và đối soát sau khi giao | P6-06 `test_cod_delivery_and_bulk_settlement` và kiểm điều kiện thu |
| REPRO-06 | IPN hợp lệ đến muộn chỉ tạo một khoản hoàn, tồn đã trả | P6-05 `test_repro_06_late_receipt_refunds_once_and_keeps_inventory_released` |
| REPRO-07 | Hàng hoàn nhập từng dòng theo kiểm hàng, hoàn tiền mô phỏng đúng | P6-06 `test_return_after_delivery_failure` |
| REPRO-08 | Shipping hồi phục nhận lệnh, không tạo vận đơn trùng | P6-06 `test_shipping_outage_does_not_lose_verified_payment` |
| REPRO-09 | Giữ/trả lặp hoặc sai mã không làm lệch tồn | P6-03 `test_inventory.py` |
| REPRO-10 | Tracking công khai không trả PII | P6-06 `test_vnpay_paid_delivery_with_public_privacy` |
| REPRO-11 | Order chết sau reserve, kho và key khôi phục đúng | P6-04 `test_repro_11_order_dies_after_reserve_then_recovery_and_same_key` |
| REPRO-12 | PAY hợp lệ, thanh toán lại có giới hạn, giải phóng giữ kho sau hạn | P6-05 `test_repro_12_repayment_window_and_expiry` |

## 4. Ma trận AC trọng tâm

| AC | Trạng thái | Bằng chứng và phạm vi |
|---|---|---|
| AC-API-01 | **PASS — QA** | Sáu Swagger/OpenAPI qua Gateway, đối chiếu với route đã đăng ký gồm 84 hướng Gateway, 23 nội bộ. 3 alias Shipping ngoài danh mục chính và ẩn trong OpenAPI. Việc chặn Swagger/OpenAPI trên tunnel công khai **NOT VERIFIED**. |
| AC-SRC-02 | **PASS — QA** | Catalog thử thứ hạng theo số lượng, chỉ tính reservation `CONSUMED` có `delivered_at` trong 30 ngày. Loại hủy, hoàn hàng và các bản ghi quá hạn. |
| AC-OBS-01 | **PASS — QA tập trung**, cùng bằng chứng Grafana P6-09 | 7 Prometheus target lên, Gateway và Catalog counter tăng, có metric nghiệp vụ. Dừng Catalog làm `up=0`, backlog/tuổi sự kiện tăng, sau khôi phục về 0. Request ID được nối qua ba tiến trình. Lượt full chốt ghi lỗi timeout ở ca outage. |
| AC-RPT-01 | **PASS — QA tập trung** | Ba nhóm báo cáo đã qua kiểm tổng tiền theo đơn giao, tiền thu, COD và hoàn mô phỏng. Kiểm lọc ngày theo giờ Việt Nam. Lịch sử timeout của lượt full chốt giữ ở mục 2. |
| AC-RPT-02 | **PASS — QA** | Sáu role CONNECT đúng database, 30 cặp truy cập giữa các DB bị từ chối. |
| AC-ADM-01, AC-UX-01 | **PASS — bằng chứng P6-08**, smoke P6-10 đạt | Các hàng đợi Admin và toàn bộ luồng responsive đã kiểm ở P6-08. P6-10 kiểm trang chủ, chi tiết sách, tìm/lọc và Dashboard trên Chrome. |
| AC-OPS-01 | **PASS — bằng chứng thật P6-05** | Web, Return và IPN qua HTTPS trên merchant đã nghiệm thu. Kiểm lại trên bản tích hợp cuối **NOT VERIFIED**. |
| AC-NTF-03 | **PASS — bằng chứng Operator P6-02** | Gmail thật nhận thư đặt COD. P6-05 bổ sung bằng chứng nhận thư xác minh và xác nhận thanh toán qua HTTPS. Kiểm lại bản tích hợp cuối **NOT VERIFIED**. |
| AC-CHK-06, AC-NTF-01/02 | **PASS — QA** | Catalog treo khi giữ kho dẫn tới `503` rồi phục hồi tồn. Notification ngừng vẫn tạo được đơn, thư được nhận sau khôi phục. Sự kiện lặp và đến muộn chỉ tạo một thư trên Mailpit. |
| AC-OBX-01 | **PASS — QA** | Hủy vận đơn đến trước tạo. Shipping giữ tombstone và lệnh tạo lặp không sinh vận đơn hoạt động. |
| AC-OBX-02 | **PASS — QA** | Notification ngừng, Order restart giữa chuỗi hủy. Cả 7 sự kiện của cùng đơn được dispatch đúng thứ tự qua bốn đích. |
| AC-OBX-03 | **PASS — QA** | Order chết sau HTTP, lease hết rồi gửi lại, đúng một biến động trả kho và một thông báo hủy. |
| AC-COD-01/02, AC-SHP-01…04/06, AC-REF-01/02 | **PASS — QA** | Luồng giao và đối soát COD, hành trình và bảo mật tracking, trả từng dòng hàng bán được, hoàn mô phỏng và replay được kiểm trong `tests/p606`. |
| AC-RCN-01…04/06/07 | **PASS — mock và QA** | Chữ ký, claim, giới hạn truy vấn, sau grace, và tiền đến muộn được kiểm trong `tests/p605`. Trust thật vẫn tắt. |
| AC-NTF-08 | **PARTIAL** | Test redaction và lifecycle tự động. Luồng xác minh và đặt lại qua ngrok kèm đối soát đủ log/outbox **NOT VERIFIED**. |
| AC-RCN-05, O-06 | **BLOCKED** | Provider từng trả `99` thiếu chữ ký. Cần xác nhận endpoint, quyền merchant và IP backend trước khi thử giới hạn lại. |
| AC-MIG-01 | **NOT PASSED** | Chưa đủ dữ liệu để cập nhật đầy đủ legacy. Kiểm rehearsal và fresh install ghi ở mục 7. |
| AC-ORD-04 / UC16 | **NOT IMPLEMENTED — COULD** | Reorder chưa triển khai, nằm trong danh mục thiết kế 108. |

## 5. D-47, các luồng và sự cố

Mặc định Order bật đủ `catalog,notification,payment,shipping` và dùng `ORDER_OUTBOX_ALLOW_DISABLED_CONSUMERS=false`. QA kiểm FIFO theo `aggregate` trước các lần gửi đến consumer khác nhau, cả lúc head chưa đến hạn retry và lúc head còn lease. Test bổ sung kiểm Payment down chặn Shipping phía sau, và Notification down cùng Order restart giữ thứ tự bốn đích. Giao nhận outbox vẫn at-least-once. Idempotency tại tầng nghiệp vụ và bảo đảm SMTP theo thiết kế P6-02.

| Luồng hoặc sự cố qua Gateway | Bằng chứng QA |
|---|---|
| COD đến giao thành công và đối soát | `test_cod_delivery_and_bulk_settlement` kiểm checkout, đóng gói, bàn giao, giao, thu và đối soát đúng trạng thái. |
| VNPay mock đến giao thành công | `test_vnpay_paid_delivery_with_public_privacy` dùng attempt và IPN đã ký, kiểm trạng thái đơn/vận đơn khi giao và dữ liệu tracking công khai. |
| Hủy trước bàn giao và hoàn tiền | `test_cancel_before_handover`, `test_ac_can_02_paid_vnpay_cancel_requests_refund_only` và `test_excess_refunds_preserve_order_money_status` kiểm trả giữ kho/voucher, hoàn mô phỏng và bảo toàn khoản đã thu chính. |
| Giao thất bại và hàng hoàn | `test_return_after_delivery_failure` kiểm hai nhánh COD/VNPay, phần bán được nhập lại và cách xử lý tiền. |
| Catalog ngừng lúc checkout | `test_ac_chk_06_catalog_hangs_during_reserve` chứng minh `503`, đơn thất bại và phiếu giữ được trả khi phục hồi. |
| Order ngừng lúc nhận IPN | `test_order_unavailable_after_ipn_and_recovers` giữ được thanh toán và chuyển kết quả tới Order sau hồi phục. |
| Shipping ngừng khi xác nhận thanh toán | `test_shipping_outage_does_not_lose_verified_payment` lưu thanh toán, dispatch lại và vẫn chỉ có một vận đơn. |
| Notification hoặc Payment ngừng | `test_ac_ntf_02_notification_down_then_back`, `test_ac_obx_02_cancel_chain_survives_order_restart`, `test_cod_tombstone_and_enabled_payment_backoff_blocks_fifo` và `test_payment_outage_preserves_new_orders_and_blocks_refund_followers` kiểm hậu tố chưa gửi, khôi phục và nhận đúng một tác động nghiệp vụ. |
| Worker chết, head chưa đến hạn hoặc hết lease | AC-OBX-03 của Order, `test_payment_outbox_crash_after_http_replays_without_double_count`, `test_head_leased_or_not_due_blocks_its_whole_aggregate` và `test_multi_destination_keeps_global_fifo_and_receivers_accept_seq_gaps` đạt. |

## 6. VNPay, Gmail và HTTPS công khai

| Mã | Providers thật | Phạm vi tự động |
|---|---|---|
| V-00 | **PASS P6-05** trên PAY sandbox merchant mới, Gateway và Return HTTPS | Allowlist endpoint |
| V-01 | **PASS P6-05** hai giao dịch `00/00`, Payment PAID, Order CONFIRMED/PAID | PAY, IPN và outbox |
| V-02 | **PASS P6-05** chữ ký IPN và Return hợp lệ, Return chỉ đọc | Vector HMAC-SHA512 và callback |
| V-03 | **PASS P6-05** hủy `24/02`, attempt FAILED, không phát sự kiện tiền | IPN failure |
| V-04 | **NOT VERIFIED** với provider gửi lại | IPN lặp và cạnh tranh |
| V-05 | **BLOCKED**, phản hồi chỉ có `99` và thông báo lỗi, thiếu chữ ký | QueryDR có chữ ký đúng/sai, fail-safe với unsigned |
| V-06 | **BLOCKED**, chưa quan sát `91` có chữ ký thật | `91` trước/sau hạn |
| V-07 | **NOT VERIFIED** provider cho phép thanh toán sau hạn | Tiền đến muộn, hoàn mô phỏng |
| V-08 | **NOT VERIFIED** trên URL Return thật bị sửa | Return thất bại với chữ ký sai hoặc tham số lặp |
| V-09 | **NOT VERIFIED** trên cổng thật dưới 5.000 VND | Kiểm biên Checkout 4.999 và 5.000 VND |
| V-10 | **PASS trong mẫu hai giao dịch P6-05** có hai TransactionNo khác nhau. E-28 **NOT VERIFIED** về phạm vi duy nhất phía provider | Unique index và xử lý cạnh tranh trên ứng dụng |
| V-11 | **BLOCKED**, chưa có `94` có chữ ký và bằng chứng rate limit provider | `94`, rate limit theo attempt và claim dùng chung |
| G-01 | **PASS P6-02/P6-05** người vận hành nhận Gmail xác minh | Mailpit và test SMTP giả lập |
| G-02 | **PASS P6-02 với sai khác kịch bản**. `PASSWORD_RESET` gửi lại thành công sau khôi phục mật khẩu SMTP. Quan sát `SMTPServerDisconnected`, mã `535` **NOT VERIFIED** | Retry worker và redaction theo từng test |
| G-03 | **PASS P6-02 localhost và P6-05 HTTPS**. Người vận hành mở link, xác minh, đăng nhập. P6-05 thêm thư xác nhận thanh toán | Auth token và UI link |

Nguyên nhân gốc của `99` và các điều kiện nâng trust chưa được xác nhận. Hệ thống giữ thanh toán chưa xác minh ở trạng thái an toàn. Các mốc là 15 phút cho attempt, 30 phút cho đơn, thêm tối đa 5 phút grace để xác minh và xử lý saga. Refund trong đồ án được mô phỏng. [Bằng chứng P6-05](P6_05_FINAL_ACCEPTANCE_REPORT.md) · [Bằng chứng P6-02](P6_02_VERIFICATION_REPORT.md) · [Gmail SMTP setup](GMAIL_SMTP_SETUP.md)

Tài liệu QueryDR 2.1.0 vẫn liệt kê `POST application/json` tại `https://sandbox.vnpayment.vn/merchant_webapi/api/transaction`. Source dùng RequestId hex 32 ký tự, `TransactionDate` từ `CreateDate` của lần PAY, `CreateDate` mới theo GMT+7, IP máy chủ từ cấu hình backend và HMAC-SHA512 theo thứ tự trường đã công bố. Tài liệu công khai không xác nhận quyền QueryDR của merchant đang dùng PAY tại host mới. P6-10 chỉ đối chiếu tài liệu và bằng chứng hiện có, giữ nguyên endpoint và gửi 0 request mới tới provider. [QueryDR VNPay 2.1.0](https://sandbox.vnpayment.vn/apis/docs/truy-van-hoan-tien/querydr%26refund.html)

Kiểm cấu hình container merchant2 ở chế độ chỉ đọc. URL nền là HTTPS, Return/IPN cùng origin và đúng path, PAY đúng endpoint đã nghiệm thu, QueryDR đúng endpoint đã công bố và trust tắt. Cấu hình JWT và xác thực nội bộ hiện diện. Gmail dùng STARTTLS cổng 587. Giá trị `VNPAY_QUERYDR_IP_ADDR` hiện chưa có IP ngoài loopback được xác minh. Gateway và Mailpit chỉ bind loopback, sáu service và PostgreSQL không publish cổng host. Đường ngrok và luồng nhà cung cấp trên phiên bản P6-10 chưa chạy lại.

## 7. Migration và backup/restore

Fresh-install QA đã lên `0003_contract` cho Auth, Catalog, Order, Payment và Shipping, `0001_initial` cho Notification. Đã đọc revision trực tiếp từ sáu database QA.

Trên bản sao mới trong QA, kiểm SHA-256 từng file từ manifest P6-00, `pg_restore`, kiểm guard từ chối khởi động unstamped với exit 3, rồi `pg_dump -Fc` và restore lần hai. Số dòng và SHA-256 dữ liệu từng bảng giống nhau trước/sau guard và qua hai lần restore. SHA-256 file nguồn giữ nguyên. Tổng hợp exit 0 trong `.env.p610.legacy.log`.

| Dump P6-00 | Bảng | Dòng | Kết quả QA |
|---|---:|---:|---|
| Auth | 2 | 35 | PASS restore và guard |
| Catalog | 4 | 127 | PASS restore và guard |
| Order | 5 | 96 | PASS restore và guard |
| Payment | 2 | 50 | PASS restore và guard |
| Shipping | 2 | 36 | PASS restore và guard |

Kết quả này kiểm mức backup, restore và guard đối với database cũ chưa stamp. Bản sao đã mở rộng và các precondition contract có bằng chứng riêng từ các phase trước. P6-03 ghi 64 ISBN legacy chưa có căn cứ và 42 biến động kho cần đối chiếu. P6-00 ghi hai lần giữ kho mồ côi. P6-05 ghi hai COD PAID thiếu bằng chứng giao/thu. P6-06 từ chối contract Shipping trên bản sao ở `0002_expand`, giữ nguyên 13 vận đơn và 23 sự kiện. Cần duyệt ánh xạ trạng thái, các lần giao và tác nhân lịch sử. Không bổ sung số liệu hoặc bù tồn giả. AC-MIG-01 **NOT PASSED** giữ đến khi các precondition được duyệt và có bằng chứng kiểm contract trên bản sao. [P6-00](P6_00_VERIFICATION_REPORT.md) · [P6-03](P6_03_VERIFICATION_REPORT.md) · [P6-05](P6_05_FINAL_ACCEPTANCE_REPORT.md) · [P6-06](P6_06_VERIFICATION_REPORT.md)

## 8. Đồng bộ API, quy tắc và sơ đồ

- Giữ sáu microservice, 31 Use Case, 35 bảng nghiệp vụ và hai bảng archive Payment. Đã đối chiếu Use Case, ERD, Architecture và Sequence, danh mục API, Business Rules và Implementation Plan. Source Draw.io giữ theo thiết kế đã duyệt, gồm ERD-00, ERD-04 và SEQ-04.
- Đã xuất lại **24 PNG và 3 PDF** từ ba source Draw.io bằng Draw.io Desktop 32.7.4 và Poppler. Đã xem bố cục của 24 trang, xem chi tiết ERD tổng quan, Payment và sequence thanh toán/đối soát/hết hạn. PDF tương ứng 7 trang Use Case, 7 ERD và 10 Architecture/Sequence. Lượt tiếp tục P6-10 kiểm lại số trang bằng `pdfinfo` và xác nhận SHA-256 của toàn bộ 27 tệp trong thư mục sơ đồ khớp bản xuất. [Draw.io Desktop](https://github.com/jgraph/drawio-desktop/releases/tag/v32.7.4)
- BR-SRC-06/D-32 và BR-INV-16 thống nhất. Order phát thời điểm `DELIVERED`, Catalog lưu `delivered_at` trên reservation `CONSUMED` và cộng số lượng trong cửa sổ 30 ngày. Đơn hủy, giao thất bại, hàng hoàn và đơn quá cửa sổ không được cộng. Trang chủ không dùng đơn đặt hoặc số lượng thanh toán làm số bán chạy. Ca kiểm cửa sổ và xếp hạng ở lượt full 1 đã PASS.

## 9. Thay đổi và lỗi đã xử lý

- Compose và cấu hình Order dùng đủ bốn consumer theo gate D-47. Giữ chế độ tương thích để chạy profile chuyển tiếp có chủ đích.
- Bổ sung Swagger/OpenAPI Notification qua Gateway với cấu hình nhất quán với các service đã có. Phép kiểm đọc độc lập danh mục API, registry route của từng service và schema qua Gateway, tôn trọng `include_in_schema`.
- Đồng bộ kiểm thử quyền gửi thông báo với BR-NTF-01. Order được gửi thư hoàn tất hoàn tiền mô phỏng và bàn giao, Auth vẫn bị chặn với cả hai loại, loại ngoài hợp đồng trả 422.
- Với consumer Shipping hoạt động, ca Admin backlog tự tạo đơn và dừng ngắn Shipping trong QA để kiểm có backlog lúc ngừng, rồi xác minh dispatch sau hồi phục.
- Ca hủy COD kiểm hai lệnh Shipping đã dispatch và trạng thái `CANCELLED` thực tế khi D-47 đã bật toàn bộ đích.
- Các guard kiểm thử cho phép đúng project QA tích hợp, giữ các môi trường QA lịch sử. Catalog 41 sách và dashboard yêu cầu báo cáo rỗng chạy trước các ca tạo dữ liệu trên QA P6-10.
- Bổ sung kiểm cửa sổ bán chạy và điều kiện FIFO xuyên đích. Runtime timeout, logic tính bán chạy, hoàn tiền, catalog demo và giao diện giữ nguyên.

## 10. Blocker và giới hạn

- **BLOCKED** QueryDR thật O-06/AC-RCN-05. Sau khi VNPay xác nhận endpoint đã công bố, quyền QueryDR merchant, IP outbound và giới hạn tần suất, Operator kiểm trên attempt Sandbox hợp lệ với trust tắt. Chỉ cân nhắc bật trust khi có chữ ký, binding và dữ liệu phản hồi hợp lệ được duyệt.
- **NOT PASSED** AC-MIG-01. Độ đầy đủ của dữ liệu legacy cần xử lý riêng trên bản sao có kiểm soát.
- **NOT VERIFIED** E-28 toàn phạm vi provider, V-04/V-07/V-08/V-09 thực tế, kiểm thiết bị khác và AC-NTF-08 đầy đủ qua HTTPS. UC16 optional. Rate limit ghi Review theo BR-REV-12 còn mở ở mức SHOULD. Ảnh demo có fallback, khả năng tải phụ thuộc CDN Open Library.
- **NOT VERIFIED** việc chặn Swagger/OpenAPI trên tunnel công khai. Kiến trúc yêu cầu chặn tài liệu ở profile công khai. Gateway mặc định phục vụ Swagger cho QA và local, cùng cấu hình đó không tự tắt tài liệu khi đưa qua ngrok. Operator cần áp dụng policy chặn và kiểm từ bên ngoài trước demo công khai. [Kiến trúc](MICROSERVICES_ARCHITECTURE.md) · [ngrok Traffic Policy](https://ngrok.com/docs/gateway/traffic-policy/getting-started/agent-endpoints)
- **PARTIAL** về tính ổn định thời gian phản hồi Catalog summary khi service dừng. Lượt full chốt ghi timeout, lượt chạy lại đúng kịch bản đạt. Tiếp tục ghi nhận request ID, thời gian và upstream status nếu tái xuất hiện.

## 11. Khởi chạy và demo

Thực hiện hướng dẫn QA/mock trong [README](../README.md). Dùng project riêng với cổng loopback. Kiểm Gateway health, `/docs/{service}`, Prometheus và Grafana, giữ `ORDER_OUTBOX_ALLOW_DISABLED_CONSUMERS=false` và đủ bốn đích. Dùng Mailpit kiểm thư QA.

Nếu có lịch nghiệm thu lại với providers, dùng cấu hình merchant ngoài Git trên một môi trường riêng đã được phép. Kiểm `PUBLIC_BASE_URL` HTTPS, Return và IPN cùng hostname Gateway, PAY host được cấp, JWT và xác thực nội bộ. Chỉ đưa cổng Gateway qua tunnel. PostgreSQL, Mailpit, Prometheus, Grafana và cổng trực tiếp của service giữ nội bộ/localhost. Operator thực hiện thanh toán Sandbox và kiểm Gmail thủ công. Chỉ lưu trạng thái đã ẩn danh cùng correlation ID, không lưu token, địa chỉ mail, App Password hoặc hash secret.

## 12. Evidence và log cục bộ

- `.env.p610.full1.log` và `.env.p610.full1.xml` chứa lượt full đầu. `.env.p610.full1-classification.tsv` chứa phân loại đã lược dữ liệu. `.env.p610.swagger.log` và `.env.p610.targeted.{log,xml}` là các lượt kiểm riêng. `.env.p610.fresh-stack.log` và `.env.p610.full2.{log,xml}` ghi lượt chốt. Đi cùng có các file `.exit` của từng lượt.
- `.env.p610.dashboard-stack.log` và `.env.p610.dashboard.{log,xml,exit}` lưu lượt kiểm lại Dashboard và hủy COD.
- `.env.p610.legacy.log` và `.env.p610.legacy-result.json` lưu tổng hợp rehearsal. `.env.p610.diagrams/` lưu các bản xuất đối chiếu, bản bàn giao ở `docs/diagrams/`.
- `.env.p610.browser.log` và `.env.p610.browser-rerun.log` lưu hai lượt Chrome. Sáu ảnh QA trong `.env.p610.evidence/` gồm `desktop-home.png`, `mobile-home.png`, `tablet-home.png`, `desktop-book.png`, `mobile-book.png` và `admin-dashboard.png`.
- Hồ sơ P6-05/02 dẫn nguồn provider thật đã được Operator xác nhận. Dữ liệu và hồ sơ cục bộ giữ ngoài danh sách stage.

## 13. Tệp đề xuất stage

**47 đường dẫn được Architect duyệt cho commit local.**

- `.env.example`, `README.md`, `docker-compose.yml`, `infra/nginx/nginx.conf`, `services/order-service/app/config.py`.
- `docs/API_SPECIFICATION.md`, `docs/PROGRESS.md`, `docs/P6_10_VERIFICATION_REPORT.md`.
- `tests/conftest.py`, `tests/gateway/test_gateway.py`, `tests/p602/test_notification_api.py`, `tests/p603/test_inventory.py`, `tests/p604/test_orders.py`, `tests/p604/test_zz_faults.py`, `tests/p605/test_payment_e2e.py`, `tests/p606/test_fulfillment.py`, `tests/p607/test_reviews.py`, `tests/p608/test_demo_catalog.py`, `tests/p609/test_monitoring_dashboard.py`, `tests/test_05_cancel_idor.py`.
- `docs/diagrams/usecase/` gồm `BookStore3P_UseCase.pdf`, `UC-00_TongQuan.png`, `UC-01_TaiKhoan.png`, `UC-02_MuaSach.png`, `UC-03_DanhMuc_TonKho_DanhGia.png`, `UC-04_DonHang_VanChuyen.png`, `UC-05_ThanhToan_HoanTien_DoiSoat.png`, `UC-06_Voucher_QuanTri.png`.
- `docs/diagrams/erd/` gồm `BookStore3P_ERD.pdf`, `ERD-00_TongQuan.png`, `ERD-01_auth_db.png`, `ERD-02_catalog_db.png`, `ERD-03_order_db.png`, `ERD-04_payment_db.png`, `ERD-05_shipping_db.png`, `ERD-06_notification_db.png`.
- `docs/diagrams/architecture/` gồm `BookStore3P_Architecture.pdf`, `ARCH-01_TongQuan.png`, `ARCH-02_GiaoTiep.png`, `ARCH-03_TrienKhai.png`, `SEQ-01_DangKy_XacMinh.png`, `SEQ-02_Checkout_COD.png`, `SEQ-03_Checkout_VNPay_IPN.png`, `SEQ-04_ThanhToanLai_DoiSoat_HetHan.png`, `SEQ-05_Huy_TienDenMuon_ThuTrung.png`, `SEQ-06_BanGiao_GiaoHang_COD.png`, `SEQ-07_GiaoThatBai_HangHoan_HoanTien.png`.

## 14. Kết luận

Architect chính thức chấp thuận **P6-10 — CONDITIONAL PASS — DEVELOPMENT/DEMO CLOSED**. Phase 06 đóng trong phạm vi development/demo trên baseline `6d57c3a46a192aa269996b9670ee2f71e38b45d4`. Đủ 12/12 REPRO, D-47 hoạt động trên bốn đích, sáu Swagger và các luồng COD, Shipping, VNPay mock, hoàn mô phỏng, kho và kiểm soát truy cập đã có bằng chứng QA. Diễn tập backup/restore bảo toàn cả năm bản sao.

Full chốt giữ nguyên 486 PASS, 2 FAIL, exit 1. Architect chấp thuận đóng ca hủy COD vì assertion theo D-47 xác minh hai lệnh Shipping đã dispatch, vận đơn `CANCELLED` và ca đã đạt ở lượt chạy riêng 5/5. Timeout Catalog summary khi service dừng vẫn là giới hạn đã biết. Nguyên nhân gốc chưa được xác định. JWT và timeout runtime giữ nguyên.

Danh mục có **108 endpoint thiết kế**, **107 API triển khai**, UC16 **NOT IMPLEMENTED — COULD** và **3 alias Shipping ngoài danh mục chính**. QueryDR thật vẫn **BLOCKED**, `VNPAY_QUERYDR_TRUSTED=false` và **AC-MIG-01 NOT PASSED**.

Phase 07 tiếp nhận kiểm tra VNPay Sandbox và Gmail thật trên phiên bản cuối, xác minh chặn Swagger/OpenAPI qua tunnel công khai và kiểm thử trên thiết bị khác. Phase 07 chưa bắt đầu tại thời điểm đóng nghiệm thu này.
