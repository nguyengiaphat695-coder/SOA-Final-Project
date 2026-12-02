# Phase 07 — Triển khai demo BookStore3P

## 1. Baseline và môi trường

- Baseline `1eb4ccc1787053d1eac1de9c801c1b82d70886b4`. Phase 06 đã đóng **CONDITIONAL PASS — DEVELOPMENT/DEMO CLOSED**. Full chốt P6-10 giữ **486 PASS, 2 FAIL, exit 1**. Targeted cuối giữ **5/5 PASS, exit 0**.
- Docker Engine 29.9.2, RAM khả dụng trước triển khai 1.377 MiB, đĩa trống 34,7 GiB. Dừng riêng stack QA P6-10 để nhường tài nguyên. Giữ các volume QA, legacy, merchant và demo cũ.
- `bs3p-phase07-demo` dùng volume mới và seed đã nghiệm thu gồm 41 ấn bản, 7 thể loại. Credentials runtime lưu trong tệp local được Git ignore. Mật khẩu seed, JWT, token nội bộ và mật khẩu database được sinh mới. Chỉ tái sử dụng cấu hình VNPay Sandbox và Gmail đã được duyệt. Đơn COD mô phỏng ban đầu được giữ nguyên. Bộ dữ liệu minh họa bổ sung được ghi ở cuối báo cáo.

## 2. Container và cơ sở dữ liệu

**11/11 healthy**. Có sáu microservice Auth, Catalog, Order, Payment, Shipping và Notification cùng PostgreSQL, Nginx Gateway, nginx-exporter, Prometheus và Grafana. PostgreSQL có `auth_db`, `catalog_db`, `order_db`, `payment_db`, `shipping_db`, `notification_db`. Order chạy đủ `catalog,notification,payment,shipping`, ngoại lệ D-47 tắt. Order fault injection và Payment test profile tắt. Mailpit và QueryDR mock không có trong stack demo.

## 3. URL truy cập

| Điểm truy cập | URL |
|---|---|
| Website và Swagger local | `http://127.0.0.1:19780`, Swagger `/docs/auth`, `/docs/catalog`, `/docs/order`, `/docs/payment`, `/docs/shipping`, `/docs/notification` |
| Gateway lọc cho ngrok | `http://127.0.0.1:19782` |
| Prometheus | `http://127.0.0.1:20790/targets` |
| Grafana | `http://127.0.0.1:14700` |
| HTTPS public | `https://tactful-bubbly-scenic.ngrok-free.dev` |

## 4. Smoke test

| Hạng mục | Kết quả |
|---|---|
| Trang chủ, 41 sách sạch, 7 thể loại | **PASS** HTTP và API demo |
| Tìm sách không dấu và lọc thể loại | **PASS** API Gateway |
| Đăng nhập seed, JWT sai, RBAC Admin | **PASS**. Khách nhận 403 ở báo cáo Admin, JWT sai nhận 401. |
| Giỏ, checkout, đặt COD, Admin xử lý | **PASS**. Order CONFIRMED và sau thao tác Admin chuyển sang đóng gói, vận đơn mô phỏng READY_TO_SHIP. |
| Dashboard Admin | **PASS** ba API tổng hợp và cả ba nhóm hiện trên Chrome |
| Prometheus và Grafana | **PASS** 7/7 targets UP và 2 dashboard truy cập được qua API Grafana |
| VNPay Sandbox và Gmail thật | **PASS trong luồng đã đối chiếu**. Xem mục 6 và ma trận cuối. |

Shipping, đối soát COD và hoàn tiền giữ cách trình bày mô phỏng đã nghiệm thu. Các thay đổi chỉ ở cấu hình triển khai và route công khai. Dùng smoke tập trung, không chạy lại full regression 488 ca.

## 5. Chính sách tunnel

Gateway demo có hai cổng loopback. Cổng 19780 dành cho máy trình bày với sáu Swagger/OpenAPI. Cổng 19782 chỉ cho các trang ứng dụng, assets và `/api/v1/` qua danh sách route đối chiếu với URI đã chuẩn hóa. `/docs`, `/openapi`, `/internal`, `/metrics`, `/stub_status` và đường dẫn hạ tầng khác bị chặn. Nginx kiểm cấu hình thành công. Smoke cổng 19782 kiểm **17/17** đường dẫn trả 403, xác minh storefront và Return trả 200, yêu cầu IPN thiếu chữ ký bị từ chối bằng mã `97`. Đây là ca bảo mật tuyến IPN.

