# P6-08 — Kiểm chứng Frontend, Admin và dữ liệu sách

Ngày 02/12/2026. Baseline local trên `main` là `5eec25f50d5f08745e1767a08b9e06090ceef20c`. Architect đã đóng P6-07 với quyết định **PASS — DEVELOPMENT/DEMO CLOSED**. [Báo cáo P6-07](P6_07_VERIFICATION_REPORT.md)

**PASS — DEVELOPMENT/DEMO CLOSED.** Architect đã duyệt báo cáo cuối và 7 ảnh giao diện/catalog, chính thức đóng P6-08, P6-08.1 và P6-08.2. Bộ demo được chấp nhận có **41 ấn bản, 15 ấn bản tiếng Việt, 7 thể loại và 41/41 bìa hiển thị trên Chrome**. Kết quả từng lượt kiểm được ghi ở mục 3, 7 và 8. Full regression thuộc P6-10.

## 1. Màn hình và bao phủ Use Case

Giao diện dùng HTML, JavaScript và Tailwind CSS hiện có. Tailwind được biên dịch thành CSS tĩnh và phông Lora tiếng Việt được phục vụ từ Gateway. Nhận diện dùng xanh đậm, giấy ấm và ảnh không gian đọc sách. Dữ liệu kinh doanh demo được ghi rõ trên trang. [Nguồn ảnh banner của Andrea Lacasse](https://unsplash.com/photos/an-open-book-sitting-on-top-of-a-wooden-table-QRv1q3v64iw) · [Giấy phép Unsplash](https://unsplash.com/license)

| Màn hình / nhóm việc | Use Case và mức | Phạm vi bàn giao |
|---|---|---|
| Tài khoản, xác minh, phục hồi | UC01–04, UC06 MUST. UC05 SHOULD | Đăng ký, xác minh qua Mailpit, đăng nhập/đăng xuất, quên và đặt lại mật khẩu, hồ sơ và sổ địa chỉ. Trang token bỏ fragment sau khi đọc. UC05 dùng form đổi mật khẩu hiện có. |
| Trang chủ và chi tiết sách | UC07 MUST | Tìm có dấu/không dấu, lọc, sắp xếp, phân trang. Bốn mục lấy dữ liệu API. Bán chạy lấy từ sách đã giao, mục đánh giá cao chỉ hiển thị sách có lượt đánh giá. |
| Giỏ, thanh toán và kết quả | UC09–12 MUST | Số lượng, dòng hết hàng hoặc ngừng bán, phí, voucher, COD và VNPay Sandbox. Khi nhận `409 CHECKOUT_CHANGED`, người mua cần xem lại giá/phí/địa chỉ trước khi đặt. Return hiển thị kết quả từ API đọc. |
| Đơn và vận đơn | UC08, UC13–14 MUST | Tra cứu vận đơn công khai, chi tiết/lịch sử thuộc chủ đơn, tính năng thử lại và hủy theo trạng thái. |
| Mua lại | UC16 COULD | **NOT IMPLEMENTED — COULD**. |
| Sách, danh mục và kho | UC17–19 MUST | Sách, tác giả, NXB, thể loại, nhập/điều chỉnh/kiểm kê và nhật ký tồn. Hàng đợi tồn thấp dùng API hiện hành. |
| Vận hành đơn và tiền | UC21–27 MUST | Sidebar, đơn chờ đóng gói, vận đơn theo chặng, hàng hoàn, VNPay đối soát, COD và hoàn tiền mô phỏng, voucher. Thao tác giữ ràng buộc của backend. |
| Đánh giá | UC15, UC20 MUST | Viết/sửa/xóa theo quyền, ẩn/hiện và lịch sử kiểm duyệt. |
| Thông báo | UC29 SHOULD | Lọc theo trạng thái, đưa email lỗi hợp lệ vào hàng đợi gửi lại. API quản trị trả trạng thái và số lần thử. |
| Dashboard và tác vụ nền | UC28 thuộc P6-09, UC30–31 giữ phạm vi hiện có | Hàng đợi tác vụ của Admin trong P6-08. Đối soát qua UI Admin hiện hành. Hết hạn đơn do worker. |

## 2. Dữ liệu và nguồn bìa

- **41 ấn bản có nguồn**, gồm **23 ấn bản tiếng Việt**. Nguồn theo từng ISBN là NXB Trẻ, Open Library và trang chính thức của Pearson/Penguin Random House. Manifest chứa tiêu đề, người viết, nhà xuất bản, năm, số trang, URL nguồn, URL bìa và trạng thái sử dụng. Một số hồ sơ P6-03 được loại khỏi profile mới khi nguồn hiện tại mâu thuẫn. [Manifest](../services/catalog-service/app/demo_catalog.json)
- **16 URL bìa gắn với hồ sơ ấn bản** đã trả JPEG HTTP 200. Ảnh được nhúng từ máy chủ Open Library theo hướng dẫn hiển thị của nguồn. Quyền tái phân phối file ảnh chưa xác nhận. 25 ấn bản còn lại hiển thị trạng thái thiếu bìa, gồm các URL nhà xuất bản chưa có căn cứ sử dụng ảnh trong dự án. [Hướng dẫn hiển thị bìa Open Library](https://openlibrary.org/dev/docs/api/covers)
- Để nạp bộ dữ liệu này, đặt `CATALOG_DEMO_PROFILE=true` trong tệp cấu hình của stack demo mới trước lần khởi động đầu tiên. Profile chạy trên Catalog rỗng hoặc Catalog đã có dấu seed P6-08. Seed bỏ qua ISBN có sẵn và dùng luồng `RECEIPT` để ghi tồn mở đầu. Kiểm thử restart xác nhận số sách, tồn, tổng sao và số phiếu nhập giữ nguyên. Giá, khuyến mãi, tồn đầu kỳ và trọng lượng tính phí là dữ liệu mô phỏng.

## 3. Kiểm thử và ảnh giao diện

Stack `bs3p-p608-qa` dùng PostgreSQL riêng, Mailpit, thông tin xác thực test và callback VNPay ký bằng secret test. Dùng [Gateway QA](http://127.0.0.1:18680) và [Mailpit QA](http://127.0.0.1:18625).

| Lần kiểm | Kết quả | Log cục bộ (Git ignore) |
|---|---|---|
| Khởi động QA | Lần đầu lỗi bìa trống do `cover_url NOT NULL`. Dùng chuỗi rỗng trong schema hiện có, khởi động lại 13/13 healthy | `.env.p608.stack.log`, `.env.p608.stack-final.log` |
| Hồi quy tập trung | **34 collected, 34 PASS, exit 0**. Seed/khởi động lại, Catalog, kho, xác minh và reset bằng Mailpit, RBAC, checkout 409, voucher, COD và Return/IPN VNPay | `.env.p608.focused.log` |
| Kiểm liên kết bìa | **16/16 HTTP 200 JPEG**, không lưu bản sao bìa | `.env.p608.covers.log` |
| Chrome headless | **PASS, exit 0**. Đăng ký, xác minh và reset qua Mailpit. Tìm không dấu, lọc theo thể loại, giỏ và voucher. Checkout COD gặp 409 do địa chỉ thay đổi, yêu cầu xác nhận lại trước khi đặt. Admin nhập kho, CRUD tác giả, xem thông báo, đóng gói, giao và đối soát COD. Khách tra vận đơn khi chưa đăng nhập, đánh giá sách đã mua và Admin ẩn/hiện có lịch sử. VNPay QA mô phỏng PAY/IPN, chứng minh Return chỉ đọc, thử lại với mã giao dịch mới, hủy đơn, giao thất bại và hoàn tiền mô phỏng. Cả năm hàng đợi Admin được kiểm. Không ghi nhận ngoại lệ JavaScript chưa xử lý trong lượt đạt. | `.env.p608.browser-acceptance-final.log` |

Các lượt Chrome đầu phát hiện nút thêm địa chỉ có thể bấm khi trang chưa gắn handler và tra cứu công khai có thể phải đợi phiên đăng nhập. Đã sửa và kiểm lại qua Chrome. Script QA được đồng bộ với điều hướng chính thức và dùng ISBN, nội dung đánh giá riêng để phân biệt với fixture từ các lần chạy trước.

Ảnh Chrome dùng dữ liệu QA và lưu cục bộ trong thư mục bị Git ignore.

| Màn hình | Ảnh |
|---|---|
| Trang chủ | [Desktop](../.env.p608.evidence/desktop-home.png) · [Tablet](../.env.p608.evidence/tablet-home.png) · [Mobile](../.env.p608.evidence/mobile-home.png) |
| Chi tiết Mắt biếc, ISBN 9786041005143 | [Desktop](../.env.p608.evidence/desktop-book.png) · [Mobile](../.env.p608.evidence/mobile-book.png) |
| Giỏ và checkout | [Giỏ mobile](../.env.p608.evidence/mobile-cart.png) · [Checkout desktop](../.env.p608.evidence/desktop-checkout.png) · [Checkout mobile](../.env.p608.evidence/mobile-checkout.png) |
| Hàng đợi Admin | [Desktop](../.env.p608.evidence/desktop-admin.png) · [Mobile](../.env.p608.evidence/mobile-admin.png) |
| Tra cứu và kết quả thanh toán | [Tra cứu khách vãng lai](../.env.p608.evidence/mobile-tracking.png) · [Kết quả VNPay QA](../.env.p608.evidence/desktop-payment.png) |

## 4. Nghiệm thu và chuyển tiếp

| Tiêu chí | Kết quả |
|---|---|
| `AC-UX-01` | **PASS** trên Chrome ở 375 px. Trang chủ, chi tiết sách, giỏ và checkout không cuộn ngang. Đã xem ảnh và thao tác các điều khiển chính. Trang chủ cũng kiểm ở 768 và 1440 px. |
| `AC-ADM-01` | **PASS trên QA**. Đơn chờ đóng gói, lần thử `UNCERTAIN`, hoàn tiền `REQUESTED`, COD `COLLECTED` và vận đơn `RETURNING` xuất hiện đúng hàng đợi và rời đi khi được xử lý. Lần thử `UNCERTAIN` được giải quyết bằng IPN ký hợp lệ bằng khóa QA. |
| `AC-ORD-04` | **NOT IMPLEMENTED — COULD** (UC16). |
| Bìa đúng ấn bản | **PARTIAL**. 16/41 liên kết bìa có căn cứ và tải được. 25/41 thiếu bìa đủ căn cứ. |
| QueryDR và migration | QueryDR thực tế **BLOCKED**, giữ `VNPAY_QUERYDR_TRUSTED=false` ở môi trường thật. O-06 và AC-RCN-05 còn mở. **AC-MIG-01 NOT PASSED**. |

Dashboard UC28 thuộc P6-09. D-47, full regression, kiểm legacy, xác minh QueryDR thật và xuất sơ đồ tiếp tục ở P6-10. Lượt này dùng Mailpit và IPN ký bằng khóa QA. Bằng chứng Gmail/VNPay thật của P6-05 được ghi tại báo cáo phase đó. [P6-05](P6_05_FINAL_ACCEPTANCE_REPORT.md) · [P6-06](P6_06_VERIFICATION_REPORT.md)

## 5. Tệp đề xuất stage

37 tệp thuộc danh sách đã review cho P6-08, P6-08.1 và P6-08.2. Cấu hình QA, ảnh, log và dữ liệu thử giữ cục bộ.

- `docker-compose.yml`, `infra/scripts/build-frontend.ps1`, `infra/scripts/frontend-utilities.css`
- CSS `frontend/css/styles.css`, `frontend/css/utilities.css`
- Tài nguyên `frontend/assets/reading-room.webp`, `frontend/assets/fonts/lora-latin-wght-normal.woff2`, `frontend/assets/fonts/lora-vietnamese-wght-normal.woff2`, `frontend/assets/fonts/lora-LICENSE.txt`
- Trang `frontend/account.html`, `frontend/admin.html`, `frontend/book.html`, `frontend/cart.html`, `frontend/checkout.html`, `frontend/index.html`, `frontend/login.html`, `frontend/orders.html`, `frontend/payment-result.html`, `frontend/reset-password.html`, `frontend/verify-email.html`
- JS `frontend/js/account.js`, `frontend/js/admin.js`, `frontend/js/admin-work.js`, `frontend/js/book.js`, `frontend/js/checkout.js`, `frontend/js/home.js`, `frontend/js/orders.js`, `frontend/js/ui.js`
- Catalog `services/catalog-service/app/config.py`, `services/catalog-service/app/demo_catalog.json`, `services/catalog-service/app/main.py`, `services/catalog-service/app/schemas.py`, `services/catalog-service/app/seed.py`
- `tests/p608/test_demo_catalog.py`, `docs/API_SPECIFICATION.md`, `docs/PROGRESS.md`, `docs/P6_08_VERIFICATION_REPORT.md`

## 6. Quyết định Architect sau P6-08

Architect đã xem báo cáo và 12 ảnh QA, chấp thuận **CONDITIONAL PASS** và giữ phase mở để thực hiện P6-08.1. Các số liệu ở mục 1–5 ghi lại lượt bàn giao ban đầu.

## 7. P6-08.1 — Bìa sách và tinh chỉnh giao diện

- **41 ấn bản, 23 ấn bản tiếng Việt, 21 bìa xác minh, 20 mục giữ trạng thái thiếu bìa.** Bổ sung bìa *Cảm ơn người lớn*, *Atomic Habits*, *Clean Code*, *Zero to One* và *How to Win Friends and Influence People*. Mỗi bổ sung có hồ sơ Open Library gắn cùng ISBN trong manifest. Số trang của *How to Win Friends and Influence People* cập nhật thành 288 theo hồ sơ ấn bản dùng để đối chiếu bìa. Cả 21 ảnh được nhúng trực tiếp theo hướng dẫn Open Library. Dùng `?default=false` để máy chủ trả 404 khi bìa mất và giao diện hiển thị lỗi tải thay cho ảnh rỗng. [Manifest](../services/catalog-service/app/demo_catalog.json) · [Hướng dẫn Open Library](https://openlibrary.org/dev/docs/api/covers)
- **Tái hiện bốn khung trống của ảnh desktop cũ.** Chrome trên Gateway QA cũ ghi nhận 4 ảnh bật lazy load và có `naturalWidth=0` ngay khi thẻ xuất hiện. Sau khi chờ, 4/4 ảnh giải mã thành công. Kết quả tái hiện phù hợp với việc ảnh được chụp trước khi tải xong. Khu vực gợi ý nay tải ngay bìa, dùng lưới vừa số thẻ và khung ảnh thấp hơn trên desktop. Banner mobile thu gọn, đo được 380 px ở chiều rộng 375 px. Năm sách nổi bật trong profile sạch đều có bìa.
- **Demo sạch `bs3p-p608-polish`.** Toàn bộ 41 ISBN, tên thể loại và NXB khớp manifest. Giao diện hiển thị đủ sáu thể loại thật, không có danh mục fixture. Truy vấn chỉ đọc xác nhận 0 đơn hàng và kiểm thử seed xác nhận số lượt đánh giá bằng 0. API và tab **Bán chạy** đều trả trạng thái rỗng. Đã đối chiếu BR-SRC-06 với truy vấn hiện hành. Chỉ cộng số lượng từ phiếu giữ kho `CONSUMED` đã ghi thời điểm giao thành công trong 30 ngày qua theo sự kiện `DELIVERED`. Không thay đổi truy vấn hay tạo dữ liệu giao hàng cho lượt này.
- **Kiểm thử P6-08.1**. Pytest seed/manifest và restart đạt **2/2, exit 0**. Chrome xác nhận **21/21** liên kết giải mã được, **5/5** bìa nổi bật trên desktop/mobile, chi tiết Mắt biếc, trạng thái thiếu bìa, trạng thái lỗi do chặn ảnh có kiểm soát và không cuộn ngang ở 375 px. Log cục bộ `.env.p608.polish.seed.log` và `.env.p608.polish.browser-final.log`.

| Ảnh mới sau khi bìa đã tải | Desktop | Mobile |
|---|---|---|
| Trang chủ demo sạch | [Trang chủ](../.env.p608.polish.evidence/desktop-home.png) | [Trang chủ](../.env.p608.polish.evidence/mobile-home.png) |
| Chi tiết Mắt biếc | [Chi tiết](../.env.p608.polish.evidence/desktop-book.png) | [Chi tiết](../.env.p608.polish.evidence/mobile-book.png) |

Ở cuối lượt P6-08.1, còn 20 bìa thiếu căn cứ gắn đúng ấn bản và quyền sử dụng. P6-08.2 thay các mục đó theo kết quả ở mục 8. QueryDR thực tế **BLOCKED**, `VNPAY_QUERYDR_TRUSTED=false`, O-06 và AC-RCN-05 còn mở. **AC-MIG-01 NOT PASSED**. D-47, legacy, full regression và xuất sơ đồ tiếp tục ở P6-10 như mục 4.

## 8. P6-08.2 — Bộ catalog demo cuối

Bộ seed dành cho demo mới có **41 ấn bản trên 7 thể loại**, gồm **15 ấn bản tiếng Việt**. Giữ nguyên cả 21 hồ sơ đã có bìa và thay 20 mục thiếu bìa bằng 12 ấn bản tiếng Việt và 8 ấn bản tiếng Anh. Số ấn bản tiếng Việt giảm từ 23 xuống 15 sau khi áp dụng tiêu chí bìa đúng ấn bản. Thể loại Khoa học chỉ được thêm trong profile demo mới. Các dữ liệu giá và tồn vẫn là dữ liệu demo.

Đối chiếu ISBN-13, tựa, tác giả, NXB, năm và số trang theo hồ sơ từng ấn bản. Manifest ghi riêng nguồn metadata và hồ sơ gắn bìa theo ISBN. Với *Lửa và băng*, dùng thông tin ấn bản tái bản năm 2019, 373 trang theo biên mục của Thư viện Quốc gia Việt Nam. Với *Những thành phố giấy*, đối chiếu thêm thư viện FPT. Bìa nhúng trực tiếp từ Open Library, có fallback khi ảnh lỗi. [Manifest](../services/catalog-service/app/demo_catalog.json) · [Thư viện Quốc gia Việt Nam](https://opac.nlv.gov.vn/pages/opac/wpid-detailbib-id-775044.html) · [Thư viện FPT](https://library.fpt.edu.vn/SearchBook/Detail?detail_id=9485) · [Hướng dẫn hiển thị bìa Open Library](https://openlibrary.org/dev/docs/api/covers)

### Kết quả kiểm chứng

| Kiểm tra | Kết quả |
|---|---|
| Manifest | **PASS**. 41 ISBN-13 duy nhất, đúng checksum, 41 URL bìa phân biệt. 21 hồ sơ giữ lại khớp từng trường với P6-08.1. |
| Seed và restart | **2/2 PASS, exit 0** trên stack `bs3p-p608-final-verified` với database demo mới. Đối chiếu dữ liệu API và tồn mở đầu với manifest. Sau restart, ID sách, tồn, số lượt đánh giá và phiếu nhập giữ nguyên. |
| Hiển thị bìa | **41/41 PASS, exit 0** trên Chrome. Cuộn tới từng thẻ của cả bốn trang danh mục, kiểm URL gắn với ISBN và kích thước ảnh giải mã. Trang chủ desktop và mobile tải đủ năm bìa nổi bật trước khi chụp. |

Lượt kiểm trước phát hiện một URL của *Sen nở trời phương ngoại* hiển thị trang nhan đề. Sau khi thay bằng mã bìa trước từ cùng hồ sơ ISBN, đã chạy lại hai ca seed và Chrome trên stack sạch. Log cục bộ `.env.p608.final-verified.seed.log` và `.env.p608.final-verified.browser.log`.

Ảnh mới từ stack demo cuối. [Trang chủ desktop](../.env.p608.final-verified.evidence/desktop-home.png) · [Trang chủ mobile](../.env.p608.final-verified.evidence/mobile-home.png) · [Danh mục sách](../.env.p608.final-verified.evidence/desktop-catalog.png)

Architect đã chấp nhận kết quả của lượt P6-08.2. Bìa phụ thuộc kết nối và khả dụng của CDN Open Library. Giao diện giữ fallback khi tải lỗi.

Tại P6-10, đối chiếu BR-SRC-06 với BR-INV-16 về nguồn thời điểm giao thành công từ sự kiện `DELIVERED` và mốc bắt đầu cửa sổ 30 ngày tính bán chạy.

### Tệp đề xuất stage cho P6-08.2

- `services/catalog-service/app/demo_catalog.json`
- `services/catalog-service/app/seed.py`
- `docs/P6_08_VERIFICATION_REPORT.md`

Danh sách P6-08 tổng thể ở mục 5. Ảnh và cấu hình stack kiểm chứng giữ cục bộ. QueryDR thực tế **BLOCKED**, `VNPAY_QUERYDR_TRUSTED=false`, O-06 và AC-RCN-05 còn mở. **AC-MIG-01 NOT PASSED**. Giữ các điều kiện P6-10 ở mục 4.
