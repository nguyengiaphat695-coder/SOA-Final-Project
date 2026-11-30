# Đề Xuất Đồ Án Cuối Kỳ (Project Proposal)

**Tên đề tài:** BookStore3P — Hệ thống Cửa hàng Sách Trực tuyến theo Kiến trúc Microservices  
**Môn học:** Kiến trúc Hướng Dịch vụ (504070) — HK1/2026-2027  
**Khoa:** Công nghệ Thông tin — Trường Đại học Tôn Đức Thắng  

---

## 1. Mô tả đồ án (Project Description)

**BookStore3P** là nền tảng thương mại điện tử chuyên bán sách bản quyền trực tuyến, cho phép khách hàng tìm kiếm, lọc và xem chi tiết thông số xuất bản sách, quản lý giỏ hàng, ước tính phí vận chuyển theo vùng miền, đặt hàng với thanh toán **COD** hoặc **VNPay Sandbox**, theo dõi hành trình vận đơn theo thời gian thực và hỗ trợ quản trị viên vận hành kho sách, đơn hàng, vận đơn và đối soát thu hộ.

Hệ thống được thiết kế theo kiến trúc **Microservices** nhằm minh họa rõ nguyên lý phân rã dịch vụ theo miền nghiệp vụ (**Bounded Context**), giao tiếp REST API chuẩn hóa qua **API Gateway**, độc lập dữ liệu theo mô hình **Database-per-Service**, xử lý giao dịch phân tán với **Saga Orchestration**, đảm bảo an toàn cạnh tranh đồng thời và tích hợp cổng thanh toán bên thứ ba trong môi trường triển khai bằng **Docker Compose**.

---

## 2. Mục tiêu đồ án (Project Objectives)

- Thiết kế và phân rã kiến trúc ứng dụng hướng dịch vụ thành các Microservices độc lập, trách nhiệm rõ ràng, không chia sẻ trực tiếp bảng hay kết nối cơ sở dữ liệu chéo.
- Xây dựng các **RESTful API** chuẩn hóa tài liệu **OpenAPI/Swagger**, chuẩn hóa mã lỗi và thông điệp lỗi thống nhất giữa mọi service.
- Tích hợp giao tiếp đồng bộ liên dịch vụ qua HTTP REST (`httpx`) với cơ chế **Saga Orchestration**, kiểm soát timeout và hoàn tác bù trừ (`Compensation`).
- Đảm bảo tính nhất quán dữ liệu trước các bài toán phân tán thực tế: chống đặt trùng bằng **`Idempotency-Key`** và chống bán vượt tồn kho đồng thời bằng khóa bi quan ở tầng cơ sở dữ liệu (**`SELECT ... FOR UPDATE`**).
- Tích hợp dịch vụ thanh toán bên thứ ba **VNPay Sandbox** (`HMAC-SHA512`, Return URL & IPN Callback) và hỗ trợ truy cập từ Internet thông qua **`ngrok`**.
- Đóng gói, triển khai toàn bộ hệ thống bằng **Docker / Docker Compose** và thiết lập giám sát vận hành tập trung qua **Prometheus + Grafana**.

---

## 3. Phạm vi chức năng cốt lõi (Core Business Functions)

Theo yêu cầu môn học, đồ án tách bạch rạch ròi **4 chức năng nghiệp vụ cốt lõi** (mỗi chức năng tương ứng một dịch vụ cốt lõi độc lập):

### 3.1. Quản lý Danh mục Sách & Tồn kho (`Catalog & Inventory Service`)
- Xem danh sách sách, chi tiết thông số xuất bản (ISBN, tác giả, NXB, năm xuất bản, số trang, khối lượng, tồn kho thực tế).
- Quản lý thể loại, nhà xuất bản, thêm/cập nhật/ngừng bán đầu sách (Admin).
- Điều chỉnh tồn kho thủ công và lưu nhật ký biến động tồn kho (`inventory_logs`).
- Cung cấp API nội bộ giữ chỗ (`reserve`) và hoàn trả (`release` có idempotency) tồn kho nguyên tử theo lô hàng cho Order Service.