PostgreSQL, exporter và cổng trực tiếp của sáu service chỉ ở mạng Compose. Prometheus và Grafana bind `127.0.0.1`. Agent ngrok xác nhận đích `127.0.0.1:19782` và `inspect=false`. Qua URL HTTPS công khai, **17/17** đường dẫn bị chặn, storefront, health, Return, trang xác minh và CSS trả 200, Admin không có JWT trả 401, và IPN unsigned trả `97`. Hai HTTP client dùng user-agent không phải trình duyệt nhận JSON `97` ngay cả khi không dùng header bỏ qua cảnh báo ngrok. User-agent trình duyệt có thể nhận trang cảnh báo của ngrok. Callback có chữ ký do VNPay thật gửi vẫn chờ giao dịch Operator. [ngrok Agent CLI](https://ngrok.com/docs/gateway/agent/cli)

## 6. VNPay và Gmail thật

- Cấu hình runtime đã xác minh `PUBLIC_BASE_URL` HTTPS, Return/IPN cùng origin và đúng path, PAY `https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html`, merchant Sandbox đã được duyệt và `VNPAY_QUERYDR_TRUSTED=false`.
- Notification xác nhận `smtp.gmail.com:587` và STARTTLS. Sau bổ sung Phase 07, demo bật `SMTP_ALLOW_PUBLIC_RECIPIENTS=true` cho địa chỉ khách hợp lệ. File env vẫn giữ allowlist cũ để có thể quay lại chế độ giới hạn. QA và các profile khác giữ cờ mặc định `false`. Hai địa chỉ seed tiếp tục bị chặn gửi thư.
- Hai đơn VNPay trên chính deployment Phase 07 đã được đối chiếu trong mục 12. Operator xác nhận nhận Gmail sau hoàn tiền mô phỏng. Notification có bản ghi SENT tương ứng. [Báo cáo P6-05](P6_05_FINAL_ACCEPTANCE_REPORT.md)

### Kiểm chứng gửi tới địa chỉ ngoài allowlist

| Kiểm tra | Kết quả |
|---|---|
| SMTP và worker | **14 PASS**, 12 ngoài phạm vi chọn, exit 0 với mock SMTP. Xác nhận gửi tới địa chỉ mới dù danh sách cũ còn cấu hình, chặn cả hai địa chỉ seed và từ chối profile công khai nếu thiếu STARTTLS hoặc dùng Mailpit. |
| Chống spam trên HTTPS công khai | **PASS**. Request thiếu dữ liệu vào đăng ký nhận 422 rồi 429 khi hết burst. Quên mật khẩu và gửi lại xác minh sử dụng chung bucket công khai và nhận 429 khi vượt ngưỡng. Kiểm thử không tạo tài khoản hay gửi thư. Swagger công khai vẫn bị chặn và Swagger local trả 200. |
| Giới hạn theo tài khoản | Đăng ký giữ ngăn email trùng. Gửi lại xác minh yêu cầu đăng nhập, duy trì 1 lần/60 giây và 5 lần/24 giờ. Quên mật khẩu duy trì 3 token/giờ mỗi khách, giữ thông báo chung và bỏ qua Admin. Các ràng buộc này ở Auth giữ nguyên. |
| Chuyển cấu hình demo | **PASS**. Gateway thêm giới hạn đăng ký 2 yêu cầu/phút, burst 4, và quên mật khẩu/gửi lại 6 yêu cầu/phút, burst 6. Sau khi kiểm Gateway, chỉ recreate Notification để bật cờ. Xác nhận Payment, PostgreSQL, Gateway mới và tiến trình ngrok giữ nguyên qua lần chuyển cờ. |
| Gmail thật và ngoài allowlist cũ | Tài khoản Gmail của hai đơn đã xác minh, thuộc allowlist cũ. Notification ghi nhận thư xác minh SENT và thư hoàn tiền mô phỏng SENT. Kiểm Gmail ngoài allowlist cũ đạt với mock, còn **CHƯA XÁC MINH** bằng thư thật. |

### Kịch bản Operator để trình diễn lại

1. Mở trang đăng nhập HTTPS, chọn **Đăng ký** và dùng Gmail mới ngoài allowlist cũ. Nếu ngrok hiện cảnh báo, chọn **Visit Site** rồi tiếp tục. Mở thư xác minh, bấm liên kết qua cùng domain và đăng nhập. [Trang đăng nhập demo](https://tactful-bubbly-scenic.ngrok-free.dev/login.html)
2. Thêm một sách và địa chỉ mô phỏng, chọn **VNPay Sandbox** ở Checkout. Dùng dữ liệu thẻ test chính thức của VNPay. Quay lại trang kết quả, ghi mã đơn và chờ thư xác nhận thanh toán. Nếu Return hiển thị chờ xác nhận, đối chiếu trạng thái IPN trước khi thử lại. [Dữ liệu thẻ test VNPay](https://sandbox.vnpayment.vn/apis/vnpay-demo/)
3. Dùng điện thoại trên Wi-Fi khác hoặc 4G/5G để mở URL public, kiểm trang chủ, danh mục và chi tiết sách. Báo lại mã đơn và ba kết quả quan sát gồm nhận thư xác minh, nhận thư xác nhận thanh toán và truy cập từ điện thoại. Giữ riêng thông tin thẻ, email, token và liên kết xác minh.

## 7. Kiểm tra thiết bị khác

**PASS — Operator.** Chủ dự án xác nhận truy cập website demo HTTPS trên điện thoại. Loại mạng, hệ điều hành và phiên bản trình duyệt chưa được ghi nhận. Bằng chứng responsive tự động bằng viewport Chrome thuộc lượt kiểm riêng.

## 8. Ảnh và evidence cục bộ

Log khởi động, smoke local, HTTPS public và Chrome lần lượt lưu tại `.env.phase07.start.log`, `.env.phase07.smoke.log`, `.env.phase07.public.log` và `.env.phase07.browser.log`. Cả bốn lượt kết thúc exit 0. Sáu ảnh trong `.env.phase07.evidence/` gồm `desktop-home.png`, `tablet-home.png`, `mobile-home.png`, `desktop-book.png`, `mobile-book.png`, `admin-dashboard.png`. Chrome kiểm ảnh trong viewport đã tải trước khi chụp. Ảnh này ghi lại deployment qua listener lọc local 19782. Kiểm SMTP và giới hạn HTTPS đợt bổ sung có log riêng tại `.env.phase07.mail-tests.log` và `.env.phase07.mail-rate.log`.

## 9. Tệp thay đổi

- `compose.demo.yml` cô lập tên container và publish loopback cho Gateway demo.
- `infra/nginx/nginx.conf` thêm listener Gateway dành cho tunnel và giới hạn route.
- `docker-compose.yml`, `.env.example` và `services/notification-service/app/config.py` thêm cờ gửi tới khách công khai. `services/notification-service/app/worker.py` cập nhật mô tả điều kiện lọc. `tests/p602/test_smtp_worker.py` thêm ca mock cho chính sách mới.
- `README.md`, `docs/GMAIL_SMTP_SETUP.md`, `docs/PHASE_07_DEPLOYMENT_REPORT.md`, `docs/PROGRESS.md` cập nhật hướng dẫn và trạng thái.

## 10. Blocker và giới hạn

QueryDR thật **BLOCKED**, trust vẫn `false`. Nguyên nhân gốc của timeout Catalog summary khi service dừng vẫn chưa được xác định. **AC-MIG-01 NOT PASSED**. Mục 12 tách các ca provider đã đạt, các ca chưa kiểm chứng và phạm vi AC-NTF-08 còn thiếu.

## 11. Quyết định nghiệm thu

Ngày 03/12/2026, chủ dự án duyệt **CONDITIONAL PASS — READY FOR ACADEMIC DEMONSTRATION** và đóng Phase 07 trong phạm vi demo. Triển khai, HTTPS, thanh toán VNPay Sandbox, giao hàng và hoàn tiền mô phỏng, thông báo Gmail, Dashboard và truy cập điện thoại đã có bằng chứng phù hợp với phạm vi từng ca. Các điều kiện mở ở mục 12 vẫn giữ.

## Bổ sung Phase 07 — Danh mục địa chỉ giao hàng

Snapshot địa chỉ ngày 03/12/2026 có **34 đơn vị cấp tỉnh, 3.321 đơn vị cấp xã**, gồm 2.599 xã, 709 phường và 13 đặc khu. Mỗi đơn vị có mã chính thức. Dữ liệu gốc trích từ Phụ lục I và II của Quyết định 19/2025/QĐ-TTg. Đã kiểm mã cấp xã duy nhất toàn quốc và đủ số lượng công bố của từng đơn vị cấp tỉnh. [Công báo 919–920](https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2025/6/45430/57438-1-2025919-92019-2025-qd-ttg.pdf) · [Công báo 921–922](https://congbaocdn.chinhphu.vn/CongBaoCP/CongBao/2025/7/45431/57440-1-921-922.pdf)

Đã đối chiếu danh mục cập nhật năm 2026 của Cục Thống kê. Chuẩn hóa tên thành phố Đồng Nai theo Nghị quyết 30, thành phố Quảng Ninh theo Nghị quyết 36 và thành phố Bắc Ninh theo Nghị quyết 39. Cập nhật loại đơn vị của 10 phường Đồng Nai và 12 phường Bắc Ninh theo Nghị quyết 237 và 388. Điều chỉnh địa giới Hà Nội–Phú Thọ có hiệu lực 01/01/2027, ngoài mốc dữ liệu. [Danh mục Cục Thống kê](https://danhmuchanhchinh.nso.gov.vn/NghiDinh.aspx) · [30/2026/QH16](https://vanban.chinhphu.vn/?docid=218009&pageid=27160) · [36/2026/QH16](https://vanban.chinhphu.vn/?classid=1&docid=219325&orggroupid=1&pageid=27160) · [39/2026/QH16](https://vanban.chinhphu.vn/?docid=219328&orggroupid=1&pageid=27160) · [237/NQ-UBTVQH16](https://vanban.chinhphu.vn/?docid=217876&pageid=27160) · [388/NQ-UBTVQH16](https://vanban.chinhphu.vn/?docid=219223&pageid=27160) · [Điều chỉnh Hà Nội–Phú Thọ](https://xaydungchinhsach.chinhphu.vn/dieu-chinh-dia-gioi-don-vi-hanh-chinh-cap-tinh-cap-xa-119261126224954866.htm)

Tệp duy nhất `shared/bookstore_shared/administrative_units.json` có SHA-256 `be1d9106c7639ab65e7741156ee50c47434a3e9c6b369eecc214e6e238d642ee`. Auth đọc tệp cục bộ để xác thực. Gateway đóng gói cùng tệp làm asset cho form. Hai màn hình dùng chung form có tìm kiếm không dấu, danh sách cấp xã lọc theo tỉnh/thành phố, và ô nhập số nhà, tên đường. Địa chỉ tạo tại checkout được lưu vào sổ địa chỉ rồi chọn để lấy báo giá qua API hiện hành.

Backend trả `422 ADDRESS_UNIT_MISMATCH` nếu tạo hoặc đổi nơi giao với cặp ngoài danh mục. Giữ nguyên nhãn cũ khi chỉ sửa liên hệ hoặc mặc định trên địa chỉ đã lưu. Đơn đã đặt vẫn dùng snapshot cũ. Phí và quy tắc từ chối tỉnh legacy đã sáp nhập của Shipping giữ nguyên, vì tên hiện hành và tên cũ cùng ánh xạ về vùng tương ứng. Không di chuyển dữ liệu.

Kiểm hồi quy riêng trên QA **21 PASS, exit 0** cho sổ địa chỉ, xác thực cặp cấp tỉnh/cấp xã, S9, checkout và báo phí. Chrome kiểm hai màn hình, thử tìm không dấu, kiểm đổi tỉnh làm bỏ lựa chọn cấp xã, lưu từ checkout mobile và kiểm phí Đồng Nai 28.000 đ. Lượt Chrome đầu dừng trước submit vì trường điện thoại bắt buộc chưa điền. Lượt cuối điền đủ trường và đạt cả hai luồng. Ảnh `.env.address.evidence/account-ward-search.png` và `.env.address.evidence/checkout-ward-search-mobile.png` là dữ liệu QA.

**Triển khai demo ngày 03/12/2026 — PASS, exit 0.** Chỉ build và cập nhật `auth-service` và `api-gateway` trên stack demo đang chạy. `nginx -t` đạt, cả hai container mới healthy. Đối chiếu trước và sau xác nhận giữ nguyên danh sách volume, tiến trình ngrok và các container PostgreSQL, Payment, Notification, Order và Shipping. Stack QA P6-10 đã dừng để giải phóng tài nguyên theo quyền đã cấp, tất cả volume được giữ lại.

| Kiểm tra sau triển khai | Kết quả |
|---|---|
| HTTPS công khai, kiểm chỉ đọc | **PASS, exit 0.** Danh mục địa chỉ, ba tệp JavaScript và hai trang HTML trả đúng nội dung theo SHA-256 của bản triển khai. Health trả 200, Swagger và `/internal/` trả 403, API sổ địa chỉ chưa đăng nhập trả 401. |
| Chrome trên Gateway loopback của cùng stack demo | **PASS, exit 0.** Danh mục đủ 34 đơn vị cấp tỉnh và 3.321 đơn vị cấp xã. Backend trả 422 cho cặp sai. Tạo và sửa địa chỉ qua danh sách tìm kiếm không dấu, đổi tỉnh xóa lựa chọn cấp xã trước đó. Checkout mobile lưu rồi chọn địa chỉ Đồng Nai, hiển thị **28.000 đ**, trùng báo giá của API Shipping. Dữ liệu địa chỉ và giỏ hàng tạm đã được dọn, lượt kiểm kết thúc trước bước đặt đơn. |
| Luồng đăng nhập và dropdown qua HTTPS công khai | **PASS — Operator.** Chủ dự án xác nhận đăng nhập, quản lý địa chỉ và chọn Phường/Xã trên HTTPS. Kết quả tự động Chrome dùng fixture được ghi riêng bên dưới. |

Ảnh Chrome của stack demo lưu tại `.env.address-demo.evidence/demo-account-edit.png` và `.env.address-demo.evidence/demo-mobile-checkout-ward.png`. Log Chrome ở `.env.address.demo-browser.log`, mã thoát các lượt triển khai và smoke ở `.env.address.demo-deploy.exit`, `.env.address.https-static.exit` và `.env.address.demo-browser.exit`. Kết quả **21/21 PASS** trên QA vẫn là lượt kiểm riêng.

## Bổ sung Phase 07 — Dữ liệu nghiệp vụ minh họa

Ngày 03/12/2026, tạo dữ liệu **chỉ dùng để trình diễn** qua API hiện hành trên chính stack `bs3p-phase07-demo`. Tài khoản seed đặt COD qua giỏ hàng và checkout. Admin xử lý, bàn giao, chuyển các trạng thái vận đơn mô phỏng và thực hiện đối soát. Catalog tính bán chạy từ đơn DELIVERED, và đánh giá công khai đi qua kiểm tra đã mua. Địa chỉ trên các đơn mới, nội dung đánh giá và mô tả voucher có dấu hiệu nhận biết minh họa. Số liệu tài chính dưới đây là kết quả nghiệp vụ mô phỏng.

| Hạng mục | Kết quả đã đối chiếu |
|---|---|
| Bán chạy | **8** ấn bản qua API trang chủ và sắp xếp bán chạy. Trang chủ theo thiết kế hiển thị 6 thẻ. |
| Đánh giá cao | **7** ấn bản đạt 4–5 sao. Tổng **8 đánh giá** có xác nhận đã mua, gồm 3 đánh giá 5 sao, 4 đánh giá 4 sao và 1 đánh giá 3 sao. **33 ấn bản** vẫn chưa có lượt bán và đánh giá. |
| Đơn và COD | **11** đơn minh họa mới gồm **8 DELIVERED** và **3 CONFIRMED** chờ Admin xử lý. Trong 8 đơn đã giao, **2 SETTLED** và **6 COLLECTED**. Mỗi đơn COD đã giao tự chuyển sang COLLECTED và xuất hiện trong hàng chờ đối soát. Chọn hai đơn dưới đây để trình diễn. Ba đơn chờ xử lý vẫn ở COD_PENDING. Đơn PROCESSING từ smoke trước giữ nguyên. |
| Voucher | **DEMO10** giảm 10% tiền hàng từ **50.000 đ**, tối đa **30.000 đ**, hiệu lực 7 ngày đến **02:12 ngày 10/12/2026, giờ Việt Nam**. Mỗi khách dùng tối đa một lần. Preview kiểm giảm 6.300 đ trên 63.000 đ và chạm trần 30.000 đ trên 315.000 đ. Chưa tiêu lượt voucher. |
| Admin Dashboard | Ba API tổng hợp đạt. Doanh thu đơn đã giao và tiền COD đã thu cùng là **3.512.000 đ**, trong đó **534.000 đ** đã đối soát và **2.978.000 đ** chờ đối soát. Dữ liệu đối chiếu trực tiếp với tổng tiền từng đơn. |
| Kiểm tra HTTPS công khai | **PASS**. Trang chủ trả 200. API trả đủ 8 sách bán chạy và 8 sách có đánh giá. |
| Chrome trên Gateway demo local | **PASS** ở lượt xác minh cuối, exit 0. Hai mục Bán chạy và Đánh giá cao hiển thị mỗi mục 6 thẻ. Ba nhóm Dashboard và dòng DEMO10 trong Admin hiển thị. |
| SMTP và VNPay | 19 thông báo của đơn minh họa đều **SKIPPED / RECIPIENT_NOT_ALLOWED**, không có thời điểm gửi. Cấu hình SMTP, VNPay, ngrok và volume giữ nguyên. Lượt bổ sung chỉ dùng COD. |

- **Đã đối soát** `BS20261202-BC88M4`, `BS20261202-AELFCB`.
- **Hai đơn chờ đối soát để trình diễn** `BS20261202-MFN68Y`, `BS20261202-J8869B`.
- **Đơn mới chờ xử lý** `BS20261202-D6B8U6`, `BS20261202-6Z7X3R`, `BS20261202-6RJPGV`.
- **Sách giữ để thực hành lượt bán và đánh giá đầu tiên** `Wonder`, `The Little Prince`, `Những thành phố giấy`.

Tại checkpoint tạo dữ liệu minh họa, có 8 đánh giá trên 8 sách. Mốc **10–15 đánh giá minh họa** còn thiếu ít nhất 2 tại thời điểm đó. Mỗi khách đã xác minh chỉ được có một đánh giá cho mỗi sách đã mua. Kết quả nghiệm thu VNPay/Gmail và đánh giá của Operator được ghi riêng ở mục 12.

Lượt tạo dữ liệu và kiểm tra đầu kết thúc exit 1 ở điều kiện chờ thông báo do script nhầm bộ đếm nhận việc với số lần gửi SMTP. Lượt xác minh lại chỉ đọc đối chiếu trạng thái SKIPPED, lý do RECIPIENT_NOT_ALLOWED và thời điểm gửi rỗng, đạt exit 0. Lượt Chrome đầu chờ sai số thẻ của mục Sách nổi bật. Lượt Chrome cuối dùng điều kiện chờ thẻ đầu tiên ở mục Sách nổi bật và xác nhận đúng 6 thẻ ở từng mục cần kiểm. Các lượt xác minh giữ nguyên đơn, voucher và đánh giá.

Kết quả API lưu trong `.env.phase07.business-result.json`. Bốn ảnh trong `.env.phase07.business.evidence/` gồm `bestsellers.png`, `rating.png`, `business-dashboard.png` và `business-voucher.png`. Không chạy full regression.

## Bổ sung Phase 07 — Nút thêm địa chỉ qua HTTPS

Tái hiện lỗi bằng cách nạp mô-đun JavaScript ở baseline cùng HTML của bản địa chỉ hai cấp. JavaScript cũ của sổ địa chỉ gắn sự kiện vào nút đóng của form cũ. Phần tử này đã bị bỏ khỏi HTML mới, nên phát sinh `TypeError` trước khi bỏ `disabled`. Mô-đun checkout cũ thiếu bộ xử lý cho nút thêm địa chỉ mới. Trước bản sửa, các trang và mô-đun dùng lại cùng URL và phản hồi thiếu chỉ dẫn xác thực cache. Lỗi ghép sai phiên bản đã được tái hiện. Phiên Chrome thật của người báo lỗi chưa được quan sát trực tiếp.

Hai trang giờ tham chiếu JavaScript và module form theo phiên bản. Gateway yêu cầu xác thực cache lại cho các tài nguyên địa chỉ, đồng thời trả 404 khi các tệp đó thiếu. Sổ địa chỉ chỉ bật nút sau khi form tạo xong và đã gắn sự kiện, độc lập với request tải hồ sơ và danh sách. Form kiểm tra JSON danh mục trước khi mở, báo lỗi và cho thử lại nếu lần tải đầu thất bại.

| Kiểm chứng | Kết quả |
|---|---|
| Tái hiện lệch phiên bản và khởi tạo chậm | **PASS**. JavaScript cũ với HTML mới giữ nút ở `disabled` sau lỗi. Bản mới mở được callback form khi hai request hồ sơ và danh sách còn đang chờ. |
| HTTPS công khai | **PASS**. Hai HTML, ba JavaScript theo phiên bản và danh mục trả 200, đúng MIME, có `Cache-Control: no-cache`. JSON đủ 34 đơn vị cấp tỉnh và 3.321 đơn vị cấp xã. Swagger, `/internal/` và metrics vẫn trả 403. |
| Chrome trên HTTPS công khai | **PASS với fixture Customer và API**. HTML, JavaScript và danh mục tải trực tiếp qua ngrok. Cả hai nút mở form, tìm Phường/Xã theo tỉnh và lưu trên fixture. Cố ý trả HTML thay JSON một lần ở sổ địa chỉ, xác nhận thông báo lỗi và tải lại thành công. Network ghi nhận tài nguyên đúng MIME, Console không có exception. |
| Chrome loopback với Customer seed và API thật | **PASS**. API từ chối cặp hành chính sai. Thêm và sửa địa chỉ qua sổ địa chỉ, lưu một địa chỉ qua checkout mobile, đối chiếu báo phí Đồng Nai 28.000 đ. Đã dọn địa chỉ và giỏ tạm, không đặt đơn. |
| Phiên Customer thật qua HTTPS | **PASS — Operator tại nghiệm thu cuối.** Chủ dự án xác nhận quản lý địa chỉ và chọn Phường/Xã. Tự động điều khiển phiên thật chưa thực hiện, vì công cụ không xác định được URL của cửa sổ người dùng. |
| Bảo toàn deployment | **PASS**. `nginx -t` đạt, chỉ Gateway được cập nhật và healthy. ID của 10 container còn lại, danh sách volume và PID ngrok giữ nguyên. Kiểm đọc xác nhận dữ liệu COD, đánh giá, DEMO10 và ba nhóm báo cáo Admin còn đúng sau cập nhật. |

Log kiểm Chrome HTTPS ở `.env.phase07.address-fix-https.log` và Chrome loopback ở `.env.phase07.address-fix-local.log`. Không chạy full regression.

## Bổ sung Phase 07 — Đánh giá ngay trong chi tiết đơn hàng

Đơn đã giao hiển thị nút đánh giá theo từng đầu sách cho Customer đã xác minh. Nút mở ngay form chọn 1–5 sao và nhập nhận xét trên màn hình chi tiết đơn. Trang sách và chi tiết đơn dùng cùng form, API và quy tắc quyền. Sau khi lưu thành công, dòng sách chuyển sang **Đã đánh giá · Sửa**. Đánh giá bị ẩn hiển thị **Đánh giá đã ẩn · Sửa**, giữ nguyên quyền sửa và điều kiện không cho xóa. Đơn chưa giao hoặc đã hủy không hiện nút. Luồng kiểm duyệt, xác thực quyền mua và tính điểm trung bình giữ nguyên ở backend.

| Kiểm chứng | Kết quả |
|---|---|
| Dữ liệu demo thật | **PASS, chỉ đọc.** API Admin xác nhận đơn `BS20261202-78A7QE` là DELIVERED và có bốn đầu sách. Catalog và danh sách đánh giá công khai của cả bốn sách phản hồi qua HTTPS. API đọc đánh giá của chính khách trả 401 khi chưa đăng nhập. |
| Chrome với website HTTPS và fixture riêng | **PASS, exit 0.** Dùng đúng mã đơn và bốn sách đã đối chiếu. Kiểm nút theo sách chưa đánh giá, đã đánh giá và bị ẩn, mở form, chọn 1–5 sao, gửi và sửa qua fixture, trạng thái cập nhật sau lưu, không hiện nút và không hỏi API đánh giá trên đơn chưa giao/đã hủy. Form trang sách tiếp tục hoạt động. Các thao tác ghi chỉ xảy ra trong fixture trình duyệt. |
| Phiên Customer thật | **PASS cho nghiệp vụ đánh giá và kiểm duyệt.** Operator xác nhận thao tác trên HTTPS, Catalog có đánh giá và lịch sử kiểm duyệt cho đơn thật. Đường bấm cụ thể từ chi tiết đơn được kiểm tự động với fixture. |
| Triển khai | **PASS.** Chỉ cập nhật Gateway. `nginx -t` đạt, Gateway healthy. Giá trị đối chiếu ID 10 container còn lại, danh sách volume và PID ngrok giữ nguyên. |

Log Chrome tại `.env.phase07.order-review-https.log`. Không gửi, sửa hoặc xóa đánh giá thật. Không chạy full regression.

## 12. Đối chiếu nghiệm thu cuối ngày 03/12/2026

Checkpoint trước mất kết nối đã lưu kết quả khởi động, smoke, SMTP, địa chỉ, cache và đánh giá. Nghiệm thu tái sử dụng các lượt đó. Đối chiếu cuối dùng SELECT trong transaction READ ONLY, kiểm HTTP chỉ đọc và xác nhận thao tác của chủ dự án. Bằng chứng SQL tổng hợp lưu cục bộ trong `.env.phase07.final-db.log`. Lượt kiểm runtime đầu dừng vì script chưa bỏ dấu nháy quanh PUBLIC_BASE_URL. Lượt xác minh runtime sau đó đạt exit 0, lưu tại `.env.phase07.final-runtime-rerun.log`. Báo cáo chỉ giữ mã đơn, trạng thái, số tiền và số đếm.

### 12.1. Hai đơn VNPay Sandbox

| Đơn | Payment và VNPay | Order, Shipping, Catalog | Outbox và Notification |
|---|---|---|---|
| `BS20261202-78A7QE` · **774.000 đ** | Lần thành công PAID, mã provider **00/00** và `paid_at` có giá trị. Có IPN và Return cùng chữ ký hợp lệ, kết quả PAID trong log. Một lần thử trước đó FAILED **24/02**, IPN và Return có chữ ký hợp lệ, `paid_at` rỗng. | **DELIVERED/PAID**, 4 sách, vận đơn đi qua READY_TO_SHIP → PICKED_UP → IN_TRANSIT → OUT_FOR_DELIVERY → DELIVERED. Reservation **CONSUMED** có `delivered_at`. | Một `ATTEMPT_PAID` nguồn **IPN** và một `ATTEMPT_FAILED` cho lần thử trước, cả hai DISPATCHED. Mỗi lệnh `PAYMENT_CONFIRMED`, `CREATE_SHIPMENT`, `CONSUME_RESERVATION` và `MARK_DELIVERED` DISPATCHED đúng một lần. Thư đặt hàng, xác nhận thanh toán và bàn giao đều SENT. |
| `BS20261202-5E2UZK` · **81.000 đ** | Thanh toán ban đầu có IPN và Return chữ ký hợp lệ, mã **00/00** và kết quả PAID. Attempt cuối **REFUNDED**. Một bản ghi hoàn mô phỏng **COMPLETED**, lý do ORDER_CANCELLED, đúng 81.000 đ. | **CANCELLED/REFUNDED**, 1 sách. Vận đơn READY_TO_SHIP → CANCELLED. Reservation **RELEASED**. Yêu cầu hoàn ở Order **COMPLETED**. | Một `ATTEMPT_PAID` nguồn **IPN** và một `REFUND_COMPLETED` phía Payment, đều DISPATCHED. Order đã dispatch đúng một lần các lệnh tạo/hủy vận đơn, trả tồn, yêu cầu hoàn và báo hoàn tất. Notification có một thư hoàn tiền SENT tới Gmail. **Operator xác nhận** Customer thấy kết quả và nhận Gmail. |

Hai lần thanh toán thành công có hai số giao dịch provider khác nhau. Mã 24/02 ở lần thất bại là mã của VNPay lưu trên lần thử. Cột mã phản hồi trong log callback ghi mã ứng dụng trả lại, nên log có thể là 00 trong lúc kết quả vẫn FAILED. Luồng hoàn tiền là mô phỏng.

Dashboard tại checkpoint **4.367.000 đ tổng thu = 855.000 đ VNPay + 3.512.000 đ COD**. Hoàn mô phỏng **81.000 đ**, thu ròng **4.286.000 đ**. COD đã đối soát **1.772.000 đ**, còn chờ **1.740.000 đ**. Các số này là snapshot nghiệm thu từ dữ liệu Payment. Sau khi tiếp tục demo, Dashboard có thể thay đổi theo giao dịch.

### 12.2. Ma trận chốt Phase 07

| Phạm vi truy vết | Trạng thái | Bằng chứng và giới hạn |
|---|---|---|
| UC01/02/03/06, AC-AUTH-01, AC-NTF-03 | **PASS** cho tài khoản mẫu | Operator xác nhận đăng nhập, quản lý địa chỉ trên HTTPS và nhận thư hoàn. SQL xác nhận một tài khoản Gmail của hai đơn đã xác minh, token xác minh đã được dùng, Notification có thư xác minh và các thư nghiệp vụ SENT. SENT là trạng thái phía ứng dụng. |
| Gmail ngoài allowlist cũ, UC04 và AC-NTF-08 | **PARTIAL** | 14 test SMTP với mock và kiểm 429 qua HTTPS đã lưu từ checkpoint. Cấu hình công khai và STARTTLS đang bật. Tài khoản hai đơn thuộc allowlist cũ, chưa thấy bản ghi SENT xác minh ngoài danh sách cũ. Luồng đặt lại mật khẩu và đối chiếu đầy đủ log/outbox qua tunnel chưa được tái hiện. |
| UC06/10, BR-AUTH-12, cặp tỉnh/phường, cache | **PASS** trong phạm vi demo | Operator đã dùng địa chỉ trên HTTPS. Kế thừa 21/21 QA, Chrome loopback có API thật, Chrome HTTPS dùng fixture và kiểm Network/Console ở các mục bổ sung. Tài nguyên có phiên bản và danh mục 34/3.321 được kiểm chỉ đọc. |
| UC07/09/10/11/27, catalog, giỏ và voucher | **PASS** trong phạm vi demo | Operator xác nhận tìm/lọc, giỏ, voucher và khóa điều kiện mã đã dùng. Catalog 41 ấn bản, Swagger local trả JSON 200. SQL cho thấy DEMO10 đúng 10% / 50.000 / 30.000 đ, một lượt USED. Không thử thay đổi voucher lúc nghiệm thu. |
| UC12/13/14/21/22/25/26, AC-OPS-01, AC-OBX-01…03 | **PASS** cho ca thực tế mục 12.1 | IPN, Return, Order, Payment, Shipping, Catalog, Outbox và Gmail có bằng chứng cho hai đơn. COD đối soát được Operator xác nhận và số tiền khớp SQL. Các ca outage, FIFO, replay kế thừa P6-10, không chạy lại trên demo. |
| UC18/19, nhập kho/điều chỉnh/kiểm kê | **PASS** | Operator xác nhận thao tác Admin. SQL có một RECEIPT do Admin tạo, một ADJUSTMENT DAMAGED và một ADJUSTMENT STOCKTAKE. |
| UC15/20, AC-REV-01…07 | **PASS** trong phạm vi demo | Operator xác nhận đánh giá và kiểm duyệt. SQL có một đánh giá VISIBLE và hai bản ghi kiểm duyệt liên quan đơn đã giao. Nút/form trực tiếp trong đơn và trạng thái không đủ điều kiện được kiểm riêng trên Chrome HTTPS dùng fixture. Đường bấm cụ thể của Operator chưa được xác nhận. |
| UC28, AC-OBS-01, AC-RPT-01/02 | **PASS** trong phạm vi demo | 11/11 container healthy, sáu logical DB, Prometheus 7/7, hai Grafana dashboard có panel và Operator thấy dữ liệu. Ba tổng tiền khớp SQL. RBAC cho báo cáo và phân quyền DB kế thừa kiểm chứng QA P6-09/P6-10, kết hợp 401 khi gọi Admin API công khai chưa đăng nhập. |
| Chính sách tunnel, Swagger local, thiết bị khác | **PASS** trong phạm vi kiểm | Kiểm HTTP chặn Swagger/OpenAPI, internal, metrics và các route hạ tầng qua tunnel. Swagger cả sáu local hoạt động. Operator xác nhận truy cập HTTPS trên điện thoại. Cổng PostgreSQL và các service không publish ra host. Grafana và Prometheus chỉ bind loopback. |
| AC-RCN-05, O-06 và V05/V06/V11 | **BLOCKED** | QueryDR thực tế chưa có phản hồi ký hợp lệ. Giữ `VNPAY_QUERYDR_TRUSTED=false`. Chỉ kiểm lại có giới hạn khi VNPay xác nhận endpoint, quyền merchant và IP outbound. |
| V04, V07, V08, V09 và E-28 toàn phạm vi provider | **CHƯA XÁC MINH** | Hai ca có IPN thật không bổ sung bằng chứng provider cho duplicate, giao dịch sau hạn, Return bị sửa, ngưỡng số tiền hay toàn bộ E-28. |
| AC-MIG-01, timeout Catalog summary, UC16 | **NOT PASSED / CHƯA XÁC MINH / COULD** | AC-MIG-01 vẫn NOT PASSED. Nguyên nhân gốc timeout Catalog summary khi service dừng chưa xác định. UC16 NOT IMPLEMENTED — COULD. Giữ giới hạn CDN bìa và BR-REV-12 mức SHOULD. |

Ma trận này đối chiếu [Use Case và AC](USE_CASE_SPECIFICATION.md), [Design Review Gate](DESIGN_REVIEW_GATE.md) và [P6-10](P6_10_VERIFICATION_REPORT.md). Bản hiện hành có 108 endpoint thiết kế, 107 API triển khai, 3 alias Shipping ngoài danh mục chính. Hồ sơ P6-10 giữ riêng full đầu **434 PASS, 52 FAIL, 2 ERROR**; targeted **8/8 PASS**; full chốt **486 PASS, 2 FAIL, exit 1**; targeted cuối **5/5 PASS, exit 0**. Phase 07 không chạy lại full regression.

### 12.3. Git và secrets

Tại checkpoint nghiệm thu trước khi chốt, HEAD nền là `1eb4ccc1787053d1eac1de9c801c1b82d70886b4`, `main` đi trước `origin/main` 5 commit theo ref cục bộ và index rỗng. Kiểm `git diff --check` đạt. So sánh các giá trị runtime nhạy cảm với tệp trong phạm vi Phase 07 không thấy giá trị trùng. Mẫu URL có credentials trong test checkout đã nằm ở baseline và không đổi. Các tệp môi trường, log và ảnh checkpoint lưu cục bộ. Bàn giao Git chỉ gồm tệp thuộc phạm vi Phase 07 đã rà soát. Archive, đường dẫn lạc và thư mục evidence được giữ riêng.
