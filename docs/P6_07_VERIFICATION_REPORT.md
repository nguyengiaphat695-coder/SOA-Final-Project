# P6-07 — Kiểm chứng Review & Rating

Ngày 02/12/2026. Baseline local trên `main` là commit P6-06 `21d52ffacab313f5cc810aa9d320eb03c24c4e6b`. Architect đã đóng P6-06 với kết luận **CONDITIONAL PASS — DEVELOPMENT/DEMO CLOSED**. [Báo cáo P6-06](P6_06_VERIFICATION_REPORT.md)

## 1. Phạm vi

- UC15 dùng chính Catalog. Khi tạo đánh giá, Catalog kiểm email đã xác minh trong JWT và gọi S6 để Order xác nhận chủ đơn, sách và trạng thái `DELIVERED`. S6 chỉ cho caller Catalog. Catalog lưu mã đơn làm bằng chứng, tên rút gọn và thời điểm. Mất kết nối Order trả `503 ORDER_UNAVAILABLE` trước khi ghi.
- Khách sửa hoặc xóa mềm đánh giá của mình. Đánh giá ẩn vẫn ẩn sau khi sửa, chặn xóa và chặn viết lại. Đánh giá đã xóa mềm cho phép viết mới. Khách đã nhận sách ngừng bán vẫn đánh giá được.
- UC20 dùng chính Catalog. Admin lọc danh sách, ẩn có lý do, hiện lại và xem lịch sử có người thao tác, thời điểm và lý do. Mọi thao tác ghi khóa dòng sách, cập nhật điểm và số lượt từ đánh giá `VISIBLE` trong cùng transaction. Chỉ mục một phần hiện có bảo đảm tối đa một đánh giá chưa xóa mỗi khách và sách.
- API công khai giới hạn dữ liệu theo BR-REV-04. Hai điểm đọc có JWT cung cấp đánh giá cá nhân và lịch sử kiểm duyệt cho giao diện. Nhận xét được hiển thị dưới dạng văn bản. Schema hiện có đủ cho P6-07. [API](API_SPECIFICATION.md) · [Kiến trúc S6](MICROSERVICES_ARCHITECTURE.md)

## 2. Ma trận nghiệm thu

| Tiêu chí | Kết quả QA | Bằng chứng |
|---|---|---|
| AC-REV-01 | **PASS** | `403 REVIEW_NOT_ELIGIBLE` khi chưa mua, chưa nhận hoặc chỉ có đơn của người khác. Email chưa xác minh trả `403 EMAIL_NOT_VERIFIED`. Đơn đã giao tạo được đánh giá kèm bằng chứng, với tồn và đơn giữ nguyên. |
| AC-REV-02 | **PASS** | Yêu cầu tạo lần nữa trả `409 REVIEW_EXISTS`. Sau xóa mềm, tạo lại có ID mới. |
| AC-REV-03 | **PASS** | Điểm 1 và 5 cho 3,0/2 lượt. Ẩn điểm 1 cho 5,0/1 lượt. Sửa đánh giá ẩn thành 2 rồi hiện lại cho 3,5/2 lượt. Kiểm lý do và lịch sử Admin. |
| AC-REV-04 | **PASS** | Dừng Order riêng ở QA. Sau khi đã từng được quyền, viết lại nhận `503`, số dòng và tổng điểm giữ nguyên. Khởi động Order rồi viết lại thành công. |
| AC-REV-05 | **PASS** | Hai yêu cầu đồng thời cho cùng khách/sách trả đúng một `201` và một `409`. |
| AC-REV-06 | **PASS** | Xóa đánh giá ẩn trả `409 REVIEW_HIDDEN`. Tạo mới bị chặn. Chủ đánh giá sửa được khi đang ẩn. |
| AC-REV-07 | **PASS** | Kiểm toàn bộ tập khóa công khai. Chủ đơn khác nhận `404` khi sửa/xóa. Kiểm đầu vào sao 1–5 dạng số nguyên, nhận xét 1.000 ký tự, sách ngừng bán và nhận xét HTML hiển thị dưới dạng văn bản trên Chrome. |

## 3. Các lần chạy

Stack `bs3p-p607-qa` có Gateway loopback, PostgreSQL riêng và Mailpit. Dữ liệu và thông tin xác thực dành cho kiểm thử.

