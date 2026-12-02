# BookStore3P — Đặc tả REST API mục tiêu (Phase 05)

> **Danh mục thiết kế:** 108 endpoint, gồm 85 mục hướng Gateway và 23 mục nội bộ. Triển khai 107 mục. UC16 `POST /api/v1/orders/{order_id}/reorder` ở mức **NOT IMPLEMENTED — COULD**. Gateway phục vụ tài liệu OpenAPI cho sáu service và chặn truy cập `/internal/*`. Phạm vi công bố OpenAPI của các route giữ theo cấu hình từng service, trong đó ba đường dẫn Shipping tương thích được ẩn. [Quyết định thiết kế](DESIGN_REVIEW_GATE.md) · [Kiến trúc](MICROSERVICES_ARCHITECTURE.md)

## 1. Quy ước chung

| Hạng mục | Quy ước |
|---|---|
| Base URL | `{PUBLIC_BASE_URL}` (ngrok) hoặc `http://localhost:8080`; mọi API công khai dưới `/api/v1`; API nội bộ `/internal/*` chỉ trong mạng `bookstore_net` |
| Định dạng | JSON UTF-8; tiền: **số nguyên VND**; thời gian: ISO-8601 UTC (`2026-12-01T03:15:00Z`); mã định danh: UUID |
| Xác thực | `Authorization: Bearer <access_token>` (CUSTOMER, ADMIN); refresh token trong cookie; nội bộ: `X-Internal-Token`, `X-Service-Name`; callback VNPay: chữ ký HMAC |
| Truy vết | `X-Request-ID` (Gateway gắn nếu thiếu, trả lại trong phản hồi) |
| Idempotency | `Idempotency-Key: <uuid>` bắt buộc với `POST /api/v1/orders`, `POST /api/v1/orders/{id}/payments`; lưu 24 giờ; cùng khóa khác nội dung → `409 IDEMPOTENCY_CONFLICT`. Sự kiện outbox: `X-Event-Id`, `X-Aggregate-Seq` |
| Phân trang | `page` (từ 1), `size` (≤ 50); phản hồi `{items, page, size, total}` |
| Lỗi | `{"error": {"code": "CHECKOUT_CHANGED", "message": "…", "details": {…}}, "request_id": "…"}`; mã HTTP: 400 dữ liệu sai cú pháp/token, 401 chưa xác thực, 403 không có quyền, 404 không tồn tại (hoặc không thuộc quyền xem), 409 xung đột trạng thái, 422 vi phạm quy tắc dữ liệu, 429 vượt giới hạn tần suất, 503 phụ thuộc ngừng, 504 phụ thuộc quá thời gian |
| Phân quyền | **PUBLIC** không cần đăng nhập · **CUSTOMER** người đã đăng nhập (Khách hàng; Admin dùng được các API tài khoản) · **ADMIN** vai trò admin · **CALLBACK** VNPay (chữ ký) · **INTERNAL** service khác (token nội bộ) |

### 1.1. Kiểm tra chủ sở hữu (INV-A-01)

Mỗi service kiểm quyền **trong database của chính mình**, không gọi service khác để hỏi "đơn này của ai". Tài nguyên không thuộc người gọi trả `404` (không tiết lộ tồn tại).

| Service | API khách hàng | Cột / cách kiểm |
|---|---|---|
| Auth | `/api/v1/users/me…`, sổ địa chỉ, đổi mật khẩu, đăng xuất, gửi lại thư xác minh | `users.id = sub`; `addresses.user_id = sub`; phiên theo cookie của chính người gọi |
| Catalog | Viết, sửa, xóa đánh giá | Viết: S6 hỏi Order với `user_id = sub`; sửa/xóa: `reviews.user_id = sub` |
| Order | Giỏ, xem trước, đặt hàng, đơn của tôi, chi tiết, thanh toán, hủy, mua lại | `carts.user_id = sub`; `orders.user_id = sub`; địa chỉ qua S9 với `user_id = sub` |
| Payment | Trạng thái lần thử; thanh toán, khoản dư, hoàn tiền, COD của đơn | `payment_attempts.user_id = sub`; `cod_records.user_id = sub`; hoàn tiền nối qua `attempt_id`. Không có dòng nào khớp `(order_id, user_id)` → `404` |
| Shipping | Vận đơn đầy đủ của đơn | `shipments.user_id = sub`; tra cứu công khai theo mã vận đơn chỉ trả cột công khai |
| Notification | (không có API khách hàng) | Chỉ Admin và nội bộ |

API **ADMIN**: mỗi service tự kiểm `role = admin` trong JWT. API **INTERNAL**: kiểm `X-Internal-Token` và `X-Service-Name` thuộc danh sách bên gọi của endpoint (cột "Bên gọi"); Gateway trả `403` cho mọi đường dẫn `/internal/*`.

## 2. Endpoint theo service

### 2.1. Auth & User Service (`auth-service`, 17 endpoint)

