# Thiết kế REST API v1 — BookStore3P

Gateway mặc định `http://localhost:8080` (hoặc domain HTTPS do `ngrok` cấp phát); đổi `GATEWAY_PORT` thì dùng cổng tương ứng. Tiền tệ tính bằng VNĐ nguyên (`integer`); thời gian chuẩn ISO 8601 có múi giờ UTC. Tài liệu OpenAPI JSON được từng service FastAPI tự động sinh tại `/openapi/auth.json`, `/openapi/catalog.json`, `/openapi/order.json`, `/openapi/shipping.json`, `/openapi/payment.json` (tương ứng trang Swagger `/docs/auth`, `/docs/catalog`, `/docs/order`, `/docs/shipping`, `/docs/payment` qua API Gateway).

---

## 1. Authentication và quy tắc chung

- Các API yêu cầu đăng nhập dùng header `Authorization: Bearer <access_token>`. JWT chứa `sub` (`user_id`), `email`, `role` (`customer` hoặc `admin`), `exp`.
- Mọi thao tác thuộc sở hữu cá nhân (hồ sơ, địa chỉ, giỏ hàng, đặt hàng, xem/hủy đơn, theo dõi vận đơn theo đơn hàng) lấy `user_id` từ JWT và kiểm tra quyền sở hữu. API quản trị yêu cầu `role == "admin"`, nếu sai trả `403`.
- Các API nội bộ (`/internal/*`) bắt buộc header `X-Internal-Token`; Nginx API Gateway chặn toàn bộ đường dẫn `/internal/*` từ bên ngoài với HTTP `403`.
- Endpoint `POST /api/v1/orders` bắt buộc header `Idempotency-Key` độ dài 8–128 ký tự. Giữ nguyên key khi cần thử lại một yêu cầu chưa rõ kết quả; đổi nội dung đặt hàng với cùng key trả `409`.
- Client **không gửi** `unit_price`, `subtotal`, `shipping_fee`, `total_amount` hay `user_id` khi đặt hàng; backend tự lấy giá sách xác thực từ `catalog-service` và phí vận chuyển từ `shipping-service`.
- Request sai kiểu dữ liệu, thiếu trường bắt buộc hoặc vi phạm ràng buộc Pydantic v2 trả `422`. Format lỗi chuẩn thống nhất:
  `{"error": {"code": "...", "message": "...", "details": {...}}}` (kèm `detail` tương thích chuẩn OpenAPI nếu validation tự động).

---

## 2. Danh mục operation

### BookStore3P Auth & User Service (`:8001`)

| Method và URI | Input | Response thành công | Lỗi |
|---|---|---|---|
| GET `/health` |  | 200 HealthView | 503 |
| GET `/metrics` |  | 200 Prometheus text | — |
| POST `/api/v1/auth/register` | body: RegisterBody | 201 UserView | 409, 422, 503 |
| POST `/api/v1/auth/login` | body: LoginBody | 200 LoginView | 401, 403, 422, 503 |
| POST `/api/v1/auth/logout` | auth: BearerJWT | 200 MessageView | 401 |
| GET `/api/v1/users/me` | auth: BearerJWT | 200 UserView | 401, 404, 503 |
| PUT `/api/v1/users/me` | body: UpdateProfileBody; auth: BearerJWT | 200 UserView | 401, 422, 503 |
| GET `/api/v1/users/me/addresses` | auth: BearerJWT | 200 list[AddressView] | 401, 503 |
| POST `/api/v1/users/me/addresses` | body: AddressBody; auth: BearerJWT | 201 AddressView | 401, 422, 503 |
| PUT `/api/v1/users/me/addresses/{address_id}` | path address_id: uuid; body: AddressBody; auth: BearerJWT | 200 AddressView | 401, 403, 404, 422, 503 |
| DELETE `/api/v1/users/me/addresses/{address_id}` | path address_id: uuid; auth: BearerJWT | 200 MessageView | 401, 403, 404, 503 |

### BookStore3P Catalog & Inventory Service (`:8002`)

