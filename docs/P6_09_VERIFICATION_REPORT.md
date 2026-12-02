# P6-09 — Kiểm chứng Monitoring và Dashboard Admin

Ngày 02/12/2026. Baseline local `0ea4e2cd6a3ea8506bb7fc9c107d0c6a8e77015e` trên `main`. P6-08 đã đóng development/demo.

**PASS — DEVELOPMENT/DEMO CLOSED.** Architect đã duyệt báo cáo và cả 5 ảnh bằng chứng, xác nhận AC-OBS-01, AC-RPT-01 và AC-RPT-02 đạt trong phạm vi QA.

## 1. Phạm vi triển khai

| Nguồn | Dữ liệu triển khai |
|---|---|
| Nginx exporter | `nginx_up`, tổng HTTP request, tốc độ từ bộ đếm và kết nối Nginx. |
| Sáu service | `up`, tổng HTTP request, tốc độ, 4xx/5xx và p95 từ histogram. Nhãn HTTP chỉ gồm nhóm status, method và route template. |
| Auth, Order và Payment | `outbox_backlog`, `outbox_oldest_pending_age_seconds`, `outbox_dispatch_total`. Điểm đến cố định. Gauge trở về 0 khi hàng đợi hết sự kiện. |
| Order | `order_status`, `order_stale_creating` theo ngưỡng REC-01. |
| Payment | `payment_attempt_status` gồm `UNCERTAIN`, `payment_refunds_requested`, `payment_cod_unsettled`. |
| Notification | `notification_status` gồm `FAILED`. |

Grafana provision dashboard kỹ thuật **Giám sát Microservices & API Gateway** và **Vận hành nghiệp vụ**. Panel vận hành gắn `up` vào truy vấn gauge, hiển thị mất mẫu khi nguồn mất kết nối. Exporter Nginx hiện có cung cấp availability và lưu lượng Gateway. Tỷ lệ lỗi và p95 lấy từ sáu service.

UC28 mở ở **Admin → Dashboard kinh doanh**. Gateway chuyển ba API tóm tắt tới đúng chủ dữ liệu. Bộ lọc dùng giờ Việt Nam và tính cả hai ngày đã chọn. Doanh thu gồm tiền hàng sau giảm và phí của đơn đã giao. Tiền đã thu, COD đối soát và hoàn mô phỏng sử dụng ngày nghiệp vụ tương ứng. Khoản thanh toán thành công thực sự được tính một lần theo attempt; lần thử thất bại và IPN gửi lại không cộng tiền lần nữa. Tồn kho là ảnh chụp hiện tại. Lỗi một API chỉ ảnh hưởng phần của nguồn đó.

Gateway và service ghi JSON theo `X-Request-ID`. Access log dùng route template hoặc đường dẫn cố định đã định danh. Query string, body và thông tin xác thực không được đưa vào access log.

## 2. Kiểm thử và bằng chứng

| Lượt kiểm | Kết quả |
|---|---|
| Unit test bộ lọc ngày | **3 PASS**, kiểm biên ngày Việt Nam, giới hạn tùy chọn và ngày không hợp lệ. Log `.env.p609.unit.log`. |
| Kiểm tra tĩnh | Kiểm cú pháp Python, JavaScript, cấu trúc JSON Grafana và diff. |
| Pytest tích hợp trước khi khôi phục Docker | **1 FAIL, 3 ERROR** do stack chưa khởi động, Gateway và PostgreSQL không kết nối được. Lượt này không chứng minh AC tích hợp. Log `.env.p609.focused.log`. |
| Build và khởi động QA sau khi người vận hành mở Docker | Engine 29.9.2 phản hồi `docker version` và `docker ps`. Image build thành công. Lần khởi động đầu gặp Catalog unhealthy trong lúc PostgreSQL hoàn tất khởi tạo. Các container QA tự thử lại, sau đó tiếp tục với image đã build. Log `.env.p609.stack-live.log` và `.env.p609.stack-live-rerun.log`. |
| Pytest tích hợp khi Gateway và Prometheus đã lên | **2 PASS, 2 ERROR, exit 1** trong 51,24 giây. Prometheus đạt 7 scrape targets UP, bộ đếm Gateway và Catalog tăng sau request, có gauge nghiệp vụ. Kiểm tra vai trò PostgreSQL đạt. Hai ca Admin dừng ở fixture đăng nhập do HTTP read timeout. Log `.env.p609.focused-live.log`. |
| Chạy lại đúng hai ca Admin | **2 PASS, 2 deselected, exit 0** trong 203,97 giây. Dùng timeout client QA 35 giây để chờ đăng nhập trên máy kiểm thử. Timeout Gateway và timeout giữa các service giữ nguyên. Log `.env.p609.focused-rerun.log`. |
| Chrome | Lượt đầu chụp Prometheus và cả hai dashboard Grafana, dừng khi chờ hàng đợi trang Admin. Lượt sau mở tab UC28 khi sidebar đã sẵn sàng và đạt cả hai ca Admin, **exit 0**. Log `.env.p609.browser.log` và `.env.p609.browser-admin.log`. |
| Chrome chụp lại Monitoring | **Exit 0**. Ảnh Targets thấy đủ 7 nguồn UP. Hai ảnh Grafana được chụp lại sau kịch bản Catalog và ba đơn hàng. Log `.env.p609.browser-obs-final.log`. |