| Method | Path | Quyền | UC | Mô tả | Request | Response | Lỗi | Idempotency | Bên gọi |
|---|---|---|---|---|---|---|---|---|---|
| `POST` | `/api/v1/auth/register` | Công khai | UC01 | Đăng ký tài khoản khách hàng (chưa xác minh) | full_name, email, phone, password | 201 {user_id, email, email_verified:false} | 409 EMAIL_EXISTS, 422 VALIDATION_ERROR | — | Trình duyệt |
| `POST` | `/api/v1/auth/verify-email` | Công khai | UC02 | Xác minh email bằng token (người dùng bấm nút) | token | 200 {email_verified:true} | 400 TOKEN_INVALID \| TOKEN_EXPIRED \| TOKEN_SUPERSEDED | Tự nhiên: token dùng một lần | Trình duyệt |
| `POST` | `/api/v1/auth/verify-email/resend` | Khách hàng (JWT) | UC02 | Gửi lại thư xác minh | — | 202 | 429 RATE_LIMITED, 409 ALREADY_VERIFIED | — | Trình duyệt |
| `POST` | `/api/v1/auth/login` | Công khai | UC03 | Đăng nhập; access token + refresh token (cookie HttpOnly) | email, password | 200 {access_token, expires_in:900, user}; Set-Cookie refresh_token | 401 INVALID_CREDENTIALS, 403 ACCOUNT_LOCKED, 429 | — | Trình duyệt |
| `POST` | `/api/v1/auth/refresh` | Công khai | UC03 | Làm mới phiên (xoay vòng refresh token) | cookie refresh_token + header X-Requested-With | 200 {access_token, expires_in}; Set-Cookie mới | 401 SESSION_REVOKED \| SESSION_EXPIRED | Tự nhiên: UNIQUE previous_session_id | Trình duyệt |
| `POST` | `/api/v1/auth/logout` | Khách hàng (JWT) | UC03 | Đăng xuất (thu hồi phiên hiện tại) | cookie refresh_token | 204 | — | — | Trình duyệt |
| `POST` | `/api/v1/auth/password/forgot` | Công khai | UC04 | Yêu cầu đặt lại mật khẩu (luôn cùng phản hồi) | email | 202 | — | — | Trình duyệt |
| `POST` | `/api/v1/auth/password/reset` | Công khai | UC04 | Đặt lại mật khẩu bằng token; thu hồi mọi phiên | token, new_password | 204 | 400 TOKEN_INVALID \| TOKEN_EXPIRED, 422 WEAK_PASSWORD | — | Trình duyệt |
| `POST` | `/api/v1/auth/password/change` | Khách hàng (JWT) | UC05 | Đổi mật khẩu (Khách hàng/Admin); phiên mới cho thiết bị hiện tại | current_password, new_password | 200 {access_token}; Set-Cookie | 401 INVALID_CREDENTIALS, 422 | — | Trình duyệt |
| `GET` | `/api/v1/users/me` | Khách hàng (JWT) | UC06 | Xem hồ sơ | — | 200 {id, full_name, email, phone, email_verified} | — | — | Trình duyệt |
| `PUT` | `/api/v1/users/me` | Khách hàng (JWT) | UC06 | Sửa họ tên, SĐT (không đổi email) | full_name, phone | 200 | 422 | — | Trình duyệt |
| `GET` | `/api/v1/users/me/addresses` | Khách hàng (JWT) | UC06 | Sổ địa chỉ | — | 200 [address] | — | — | Trình duyệt |
| `POST` | `/api/v1/users/me/addresses` | Khách hàng (JWT) | UC06 | Thêm địa chỉ theo danh mục hai cấp (địa chỉ đầu tiên tự là mặc định) | recipient_name, recipient_phone, province, ward, street_address | 201 | 409 ADDRESS_LIMIT, 422 ADDRESS_UNIT_MISMATCH | — | Trình duyệt |
| `PUT` | `/api/v1/users/me/addresses/{address_id}` | Khách hàng (JWT) | UC06 | Sửa địa chỉ. Nếu đổi nơi giao, phải chọn cặp đơn vị hiện hành. Khi chỉ sửa liên hệ, vị trí cũ đã lưu được giữ nguyên | như trên | 200 | 403, 404, 422 ADDRESS_UNIT_MISMATCH | — | Trình duyệt |
| `DELETE` | `/api/v1/users/me/addresses/{address_id}` | Khách hàng (JWT) | UC06 | Xóa địa chỉ (chuyển mặc định nếu cần) | — | 204 | 403, 404 | — | Trình duyệt |
| `POST` | `/api/v1/users/me/addresses/{address_id}/default` | Khách hàng (JWT) | UC06 | Đặt địa chỉ mặc định | — | 200 | 403, 404 | — | Trình duyệt |
| `POST` | `/internal/users/{user_id}/checkout-profile` | Nội bộ (token nội bộ) | UC10, UC11 | Hồ sơ checkout: tài khoản còn hoạt động, email đã xác minh, ảnh chụp địa chỉ **thuộc chính user_id** | address_id | 200 {user_id, is_active, email_verified, email, full_name, address{address_id, recipient_name, recipient_phone, province, ward, street_address, legacy_district, address_version}} | 404 USER_NOT_FOUND, 422 ADDRESS_NOT_FOUND (không có, đã xóa hoặc thuộc người khác) | Chỉ đọc | Order (xem trước, Saga bước 0) |

### 2.2. Catalog & Inventory Service (`catalog-service`, 34 endpoint)

Trong API quản trị sách, `cover_url` nhận chuỗi rỗng khi chưa có bìa đủ căn cứ. Các API đọc giữ trường này. Giao diện hiển thị trạng thái thiếu bìa bằng văn bản.

