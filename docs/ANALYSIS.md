# Phân tích nghiệp vụ và dữ liệu — BookStore3P

## 1. Phạm vi, mục tiêu và tác nhân

**BookStore3P** là hệ thống cửa hàng sách trực tuyến được xây dựng theo kiến trúc **Microservices**, hỗ trợ thị trường sách Việt Nam với hai tuyến người dùng thực tế là **Khách hàng (Customer)** và **Quản trị viên (Admin)**, kết nối cổng thanh toán trực tuyến **VNPay Sandbox** hoặc thanh toán khi nhận hàng (**COD**).

Hệ thống tách bạch rõ **4 chức năng nghiệp vụ cốt lõi** và **các chức năng hỗ trợ**:
- **4 Chức năng nghiệp vụ cốt lõi (Core Business Functions):**
  1. **Quản lý Danh mục Sách & Tồn kho** (`catalog-service`, `:8002`): Quản lý đầu sách, thể loại, nhà xuất bản, kiểm tra/trừ tồn kho nguyên tử và hoàn trả tồn kho bù trừ.
  2. **Quản lý Giỏ hàng & Đơn hàng** (`order-service`, `:8003`): Quản lý giỏ hàng lưu trên database, điều phối đặt hàng (Saga), xem lịch sử/chi tiết đơn, hủy đơn hoàn kho, quản lý vòng đời trạng thái đơn hàng.
  3. **Xử lý Thanh toán** (`payment-service`, `:8005`): Khởi tạo giao dịch `VNPAY` / `COD`, tích hợp Adapter VNPay Sandbox (HMAC-SHA512), xác thực Return URL / IPN Callback, đối soát và xác nhận thu hộ COD.
  4. **Quản lý Giao vận** (`shipping-service`, `:8004`): Tính phí vận chuyển theo khu vực và số lượng/giá trị đơn, tạo vận đơn, theo dõi hành trình giao hàng và cập nhật trạng thái vận đơn.
- **Thành phần & Chức năng hỗ trợ (Supporting Functions — không tính vào 4 chức năng cốt lõi):**
  - **API Gateway (`nginx`, `:8080` -> `:80`):** Cổng vào duy nhất phân phối Web UI, định tuyến REST API, xử lý CORS và chuyển tiếp xác thực.
  - **Auth & User Service (`auth-service`, `:8001`):** Đăng ký tài khoản, đăng nhập/đăng xuất, cấp JWT Token, quản lý hồ sơ cá nhân, sổ địa chỉ giao hàng và phân quyền `customer` / `admin`.
  - **Tìm kiếm & Hạ tầng quan sát:** Tìm kiếm/lọc sách đa tiêu chí, OpenAPI/Swagger, endpoint `/health` và `/metrics` cho **Prometheus** & **Grafana**, công khai Internet bằng **ngrok**.

**Tác nhân hệ thống:**
- **Khách vãng lai (Guest):** Chưa đăng nhập; có thể đăng ký, đăng nhập, tìm kiếm/lọc sách và xem chi tiết thông số xuất bản cùng tình trạng tồn kho.
- **Khách hàng (Customer):** Kế thừa quyền của Khách vãng lai; sau đăng nhập có thể quản lý hồ sơ & sổ địa chỉ, quản lý giỏ hàng, đặt hàng (VNPay hoặc COD), xem lịch sử đơn hàng, hủy đơn hợp lệ và theo dõi hành trình vận đơn.
- **Quản trị viên (Admin):** Người vận hành hệ thống; đăng nhập quản trị sách, NXB, thể loại, tồn kho, quản lý trạng thái đơn hàng, xác nhận thu hộ COD, đối soát giao dịch và cập nhật trạng thái vận đơn.
- **VNPay Sandbox:** Hệ thống ngoài ranh giới mạng Docker của BookStore3P; tiếp nhận điều hướng thanh toán và trả kết quả Return URL / IPN Callback có chữ ký HMAC-SHA512.

Sơ đồ Use Case nằm tại `diagrams/01_usecase_diagrams.drawio`; sơ đồ kiến trúc tại `diagrams/02_microservices_architecture.drawio`; sơ đồ ERD tại `diagrams/erd.drawio`.

---

## 2. Quy tắc nghiệp vụ và điều kiện nghiệm thu