| Method và URI | Input | Response thành công | Lỗi |
|---|---|---|---|
| GET `/health` |  | 200 HealthView | 503 |
| GET `/metrics` |  | 200 Prometheus text | — |
| GET `/api/v1/categories` |  | 200 list[CategoryView] | 503 |
| POST `/api/v1/categories` | body: CategoryBody; auth: BearerJWT (Admin) | 201 CategoryView | 401, 403, 409, 422, 503 |
| GET `/api/v1/publishers` |  | 200 list[PublisherView] | 503 |
| POST `/api/v1/publishers` | body: PublisherBody; auth: BearerJWT (Admin) | 201 PublisherView | 401, 403, 409, 422, 503 |
| GET `/api/v1/books` | query q, category_id, publisher_id, min_price, max_price, featured, sort, page, page_size | 200 BookListView | 422, 503 |
| GET `/api/v1/books/{book_id}` | path book_id: uuid | 200 BookView | 404, 422, 503 |
| POST `/api/v1/books` | body: BookCreateBody; auth: BearerJWT (Admin) | 201 BookView | 401, 403, 409, 422, 503 |
| PUT `/api/v1/books/{book_id}` | path book_id: uuid; body: BookUpdateBody; auth: BearerJWT (Admin) | 200 BookView | 401, 403, 404, 409, 422, 503 |
| PATCH `/api/v1/books/{book_id}/inventory` | path book_id: uuid; body: InventoryAdjustBody; auth: BearerJWT (Admin) | 200 BookView | 401, 403, 404, 422, 503 |
| DELETE `/api/v1/books/{book_id}` | path book_id: uuid; auth: BearerJWT (Admin) | 200 MessageView | 401, 403, 404, 503 |
| POST `/internal/books/batch` | body: BookBatchBody; auth: InternalToken | 200 list[BookSnapshotView] | 403, 422, 503 |
| POST `/internal/inventory/reserve` | body: InventoryOrderBody; auth: InternalToken | 200 InventoryReserveView | 403, 404, 409, 422, 503 |
| POST `/internal/inventory/release` | body: InventoryOrderBody; auth: InternalToken | 200 MessageView | 403, 404, 422, 503 |

### BookStore3P Cart & Order Service (`:8003`)

| Method và URI | Input | Response thành công | Lỗi |
|---|---|---|---|
| GET `/health` |  | 200 HealthView | 503 |
| GET `/metrics` |  | 200 Prometheus text | — |
| GET `/api/v1/cart` | auth: BearerJWT | 200 CartView | 401, 503 |
| POST `/api/v1/cart/items` | body: CartAddItemBody; auth: BearerJWT | 200 CartView | 401, 404, 409, 422, 503 |
| PUT `/api/v1/cart/items/{book_id}` | path book_id: uuid; body: CartUpdateItemBody; auth: BearerJWT | 200 CartView | 401, 404, 409, 422, 503 |
| DELETE `/api/v1/cart/items/{book_id}` | path book_id: uuid; auth: BearerJWT | 200 CartView | 401, 404, 503 |
| DELETE `/api/v1/cart` | auth: BearerJWT | 200 MessageView | 401, 503 |
| POST `/api/v1/orders` | header Idempotency-Key (8–128 ký tự); body: OrderCreateBody; auth: BearerJWT | 201 OrderCreateView; 200 OrderCreateView (replay) | 400, 401, 409, 422, 502, 503, 504 |
| GET `/api/v1/orders` | query status (tùy chọn), page, page_size; auth: BearerJWT | 200 OrderListView | 401, 422, 503 |
| GET `/api/v1/orders/{order_id}` | path order_id: uuid; auth: BearerJWT | 200 OrderDetailView | 401, 403, 404, 503 |
| POST `/api/v1/orders/{order_id}/cancel` | path order_id: uuid; body: CancelOrderBody; auth: BearerJWT | 200 OrderDetailView | 401, 403, 404, 409, 503 |
| GET `/api/v1/orders/admin/all` | query status, q, page, page_size; auth: BearerJWT (Admin) | 200 OrderListView | 401, 403, 422, 503 |
| PATCH `/api/v1/orders/admin/{order_id}/status` | path order_id: uuid; body: OrderStatusBody; auth: BearerJWT (Admin) | 200 OrderDetailView | 401, 403, 404, 409, 422, 503 |
| POST `/internal/orders/{order_id}/payment-result` | path order_id: uuid; body: InternalPaymentResultBody; auth: InternalToken | 200 MessageView | 403, 404, 422, 503 |
| POST `/internal/orders/{order_id}/delivery-result` | path order_id: uuid; body: InternalDeliveryResultBody; auth: InternalToken | 200 MessageView | 403, 404, 422, 503 |