| Method | Path | Quyền | UC | Mô tả | Request | Response | Lỗi | Idempotency | Bên gọi |
|---|---|---|---|---|---|---|---|---|---|
| `GET` | `/api/v1/books` | Công khai | UC07 | Tìm, lọc, sắp xếp sách đang bán (≤ 50/trang) | q, category, publisher, price_min, price_max, in_stock, featured, sort, page, size | 200 {items[], page, total} | 422 | — | Trình duyệt |
| `GET` | `/api/v1/books/home` | Công khai | UC07 | Sách mới, nổi bật, bán chạy (SHOULD) | — | 200 {new[], featured[], bestsellers[]} | — | — | Trình duyệt |
| `GET` | `/api/v1/books/{book_ref}` | Công khai | UC07 | Chi tiết sách theo slug hoặc id (cả sách ngừng bán, có nhãn) | — | 200 {book, authors[], translators[], rating_avg, rating_count, available} | 404 | — | Trình duyệt |
| `GET` | `/api/v1/books/{book_id}/reviews` | Công khai | UC07 | Đánh giá đang hiển thị (BR-REV-04) | page | 200 {items[{reviewer_display_name, rating, comment, created_at, edited_at, verified_purchase}], page, has_more} | 404 BOOK_NOT_FOUND | — | Trình duyệt |
| `GET` | `/api/v1/categories` | Công khai | UC07 | Danh sách thể loại | — | 200 | — | — | Trình duyệt |
| `GET` | `/api/v1/publishers` | Công khai | UC07 | Danh sách NXB | — | 200 | — | — | Trình duyệt |
| `POST` | `/api/v1/books/{book_id}/reviews` | Khách hàng (JWT) | UC15 | Viết đánh giá (đã xác minh email, đã nhận sách) | rating, comment | 201 | 403 REVIEW_NOT_ELIGIBLE \| EMAIL_NOT_VERIFIED, 409 REVIEW_EXISTS, 503 ORDER_UNAVAILABLE | — | Trình duyệt |
| `GET` | `/api/v1/books/{book_id}/reviews/me` | Khách hàng (JWT) | UC15 | Đọc đánh giá hiện tại của mình, gồm đánh giá bị ẩn | — | 200 {review: {id, rating, comment, status, created_at, edited_at} hoặc null} | 401, 403 | — | Trình duyệt |
| `PUT` | `/api/v1/reviews/{review_id}` | Khách hàng (JWT) | UC15 | Sửa đánh giá của mình | rating, comment | 200 | 403, 404 | — | Trình duyệt |
| `DELETE` | `/api/v1/reviews/{review_id}` | Khách hàng (JWT) | UC15 | Xóa mềm đánh giá đang hiển thị | — | 204 | 409 REVIEW_HIDDEN, 403, 404 | — | Trình duyệt |
| `GET` | `/api/v1/admin/books` | Admin (JWT, role admin) | UC17 | Danh sách sách (cả ngừng bán) | — | 200 | — | — | Trình duyệt |
| `POST` | `/api/v1/admin/books` | Admin (JWT, role admin) | UC17 | Thêm sách (ISBN chuẩn hóa, tác giả theo thứ tự) | isbn, title, author_ids[], translator_ids[], category_id, publisher_id, …, original_price, sale_price | 201 | 409 ISBN_EXISTS, 422 ISBN_INVALID | — | Trình duyệt |
| `PUT` | `/api/v1/admin/books/{book_id}` | Admin (JWT, role admin) | UC17 | Sửa thông tin, giá (không sửa tồn) | như trên | 200 | 422, 404 | — | Trình duyệt |
| `PATCH` | `/api/v1/admin/books/{book_id}/status` | Admin (JWT, role admin) | UC17 | Ngừng/mở bán; nổi bật | is_active, is_featured | 200 | — | — | Trình duyệt |
| `GET` | `/api/v1/admin/authors` | Admin (JWT, role admin) | UC17 | Danh sách tác giả/người dịch để chọn khi thêm/sửa sách (hiện `disambiguation` vì người trùng tên là bản ghi khác nhau). Bổ sung ở P6-03, Architect chấp thuận 01/12/2026 | q | 200 [{id, display_name, disambiguation, books}] | — | — | Trình duyệt |
| `POST` | `/api/v1/admin/{collection}` | Admin (JWT, role admin) | UC17 | Thêm thể loại / NXB / tác giả (collection ∈ categories, publishers, authors) | name, … | 201 | 409 NAME_EXISTS (thể loại, NXB) | — | Trình duyệt |
| `PUT` | `/api/v1/admin/{collection}/{id}` | Admin (JWT, role admin) | UC17 | Sửa thể loại / NXB / tác giả | name, … | 200 | 409 | — | Trình duyệt |
| `DELETE` | `/api/v1/admin/{collection}/{id}` | Admin (JWT, role admin) | UC17 | Xóa khi không còn sách tham chiếu | — | 204 | 409 IN_USE | — | Trình duyệt |
| `POST` | `/api/v1/admin/inventory/receipts` | Admin (JWT, role admin) | UC18 | Nhập kho có chứng từ | book_id, quantity, document_no | 201 | 422 | — | Trình duyệt |
| `POST` | `/api/v1/admin/inventory/adjustments` | Admin (JWT, role admin) | UC19 | Điều chỉnh ± có mã lý do, ghi chú | book_id, change, reason_code, note | 201 | 422 NEGATIVE_STOCK | — | Trình duyệt |
| `POST` | `/api/v1/admin/inventory/stocktakes` | Admin (JWT, role admin) | UC19 | Kiểm kê: số đếm thực tế | book_id, counted_on_hand, note | 201 | 422 BELOW_HELD | — | Trình duyệt |
| `GET` | `/api/v1/admin/inventory/low-stock` | Admin (JWT, role admin) | UC19 | Cảnh báo sắp hết/hết hàng (SHOULD) | — | 200 | — | — | Trình duyệt |
| `GET` | `/api/v1/admin/inventory/movements` | Admin (JWT, role admin) | UC19 | Sổ biến động theo sách | book_id, page | 200 | — | — | Trình duyệt |
| `GET` | `/api/v1/admin/reviews` | Admin (JWT, role admin) | UC20 | Danh sách đánh giá để kiểm duyệt | book_id, rating, status, page | 200 {items[], page, has_more} | — | — | Trình duyệt |
| `GET` | `/api/v1/admin/reviews/{review_id}/moderations` | Admin (JWT, role admin) | UC20 | Lịch sử kiểm duyệt | — | 200 {items[{action, reason, admin_id, created_at}]} | 404 REVIEW_NOT_FOUND | — | Trình duyệt |
| `POST` | `/api/v1/admin/reviews/{review_id}/hide` | Admin (JWT, role admin) | UC20 | Ẩn đánh giá (bắt buộc lý do) | reason | 200 | 404, 409 INVALID_REVIEW_STATE, 422 | — | Trình duyệt |
| `POST` | `/api/v1/admin/reviews/{review_id}/unhide` | Admin (JWT, role admin) | UC20 | Hiện lại đánh giá | reason? | 200 | 404, 409 INVALID_REVIEW_STATE, 422 | — | Trình duyệt |
| `GET` | `/api/v1/admin/catalog/summary` | Admin (JWT, role admin) | UC28 | Tồn kho hiện tại, gồm số đầu sách bán/sắp hết/hết hàng, lượng khả dụng và giá trị theo giá bìa | — | 200 | — | — | Trình duyệt |
| `POST` | `/internal/books/lookup` | Nội bộ (token nội bộ) | UC09, UC10, UC16 | Tra giá, trạng thái, tồn của nhiều sách | book_ids[] | 200 {books[{id, title, isbn13, sale_price, is_active, available, cover_url, authors}]} | — | Chỉ đọc | Order |
| `POST` | `/internal/reservations` | Nội bộ (token nội bộ) | UC10 | Giữ kho theo mã đơn (tất cả hoặc không) | order_id, items[{book_id, quantity}] | 201 {items[{book_id, quantity, unit_price}]} \| 200 (đã giữ, cùng nội dung) | 409 INSUFFICIENT_STOCK \| RESERVATION_CLOSED \| RESERVATION_MISMATCH | order_id (PK phiếu) + hash nội dung | Order (Saga) |
| `POST` | `/internal/reservations/{order_id}/release` | Nội bộ (token nội bộ) | UC10, UC14, UC21, UC30 | Trả giữ kho; chưa có phiếu → tạo dấu đã hủy | reason | 200 {status: RELEASED} | 409 RESERVATION_CONSUMED (cảnh báo) | order_id | Order (outbox: bù trừ Saga, hủy, hết hạn) |
| `POST` | `/internal/reservations/{order_id}/consume` | Nội bộ (token nội bộ) | UC22 | Tiêu thụ giữ kho khi bàn giao | — | 200 | 409 NOT_READY (thử lại) | order_id + trạng thái | Order (outbox) |
| `POST` | `/internal/reservations/{order_id}/delivered` | Nội bộ (token nội bộ) | UC22 | Ghi thời điểm giao (bán chạy) | delivered_at | 200 | 409 NOT_READY | delivered_at IS NULL | Order (outbox) |
| `POST` | `/internal/reservations/{order_id}/return-inspection` | Nội bộ (token nội bộ) | UC23 | Nhập lại/ghi hỏng hàng hoàn (một lần mỗi dòng) | lines[{book_id, restock_qty, write_off_qty}] | 200 | 422 QUANTITY_MISMATCH | UNIQUE (order, book, loại) | Order (outbox) |