| Mã | Quy tắc | Minh chứng cần quan sát |
|---|---|---|
| BR01 | Đăng ký mặc định gán vai trò `customer`; mật khẩu băm bằng bcrypt; đăng nhập cấp JWT (HS256) | Đăng ký thành công trả `201` (ẩn mật khẩu); sai mật khẩu trả `401`; email trùng trả `409`; endpoint quản trị từ chối `customer` với `403` |
| BR02 | Định danh người mua và quyền sở hữu luôn trích từ JWT xác thực, không tin ID từ client gửi lên | Tạo đơn, xem giỏ, xem/hủy đơn và xem vận đơn đối chiếu `user_id` từ JWT; truy cập đơn của tài khoản khác trả `403` |
| BR03 | Giá bán sách và trạng thái kinh doanh trong giỏ hàng/đơn hàng phải lấy từ `catalog-service` | Client không gửi đơn giá khi checkout; sách ngừng kinh doanh (`is_active = false`) bị từ chối thêm giỏ/đặt hàng |
| BR04 | Kiểm tra & trừ tồn kho nguyên tử trong SQL transaction; cấm âm kho khi đặt hàng đồng thời | `UPDATE` có điều kiện `stock_quantity >= qty`; đặt quá tồn kho trả `409`; hai request cùng mua sách cuối cùng chỉ một đơn thành công |
| BR05 | Đặt hàng bắt buộc có `Idempotency-Key` hợp lệ để chống tạo đơn lặp khi retry hoặc bấm nhiều lần | Cùng `(user_id, idempotency_key)` và payload trả nguyên kết quả cũ không trừ kho lần hai; khác payload trả `409` |
| BR06 | Lưu bản sao (snapshot) thông tin sách trong `order_items` và địa chỉ trong `orders` | Sửa giá sách hoặc xóa địa chỉ trong sổ địa chỉ sau khi mua không làm sai lệch đơn hàng cũ |
| BR07 | Tính phí vận chuyển nhất quán theo vùng tỉnh/thành phố, số lượng sách và ngưỡng miễn phí 300.000 VNĐ | TP.HCM/Hà Nội 18.000đ, lân cận 28.000đ, xa 35.000đ (phụ phí từ cuốn thứ 4); đơn hàng từ 300.000 VNĐ miễn phí ship `0đ` |
| BR08 | Đặt hàng `VNPAY` giữ trạng thái `PENDING_PAYMENT`, chỉ tạo vận đơn khi VNPay báo thanh toán thành công | Thành công (`00`) chuyển đơn `CONFIRMED` + tạo vận đơn; thất bại/hủy chuyển đơn `CANCELLED` + hoàn kho tự động |
| BR09 | Đặt hàng `COD` chuyển ngay `CONFIRMED`, tạo giao dịch `COD_PENDING` và tạo vận đơn `READY_TO_SHIP` | Sau checkout COD thành công có đồng thời mã đơn `order_code`, giao dịch `COD_PENDING` và mã vận đơn `tracking_code` |
| BR10 | Adapter VNPay Sandbox ký và xác thực mọi tham số bằng HMAC-SHA512; kiểm tra khớp `vnp_TxnRef` và `vnp_Amount` | Sai `vnp_SecureHash` hoặc sai số tiền bị từ chối ghi log `SIGNATURE_INVALID`; callback lặp không kích hoạt xác nhận/hoàn kho lần hai |
| BR11 | Bù trừ hoàn kho (Compensation) tự động khi bước Shipping/Payment lỗi sau trừ kho hoặc khi hủy đơn hợp lệ | Lỗi tạo payment sau khi đã trừ kho phải gọi `/internal/inventory/release`; cờ `inventory_released` bảo đảm chỉ hoàn kho đúng 1 lần |
| BR12 | Chỉ cho khách tự hủy đơn khi chưa thanh toán (`PENDING_PAYMENT` hoặc `CONFIRMED` với `COD`); đơn `VNPAY` đã `PAID` không cho tự hủy | Hủy đơn khi `COD` `CONFIRMED` hoặc `PENDING_PAYMENT` trả `200` và tăng lại tồn kho; hủy đơn `VNPAY` đã `PAID` hoặc đang `PROCESSING`/`SHIPPING`/`DELIVERED` trả `409` |
| BR13 | Vận đơn cập nhật theo chuỗi trạng thái hợp lệ; `PICKED_UP` đồng bộ `PROCESSING`; `IN_TRANSIT`/`OUT_FOR_DELIVERY` đồng bộ `SHIPPING`; `DELIVERED` chốt hoàn tất & thu hộ COD | Nhảy ngược trạng thái trả `409`; đồng bộ `SHIPPING` chấp nhận từ cả `CONFIRMED` và `PROCESSING`; `DELIVERED` chốt đơn `DELIVERED` và giao dịch COD sang `PAID` |
| BR14 | Dịch vụ nội bộ giao tiếp bằng `httpx` qua tên container với `timeout`, bảo vệ bởi `X-Internal-Token` | Gateway chặn `/internal/*` với `403`; khi service phụ thuộc ngừng chạy hoặc timeout, API trả `503`/`504` thay vì treo |
| BR15 | 5 FastAPI services mở `/health`, `/metrics`; Nginx Gateway mở `stub_status` qua `nginx-prometheus-exporter` cho Prometheus + Grafana; truy cập Internet qua `ngrok` | Toàn bộ 6 targets trên Prometheus đều đạt trạng thái `UP`; Grafana hiển thị Request Rate, p95 Latency, Error Rate; VNPay Sandbox callback được qua `ngrok` |

---

## 3. Use Case

### 3.1. Danh mục thống nhất với sơ đồ

Sơ đồ Use Case tổng quan gồm **15 use case (`UC-01` – `UC-15`)**, phân bổ đúng vào nhóm hỗ trợ và 4 nhóm nghiệp vụ cốt lõi:

| Mã | Tên use case | Dịch vụ phụ trách | Tác nhân tham gia | Quan hệ |
|---|---|---|---|---|
| UC-01 | Đăng ký tài khoản | `auth-service` (`:8001`) | Khách vãng lai | Use case hỗ trợ |
| UC-02 | Đăng nhập & Đăng xuất | `auth-service` (`:8001`) | Khách vãng lai; Quản trị viên | Use case hỗ trợ |
| UC-03 | Quản lý hồ sơ & Sổ địa chỉ | `auth-service` (`:8001`) | Khách hàng | Use case hỗ trợ |
| UC-04 | Tìm kiếm, lọc & xem chi tiết sách | `catalog-service` (`:8002`) | Khách vãng lai *(Customer kế thừa)* | Cốt lõi 1 — Catalog & Inventory |
| UC-05 | Quản lý sách, NXB, thể loại & tồn kho | `catalog-service` (`:8002`) | Quản trị viên | Cốt lõi 1 — Catalog & Inventory |
| UC-06 | Quản lý giỏ hàng | `order-service` (`:8003`) | Khách hàng | Cốt lõi 2 — Cart & Order |
| UC-07 | Đặt hàng | `order-service` (`:8003`) | Khách hàng | Cốt lõi 2; `<<include>>` UC-14; được UC-11 `<<extend>>` |
| UC-08 | Xem lịch sử & chi tiết đơn hàng | `order-service` (`:8003`) | Khách hàng | Cốt lõi 2 — Cart & Order |
| UC-09 | Hủy đơn hàng & hoàn kho tự động | `order-service` (`:8003`) | Khách hàng | Cốt lõi 2 — Cart & Order |
| UC-10 | Quản lý & cập nhật trạng thái đơn hàng | `order-service` (`:8003`) | Quản trị viên | Cốt lõi 2 — Cart & Order |
| UC-11 | Thanh toán trực tuyến VNPay | `payment-service` (`:8005`) | Khách hàng *(mở rộng UC-07)*; VNPay Sandbox | Cốt lõi 3 — `<<extend>>` tới UC-07 |
| UC-12 | Xác nhận thu hộ COD & đối soát giao dịch | `payment-service` (`:8005`) | Quản trị viên | Cốt lõi 3 — Payment |
| UC-13 | Theo dõi hành trình vận đơn | `shipping-service` (`:8004`) | Khách hàng | Cốt lõi 4 — Shipping |
| UC-14 | Tính phí vận chuyển | `shipping-service` (`:8004`) | Được UC-07 gọi bắt buộc | Cốt lõi 4 — Được UC-07 `<<include>>` |
| UC-15 | Tạo & cập nhật trạng thái vận đơn | `shipping-service` (`:8004`) | Quản trị viên | Cốt lõi 4 — Shipping |

Khách hàng (`Customer`) kế thừa vai trò từ Khách vãng lai (`Guest`). Quan hệ `<<include>>` đi từ `UC-07` đến `UC-14` vì mọi đơn hàng đều bắt buộc tính phí vận chuyển. Quan hệ `<<extend>>` đi từ `UC-11` trỏ về `UC-07` vì thanh toán trực tuyến VNPay chỉ kích hoạt khi khách chọn phương thức `VNPAY` (trường hợp `COD` hoàn tất `UC-07` không qua cổng thanh toán online).

---

### UC-01 – Đăng ký tài khoản

| Nội dung | Đặc tả |
|---|---|
| Tác nhân | Khách vãng lai (`Guest`) |
| Tiền điều kiện | Email đăng ký chưa tồn tại trong `auth_db` |
| Kích hoạt | Người dùng điền thông tin đăng ký và chọn Đăng ký |
| Hậu điều kiện thành công | Tài khoản mới được lưu với mật khẩu đã băm bcrypt và vai trò `customer` |

Luồng chính:

1. Khách vãng lai nhập họ tên, email, số điện thoại và mật khẩu.
2. Hệ thống kiểm tra định dạng dữ liệu bằng Pydantic v2, kiểm tra email chưa trùng.
3. Hệ thống băm mật khẩu và lưu bản ghi người dùng vào `auth_db` với `role = "customer"`.
4. Hệ thống trả về HTTP `201` kèm thông tin tài khoản (ẩn mật khẩu).

Luồng thay thế: email đã tồn tại trả `409`; dữ liệu sai định dạng hoặc mật khẩu yếu trả `422`; lỗi database trả `503`.

---

### UC-02 – Đăng nhập & Đăng xuất

| Nội dung | Đặc tả |
|---|---|
| Tác nhân | Khách vãng lai (`Guest`), Quản trị viên (`Admin`) |
| Tiền điều kiện | Tài khoản đã tồn tại và ở trạng thái `is_active = true` |
| Kích hoạt | Người dùng nhập email/mật khẩu và chọn Đăng nhập, hoặc chọn Đăng xuất |
| Hậu điều kiện thành công | Cấp JWT Access Token hợp lệ chứa `sub`, `email`, `role` khi đăng nhập; xóa phiên ở trình duyệt khi đăng xuất |

Luồng chính:

1. Người dùng nhập email và mật khẩu tại màn hình Đăng nhập.
2. `auth-service` đối chiếu mật khẩu với `password_hash` trong `auth_db`.
3. Hệ thống sinh JWT Access Token (HS256) và trả về cho trình duyệt cùng thông tin `role`.
4. Trình duyệt lưu token để đính kèm `Authorization: Bearer <token>`; khi Đăng xuất, gửi yêu cầu đăng xuất và xóa token khỏi bộ nhớ trình duyệt.