### BookStore3P Shipping Service (`:8004`)

| Method và URI | Input | Response thành công | Lỗi |
|---|---|---|---|
| GET `/health` |  | 200 HealthView | 503 |
| GET `/metrics` |  | 200 Prometheus text | — |
| POST `/api/v1/shipping/calculate` | body: ShippingCalculateBody | 200 ShippingCalculateView | 422 |
| GET `/api/v1/shipments/order/{order_id}` | path order_id: uuid; auth: BearerJWT | 200 ShipmentView | 401, 403, 404, 503 |
| GET `/api/v1/shipments/track/{tracking_code}` | path tracking_code: string | 200 ShipmentView | 404, 503 |
| GET `/api/v1/shipments/admin/all` | query status, q, page, page_size; auth: BearerJWT (Admin) | 200 ShipmentListView | 401, 403, 422, 503 |
| PATCH `/api/v1/shipments/admin/{shipment_id}/status` | path shipment_id: uuid; body: ShipmentStatusBody; auth: BearerJWT (Admin) | 200 ShipmentView | 401, 403, 404, 409, 422, 503 |
| POST `/internal/shipments` | body: InternalShipmentCreateBody; auth: InternalToken | 201 ShipmentView | 403, 409, 422, 503 |
| POST `/internal/shipments/order/{order_id}/cancel` | path order_id: uuid; auth: InternalToken | 200 MessageView | 403, 404, 503 |

### BookStore3P Payment Service (`:8005`)

| Method và URI | Input | Response thành công | Lỗi |
|---|---|---|---|
| GET `/health` |  | 200 HealthView | 503 |
| GET `/metrics` |  | 200 Prometheus text | — |
| GET `/api/v1/payments/vnpay/return` | query tham số `vnp_*` từ VNPay Sandbox | 200 VNPayReturnView (hoặc Redirect UI) | 400, 404, 503 |
| GET `/api/v1/payments/vnpay/ipn` | query tham số `vnp_*` từ server VNPay | 200 VNPayIPNResponse (`RspCode`, `Message`) | — |
| GET `/api/v1/payments/order/{order_id}` | path order_id: uuid; auth: BearerJWT | 200 PaymentView | 401, 403, 404, 503 |
| GET `/api/v1/payments/admin/all` | query method, status, q, page, page_size; auth: BearerJWT (Admin) | 200 PaymentListView | 401, 403, 422, 503 |
| POST `/api/v1/payments/admin/{payment_id}/confirm-cod` | path payment_id: uuid; auth: BearerJWT (Admin) | 200 PaymentView | 401, 403, 404, 409, 503 |
| POST `/internal/payments` | body: InternalPaymentCreateBody; auth: InternalToken | 201 InternalPaymentCreateView | 403, 409, 422, 503 |
| POST `/internal/payments/order/{order_id}/cod-paid` | path order_id: uuid; auth: InternalToken | 200 MessageView | 403, 404, 503 |
| POST `/internal/payments/order/{order_id}/cancel` | path order_id: uuid; auth: InternalToken | 200 MessageView | 403, 404, 503 |

---

## 3. Luồng gọi API tiêu chuẩn