### 2.3. Cart & Order Service (`order-service`, 24 endpoint)

| Method | Path | Quyền | UC | Mô tả | Request | Response | Lỗi | Idempotency | Bên gọi |
|---|---|---|---|---|---|---|---|---|---|
| `GET` | `/api/v1/cart` | Khách hàng (JWT) | UC09 | Xem giỏ (giá hiện hành, trạng thái từng dòng) | — | 200 {items[{book, quantity, unit_price, line_status}], subtotal} | 503 CATALOG_UNAVAILABLE (dòng hiển thị không giá) | — | Trình duyệt |
| `POST` | `/api/v1/cart/items` | Khách hàng (JWT) | UC09 | Thêm sách vào giỏ | book_id, quantity | 200 | 409 BOOK_INACTIVE \| INSUFFICIENT_STOCK, 422 | — | Trình duyệt |
| `PUT` | `/api/v1/cart/items/{book_id}` | Khách hàng (JWT) | UC09 | Sửa số lượng | quantity | 200 | 409, 422 | — | Trình duyệt |
| `DELETE` | `/api/v1/cart/items/{book_id}` | Khách hàng (JWT) | UC09 | Xóa dòng | — | 204 | — | — | Trình duyệt |
| `POST` | `/api/v1/checkout/preview` | Khách hàng (JWT) | UC10, UC11 | Tính trước tiền hàng, giảm giá, phí, tổng, phương thức hợp lệ (không giữ gì) | address_id, payment_method, voucher_code | 200 {address{…, address_version}, lines[], subtotal, discount, shipping_fee, total, allowed_methods[], voucher_status} | 403 EMAIL_NOT_VERIFIED \| ACCOUNT_LOCKED, 409 CART_NOT_READY, 422 VOUCHER_INVALID{reason} \| ADDRESS_NOT_FOUND, 503 AUTH_UNAVAILABLE | — | Trình duyệt |
| `POST` | `/api/v1/orders` | Khách hàng (JWT) | UC10, UC11, UC12 | Đặt hàng (Saga); VNPay: trả liên kết thanh toán nếu tạo được | header Idempotency-Key; address_id, address_version, payment_method, voucher_code, seen{lines[{book_id, quantity, unit_price}], discount, shipping_fee} | 201 {order_id, order_code, status, total, payment_url?, payment_deadline_at?} | 403 EMAIL_NOT_VERIFIED \| ACCOUNT_LOCKED, 409 CHECKOUT_IN_PROGRESS \| CHECKOUT_CHANGED (giá, phí, giảm giá, địa chỉ) \| INSUFFICIENT_STOCK \| VOUCHER_INVALID \| IDEMPOTENCY_CONFLICT, 422 PAYMENT_METHOD_NOT_ALLOWED \| ADDRESS_NOT_FOUND, 503 (Auth/Catalog/Shipping không phản hồi) | Idempotency-Key (24 giờ) | Trình duyệt |
| `GET` | `/api/v1/orders` | Khách hàng (JWT) | UC13 | Đơn của tôi (không gồm FAILED) | status, page | 200 | — | — | Trình duyệt |
| `GET` | `/api/v1/orders/{order_id}` | Khách hàng (JWT) | UC13 | Chi tiết đơn + dòng thời gian | — | 200 {order, items[], history[], voucher} | 404 ORDER_NOT_FOUND (gồm đơn của khách khác, theo §1.1) | — | Trình duyệt |
| `POST` | `/api/v1/orders/{order_id}/payments` | Khách hàng (JWT) | UC12 | Thanh toán / thanh toán lại VNPay. Order gọi S4 với `request_key = pay:<Idempotency-Key>` | header Idempotency-Key (giữ khóa khi retry kỹ thuật, tạo khóa mới khi khách chủ động thanh toán lại) | 201 {attempt_id, status, payment_url, expires_at, replayed} \| 200 (lần thử PENDING còn hạn; hoặc gửi lại cùng khóa: cùng lần thử với trạng thái hiện tại, `payment_url` chỉ có khi lần thử còn PENDING trong hạn, Order còn mở và Payment chưa ghi nhận tiền) | 404 ORDER_NOT_FOUND, 409 ORDER_NOT_PAYABLE \| PAYMENT_WINDOW_CLOSED \| PAYMENT_UNDER_RECONCILIATION \| PAYMENT_ALREADY_RECEIVED \| IDEMPOTENCY_CONFLICT, 503 PAYMENT_UNAVAILABLE | Idempotency-Key + UNIQUE lần thử mở; ánh xạ khóa → lần thử ở Payment (D-54, **APPROVED**) | Trình duyệt |
| `POST` | `/api/v1/orders/{order_id}/cancel` | Khách hàng (JWT) | UC14 | Khách hủy đơn | reason_code | 200 | 404 ORDER_NOT_FOUND, 409 NOT_CANCELLABLE \| ALREADY_CANCELLED | Trạng thái đơn | Trình duyệt |
| `POST` | `/api/v1/orders/{order_id}/reorder` | Khách hàng (JWT) | UC16 | Mua lại (COULD) | — | 200 {added[], skipped[]} | — | — | Trình duyệt |
| `GET` | `/api/v1/admin/orders` | Admin (JWT, role admin) | UC21 | Danh sách đơn, hàng đợi (cần đóng gói, hàng hoàn chờ kiểm) | status, queue, page | 200 | — | — | Trình duyệt |
| `GET` | `/api/v1/admin/orders/{order_id}` | Admin (JWT, role admin) | UC21 | Chi tiết đơn (Admin) | — | 200 | — | — | Trình duyệt |
| `POST` | `/api/v1/admin/orders/{order_id}/start-processing` | Admin (JWT, role admin) | UC21 | Bắt đầu đóng gói | — | 200 | 409 NOT_PAID \| INVALID_STATE | — | Trình duyệt |
| `POST` | `/api/v1/admin/orders/{order_id}/cancel` | Admin (JWT, role admin) | UC21 | Admin hủy đơn có lý do | reason | 200 | 409, 422 | — | Trình duyệt |
| `POST` | `/api/v1/admin/orders/{order_id}/return-inspection` | Admin (JWT, role admin) | UC23 | Nhận và kiểm tra hàng hoàn | lines[{book_id, restock_qty, write_off_qty}] | 200 | 409 NOT_RETURNING, 422 QUANTITY_MISMATCH | Trạng thái đơn | Trình duyệt |
| `GET` | `/api/v1/admin/vouchers` | Admin (JWT, role admin) | UC27 | Danh sách voucher và số lượt | — | 200 | — | — | Trình duyệt |
| `POST` | `/api/v1/admin/vouchers` | Admin (JWT, role admin) | UC27 | Tạo voucher | code, name, discount_type, discount_value, max_discount, min_order_amount, starts_at, ends_at, limits | 201 | 409 CODE_EXISTS, 422 | — | Trình duyệt |
| `PUT` | `/api/v1/admin/vouchers/{voucher_id}` | Admin (JWT, role admin) | UC27 | Sửa/gia hạn/tắt voucher | … | 200 | 409 VOUCHER_IN_USE, 422 | — | Trình duyệt |
| `GET` | `/api/v1/admin/orders/summary` | Admin (JWT, role admin) | UC28 | Đơn theo ngày tạo và trạng thái hiện tại. Doanh thu theo ngày giao thành công, tách tiền hàng sau giảm và phí giao | `date_from`, `date_to` (tùy chọn) | 200 | 422 khoảng ngày sai | — | Trình duyệt |
| `GET` | `/internal/orders/review-eligibility` | Nội bộ (token nội bộ) | UC15 | Khách có đơn DELIVERED chứa sách? | user_id, book_id | 200 {eligible, order_id?} | — | Chỉ đọc | Catalog |
| `POST` | `/internal/orders/{order_id}/handover` | Nội bộ (token nội bộ) | UC22 | Chấp nhận bàn giao (PROCESSING → SHIPPING) | shipment_id | 200 {accepted:true} | 409 ORDER_NOT_HANDOVERABLE | Trạng thái đơn (gửi lại → 200) | Shipping |
| `POST` | `/internal/orders/{order_id}/shipping-events` | Nội bộ (token nội bộ) | UC22 | Giao thành công / chuyển hoàn | type (DELIVERED \| RETURNING), occurred_at | 200 | 409 INVALID_STATE | Trạng thái đơn | Shipping |
| `POST` | `/internal/orders/{order_id}/payment-events` | Nội bộ (token nội bộ) | UC12, UC24, UC26, UC30 | Sự kiện thanh toán từ Payment | event_id, aggregate_seq, type (ATTEMPT_PAID \| ATTEMPT_FAILED \| ATTEMPT_EXPIRED \| ATTEMPT_UNCERTAIN \| REFUND_COMPLETED), attempt_id, amount, evidence (IPN \| QUERYDR \| ADMIN), refund_id? (REFUND_COMPLETED), occurred_at | 200 | 409 NOT_READY | Khóa dòng đơn + cập nhật có điều kiện (`counted_attempt_id IS NULL`, `order_refund_requests.status = 'REQUESTED'`); FIFO theo đơn ở bên gửi. Bên nhận **không** đòi `aggregate_seq` liên tục; `X-Event-Id`/`X-Aggregate-Seq` chỉ để truy vết (D-60). `ATTEMPT_PAID` và kết quả S5 dùng chung một thủ tục ghi nhận dưới khóa dòng đơn (D-49) | Payment (outbox) |