### 3.2. Quản lý Giỏ hàng & Điều phối Đặt hàng (`Cart & Order Service`)
- Quản lý giỏ hàng cá nhân (thêm, sửa số lượng đối chiếu tồn kho, xóa sản phẩm, làm trống giỏ).
- Điều phối quy trình đặt hàng (**Checkout Saga**): giữ kho → tính cước vận chuyển → tạo yêu cầu thanh toán (`VNPay` hoặc `COD`) → tạo vận đơn (nếu `COD`) → xóa giỏ hàng; tự động bù trừ hủy thanh toán/vận đơn và hoàn kho nếu lỗi.
- Kiểm soát `Idempotency-Key` chống đặt trùng đơn và xử lý xung đột dữ liệu.
- Xem lịch sử đơn hàng, chi tiết đơn hàng, hủy đơn hợp lệ (tự động hoàn kho) và cập nhật trạng thái xử lý đơn hàng.

### 3.3. Xử lý Thanh toán & Đối soát (`Payment Service`)
- Khởi tạo giao dịch thanh toán nội bộ (`COD` ở trạng thái `COD_PENDING`, `VNPAY` ở trạng thái `PENDING` kèm URL ký `HMAC-SHA512`).
- Tiếp nhận và xác thực chữ ký **Return URL** và **IPN Callback** từ **VNPay Sandbox**, ghi nhận `payment_logs`, xử lý idempotent khi callback lặp lại và đồng bộ kết quả (`PAID` / `FAILED`) về `Order Service`.
- Quản trị viên tra cứu, đối soát lịch sử giao dịch và xác nhận thu hộ tiền mặt `COD`.

### 3.4. Quản lý Giao vận & Theo dõi Hành trình (`Shipping Service`)
- Tính phí vận chuyển động dựa trên 3 vùng địa lý (Nội thành TP.HCM/Hà Nội `18.000 ₫`, Tỉnh lân cận `28.000 ₫`, Toàn quốc `35.000 ₫`) và chính sách miễn phí vận chuyển từ `300.000 ₫`.
- Khởi tạo vận đơn (`READY_TO_SHIP`) sau khi đơn `COD` được tạo hoặc đơn `VNPay` thanh toán thành công.
- Theo dõi hành trình vận đơn công khai theo mã vận đơn hoặc theo đơn hàng qua chuỗi sự kiện `tracking_events`.
- Quản trị viên cập nhật tiến trình giao vận theo từng chặng hợp lệ (`PICKED_UP` → `IN_TRANSIT` → `OUT_FOR_DELIVERY` → `DELIVERED` / `RETURNED`) và tự động đồng bộ trạng thái đơn hàng / thu hộ COD về `Order Service`.

---

## 4. Chức năng hỗ trợ (Supporting Functions)

Các chức năng dưới đây phục vụ khả năng vận hành và trải nghiệm người dùng, **không tính vào 4 chức năng nghiệp vụ cốt lõi**:

- Đăng ký tài khoản, Đăng nhập và Đăng xuất dùng **JWT** (`HS256`), phân quyền **RBAC** (`customer` / `admin`) qua **`Auth & User Service`**.
- Quản lý hồ sơ cá nhân và Sổ địa chỉ giao hàng nhiều địa chỉ.
- Tìm kiếm sách theo từ khóa, lọc đa tiêu chí (thể loại, nhà xuất bản, khoảng giá, sách nổi bật) và sắp xếp, phân trang.
- Tài liệu API tự động **OpenAPI / Swagger UI** hợp nhất dưới API Gateway.
- Hệ thống giám sát chỉ số **Prometheus & Grafana Dashboard** và bộ kiểm thử tự động **E2E `pytest`**.

