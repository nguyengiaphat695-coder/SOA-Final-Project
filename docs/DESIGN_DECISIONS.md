# Thiết kế Microservices và xử lý giao dịch — BookStore3P

## Quyết định bổ sung P6-04

Architect duyệt D-47 (FIFO chuyển tiếp) và D-48 (hạn VNPay legacy) theo N-04. Phạm vi cấu hình, các bất biến và hợp đồng che sự tồn tại của đơn người khác theo G-05 được ghi tại [Design Review Gate §0.1](DESIGN_REVIEW_GATE.md#01-quyết-định-bổ-sung-p6-04-theo-n-04-01122026).

## Quyết định P6-05

D-49 … D-60 (Payment, VNPay Sandbox, COD consumer, legacy `payment_db`) được ghi tại [Design Review Gate §0.2](DESIGN_REVIEW_GATE.md#02-quyết-định-p6-05-theo-n-04-architect-review-01122026). Architect đã chốt D-54 và chính sách IPN 99 của D-58. Allowlist PAY tương thích hai merchant, QueryDR cấu hình độc lập theo D-55. [Báo cáo tương thích endpoint và hướng dẫn merchant mới](P6_05_ENDPOINT_COMPATIBILITY_REPORT.md).

## 1. Service và quyền sở hữu dữ liệu

| Thành phần / Service | Port | Database và role | Nhóm nghiệp vụ | Trách nhiệm chính |
|---|---|---|---|---|
| API Gateway (`nginx`) | `:80` (`8080:80`) | Không có | Hỗ trợ hạ tầng | Điểm vào duy nhất; phục vụ Web UI; định tuyến REST API; CORS; chặn `/internal/*`; chuyển tiếp JWT |
| Auth & User Service | `:8001` | `auth_db`; `auth_user` | Hỗ trợ | Đăng ký, đăng nhập/xuất, cấp & xác thực JWT, hồ sơ cá nhân, sổ địa chỉ, RBAC (`customer`/`admin`) |
| Catalog & Inventory Service | `:8002` | `catalog_db`; `catalog_user` | Cốt lõi 1 | Quản lý sách, thể loại, NXB, tìm kiếm/lọc, trừ kho nguyên tử (`reserve`), hoàn kho (`release`) & `inventory_logs` |
| Cart & Order Service | `:8003` | `order_db`; `order_user` | Cốt lõi 2 | Giỏ hàng bền vững, điều phối đặt hàng (Saga), `Idempotency-Key`, lịch sử đơn, hủy đơn hoàn kho bù trừ |
| Shipping Service | `:8004` | `shipping_db`; `shipping_user` | Cốt lõi 4 | Tính phí vận chuyển theo vùng/số lượng, tạo vận đơn, theo dõi timeline và đồng bộ giao hàng thành công |
| Payment Service | `:8005` | `payment_db`; `payment_user` | Cốt lõi 3 | Tạo giao dịch `VNPAY`/`COD`, Adapter VNPay Sandbox (HMAC-SHA512), Return URL, IPN Callback, đối soát COD |
| Prometheus & Grafana (+ Nginx Exporter) | `:9090` / `:3000` / `:9113` | TSDB nội bộ | Quan sát hệ thống | Thu thập `/metrics` từ 5 FastAPI services và Nginx Gateway (`nginx-prometheus-exporter`); Dashboard RPS, p95 Latency, Error Rate, Up/Down |

Mỗi service chạy trong một container FastAPI độc lập trên mạng Docker bridge `bookstore_net`, chỉ nắm thông tin kết nối tới database của riêng mình (**Database-per-Service**). Một PostgreSQL server khởi tạo 5 database và 5 user/role riêng biệt; mỗi role chỉ có quyền trên schema của database tương ứng và bị thu hồi quyền chéo. Tuyệt đối không có câu lệnh JOIN hay SQL transaction xuyên nhiều database.

```mermaid
flowchart TD
    Browser["Web Browser (HTML5 / Tailwind CSS / JS) - Public ngrok HTTPS hoặc localhost:8080"]
    VNPay["External Service: VNPay Sandbox (Cổng thanh toán & IPN)"]

    Browser <-->|"Redirect thanh toán & Return URL"| VNPay
    Browser -->|"HTTPS / REST • Bearer JWT"| GW["API Gateway - Nginx (:8080 -> :80)"]

    subgraph DockerNet["Docker Network: bookstore_net (bridge)"]
        Prom["Prometheus (:9090) & Grafana (:3000)"]
        Prom -.->|"Scrape /metrics"| GW
        Prom -.->|"Scrape /metrics"| AUTH
        Prom -.->|"Scrape /metrics"| CAT
        Prom -.->|"Scrape /metrics"| ORD
        Prom -.->|"Scrape /metrics"| SHP
        Prom -.->|"Scrape /metrics"| PAY

        GW -->|"/api/v1/auth/*, /users/*"| AUTH["Auth & User Service :8001"]
        GW -->|"/api/v1/books/*, /categories/*, /publishers/*"| CAT["Catalog & Inventory Service :8002"]
        GW -->|"/api/v1/cart/*, /orders/*"| ORD["Cart & Order Service :8003"]
        GW -->|"/api/v1/shipping/*, /shipments/*"| SHP["Shipping Service :8004"]
        GW -->|"/api/v1/payments/*"| PAY["Payment Service :8005"]

        ORD <-->|"REST httpx - Kiểm tra, trừ & hoàn kho"| CAT
        ORD -->|"REST httpx - Tính phí ship & tạo vận đơn"| SHP
        SHP -.->|"REST httpx - Đồng bộ trạng thái giao hàng"| ORD
        ORD -->|"REST httpx + Idempotency-Key - Khởi tạo thanh toán"| PAY
        PAY -.->|"REST httpx - Đồng bộ kết quả thanh toán"| ORD

        AUTH -->|"SQL"| DB_AUTH[("auth_db")]
        CAT -->|"SQL"| DB_CAT[("catalog_db")]
        ORD -->|"SQL"| DB_ORD[("order_db")]
        SHP -->|"SQL"| DB_SHP[("shipping_db")]
        PAY -->|"SQL"| DB_PAY[("payment_db")]
    end

    PAY <-->|"HTTPS • HMAC-SHA512 (Payment URL & IPN)"| VNPay
```

---

## 2. Giao tiếp nội bộ, xử lý lỗi và bảo mật

### 2.1. Giao tiếp liên dịch vụ bất đồng bộ bằng `httpx`
- Mọi lời gọi liên dịch vụ sử dụng `httpx.AsyncClient` thông qua tên DNS dịch vụ trong `bookstore_net` (`http://catalog-service:8002`, `http://order-service:8003`, `http://shipping-service:8004`, `http://payment-service:8005`), tuyệt đối không dùng `localhost`.
- Cấu hình `httpx.Timeout(timeout=8.0, connect=3.0)` để tránh nghẽn kết nối dây chuyền khi dịch vụ phụ thuộc chậm hoặc sập.
- Ánh xạ lỗi nhất quán: lỗi nghiệp vụ `4xx` (`400`, `404`, `409`, `422`) được chuyển tiếp đúng mã và nội dung chuẩn; lỗi kết nối hoặc timeout (`httpx.ConnectError`, `httpx.TimeoutException`, HTTP `5xx` từ upstream) trả về `503 Service Unavailable` hoặc `504 Gateway Timeout` cho client.

### 2.2. Bảo mật API, Gateway và chống IDOR
- **Xác thực JWT (HS256):** `auth-service` cấp token chứa `sub` (`user_id`), `email`, `role` (`customer` hoặc `admin`) và `exp`. Từng FastAPI service tự xác thực JWT từ header `Authorization: Bearer` để không phụ thuộc hoàn toàn vào lớp Gateway.
- **Bảo vệ API nội bộ (`/internal/*`):** Toàn bộ endpoint liên dịch vụ bắt buộc kiểm tra header bí mật `X-Internal-Token` đọc từ biến môi trường `INTERNAL_SERVICE_TOKEN`. API Gateway Nginx chặn mọi truy cập từ bên ngoài tới `/internal/*` với HTTP `403`.
- **Chống truy cập vượt quyền (IDOR):** Các endpoint giỏ hàng, địa chỉ, chi tiết đơn hàng, hủy đơn, xem thanh toán và theo dõi vận đơn theo `order_id` luôn kiểm tra `resource.user_id == current_user.id` (trừ khi `role == "admin"`).
- **Bảo mật dữ liệu lỗi:** Không trả stack trace, câu lệnh SQL hoặc chuỗi kết nối DB ra API response; mọi lỗi hệ thống bất thường trả format chuẩn với mã `500`/`503`.

---

## 3. Ba lớp chống tranh chấp và toàn vẹn giao dịch

### 3.1. Lớp 1 — Chống bán quá tồn kho tại `catalog-service`
- Khi trừ tồn kho cho một đơn hàng nhiều sản phẩm (`POST /internal/inventory/reserve`), toàn bộ danh sách sách được xử lý trong **một SQL transaction duy nhất** trên `catalog_db`.
- Sắp xếp danh sách `book_id` theo thứ tự tăng dần trước khi khóa/cập nhật để tránh deadlock giữa hai đơn đặt cùng nhiều cuốn sách theo thứ tự ngược nhau.
- Thực thi cập nhật điều kiện nguyên tử:
  `UPDATE books SET stock_quantity = stock_quantity - :qty WHERE id = :book_id AND stock_quantity >= :qty AND is_active = true`
- Nếu bất kỳ cuốn sách nào không đủ số lượng (affected rows = 0), transaction lập tức rollback toàn bộ các cuốn đã trừ trước đó và trả `409 Conflict` kèm thông tin cuốn thiếu hàng. Khi thành công, ghi nhận biến động vào `inventory_logs`.

### 3.2. Lớp 2 — Chống tạo đơn và thanh toán lặp bằng `Idempotency-Key`
- Endpoint `POST /api/v1/orders` bắt buộc header `Idempotency-Key` (8–128 ký tự).
- `order-service` tính `request_hash = SHA-256(normalized_payload)` và truy vấn bảng `idempotency_keys` với khóa duy nhất `(user_id, idempotency_key)`:
  - Nếu chưa có: tạo bản ghi trạng thái `IN_PROGRESS` trước khi điều phối Saga.
  - Nếu đã `COMPLETED` và `request_hash` trùng khớp: trả ngay `response_status` và `response_body` đã lưu mà không trừ kho hay tạo đơn mới.
  - Nếu đã `COMPLETED` nhưng `request_hash` khác: trả `409 Conflict`.
  - Nếu đang `IN_PROGRESS` (hai request bấm đúp song song cùng mili-giây): trả `409 Conflict`.
- `payment-service` cũng lưu cột `idempotency_key` có ràng buộc `UNIQUE` trên bảng `payments` để ngăn khởi tạo hai giao dịch thanh toán cho cùng một lần thử checkout.

### 3.3. Lớp 3 — Xác thực chữ ký VNPay và chống xử lý callback trùng lặp
- Lớp `VNPayAdapter` tách riêng việc tạo URL và xác thực chữ ký **HMAC-SHA512** theo thứ tự tham số chuẩn của VNPay (`vnp_*`).
- Khi nhận Return URL hoặc IPN Callback:
  1. Kiểm tra chữ ký `vnp_SecureHash`; nếu sai, ghi log `SIGNATURE_INVALID` vào `payment_logs` và từ chối xử lý.
  2. Đối chiếu `vnp_TxnRef` và `vnp_Amount / 100 == payment.amount`.
  3. Kiểm tra trạng thái hiện tại của `payments`: chỉ chốt kết quả khi giao dịch còn ở `PENDING` (nếu đã là `PAID` hoặc `FAILED` thì trả kết quả hiện tại ngay, không kích hoạt trừ/hoàn kho lần hai khi Return URL và IPN cùng về).

---

## 4. Luồng Saga, Bù trừ (Compensation) và State Machines

Thay vì dùng giao dịch phân tán 2PC xuyên 5 database, **BookStore3P** áp dụng **Saga Orchestration** do `order-service` điều phối với các hành động bù trừ rõ ràng.

### 4.1. Sequence Diagram — Đặt hàng & Thanh toán VNPay Sandbox

```mermaid
sequenceDiagram
    autonumber
    actor C as Khách hàng (Browser)
    participant GW as API Gateway (:8080)
    participant ORD as Order Service (:8003)
    participant CAT as Catalog Service (:8002)
    participant SHP as Shipping Service (:8004)
    participant PAY as Payment Service (:8005)
    participant VNP as VNPay Sandbox

    C->>GW: POST /api/v1/orders (Idempotency-Key, address, method=VNPAY)
    GW->>ORD: Forward request + JWT
    ORD->>ORD: Kiểm tra Idempotency-Key trong order_db

    ORD->>CAT: POST /internal/inventory/reserve
    alt Hết hàng hoặc sách không đủ tồn kho
        CAT-->>ORD: 409 Conflict
        ORD-->>C: 409 Conflict (chi tiết sách thiếu hàng)
    else Đủ tồn kho
        CAT->>CAT: Trừ stock_quantity nguyên tử + ghi inventory_logs
        CAT-->>ORD: 200 OK (giá bán xác thực + snapshot sách)

        ORD->>SHP: POST /api/v1/shipping/calculate
        alt Lỗi Shipping Service hoặc timeout
            SHP-->>ORD: 503 / Timeout
            ORD->>CAT: POST /internal/inventory/release (bù trừ hoàn kho)
            ORD-->>C: 503 Service Unavailable
        else Tính phí thành công
            SHP-->>ORD: 200 OK (shipping_fee, zone)
            ORD->>ORD: Lưu order (PENDING_PAYMENT) & order_items

            ORD->>PAY: POST /internal/payments (method=VNPAY, Idempotency-Key)
            alt Lỗi Payment Service
                PAY-->>ORD: 503 / Timeout
                ORD->>ORD: Cập nhật đơn CANCELLED
                ORD->>CAT: POST /internal/inventory/release (bù trừ hoàn kho)
                ORD-->>C: 503 Service Unavailable
            else Tạo URL thanh toán thành công
                PAY->>PAY: Lưu PENDING + Ký HMAC-SHA512 tạo payment_url
                PAY-->>ORD: 201 Created (payment_url, txn_ref)
                ORD->>ORD: Xóa giỏ hàng + Lưu COMPLETED vào idempotency_keys
                ORD-->>C: 201 Created (order_code, payment_url)

                C->>VNP: Redirect sang cổng VNPay Sandbox & xác nhận OTP
                VNP->>GW: Redirect Return URL & Gọi IPN Callback (vnp_SecureHash)
                GW->>PAY: Chuyển tiếp tham số Return / IPN
                PAY->>PAY: Xác thực HMAC-SHA512, kiểm tra vnp_TxnRef & vnp_Amount

                alt vnp_ResponseCode == "00" (Thanh toán thành công)
                    PAY->>PAY: Chốt PAID + ghi payment_logs
                    PAY->>ORD: POST /internal/orders/{order_id}/payment-result (PAID)
                    ORD->>ORD: Cập nhật đơn CONFIRMED, payment_status=PAID
                    ORD->>SHP: POST /internal/shipments (tạo vận đơn READY_TO_SHIP)
                    SHP-->>ORD: 201 Created (tracking_code)
                    PAY-->>C: Kết quả thanh toán thành công
                else vnp_ResponseCode != "00" (Thanh toán thất bại / Hủy)
                    PAY->>PAY: Chốt FAILED + ghi payment_logs
                    PAY->>ORD: POST /internal/orders/{order_id}/payment-result (FAILED)
                    ORD->>CAT: POST /internal/inventory/release (hoàn kho tự động)
                    alt Hoàn kho thành công
                        CAT-->>ORD: 200 OK
                        ORD->>ORD: Cập nhật đơn CANCELLED + inventory_released=true
                        ORD-->>PAY: 200 OK
                    else Catalog Service lỗi / timeout
                        CAT-->>ORD: 503 / Timeout
                        ORD-->>PAY: 503 Service Unavailable (chưa chốt inventory_released=true)
                    end
                    PAY-->>C: Thông báo thanh toán thất bại
                end
            end
        end
    end
```

### 4.2. Sequence Diagram — Đặt hàng COD & Giao hàng Thành công

```mermaid
sequenceDiagram
    autonumber
    actor C as Khách hàng
    actor A as Quản trị viên (Admin)
    participant GW as API Gateway
    participant ORD as Order Service
    participant CAT as Catalog Service
    participant PAY as Payment Service
    participant SHP as Shipping Service

    C->>GW: POST /api/v1/orders (Idempotency-Key, method=COD)
    GW->>ORD: Forward request + JWT
    ORD->>CAT: POST /internal/inventory/reserve
    CAT-->>ORD: 200 OK
    ORD->>SHP: POST /api/v1/shipping/calculate
    SHP-->>ORD: 200 OK (shipping_fee)
    ORD->>ORD: Lưu đơn (status=CONFIRMED, payment_status=UNPAID)
    ORD->>PAY: POST /internal/payments (method=COD)
    PAY->>PAY: Tạo bản ghi COD_PENDING
    PAY-->>ORD: 201 Created
    ORD->>SHP: POST /internal/shipments (tạo vận đơn READY_TO_SHIP)
    SHP-->>ORD: 201 Created (tracking_code)
    ORD->>ORD: Xóa giỏ hàng + hoàn tất idempotency_keys
    ORD-->>C: 201 Created (order_code, tracking_code)

    A->>GW: PATCH /api/v1/shipments/admin/{id}/status (IN_TRANSIT -> DELIVERED)
    GW->>SHP: Forward request (role=admin)
    SHP->>SHP: Cập nhật shipments=DELIVERED + ghi tracking_events
    SHP->>ORD: POST /internal/orders/{order_id}/delivery-result (DELIVERED)
    ORD->>ORD: Cập nhật status=DELIVERED, payment_status=PAID
    ORD->>PAY: POST /internal/payments/order/{order_id}/cod-paid
    PAY->>PAY: Chốt COD_PENDING -> PAID + ghi payment_logs
    SHP-->>A: 200 OK (Giao hàng & đối soát COD hoàn tất)
```

### 4.3. Sequence Diagram — Hủy đơn hàng & Hoàn kho Tự động

```mermaid
sequenceDiagram
    autonumber
    actor U as Khách hàng / Admin
    participant GW as API Gateway
    participant ORD as Order Service
    participant CAT as Catalog Service
    participant SHP as Shipping Service
    participant PAY as Payment Service

    U->>GW: POST /api/v1/orders/{order_id}/cancel (reason)
    GW->>ORD: Forward + JWT
    ORD->>ORD: Kiểm tra quyền sở hữu / Admin & trạng thái đơn

    alt Đơn đã PROCESSING, SHIPPING, DELIVERED hoặc CANCELLED
        ORD-->>U: 409 Conflict (Không thể hủy đơn ở trạng thái hiện tại)
    else Đơn ở PENDING_PAYMENT hoặc CONFIRMED (hợp lệ)
        ORD->>CAT: POST /internal/inventory/release (order_code, items)
        alt Catalog Service gián đoạn / timeout
            CAT-->>ORD: 503 / Timeout
            ORD-->>U: 503 Service Unavailable (giữ nguyên chưa chốt hủy để tránh mất tồn kho)
        else Hoàn kho thành công
            CAT->>CAT: Cộng lại stock_quantity + ghi inventory_logs (RELEASE)
            CAT-->>ORD: 200 OK
            ORD->>ORD: Cập nhật status=CANCELLED, inventory_released=true, cancel_reason
            ORD->>SHP: POST /internal/shipments/order/{order_id}/cancel
            ORD->>PAY: POST /internal/payments/order/{order_id}/cancel
            ORD-->>U: 200 OK (Đã hủy đơn & hoàn tồn kho)
        end
    end
```

### 4.4. State Machines

#### Trạng thái Đơn hàng (`Order Status`)

```mermaid
stateDiagram-v2
    [*] --> PENDING_PAYMENT : Tạo đơn VNPAY
    [*] --> CONFIRMED : Tạo đơn COD
    PENDING_PAYMENT --> CONFIRMED : VNPay PAID
    PENDING_PAYMENT --> CANCELLED : VNPay FAILED hoặc Hủy đơn (Hoàn kho)
    CONFIRMED --> PROCESSING : Admin đóng gói hoặc Vận đơn PICKED_UP
    CONFIRMED --> SHIPPING : Vận đơn IN_TRANSIT / OUT_FOR_DELIVERY
    CONFIRMED --> CANCELLED : Khách/Admin hủy đơn COD trước khi giao (Hoàn kho)
    PROCESSING --> SHIPPING : Vận đơn IN_TRANSIT / OUT_FOR_DELIVERY
    SHIPPING --> DELIVERED : Vận đơn DELIVERED
    SHIPPING --> CANCELLED : Vận đơn RETURNED (Hoàn kho)
    DELIVERED --> [*]
    CANCELLED --> [*]
```

#### Trạng thái Vận đơn (`Shipment Status`)

```mermaid
stateDiagram-v2
    [*] --> READY_TO_SHIP : Tạo vận đơn
    READY_TO_SHIP --> PICKED_UP : Đã lấy hàng
    READY_TO_SHIP --> CANCELLED : Hủy đơn hàng
    PICKED_UP --> IN_TRANSIT : Đang trung chuyển
    IN_TRANSIT --> OUT_FOR_DELIVERY : Đang giao cho khách
    OUT_FOR_DELIVERY --> DELIVERED : Giao thành công
    OUT_FOR_DELIVERY --> RETURNED : Giao thất bại / Hoàn hàng
    DELIVERED --> [*]
    RETURNED --> [*]
    CANCELLED --> [*]
```

---

## 5. VNPay Sandbox, Public Internet (`ngrok`) và Giám sát (Observability)

### 5.1. Tích hợp VNPay Sandbox & `ngrok`
- Cấu hình qua biến môi trường: `VNPAY_TMN_CODE`, `VNPAY_HASH_SECRET`, `VNPAY_PAYMENT_URL`, `VNPAY_RETURN_URL`, `VNPAY_IPN_URL`.
- Khi public hệ thống ra Internet bằng `ngrok http 8080`, cập nhật `PUBLIC_BASE_URL=https://<subdomain>.ngrok-free.app` (tương ứng `VNPAY_RETURN_URL=${PUBLIC_BASE_URL}/payment-result.html` hoặc qua API Return của Gateway) để trình duyệt và máy chủ VNPay Sandbox truy cập trực tiếp về Gateway `:8080` -> `payment-service:8005`.

### 5.2. Giám sát Prometheus & Grafana
- Cả 5 FastAPI services mở `/health` (kiểm tra kết nối database bằng `SELECT 1`) và `/metrics` (định dạng Prometheus thông qua `prometheus-fastapi-instrumentator`).
- Nginx API Gateway bật `/stub_status` nội bộ và chạy kèm `nginx-prometheus-exporter` (`:9113/metrics`) để Prometheus thu thập metrics của Gateway chuẩn xác mà không cần biên dịch lại Nginx.
- **Prometheus (`:9090`)** scrape định kỳ 10s một lần trên tất cả **6 targets** (`api-gateway` qua exporter + 5 microservices), bảo đảm mọi target đều ở trạng thái `UP`.
- **Grafana (`:3000`)** tự động nạp datasource Prometheus và Dashboard theo dõi:
  - Lưu lượng request (RPS) theo từng service (`rate(http_requests_total[1m])`).
  - Độ trễ phân vị thứ 95 (`histogram_quantile(0.95, ...)`).
  - Tỷ lệ lỗi HTTP `4xx` / `5xx`.
  - Trạng thái sống/chết (`up == 1`) của từng service và API Gateway.

---

## 6. Chính sách Tính Phí Vận chuyển & Dữ liệu Seed

| Khu vực (`zone`) | Tỉnh / Thành phố áp dụng | Cước cơ bản (<= 3 cuốn) | Phụ phí từ cuốn thứ 4 | Ngưỡng miễn phí ship | Dự kiến giao |
|---|---|---|---|---|---|
| `ZONE_1_INNER` | TP. Hồ Chí Minh, Hà Nội | 18.000 VNĐ | +2.000 VNĐ / cuốn | Đơn từ 300.000 VNĐ | 1 – 2 ngày |
| `ZONE_2_NEAR` | Bình Dương, Đồng Nai, Long An, Cần Thơ, Hải Phòng, Bắc Ninh, Hưng Yên, Đà Nẵng... | 28.000 VNĐ | +3.000 VNĐ / cuốn | Đơn từ 300.000 VNĐ | 2 – 3 ngày |
| `ZONE_3_FAR` | Các tỉnh còn lại (Miền Trung, Tây Nguyên, Miền Núi phía Bắc, ĐBSCL xa) | 35.000 VNĐ | +4.000 VNĐ / cuốn | Đơn từ 300.000 VNĐ | 3 – 5 ngày |

Hệ thống khởi tạo sẵn dữ liệu sách Việt Nam thực tế (từ NXB Trẻ, Nhã Nam, Kim Đồng, NXB Tổng Hợp TP.HCM, NXB Thế Giới... với đầy đủ mã ISBN, tác giả, số trang, giá gốc, giá giảm, tồn kho thực tế), cùng tài khoản mẫu `customer` và `admin` để vận hành và kiểm thử E2E (`pytest` + `httpx`).