1. **Đăng ký / Đăng nhập:** `POST /api/v1/auth/register` -> `POST /api/v1/auth/login` để lấy `access_token`.
2. **Duyệt & tìm sách:** `GET /api/v1/categories`, `GET /api/v1/publishers`, `GET /api/v1/books?q=...&category_id=...` -> `GET /api/v1/books/{book_id}`.
3. **Quản lý giỏ & địa chỉ:** `POST /api/v1/cart/items` (`book_id`, `quantity`), `GET /api/v1/users/me/addresses`, `POST /api/v1/shipping/calculate` để xem trước phí vận chuyển.
4. **Đặt hàng (Checkout):** `POST /api/v1/orders` với header `Authorization: Bearer ...` và `Idempotency-Key: <uuid-v4>`:
   - Với `payment_method = "VNPAY"`: nhận `201` chứa `payment_url`; chuyển hướng trình duyệt sang VNPay Sandbox -> VNPay trả về `/api/v1/payments/vnpay/return` và `/api/v1/payments/vnpay/ipn` -> giao dịch `PAID`, đơn chuyển `CONFIRMED` và tự động sinh vận đơn.
   - Với `payment_method = "COD"`: nhận `201` với đơn ở trạng thái `CONFIRMED` kèm `tracking_code` ngay lập tức.
5. **Theo dõi / Hủy đơn:** `GET /api/v1/orders/{order_id}`, `GET /api/v1/shipments/order/{order_id}`, hoặc `POST /api/v1/orders/{order_id}/cancel` (khi đơn ở `PENDING_PAYMENT` / `CONFIRMED`) để hủy và hoàn kho.
6. **Quản trị Admin:** Đăng nhập tài khoản `admin` -> quản lý sách/kho (`POST/PUT/PATCH /api/v1/books*`), cập nhật trạng thái đơn (`PATCH /api/v1/orders/admin/{id}/status`), cập nhật vận đơn (`PATCH /api/v1/shipments/admin/{id}/status`), đối soát thanh toán (`POST /api/v1/payments/admin/{id}/confirm-cod`).

---

## 4. Trạng thái và lỗi nghiệp vụ

| Điều kiện | Kết quả HTTP |
|---|---|
| Giỏ hàng trống hoặc dữ liệu logic đầu vào sai ở tầng nghiệp vụ | `400` |
| Thiếu, sai hoặc hết hạn JWT Token | `401` |
| Không đủ quyền `admin`, truy cập tài nguyên người khác (IDOR) hoặc sai `X-Internal-Token` | `403` |
| Không tìm thấy sách, địa chỉ, đơn hàng, vận đơn hoặc giao dịch | `404` |
| Trùng email/ISBN, hết tồn kho, trùng `Idempotency-Key` khác payload, hoặc chuyển trạng thái đơn/vận đơn không hợp lệ | `409` |
| Lỗi validation Pydantic v2 (sai kiểu dữ liệu, thiếu trường, số âm, UUID sai) | `422` |
| Lỗi phản hồi bất hợp lệ từ service bên thứ ba / upstream | `502` |
| Database hoặc microservice phụ thuộc mất kết nối | `503` |
| Service phụ thuộc vượt quá thời gian chờ (`httpx` timeout) | `504` |

Vòng đời trạng thái chuẩn:
- **Order:** `PENDING_PAYMENT` -> `CONFIRMED` -> `PROCESSING` -> `SHIPPING` -> `DELIVERED` (nhánh hủy/hoàn: `CANCELLED`).
- **Payment:** `PENDING` / `COD_PENDING` -> `PAID` (nhánh lỗi/hủy: `FAILED` / `CANCELLED`).
- **Shipment:** `READY_TO_SHIP` -> `PICKED_UP` -> `IN_TRANSIT` -> `OUT_FOR_DELIVERY` -> `DELIVERED` (nhánh hoàn/hủy: `RETURNED` / `CANCELLED`).

---

## 5. Model Request và Response (Pydantic v2 Schemas)

### 5.1. Nhóm Dùng chung & Auth (`auth-service`)