**AC-RPT-02 PASS.** Kiểm tra cấu hình runtime cho thấy mỗi container nghiệp vụ có đúng một `DATABASE_URL` tới database do service đó sở hữu. PostgreSQL xác nhận 6 quyền `CONNECT` đúng chủ và từ chối 30 cặp chéo. Ba API UC28 phụ thuộc phiên database cục bộ của service sở hữu.

**AC-OBS-01 PASS trên QA.** Prometheus thấy Gateway và sáu service UP. Sau 4 request Gateway, bộ đếm Gateway tăng ít nhất 4 và bộ đếm route `/api/v1/books` tại Catalog tăng ít nhất 4. Chrome mở hai dashboard provision, Grafana truy vấn dữ liệu Prometheus. Khi Catalog dừng, API tổng hợp Catalog mất kết nối còn Order và Payment vẫn trả số liệu. Sự kiện giao COD qua API tạo backlog Order → Catalog **0 → 1**, tuổi sự kiện quan sát **11 giây**. Sau khi Catalog UP, backlog và tuổi đều về **0**. Log Gateway, Order và Catalog cùng chứa `p609-chain-a21aa67d3f2e4402`. Mẫu token trong query và mẫu Authorization của request thử đều vắng trong log của ba nguồn.

**AC-RPT-01 PASS trên QA.** Kịch bản có một đơn VNPay đã giao, một đơn COD đã giao chưa đối soát, một đơn VNPay đã trả rồi hủy và hoàn mô phỏng. Tiền tính theo lịch Việt Nam. Đơn có lần thử thất bại rồi thanh toán lại và callback gửi lặp vẫn chỉ cộng khoản đã thu đúng một lần.

| Chỉ số trong kịch bản | VND |
|---|---:|
| Doanh thu đơn đã giao | 136.000 |
| Tiền hàng sau giảm | 100.000 |
| Phí vận chuyển | 36.000 |
| Tổng đã thu | 204.000 |
| COD đã đối soát | 0 |
| COD chưa đối soát | 68.000 |
| Hoàn đang chờ sau khi hoàn tất | 0 |
| Đã hoàn mô phỏng | 68.000 |
| Thu ròng | 136.000 |

Đã kiểm kỳ rỗng, ngày đảo ngược, khoản hoàn còn chờ trước khi hoàn tất, 401 khi chưa xác thực và 403 khi là Customer ở cả ba API. Chrome chặn riêng request tổng hợp Catalog và thấy thông báo thiếu dữ liệu, trong khi hai phần Order và Payment vẫn hiển thị.

Ảnh runtime cục bộ. [Prometheus Targets](../.env.p609.evidence/prometheus-targets.png) · [Grafana kỹ thuật](../.env.p609.evidence/grafana-technical.png) · [Grafana nghiệp vụ](../.env.p609.evidence/grafana-operations.png) · [Admin Dashboard](../.env.p609.evidence/admin-dashboard.png) · [Admin khi Catalog mất kết nối](../.env.p609.evidence/admin-dashboard-partial.png)

## 3. Demo

- Prometheus Targets `http://127.0.0.1:20290/targets`. Kiểm tra Gateway và sáu service.
- Grafana `http://127.0.0.1:14200` → thư mục **BookStore3P** → mở hai dashboard. Tài khoản Grafana lấy từ cấu hình QA cục bộ.
- Gateway QA `http://127.0.0.1:19280/admin.html` → đăng nhập Admin → **Dashboard kinh doanh**. Chọn khoảng ngày hoặc bỏ trống để xem toàn bộ.

## 4. Chuyển tiếp

P6-10 giữ full regression, D-47, legacy migration, xuất sơ đồ, cập nhật assertion Gateway theo danh mục endpoint hiện hành và đối chiếu BR-SRC-06/BR-INV-16. QueryDR thực tế vẫn **BLOCKED**, `VNPAY_QUERYDR_TRUSTED=false`, O-06 và AC-RCN-05 mở, **AC-MIG-01 NOT PASSED**.

## 5. Tệp đề xuất stage

- `docs/API_SPECIFICATION.md`, `docs/MICROSERVICES_ARCHITECTURE.md`, `docs/PROGRESS.md`, `docs/P6_09_VERIFICATION_REPORT.md`
- `frontend/admin.html`, `frontend/js/admin.js`, `frontend/js/admin-dashboard.js`
- `infra/nginx/nginx.conf`, `infra/grafana/dashboards/bookstore3p-overview.json`, `infra/grafana/dashboards/bookstore3p-operations.json`
- `services/auth-service/app/main.py`, `services/catalog-service/app/routers/admin.py`
- `services/order-service/app/main.py`, `services/order-service/app/orders.py`, `services/order-service/app/routers/admin.py`
- `services/payment-service/app/main.py`, `services/payment-service/app/routers/admin.py`
- `shared/bookstore_shared/outbox.py`, `shared/bookstore_shared/reporting.py`, `shared/bookstore_shared/request_context.py`
- `tests/p609/test_monitoring_dashboard.py`, `tests/p609/test_report_period.py`

## 6. Kết luận

Architect đã đóng P6-09 ở phạm vi development/demo. Các kết quả ở mục 2 thuộc từng lượt kiểm riêng. Lượt chạy lại dùng timeout 35 giây ở client QA. Timeout runtime của Gateway và giao tiếp giữa các service giữ nguyên. Kịch bản thanh toán dùng IPN ký bằng khóa test và hoàn tiền mô phỏng. Full regression và các điều kiện ở mục 4 thuộc P6-10.