### 2.4. Payment Service (`payment-service`, 19 endpoint)

`payment_url` dùng endpoint PAY Sandbox được chọn theo BR-PAY-04. Hợp đồng request/response S4, Return, IPN và S5 giữ nguyên. QueryDR dùng endpoint riêng theo Architecture §7.1.

QueryDR ký `vnp_IpAddr` bằng địa chỉ máy chủ từ `VNPAY_QUERYDR_IP_ADDR`. Khách hàng, Admin, S5 và worker dùng cùng cấu hình. Phản hồi thiếu chữ ký không cung cấp kết quả thanh toán. API Admin trả `502 VNPAY_NO_RESULT` khi truy vấn đã chạy nhưng không có kết quả đủ điều kiện. API xem attempt và S5 tiếp tục trả trạng thái lưu trong Payment. [Đối chiếu QueryDR và bằng chứng nghiệm thu](P6_05_FINAL_ACCEPTANCE_REPORT.md)

| Method | Path | Quyền | UC | Mô tả | Request | Response | Lỗi | Idempotency | Bên gọi |
|---|---|---|---|---|---|---|---|---|---|
| `GET` | `/api/v1/payments/vnpay/ipn` | VNPay (chữ ký HMAC) | UC12 | IPN từ VNPay (server-to-server, qua URL công khai HTTPS). Thứ tự kiểm: tham số trùng tên → chữ ký → `vnp_TmnCode` → trường bắt buộc → `vnp_TxnRef` → số tiền → bảng quyết định (BR-PAY-06/07, D-58) | tham số vnp_* có chữ ký | 200 {RspCode, Message} | RspCode 97 chữ ký sai, 01 không tìm thấy, 04 sai số tiền, 02 đã xác nhận, 99 lỗi khác. Tham số trùng tên, sai merchant, dữ liệu thiếu/mã không nhận diện → 99 theo chính sách BookStore3P; sau khi xác minh danh tính và số tiền, dữ liệu kết quả thiếu căn cứ được đưa vào đối soát | txn_ref + trạng thái lần thử | VNPay |
| `GET` | `/api/v1/payments/vnpay/return` | Công khai | UC12 | Trang kết quả gọi để kiểm chữ ký, merchant, số tiền và đọc trạng thái (không cập nhật) | tham số vnp_* từ Return URL | 200 {attempt_id, status, order_id} | 400 INVALID_SIGNATURE (gồm tham số trùng tên, `details.reason`) | — | Trình duyệt |
| `GET` | `/api/v1/payments/attempts/{attempt_id}` | Khách hàng (JWT) | UC12 | Hỏi lại trạng thái (có thể kích hoạt querydr ≤ 1 lần/30 giây); chỉ chủ lần thử | — | 200 {status, order_id, paid_at?} | 404 (không có hoặc không phải của mình) | — | Trình duyệt |
| `GET` | `/api/v1/payments/orders/{order_id}` | Khách hàng (JWT) | UC13 | Lần thử, khoản dư, hoàn tiền, COD của đơn; lọc `user_id` = JWT trên `payment_attempts`/`cod_records` | — | 200 {attempts[], refunds[], cod?} | 404 (không có dòng nào khớp order_id và user_id: của người khác hoặc chưa có dữ liệu thanh toán) | — | Trình duyệt |
| `GET` | `/api/v1/admin/payments/attempts` | Admin (JWT, role admin) | UC24 | Hàng đợi đối soát (UNCERTAIN, LATE_SUCCESS, CONFLICT, CUSTOMER_CARE) | queue, page | 200 | — | — | Trình duyệt |
| `POST` | `/api/v1/admin/payments/attempts/{attempt_id}/reconcile` | Admin (JWT, role admin) | UC24, UC31 | Đối soát ngay bằng querydr | — | 200 {status} | 502 VNPAY_NO_RESULT (trạng thái giữ nguyên) | — | Trình duyệt |
| `POST` | `/api/v1/admin/payments/attempts/{attempt_id}/resolve` | Admin (JWT, role admin) | UC24 | Chốt thủ công sau 7 ngày (bằng chứng) | result, evidence {reference, note?, txn_ref, amount, transaction_no, paid_at cho PAID} | 200 | 409 NOT_RESOLVABLE hoặc TRANSACTION_CONFLICT, 422 | — | Trình duyệt |
| `POST` | `/api/v1/admin/payments/attempts/{attempt_id}/acknowledge` | Admin (JWT, role admin) | UC24 | Đánh dấu đã xem xét cờ review | note | 200 | — | — | Trình duyệt |
| `GET` | `/api/v1/admin/cod-records` | Admin (JWT, role admin) | UC25 | COD theo trạng thái | status | 200 | — | — | Trình duyệt |
| `POST` | `/api/v1/admin/cod-records/settle` | Admin (JWT, role admin) | UC25 | Đối soát COD (một hoặc nhiều) | cod_ids[] (1–100), settlement_ref | 200 {settled[], skipped[]} gồm các mã bản ghi. Trong lô hỗn hợp, chỉ chốt bản ghi COLLECTED | 409 COD_NOT_COLLECTED khi các bản ghi tìm thấy đều chưa thu, 422 | Trạng thái COLLECTED | Trình duyệt |
| `GET` | `/api/v1/admin/refunds` | Admin (JWT, role admin) | UC26 | Hàng đợi hoàn tiền | status | 200 | — | — | Trình duyệt |
| `POST` | `/api/v1/admin/refunds/{refund_id}/complete` | Admin (JWT, role admin) | UC26 | Ghi nhận hoàn tất (mô phỏng) | reference_no, note | 200 | 409 ALREADY_COMPLETED, 422 | Trạng thái REQUESTED | Trình duyệt |
| `GET` | `/api/v1/admin/payments/summary` | Admin (JWT, role admin) | UC28 | Tiền đã thu, COD đã/chưa đối soát, hoàn tiền và tiền thu ròng (số nguyên VND) | `date_from`, `date_to` (tùy chọn) | 200 | 422 khoảng ngày sai | — | Trình duyệt |
| `POST` | `/internal/payment-attempts` | Nội bộ (token nội bộ) | UC10, UC12 | Tạo lần thử VNPay (hoặc trả lần thử PENDING còn hạn). Không tạo khi đã có lần thử ghi nhận tiền hoặc lần thử chưa đối soát (BR-PAY-02) | order_id, order_code, user_id, amount, order_deadline_at, client_ip, request_key, order_open (mặc định true) | 201 {attempt_id, status, payment_url, expires_at} \| 200 (lần thử cũ; hoặc cùng request_key: cùng lần thử, trạng thái hiện tại, `replayed: true`) | 409 ORDER_NOT_PAYABLE \| PAYMENT_UNDER_RECONCILIATION \| PAYMENT_WINDOW_CLOSED \| PAYMENT_ALREADY_RECEIVED \| IDEMPOTENCY_CONFLICT (cùng request_key khác nội dung), 422 AMOUNT_BELOW_MINIMUM | Khóa advisory theo đơn + UNIQUE lần thử mở; ánh xạ bền vững (order_id, request_key) → attempt_id kèm hash nội dung (D-54, **APPROVED**) | Order |
| `POST` | `/internal/payment-attempts/reconcile` | Nội bộ (token nội bộ) | UC30, UC31 | Đối soát các lần thử chưa chốt của đơn (QueryDR ≤ 6 s, tổng ≤ 8 s) rồi trả tổng hợp từ **một** snapshot (D-49, ví dụ mục 3) | order_id | 200 {order_id, snapshot_at, querydr, attempts[{attempt_id, txn_ref, status, amount, evidence, paid_at, money_received, countable}], has_paid, paid_attempt_id, open_count}. `attempts = []`: Payment không có lần thử nào của đơn. Lỗi/timeout là "không có thông tin", khác danh sách rỗng | 503 (Order coi như không có thông tin, D-56) | Chỉ cập nhật theo kết quả đã xác minh | Order (worker UC30) |
| `POST` | `/internal/cod-records` | Nội bộ (token nội bộ) | UC10 | Tạo bản ghi COD | order_id, order_code, user_id, amount | 201 \| 200 \| 200 (dấu đã hủy → bỏ qua) | — | UNIQUE order_id | Order (outbox) |
| `POST` | `/internal/cod-records/{order_id}/collected` | Nội bộ (token nội bộ) | UC22 | COD đã thu khi giao thành công | collected_at | 200 | 409 NOT_READY | Trạng thái | Order (outbox) |
| `POST` | `/internal/cod-records/{order_id}/cancel` | Nội bộ (token nội bộ) | UC14, UC21, UC23 | Hủy COD (dấu đã hủy nếu chưa có) | reason | 200 | — | UNIQUE order_id | Order (outbox) |
| `POST` | `/internal/refunds` | Nội bộ (token nội bộ) | UC14, UC21, UC23, UC30 | Yêu cầu hoàn toàn bộ một lần thử PAID | attempt_id, order_id, role, reason, requested_by | 201 \| 200 (đã có) | 409 ATTEMPT_NOT_PAID | UNIQUE attempt_id | Order (outbox) |