---

## 5. Kiến trúc Microservices đề xuất (Proposed Architecture)

- **API Gateway (`Nginx`, cổng `:8080`)**: Điểm truy cập duy nhất cho giao diện web tĩnh và định tuyến `/api/v1/*`, `/docs/*`, cấu hình CORS tập trung, chặn hoàn toàn truy cập ngoài tới `/internal/*` (`403 Forbidden`).
- **5 Microservices độc lập trên nền tảng FastAPI**:
  1. `auth-service` (`:8001` — `auth_db`) *[Hỗ trợ]*
  2. `catalog-service` (`:8002` — `catalog_db`) *[Cốt lõi 1]*
  3. `order-service` (`:8003` — `order_db`) *[Cốt lõi 2]*
  4. `shipping-service` (`:8004` — `shipping_db`) *[Cốt lõi 4]*
  5. `payment-service` (`:8005` — `payment_db`) *[Cốt lõi 3]*
- **Bảo mật giao tiếp**:
  - API công khai từ Gateway: xác thực độc lập **Bearer JWT** tại từng service (kèm kiểm tra vai trò Admin và chống **IDOR** theo `user_id`).
  - API nội bộ (`/internal/*`): xác thực qua HTTP Header `X-Internal-Token` bí mật dùng chung giữa các container trên mạng Docker riêng `bookstore_net`.

---

## 6. Tích hợp dịch vụ bên ngoài (External Service Integration)

- **VNPay Sandbox Payment Gateway**:
  - Service `payment-service` đóng vai trò **Payment Adapter**, tạo `vnp_SecureHash` bằng `HMAC-SHA512` trên danh sách tham số sắp xếp tăng dần.
  - Phơi cổng hệ thống ra Internet qua **`ngrok`** (`PUBLIC_BASE_URL`) để trình duyệt quay về `VNPAY_RETURN_URL` và máy chủ VNPay gọi về `VNPAY_IPN_URL`.

---

## 7. Yêu cầu kỹ thuật (Technical Requirements)

- **Ngôn ngữ & Framework Backend**: Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0 Async, `asyncpg`, `httpx`, PyJWT.
- **Cơ sở dữ liệu**: PostgreSQL 16 (mô hình 5 database và 5 user phân quyền độc lập).
- **Giao diện Web**: HTML5, Tailwind CSS, Vanilla JavaScript (ES Modules), phục vụ trực tiếp qua Nginx Gateway.
- **API Docs**: OpenAPI 3 / Swagger UI cho toàn bộ 5 service.
- **Container & Orchestration**: Dockerfile cho từng service/gateway và `docker-compose.yml` có `healthcheck` đầy đủ.
- **Observability**: `prometheus-fastapi-instrumentator`, `nginx-prometheus-exporter`, Prometheus (`:9090`), Grafana (`:3000`) kèm Dashboard tự động nạp.
- **Kiểm thử**: `pytest` + `httpx` kiểm thử E2E qua API Gateway.

---

## 8. Sản phẩm bàn giao (Expected Deliverables)

1. Tài liệu đề xuất, phân tích, thiết kế kiến trúc & kiểm thử: `docs/PROPOSAL.md`, `docs/ANALYSIS.md`, `docs/DESIGN_DECISIONS.md`, `docs/REST_API_Design.md`, `docs/TESTING.md`.
2. Bộ sơ đồ thiết kế (`draw.io` và ảnh `.png`): Use Case tổng quan, Kiến trúc Microservices, ERD 5 cơ sở dữ liệu.
3. Mã nguồn hoàn chỉnh 5 Microservices (`services/`), Giao diện Web (`frontend/`), Hạ tầng Nginx + Postgres + Prometheus + Grafana (`infra/`, `docker-compose.yml`).
4. Bộ kiểm thử tự động E2E (`tests/`) và hướng dẫn triển khai chi tiết (`README.md`).