Luồng thay thế: sai email hoặc mật khẩu trả `401`; tài khoản bị vô hiệu hóa trả `403`; dữ liệu sai định dạng trả `422`.

---

### UC-03 – Quản lý hồ sơ & Sổ địa chỉ

| Nội dung | Đặc tả |
|---|---|
| Tác nhân | Khách hàng (`Customer`) |
| Tiền điều kiện | Đã đăng nhập với JWT hợp lệ |
| Kích hoạt | Khách hàng mở mục Tài khoản cá nhân / Sổ địa chỉ giao hàng |
| Hậu điều kiện thành công | Hồ sơ hoặc danh sách địa chỉ trong `auth_db` được cập nhật đúng tài khoản sở hữu |

Luồng chính:

1. Hệ thống xác định `user_id` từ JWT và hiển thị hồ sơ cùng sổ địa chỉ hiện có.
2. Khách hàng cập nhật họ tên, số điện thoại hoặc thêm, sửa, xóa địa chỉ nhận hàng (tên người nhận, SĐT, tỉnh/thành, quận/huyện, phường/xã, địa chỉ cụ thể, cờ mặc định).
3. Nếu địa chỉ mới đặt `is_default = true`, hệ thống bỏ đánh dấu mặc định ở các địa chỉ cũ trong cùng transaction.

Luồng thay thế: token hết hạn trả `401`; sửa/xóa địa chỉ không thuộc quyền sở hữu trả `403`; không tìm thấy địa chỉ trả `404`.

---

### UC-04 – Tìm kiếm, lọc & xem chi tiết sách

| Nội dung | Đặc tả |
|---|---|
| Tác nhân | Khách vãng lai (`Guest`) *(Customer kế thừa)* |
| Tiền điều kiện | Dữ liệu sách, thể loại và NXB đã có trong `catalog_db` |
| Kích hoạt | Người dùng truy cập trang chủ, tìm kiếm/lọc hoặc chọn một đầu sách |
| Hậu điều kiện thành công | Hiển thị đúng danh sách sách phân trang hoặc chi tiết thông số xuất bản và tồn kho |

Luồng chính:

1. Người dùng nhập từ khóa (tên sách, tác giả, ISBN) hoặc lọc theo thể loại, NXB, khoảng giá, sắp xếp và phân trang.
2. `catalog-service` truy vấn các sách đang bán (`is_active = true`) kèm giá gốc, giá bán, phần trăm giảm giá và tồn kho.
3. Khi chọn một cuốn sách, hệ thống trả về đầy đủ ảnh bìa, ISBN-13, tác giả, NXB, năm xuất bản, số trang, trọng lượng, mô tả và tình trạng tồn kho (`stock_quantity`).

Luồng thay thế: không có kết quả khớp bộ lọc trả danh sách rỗng; ID sách không tồn tại trả `404`.

---

### UC-05 – Quản lý sách, NXB, thể loại & tồn kho

| Nội dung | Đặc tả |
|---|---|
| Tác nhân | Quản trị viên (`Admin`) |
| Tiền điều kiện | Đã đăng nhập với vai trò `admin` |
| Kích hoạt | Quản trị viên thao tác trong Trang Quản trị mục Sách & Kho |
| Hậu điều kiện thành công | Đầu sách, thể loại, NXB hoặc số lượng tồn kho trong `catalog_db` được cập nhật kèm log biến động |

Luồng chính:

1. Quản trị viên thêm mới/chỉnh sửa thể loại, nhà xuất bản hoặc đầu sách.
2. Để cập nhật nhanh kho, Admin nhập số lượng tồn kho mới hoặc mức điều chỉnh cho sách.
3. `catalog-service` xác thực quyền `admin`, kiểm tra ràng buộc (`sale_price <= original_price`, `stock_quantity >= 0`, ISBN duy nhất) và ghi vào `books` cùng `inventory_logs`.
4. Admin có thể xóa mềm (`is_active = false`) các đầu sách ngừng kinh doanh.

Luồng thay thế: tài khoản `customer` gọi API quản trị trả `403`; trùng ISBN/slug trả `409`; giá bán lớn hơn giá gốc hoặc tồn kho âm trả `422`.

---

### UC-06 – Quản lý giỏ hàng

| Nội dung | Đặc tả |
|---|---|
| Tác nhân | Khách hàng (`Customer`) |
| Tiền điều kiện | Đã đăng nhập; sách đang kinh doanh và còn tồn kho |
| Kích hoạt | Khách hàng thêm sách vào giỏ, sửa số lượng hoặc xóa sách trong giỏ |
| Hậu điều kiện thành công | Giỏ hàng lưu bền vững trong `order_db` với tổng tiền tính theo giá hiện hành từ `catalog-service` |

Luồng chính:

1. Khách hàng chọn thêm sách vào giỏ hoặc thay đổi số lượng trong trang Giỏ hàng.
2. `order-service` gọi `catalog-service` xác minh sách đang hoạt động và `stock_quantity >= số lượng yêu cầu`.
3. Hệ thống lưu hoặc cập nhật `carts` và `cart_items` trong `order_db`.
4. Khi xem giỏ hàng, `order-service` lấy giá bán và tồn kho mới nhất từ `catalog-service` để hiển thị cho khách.

Luồng thay thế: số lượng vượt quá tồn kho hiện tại trả `409`; sách không tồn tại trả `404`; `catalog-service` mất kết nối trả `503`.

---

### UC-07 – Đặt hàng

| Nội dung | Đặc tả |
|---|---|
| Tác nhân | Khách hàng (`Customer`) |
| Tiền điều kiện | Đã đăng nhập; giỏ hàng có ít nhất 1 sách; cung cấp địa chỉ giao hàng và `Idempotency-Key` |
| Kích hoạt | Khách hàng xác nhận đặt hàng từ trang Thanh toán (chọn `COD` hoặc `VNPAY`) |
| Hậu điều kiện thành công | Đơn hàng và snapshot sản phẩm được lưu; tồn kho đã bị trừ; giao dịch thanh toán (và vận đơn nếu là `COD`) được khởi tạo; giỏ hàng được làm sạch |

Luồng chính:

1. Khách hàng chọn địa chỉ giao hàng, phương thức thanh toán (`COD` hoặc `VNPAY`) và nhấn Đặt hàng kèm header `Idempotency-Key`.
2. `order-service` kiểm tra `idempotency_keys`: nếu key đã hoàn tất trước đó cho cùng `user_id` và payload, trả lại kết quả đơn cũ.
3. Đọc danh sách sách từ giỏ hàng và gọi `POST /internal/inventory/reserve` sang `catalog-service` để xác thực giá bán và trừ tồn kho nguyên tử.
4. Thực hiện `UC-14` (`POST /api/v1/shipping/calculate`) sang `shipping-service` lấy phí vận chuyển chính thức.
5. Lưu `orders` và `order_items` (kèm snapshot tên, ISBN, ảnh bìa, đơn giá và địa chỉ giao hàng).
6. Gọi `payment-service` khởi tạo giao dịch thanh toán:
   - Nếu là `COD`: tạo giao dịch `COD_PENDING`, chuyển đơn sang `CONFIRMED`, gọi `shipping-service` tạo vận đơn `READY_TO_SHIP`.
   - Nếu là `VNPAY`: giữ đơn ở `PENDING_PAYMENT`, nhận `payment_url` và kích hoạt nhánh mở rộng `UC-11`.
7. Làm sạch giỏ hàng và lưu response vào `idempotency_keys`.

Luồng thay thế và ngoại lệ:
- Giỏ hàng trống trả `400`.
- Bất kỳ sách nào thiếu tồn kho trả `409` và giữ nguyên kho các sách còn lại.
- Nếu `shipping-service` hoặc `payment-service` lỗi/timeout sau bước trừ kho: tự động gọi `/internal/inventory/release` sang `catalog-service` để hoàn kho bù trừ và trả `502`/`503`.
- Trùng `Idempotency-Key` nhưng khác payload trả `409`.

---

### UC-08 – Xem lịch sử & chi tiết đơn hàng

| Nội dung | Đặc tả |
|---|---|
| Tác nhân | Khách hàng (`Customer`) |
| Tiền điều kiện | Đã đăng nhập |
| Kích hoạt | Khách hàng mở trang Đơn hàng của tôi hoặc chọn một đơn hàng cụ thể |
| Hậu điều kiện thành công | Hiển thị đúng danh sách và chi tiết đơn hàng thuộc quyền sở hữu của người dùng |

Luồng chính:

1. `order-service` lọc các đơn hàng theo `user_id` từ JWT, sắp xếp mới nhất trước và hỗ trợ lọc theo trạng thái.
2. Khi xem chi tiết, hệ thống trả về snapshot sản phẩm, địa chỉ giao hàng, tổng tiền, trạng thái đơn, trạng thái thanh toán và thông tin vận đơn (nếu đã tạo).

Luồng thay thế: truy cập đơn hàng của tài khoản khác trả `403`; đơn hàng không tồn tại trả `404`.

---

### UC-09 – Hủy đơn hàng & hoàn kho tự động

| Nội dung | Đặc tả |
|---|---|
| Tác nhân | Khách hàng (`Customer`) |
| Tiền điều kiện | Đơn thuộc sở hữu của khách hàng và chưa thanh toán (`PENDING_PAYMENT`, hoặc `CONFIRMED` với `payment_method = "COD"`) |
| Kích hoạt | Khách hàng chọn Hủy đơn hàng và nhập lý do hủy |
| Hậu điều kiện thành công | Đơn chuyển `CANCELLED`; toàn bộ tồn kho trong đơn được cộng trả về `catalog_db` đúng 1 lần; vận đơn và giao dịch chờ được hủy |

Luồng chính:

1. `order-service` xác minh quyền sở hữu đơn hàng và kiểm tra trạng thái hợp lệ chưa thanh toán (`PENDING_PAYMENT`, hoặc `CONFIRMED` với phương thức `COD`).
2. Nếu cờ `inventory_released == false`, gọi `POST /internal/inventory/release` sang `catalog-service` cộng lại tồn kho và ghi `inventory_logs`.
3. Cập nhật đơn thành `CANCELLED`, `inventory_released = true`, lưu `cancel_reason`.
4. Gọi nội bộ hủy vận đơn đang `READY_TO_SHIP` bên `shipping-service` và hủy giao dịch chờ bên `payment-service`.

Luồng thay thế: đơn `VNPAY` đã thanh toán (`PAID`) không cho tự hủy (giới hạn mô phỏng không gọi API hoàn tiền thật sang cổng VNPay) và trả `409`; đơn đã `PROCESSING`, `SHIPPING`, `DELIVERED` hoặc `CANCELLED` trả `409`; `catalog-service` tạm thời gián đoạn trả `503` (không đánh dấu `inventory_released = true` để tránh thất thoát tồn kho).

---

### UC-10 – Quản lý & cập nhật trạng thái đơn hàng

| Nội dung | Đặc tả |
|---|---|
| Tác nhân | Quản trị viên (`Admin`) |
| Tiền điều kiện | Đã đăng nhập với vai trò `admin` |
| Kích hoạt | Admin xem danh sách đơn hàng toàn hệ thống hoặc chuyển trạng thái xử lý đơn |
| Hậu điều kiện thành công | Trạng thái đơn chuyển hợp lệ theo State Machine; nếu Admin hủy đơn chưa thanh toán thì hoàn kho tự động |

Luồng chính:

1. Admin lọc danh sách đơn toàn hệ thống theo trạng thái hoặc tìm theo `order_code`.
2. Admin cập nhật trạng thái xử lý đơn hợp lệ (ví dụ từ `CONFIRMED` sang `PROCESSING` khi đóng gói xong, hoặc chuyển `CANCELLED` đối với đơn chưa thanh toán kèm lý do).
3. Nếu chuyển sang `CANCELLED`, hệ thống kích hoạt hoàn kho trước rồi mới chốt `CANCELLED` và hủy vận đơn/giao dịch chờ tương tự `UC-09`.

Luồng thay thế: hủy đơn `VNPAY` đã `PAID` hoặc chuyển bước trạng thái sai quy trình (ví dụ đơn `PENDING_PAYMENT` chưa thanh toán sang `PROCESSING`, hoặc từ `CANCELLED` quay lại `CONFIRMED`) trả `409`.

---

### UC-11 – Thanh toán trực tuyến VNPay

| Nội dung | Đặc tả |
|---|---|
| Tác nhân | Khách hàng (`Customer` — mở rộng từ `UC-07`), Hệ thống ngoài **VNPay Sandbox** |
| Tiền điều kiện | Đơn hàng chọn `VNPAY`; cấu hình tham số VNPay Sandbox và URL callback hợp lệ |
| Kích hoạt | Mở rộng từ `UC-07` khi khách chọn thanh toán qua VNPay |
| Hậu điều kiện thành công | Giao dịch chốt `PAID`; đơn hàng chuyển `CONFIRMED` và tự động tạo vận đơn; nếu lỗi/hủy thì giao dịch `FAILED` và đơn tự hủy + hoàn kho |

Luồng chính:

1. Adapter VNPay trong `payment-service` ký các tham số giao dịch bằng **HMAC-SHA512** để tạo `payment_url`.
2. Trình duyệt chuyển hướng khách hàng sang cổng VNPay Sandbox để nhập thẻ test và OTP.
3. VNPay trả kết quả về `Return URL` (trình duyệt) và `IPN Callback` (server-to-server).
4. `payment-service` xác thực `vnp_SecureHash`, đối chiếu `vnp_TxnRef` và `vnp_Amount`, ghi nhật ký `payment_logs`.
5. Nếu giao dịch thành công (`vnp_ResponseCode == "00"` và `vnp_TransactionStatus == "00"`): cập nhật `PAID`, đồng bộ sang `order-service` để chuyển đơn sang `CONFIRMED` và kích hoạt tạo vận đơn bên `shipping-service`.

Luồng thay thế:
- Chữ ký `vnp_SecureHash` sai hoặc sai số tiền: từ chối xử lý, ghi log `SIGNATURE_INVALID`.
- Khách hủy thanh toán hoặc giao dịch thất bại: chốt `FAILED`, đồng bộ `order-service` chuyển đơn `CANCELLED` và hoàn kho tự động sang `catalog-service`.
- Return URL hoặc IPN gọi lặp lại khi giao dịch đã chốt: trả nguyên trạng thái đã xử lý, không thực hiện xác nhận/hoàn kho kép.

---

### UC-12 – Xác nhận thu hộ COD & đối soát giao dịch

| Nội dung | Đặc tả |
|---|---|
| Tác nhân | Quản trị viên (`Admin`) |
| Tiền điều kiện | Đã đăng nhập với vai trò `admin`; giao dịch tồn tại trong `payment_db` |
| Kích hoạt | Admin mở trang Đối soát giao dịch hoặc xác nhận đã thu tiền đơn COD |
| Hậu điều kiện thành công | Danh sách giao dịch được tra cứu đầy đủ; đơn COD xác nhận thu tiền chuyển trạng thái `PAID` |