Hai API tóm tắt Order và Payment dùng ngày `YYYY-MM-DD` theo giờ Việt Nam (UTC+07). Hai đầu mút ngày đều được tính. Mốc của đơn là `created_at`, của doanh thu là `delivered_at`. Mốc của thu VNPay là `paid_at`, thu COD và COD chưa đối soát là `collected_at`, COD đã đối soát là `settled_at`. Hoàn chờ theo `requested_at`, đã hoàn theo `completed_at`. Tồn kho Catalog là ảnh chụp hiện tại. Bỏ ngày để truy vấn toàn bộ. Mỗi nguồn sử dụng trạng thái hiện tại của bản ghi.

### 2.5. Shipping Service (`shipping-service`, 10 endpoint)

| Method | Path | Quyền | UC | Mô tả | Request | Response | Lỗi | Idempotency | Bên gọi |
|---|---|---|---|---|---|---|---|---|---|
| `GET` | `/api/v1/shipping/quote` | Công khai | UC10 | Ước tính phí (hiển thị); phí chính thức tính lại khi đặt | province, item_count, subtotal_after_discount | 200 {zone, fee, free_shipping, eta_days} | 422 | — | Trình duyệt |
| `GET` | `/api/v1/tracking/{tracking_code}` | Công khai | UC08 | Tra vận đơn công khai theo BR-SHP-12 | — | 200 {tracking_code, status, province, estimated_delivery_date, events[{status, public_description, at}]} | 404, 429 RATE_LIMITED | — | Trình duyệt |
| `GET` | `/api/v1/shipments/by-order/{order_id}` | Chủ đơn hoặc Admin (JWT) | UC13 | Vận đơn và hành trình của đơn đã được phân quyền | — | 200 | 401, 404 (gồm đơn của khách khác) | — | Trình duyệt quản trị/khách |
| `GET` | `/api/v1/admin/shipments` | Admin (JWT, role admin) | UC22, UC23 | Vận đơn theo trạng thái (cần cập nhật, RETURNING) | status | 200 | — | — | Trình duyệt |
| `POST` | `/api/v1/admin/shipments/{shipment_id}/handover` | Admin (JWT, role admin) | UC22 | Bàn giao: hỏi Order rồi ghi PICKED_UP | — | 200 | 409 ORDER_NOT_HANDOVERABLE, 503 ORDER_UNAVAILABLE | Trạng thái vận đơn (gửi lại → 200) | Trình duyệt |
| `POST` | `/api/v1/admin/shipments/{shipment_id}/events` | Admin (JWT, role admin) | UC22 | Cập nhật hành trình: IN_TRANSIT, OUT_FOR_DELIVERY, DELIVERED, DELIVERY_FAILED | status, failure_reason (bắt buộc với DELIVERY_FAILED), location?, delivery_attempt_no? (1–3 với OUT_FOR_DELIVERY/DELIVERY_FAILED) | 200 | 409 INVALID_TRANSITION, 422, 503 ORDER_UNAVAILABLE (DELIVERED, RETURNING) | UNIQUE (shipment, status, lần giao). Gửi cùng số lần giao khi thử lại sau khi vận đơn đã chuyển chặng | Trình duyệt |
| `POST` | `/internal/shipping-quotes` | Nội bộ (token nội bộ) | UC10 | Phí vận chuyển chính thức cho Saga | province, item_count, subtotal_after_discount | 200 {zone, fee, eta_days} | 422 PROVINCE_UNKNOWN | Chỉ đọc | Order (Saga) |
| `POST` | `/internal/shipments` | Nội bộ (token nội bộ) | UC10, UC12 | Tạo vận đơn khi đơn được xác nhận | order_id, order_code, user_id, recipient, address, fee, items_count | 201 \| 200 (đã có) \| 200 (dấu đã hủy → bỏ qua) | — | UNIQUE order_id | Order (outbox) |
| `POST` | `/internal/shipments/{order_id}/cancel` | Nội bộ (token nội bộ) | UC14, UC21 | Hủy vận đơn READY_TO_SHIP (dấu đã hủy nếu chưa có) | — | 200 | 409 ALREADY_PICKED_UP (cảnh báo) | UNIQUE order_id | Order (outbox) |
| `POST` | `/internal/shipments/{order_id}/returned` | Nội bộ (token nội bộ) | UC23 | Ghi RETURNED sau khi Order nhận hàng hoàn | — | 200 | 409 NOT_READY | Trạng thái | Order (outbox) |