#### HealthView
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| status | string (`"ok"`) | Có |
| service | string | Có |
| database | string (`"connected"` / `"error"`) | Có |

#### MessageView
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| message | string | Có |

#### RegisterBody
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| full_name | string; độ dài 2–120 | Có |
| email | EmailStr; tối đa 150 | Có |
| phone | string; 9–20 ký tự | Có |
| password | string; tối thiểu 6 ký tự | Có |

#### LoginBody
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| email | EmailStr | Có |
| password | string; tối thiểu 1 ký tự | Có |

#### UserView
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| id | uuid | Có |
| full_name | string | Có |
| email | string | Có |
| phone | string hoặc null | Có |
| role | string (`"customer"` hoặc `"admin"`) | Có |
| is_active | boolean | Có |
| created_at | datetime (UTC) | Có |

#### LoginView
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| access_token | string | Có |
| token_type | string (`"bearer"`) | Có |
| expires_in | integer (giây) | Có |
| user | UserView | Có |

#### AddressBody & AddressView
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| id | uuid *(chỉ có ở AddressView)* | Có |
| recipient_name | string; 2–120 ký tự | Có |
| recipient_phone | string; 9–20 ký tự | Có |
| province | string; 2–100 ký tự | Có |
| district | string; 2–100 ký tự | Có |
| ward | string; 2–100 ký tự | Có |
| street_address | string; 3–255 ký tự | Có |
| is_default | boolean (mặc định `false`) | Có |

---

### 5.2. Nhóm Catalog & Inventory (`catalog-service`)

#### CategoryBody / CategoryView & PublisherBody / PublisherView
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| id | uuid *(ở View)* | Có |
| name | string; 2–150 ký tự | Có |
| slug | string *(ở View)* | Có |
| description / country | string hoặc null | Không |

#### BookCreateBody & BookView
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| id | uuid *(ở View)* | Có |
| isbn | string; 10–20 ký tự | Có |
| title | string; 2–255 ký tự | Có |
| slug | string *(ở View)* | Có |
| author | string; 2–150 ký tự | Có |
| category_id | uuid | Có |
| publisher_id | uuid | Có |
| publish_year | integer; 1900–2100 | Có |
| pages | integer; >= 1 | Có |
| weight_grams | integer; >= 1 | Có |
| original_price | integer; >= 0 (VNĐ) | Có |
| sale_price | integer; >= 0 và <= `original_price` | Có |
| stock_quantity | integer; >= 0 | Có |
| cover_url | string; tối đa 500 ký tự | Có |
| description | string hoặc null | Không |
| is_featured | boolean (mặc định `false`) | Không |
| is_active | boolean *(ở View)* | Có |
| discount_percent | integer *(tính ở View)* | Có |

#### InventoryAdjustBody
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| stock_quantity | integer; >= 0 *(đặt trực tiếp hoặc dùng delta)* | Không |
| delta | integer *(cộng/trừ số lượng)* | Không |
| reason | string hoặc null | Không |

#### InventoryOrderBody
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| order_code | string | Có |
| items | list[InventoryItemReq (`book_id`: uuid, `quantity`: int >= 1)] | Có |

---

### 5.3. Nhóm Cart & Order (`order-service`)

#### CartAddItemBody & CartUpdateItemBody
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| book_id | uuid *(trong body với POST, path với PUT)* | Có |
| quantity | integer; >= 1 | Có |

#### CartItemView & CartView
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| items | list[CartItemView (`book_id`, `title`, `cover_url`, `unit_price`, `stock_quantity`, `quantity`, `line_total`)] | Có |
| total_items | integer | Có |
| subtotal | integer (VNĐ) | Có |

#### ShippingAddressInput
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| recipient_name | string; 2–120 ký tự | Có |
| recipient_phone | string; 9–20 ký tự | Có |
| province | string; 2–100 ký tự | Có |
| district | string; 2–100 ký tự | Có |
| ward | string; 2–100 ký tự | Có |
| street_address | string; 3–255 ký tự | Có |