Luồng chính:

1. Admin xem và lọc toàn bộ giao dịch theo phương thức (`VNPAY`, `COD`), trạng thái hoặc mã đơn hàng.
2. Với các đơn hàng `COD` đã giao thành công nhưng chưa đối soát, Admin thực hiện Xác nhận thu hộ COD (`COD_PENDING` -> `PAID`).
3. `payment-service` lưu `paid_at`, ghi log `COD_CONFIRM` và đồng bộ `payment_status = PAID` sang `order-service`.

Luồng thay thế: xác nhận thu hộ cho giao dịch không phải `COD` hoặc đã ở `PAID`/`CANCELLED`/`FAILED` trả `409`.

---

### UC-13 – Theo dõi hành trình vận đơn

| Nội dung | Đặc tả |
|---|---|
| Tác nhân | Khách hàng (`Customer`) |
| Tiền điều kiện | Đã đăng nhập; đơn hàng đã được tạo vận đơn |
| Kích hoạt | Khách hàng xem chi tiết vận đơn từ đơn hàng hoặc tra cứu theo mã vận đơn |
| Hậu điều kiện thành công | Hiển thị mã vận đơn, đơn vị vận chuyển, ngày giao dự kiến và timeline các chặng giao hàng |

Luồng chính:

1. Khách hàng gửi yêu cầu tra cứu theo `order_id` hoặc `tracking_code`.
2. `shipping-service` kiểm tra quyền sở hữu (khi tra cứu theo `order_id` gắn tài khoản) và trả về thông tin vận đơn kèm danh sách `tracking_events` theo thời gian.

Luồng thay thế: đơn hàng chưa tạo vận đơn trả `404`; xem vận đơn theo `order_id` của người khác trả `403`.

---

### UC-14 – Tính phí vận chuyển

| Nội dung | Đặc tả |
|---|---|
| Tác nhân | Được gọi bắt buộc (`<<include>>`) từ `UC-07: Đặt hàng` *(và ước tính trên màn Checkout)* |
| Tiền điều kiện | Có tỉnh/thành phố giao hàng, số lượng sách >= 1 và tạm tính tiền hàng >= 0 |
| Kích hoạt | Giao diện Checkout thay đổi địa chỉ/số lượng hoặc `order-service` gọi khi tạo đơn |
| Hậu điều kiện thành công | Trả về vùng cước, phí vận chuyển chính thức, trạng thái miễn phí ship và số ngày dự kiến |

Luồng chính:

1. `shipping-service` nhận `province`, `item_count`, `subtotal`.
2. Xác định khu vực (`ZONE_1_INNER`: TP.HCM/Hà Nội; `ZONE_2_NEAR`: tỉnh lân cận; `ZONE_3_FAR`: miền Trung/Tây Nguyên/vùng xa).
3. Nếu `subtotal >= 300.000 VNĐ`, phí ship bằng `0`; ngược lại tính cước cơ bản theo vùng cộng phụ phí đóng gói từ cuốn thứ 4.

Luồng thay thế: thiếu tên tỉnh/thành hoặc số lượng <= 0 trả `422`.

---

### UC-15 – Tạo & cập nhật trạng thái vận đơn

| Nội dung | Đặc tả |
|---|---|
| Tác nhân | Quản trị viên (`Admin`) |
| Tiền điều kiện | Đã đăng nhập với vai trò `admin`; đơn hàng đã đủ điều kiện giao vận |
| Kích hoạt | Vận đơn được tạo tự động khi đơn sẵn sàng giao, và Admin cập nhật các chặng vận chuyển |
| Hậu điều kiện thành công | Trạng thái vận đơn và mốc `tracking_events` được cập nhật; trạng thái đơn hàng và thu hộ COD được đồng bộ khi giao xong |

Luồng chính:

1. Admin xem danh sách vận đơn trên Trang quản trị và lọc theo trạng thái.
2. Chọn vận đơn và cập nhật bước tiến trình tiếp theo (`READY_TO_SHIP` -> `PICKED_UP` -> `IN_TRANSIT` -> `OUT_FOR_DELIVERY` -> `DELIVERED` hoặc `RETURNED`) kèm địa điểm và mô tả.
3. `shipping-service` kiểm tra bước chuyển trạng thái hợp lệ và lưu mốc sự kiện mới.
4. Khi chuyển sang `PICKED_UP`, đồng bộ `order-service` sang `PROCESSING` (nếu đơn đang `CONFIRMED`); khi chuyển sang `IN_TRANSIT` hoặc `OUT_FOR_DELIVERY`, đồng bộ `order-service` sang `SHIPPING` (chấp nhận chuyển từ cả `CONFIRMED` và `PROCESSING`); khi chuyển sang `DELIVERED`, đồng bộ `order-service` sang `DELIVERED` và tự động chốt `PAID` nếu đơn là `COD`; khi `RETURNED`, thông báo `order-service` hủy và hoàn kho.

Luồng thay thế: cập nhật nhảy cóc/đảo ngược trạng thái từ `DELIVERED` hoặc `CANCELLED` trả `409`.

---

## 4. Dữ liệu