Gateway giới hạn tra cứu công khai ở 60 yêu cầu/phút theo IP kết nối, cho phép burst 12. Đường dẫn tương thích `/api/v1/shipments/track/{tracking_code}` dùng cùng giới hạn và cùng dữ liệu công khai. Mô tả công khai lấy từ trạng thái chuẩn. Dữ liệu vị trí do Admin nhập chỉ có ở chi tiết đã phân quyền.

### 2.6. Notification Service (`notification-service`, 4 endpoint)

| Method | Path | Quyền | UC | Mô tả | Request | Response | Lỗi | Idempotency | Bên gọi |
|---|---|---|---|---|---|---|---|---|---|
| `GET` | `/api/v1/admin/notifications` | Admin (JWT, role admin) | UC29 | Thư theo trạng thái (FAILED) | status, type | 200 | — | — | Trình duyệt |
| `POST` | `/api/v1/admin/notifications/{notification_id}/resend` | Admin (JWT, role admin) | UC29 | Gửi lại thư lỗi (không áp dụng thư chứa token) | — | 200 | 409 TOKEN_MAIL_NOT_RESENDABLE \| NOT_FAILED | — | Trình duyệt |
| `POST` | `/internal/notifications` | Nội bộ (token nội bộ) | UC01, UC02, UC04, UC10, UC12, UC14, UC22, UC26 | Nhận yêu cầu thư | event_key, type, recipient_email, recipient_name, template_data, secret_link?, token_expires_at? | 201 \| 200 (trùng event_key) | 422 | UNIQUE event_key | Auth, Order (outbox) |
| `POST` | `/internal/notifications/cancel` | Nội bộ (token nội bộ) | UC02, UC04 | Hủy thư chứa token bị thay thế | event_key | 200 (tạo dấu đã hủy nếu chưa có) | — | UNIQUE event_key | Auth (outbox) |