| Phạm vi | Kết quả | Log cục bộ, Git ignore |
|---|---|---|
| Khởi động Docker QA | Lần đầu Catalog thiếu `httpx`, exit 1. Sau khi khai báo dependency dùng chung và build lại, 13 container healthy | `.env.p607.stack.log`, `.env.p607.stack-final.log` |
| Review, Catalog, Order, Inventory và RBAC qua Gateway | Lần đầu 25 collected, 24 PASS, 1 FAIL, exit 1. Chrome và pytest vô tình chọn chung sách trong QA. SQL chỉ đọc xác nhận có hai lượt giữ, mỗi lượt 2 cuốn. Tách fixture, giữ nguyên assertion tồn kho | `.env.p607.focused.log`, `.env.p607.fixture-conflict.log` |
| Rerun bộ tập trung | 25 collected, 25 PASS, exit 0 trong 69,67 giây. Gồm 6 ca P6-07 | `.env.p607.focused-final.log` |
| Chrome headless | Lần đầu và lần chạy với sách riêng đều 3 PASS, exit 0. Customer tạo/sửa và hiển thị an toàn, Admin ẩn/xem lịch sử/hiện, Customer xóa/viết lại | `.env.p607.browser.log`, `.env.p607.browser-final.log` |
| Quy ước dùng chung (JWT, quyền sở hữu, HTTP client và S6) | 15 collected, 15 PASS, exit 0. Tiến trình sandbox ban đầu chưa trả output và được dừng sau khi lần chạy xác nhận hoàn tất | `.env.p607.shared-final.log` |
| Kiểm tĩnh | `node --check` ba module JS và `git diff --check` đạt | Kiểm trực tiếp trên workspace |

## 4. Demo

1. Mở [Gateway QA](http://127.0.0.1:18580). Đăng ký khách thử và xác minh ở [Mailpit QA](http://127.0.0.1:18525).
2. Đặt COD. Admin đóng gói, bàn giao và cập nhật giao thành công. Khách mở trang sách, chọn số sao và đăng đánh giá. Kiểm nhãn **Đã mua hàng**, số lượt và điểm. Sửa để xem nhãn **Đã chỉnh sửa**.
3. Admin mở **Đánh giá**, lọc theo sách/sao/trạng thái, nhập lý do và bấm **Ẩn**. Kiểm lịch sử và điểm trên trang sách. Khách có thể sửa đánh giá ẩn. Sau khi Admin hiện lại, khách có thể xóa và đánh giá lại.

## 5. Giới hạn và chuyển tiếp

- BR-REV-12 ưu tiên SHOULD. Giới hạn ghi theo từng khách còn mở. Kiểm trình duyệt tập trung vào thao tác trên Chrome localhost và chặn tài nguyên ngoài. Hiển thị trên thiết bị khác còn **NOT VERIFIED**.
- QueryDR thực tế **BLOCKED**, O-06 và AC-RCN-05 còn mở, `VNPAY_QUERYDR_TRUSTED=false` ở môi trường thật. **AC-MIG-01 NOT PASSED.** Nghiệm thu D-47, full regression tích hợp và xuất lại sơ đồ chuyển tiếp P6-10. [P6-05](P6_05_FINAL_ACCEPTANCE_REPORT.md) · [P6-06](P6_06_VERIFICATION_REPORT.md)
- Danh mục hiện có 108 endpoint, gồm 85 qua Gateway và 23 nội bộ. Assertion đếm endpoint của bộ Gateway vẫn theo mốc 106/83/23. Đồng bộ assertion khi chuẩn bị full regression P6-10.

## 6. Tệp đã được review cho commit local

20 đường dẫn.

- `docker-compose.yml`, `shared/bookstore_shared/auth.py`
- `services/catalog-service/requirements.txt`, `services/catalog-service/app/config.py`, `services/catalog-service/app/main.py`, `services/catalog-service/app/security.py`, `services/catalog-service/app/routers/public.py`, `services/catalog-service/app/routers/reviews.py`
- `services/order-service/app/routers/internal.py`
- `frontend/admin.html`, `frontend/book.html`, `frontend/js/admin.js`, `frontend/js/book.js`, `frontend/js/reviews.js`
- `tests/p607/test_reviews.py`
- `docs/API_SPECIFICATION.md`, `docs/IMPLEMENTATION_PLAN.md`, `docs/MICROSERVICES_ARCHITECTURE.md`, `docs/PROGRESS.md`, `docs/P6_07_VERIFICATION_REPORT.md`

## 7. Quyết định của Architect

Ngày 02/12/2026, Architect chấp thuận **PASS — DEVELOPMENT/DEMO CLOSED** và cho phép commit local. AC-REV-01…07 đạt trên QA. Hai API đọc `GET /api/v1/books/{book_id}/reviews/me` và `GET /api/v1/admin/reviews/{review_id}/moderations` đã được đối chiếu với route triển khai, danh mục API và ma trận UC15/UC20. P6-08 là giai đoạn tiếp theo.