| Database và entity | Dữ liệu chính | Khóa và quan hệ |
|---|---|---|
| `auth_db.users` | `full_name`, `email`, `phone`, `password_hash`, `role`, `is_active` | UUID PK; `email` unique; `role` (`customer`, `admin`) |
| `auth_db.addresses` | `recipient_name`, `recipient_phone`, `province`, `district`, `ward`, `street_address`, `is_default` | FK vật lý `user_id -> users.id` ON DELETE CASCADE |
| `catalog_db.categories` | `name`, `slug`, `description` | UUID PK; `name`, `slug` unique |
| `catalog_db.publishers` | `name`, `slug`, `country` | UUID PK; `name`, `slug` unique |
| `catalog_db.books` | `isbn`, `title`, `slug`, `author`, `publish_year`, `pages`, `weight_grams`, `original_price`, `sale_price`, `stock_quantity`, `cover_url`, `is_featured`, `is_active` | UUID PK; `isbn`, `slug` unique; FK `category_id`, `publisher_id`; `sale_price <= original_price`, `stock_quantity >= 0` |
| `catalog_db.inventory_logs` | `reference_code`, `change_amount`, `action_type`, `stock_before`, `stock_after` | FK vật lý `book_id -> books.id` |
| `order_db.carts` | `user_id`, `created_at`, `updated_at` | UUID PK; `user_id` unique (`REF -> auth_db.users.id`) |
| `order_db.cart_items` | `book_id`, `quantity` | FK vật lý `cart_id -> carts.id` ON DELETE CASCADE; `REF book_id -> catalog_db.books.id`; `UNIQUE(cart_id, book_id)` |
| `order_db.orders` | `order_code`, `user_id`, `status`, `payment_method`, `payment_status`, `subtotal`, `shipping_fee`, `total_amount`, `recipient_*`, `cancel_reason`, `inventory_released` | UUID PK; `order_code` unique; `REF user_id -> auth_db.users.id` |
| `order_db.order_items` | `book_id`, `book_title_snapshot`, `book_isbn_snapshot`, `book_cover_snapshot`, `unit_price`, `quantity`, `line_total` | FK vật lý `order_id -> orders.id` ON DELETE CASCADE; `REF book_id -> catalog_db.books.id` |
| `order_db.idempotency_keys` | `user_id`, `idempotency_key`, `request_hash`, `status`, `order_id`, `response_status`, `response_body`, `expires_at` | UUID PK; `UNIQUE(user_id, idempotency_key)` |
| `shipping_db.shipments` | `tracking_code`, `order_id`, `order_code`, `user_id`, `carrier_name`, `recipient_*`, `province`, `full_address`, `zone`, `shipping_fee`, `status`, `estimated_delivery_date`, `delivered_at` | UUID PK; `tracking_code`, `order_id` unique; `REF order_id -> order_db.orders.id`, `REF user_id -> auth_db.users.id` |
| `shipping_db.tracking_events` | `status`, `location`, `description`, `created_by`, `created_at` | FK vật lý `shipment_id -> shipments.id` ON DELETE CASCADE |
| `payment_db.payments` | `txn_ref`, `order_id`, `order_code`, `user_id`, `method`, `amount`, `status`, `idempotency_key`, `vnp_transaction_no`, `vnp_bank_code`, `vnp_response_code`, `payment_url`, `paid_at` | UUID PK; `txn_ref`, `idempotency_key` unique; `REF order_id -> order_db.orders.id`, `REF user_id -> auth_db.users.id` |
| `payment_db.payment_logs` | `event_type`, `raw_payload`, `is_valid_signature`, `created_at` | FK vật lý `payment_id -> payments.id` ON DELETE CASCADE |

Sơ đồ ERD chi tiết nằm tại `diagrams/erd.drawio`. Khóa ngoại vật lý (`FK`) chỉ tồn tại bên trong từng database độc lập; mọi liên kết xuyên service (`REF`) là tham chiếu logic theo UUID và được kiểm chứng qua REST API. Giá tiền lưu bằng số nguyên VNĐ (`INTEGER`), thời gian lưu chuẩn UTC (`TIMESTAMPTZ`).

---

## 5. Phạm vi nghiệm thu và đối chiếu tiêu chí cuối kỳ

Hệ thống nghiệm thu toàn bộ các thành phần đáp ứng mục tiêu **9.5 – 10.0/10**:
- Tài liệu thiết kế chuẩn (`ANALYSIS.md`, `DESIGN_DECISIONS.md`, `REST_API_Design.md`) cùng 3 bộ sơ đồ draw.io (Use Case, Microservices Architecture, ERD).
- 5 FastAPI Microservices độc lập + Nginx API Gateway + 5 Database PostgreSQL riêng biệt + Web UI đầy đủ chức năng Customer & Admin với dữ liệu sách Việt Nam thực tế.
- Tích hợp **VNPay Sandbox** thật qua **ngrok**, giám sát bằng **Prometheus + Grafana** và bộ kiểm thử tự động E2E (`pytest` + `httpx`) bao phủ luồng chuẩn, validation, RBAC, tranh chấp tồn kho, retry Idempotency và mất kết nối service phụ thuộc.