## 3. Ví dụ dữ liệu

**Đặt hàng** — `POST /api/v1/orders`

```json
// Request (header Idempotency-Key: 6f1c2e9a-…)
{
  "address_id": "3b8f…",
  "payment_method": "VNPAY",
  "voucher_code": "SACHHAY10",
  "seen": {
    "lines": [{"book_id": "a1…", "quantity": 2, "unit_price": 89000}],
    "discount": 17800,
    "shipping_fee": 28000
  }
}
// 201
{
  "order_id": "c7…", "order_code": "BS20261201-7K3Q", "status": "PENDING_PAYMENT",
  "total": 188200, "payment_deadline_at": "2026-12-01T03:45:00Z",
  "payment_url": "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html?…"
}
// 409
{"error": {"code": "CHECKOUT_CHANGED", "message": "Giá đã thay đổi",
           "details": {"lines": [{"book_id": "a1…", "unit_price": 92000}], "shipping_fee": 28000, "discount": 18400}},
 "request_id": "…"}
```

**Giữ kho (nội bộ)** — `POST /internal/reservations`

```json
{"order_id": "c7…", "items": [{"book_id": "a1…", "quantity": 2}]}
// 201
{"order_id": "c7…", "status": "HELD", "items": [{"book_id": "a1…", "quantity": 2, "unit_price": 89000}]}
// 409
{"error": {"code": "RESERVATION_CLOSED", "message": "Phiếu đã trả hoặc đã tiêu thụ"}}
```

**Sự kiện outbox** — `POST /internal/orders/{order_id}/payment-events` (header `X-Event-Id`, `X-Aggregate-Seq`)

```json
{"type": "ATTEMPT_PAID", "attempt_id": "e2…", "amount": 188200, "evidence": "IPN", "occurred_at": "2026-12-01T03:20:11Z"}
// 200
{"result": "COUNTED"}     // hoặc "EXCESS_REFUND_REQUESTED", "ALREADY_COUNTED"
```

**Đối soát S5 (nội bộ)** — `POST /internal/payment-attempts/reconcile` (D-49)

```json
{"order_id": "c7…"}
// 200 — một snapshot dữ liệu
{"order_id": "c7…", "snapshot_at": "2026-12-01T03:50:02Z", "querydr": "NO_RESULT",
 "attempts": [
   {"attempt_id": "e2…", "txn_ref": "BS3Pe2…", "status": "PAID", "amount": 188200, "evidence": "IPN",
    "paid_at": "2026-12-01T03:20:11Z", "money_received": true, "countable": true},
   {"attempt_id": "a9…", "txn_ref": "BS3Pa9…", "status": "UNCERTAIN", "amount": 188200, "evidence": null,
    "paid_at": null, "money_received": false, "countable": false}],
 "has_paid": true, "paid_attempt_id": "e2…", "open_count": 1}
```

| Trường | Định nghĩa |
|---|---|
| `querydr` | Kết quả của lần đối soát này, chỉ để ghi nhật ký: `NOT_NEEDED`, `APPLIED`, `NO_RESULT`, `UNTRUSTED`, `RATE_LIMITED`, `NOT_CONFIGURED`, `SKIPPED_DEADLINE` |
| `evidence` | Căn cứ của trạng thái hiện tại: `IPN`, `QUERYDR`, `ADMIN` hoặc `null` |
| `money_received` | `status` ∈ {`PAID`, `REFUND_PENDING`, `REFUNDED`} |
| `countable` | `status = PAID` và `evidence` khác `null`. Lần thử đang/đã hoàn tiền **không** đủ điều kiện tính |
| `has_paid` | Có ít nhất một lần thử `money_received` |
| `paid_attempt_id` | Lần thử `countable` sớm nhất theo (`paid_at`, `created_at`, `attempt_id`), hoặc `null`. `has_paid = true` với `paid_attempt_id = null` nghĩa là chỉ còn lần thử đang/đã hoàn: Order **không** được xác nhận đơn |
| `open_count` | Số lần thử `PENDING` + `UNCERTAIN` |

**IPN** — `GET /api/v1/payments/vnpay/ipn?vnp_Amount=18820000&vnp_ResponseCode=00&vnp_TransactionStatus=00&vnp_TxnRef=…&vnp_SecureHash=…`

```json
{"RspCode": "00", "Message": "Confirm Success"}
```

**Yêu cầu thư (nội bộ)** — `POST /internal/notifications`

```json
{"event_key": "ORDER_PLACED:BS20261201-7K3Q", "type": "ORDER_PLACED", "recipient_email": "…", "recipient_name": "…",
 "template_data": {"order_code": "BS20261201-7K3Q", "total": 188200, "status": "PENDING_PAYMENT", "order_url": "{PUBLIC_BASE_URL}/orders.html?id=c7…"}}
// 201 (lần đầu) | 200 (trùng event_key)
```

## 4. Hợp đồng VNPay, SMTP, ngrok

Xem [`MICROSERVICES_ARCHITECTURE.md`](MICROSERVICES_ARCHITECTURE.md) mục 7 (đối chiếu tài liệu VNPay chính thức, danh sách kiểm thử tích hợp, biến môi trường).