#### OrderCreateBody
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| shipping_address | ShippingAddressInput | Có |
| payment_method | string (`"VNPAY"` hoặc `"COD"`) | Có |

#### OrderDetailView & OrderCreateView
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| id | uuid | Có |
| order_code | string | Có |
| user_id | uuid | Có |
| status | string | Có |
| payment_method | string | Có |
| payment_status | string | Có |
| subtotal | integer | Có |
| shipping_fee | integer | Có |
| total_amount | integer | Có |
| shipping_address | ShippingAddressInput | Có |
| items | list[OrderItemView (`book_id`, `book_title_snapshot`, `book_isbn_snapshot`, `book_cover_snapshot`, `unit_price`, `quantity`, `line_total`)] | Có |
| payment_url | string hoặc null *(trả về khi tạo đơn VNPAY)* | Không |
| tracking_code | string hoặc null *(trả về khi đã có vận đơn)* | Không |
| cancel_reason | string hoặc null | Không |
| created_at | datetime (UTC) | Có |

---

### 5.4. Nhóm Shipping & Payment (`shipping-service`, `payment-service`)

#### ShippingCalculateBody & ShippingCalculateView
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| province | string | Có |
| item_count | integer; >= 1 | Có |
| subtotal | integer; >= 0 | Có |
| zone | string *(ở View)* | Có |
| shipping_fee | integer *(ở View)* | Có |
| is_free_shipping | boolean *(ở View)* | Có |
| estimated_days | string *(ở View, ví dụ `"1 - 2 ngày"`)* | Có |

#### ShipmentStatusBody & ShipmentView
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| id | uuid *(ở View)* | Có |
| tracking_code | string *(ở View)* | Có |
| order_id | uuid *(ở View)* | Có |
| order_code | string *(ở View)* | Có |
| status | string (`READY_TO_SHIP`, `PICKED_UP`, `IN_TRANSIT`, `OUT_FOR_DELIVERY`, `DELIVERED`, `RETURNED`, `CANCELLED`) | Có |
| location | string; tối đa 150 ký tự *(ở StatusBody)* | Không |
| description | string; tối đa 255 ký tự *(ở StatusBody)* | Có |
| tracking_events | list[TrackingEventView (`status`, `location`, `description`, `created_at`)] *(ở View)* | Có |

#### InternalPaymentCreateBody
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| order_id | uuid | Có |
| order_code | string | Có |
| user_id | uuid | Có |
| method | string (`"VNPAY"` hoặc `"COD"`) | Có |
| amount | integer; > 0 | Có |
| idempotency_key | string; 8–128 ký tự | Có |
| client_ip | string (mặc định `"127.0.0.1"`) | Không |

#### PaymentView
| Field | Kiểu và ràng buộc | Bắt buộc |
|---|---|---|
| id | uuid | Có |
| txn_ref | string | Có |
| order_id | uuid | Có |
| order_code | string | Có |
| user_id | uuid | Có |
| method | string (`"VNPAY"` hoặc `"COD"`) | Có |
| amount | integer; > 0 | Có |
| status | string (`PENDING`, `COD_PENDING`, `PAID`, `FAILED`, `CANCELLED`) | Có |
| payment_url | string hoặc null | Không |
| vnp_transaction_no | string hoặc null | Không |
| paid_at | datetime hoặc null | Không |

---

## 6. Swagger UI & Kiểm thử API qua Gateway

- Mở Swagger UI của từng service qua Gateway tại `/docs/auth`, `/docs/catalog`, `/docs/order`, `/docs/shipping`, `/docs/payment`.
- Gọi `POST /api/v1/auth/login` lấy `access_token`, bấm nút **Authorize** trên Swagger để gắn `Bearer <access_token>` và kiểm thử toàn bộ API `Customer` / `Admin`.
- Các route `/internal/*` hiển thị trong OpenAPI của từng service để kiểm chứng hợp đồng giao tiếp nội bộ, nhưng bị API Gateway từ chối (`403`) khi gọi trực tiếp từ bên ngoài.
