# BookStore3P — Hệ thống Cửa hàng Sách Trực tuyến theo Kiến trúc Microservices (SOA)

Đồ án môn học **Kiến trúc Hướng Dịch vụ (504070)** — Khoa Công nghệ Thông tin, Trường Đại học Tôn Đức Thắng.

**BookStore3P** áp dụng kiến trúc Microservices hoàn chỉnh với **5 dịch vụ độc lập** sở hữu **5 cơ sở dữ liệu PostgreSQL riêng biệt** (**Database-per-Service**), đi qua một điểm truy cập duy nhất **Nginx API Gateway**, tích hợp cổng thanh toán **VNPay Sandbox** qua Internet (`ngrok`), điều phối **Checkout Saga** kèm `Idempotency-Key`, khóa bi quan chống bán lố tồn kho (`SELECT ... FOR UPDATE`), và giám sát vận hành thời gian thực bằng **Prometheus + Grafana**.

---

## 1. Kiến trúc hệ thống & Phân rã Microservices

| Thành phần | Container | Cổng | CSDL riêng | Vai trò |
| --- | --- | --- | --- | --- |
| **API Gateway + Web UI** | `bookstore-api-gateway` | `8080` (`stub_status` `:8081`) | — | Phục vụ giao diện Web HTML5/Tailwind/JS, Reverse Proxy `/api/v1/*`, Swagger tổng hợp, CORS, chặn `403` cho `/internal/*` |
| **Auth & User Service** *(Hỗ trợ)* | `bookstore-auth-service` | `8001` (nội bộ) | `auth_db` | Đăng ký, Đăng nhập JWT (`HS256`), Hồ sơ cá nhân, Sổ địa chỉ, Phân quyền RBAC (`customer`/`admin`) |
| **Catalog & Inventory Service** *(Cốt lõi 1)* | `bookstore-catalog-service` | `8002` (nội bộ) | `catalog_db` | Thể loại, Nhà xuất bản, Đầu sách, Tìm kiếm/Lọc, Trừ/Hoàn tồn kho nguyên tử & `inventory_logs` |
| **Cart & Order Service** *(Cốt lõi 2)* | `bookstore-order-service` | `8003` (nội bộ) | `order_db` | Giỏ hàng, Checkout Saga Orchestrator, `Idempotency-Key`, Lịch sử & Hủy đơn hàng |
| **Shipping Service** *(Cốt lõi 4)* | `bookstore-shipping-service` | `8004` (nội bộ) | `shipping_db` | Tính phí vận chuyển 3 vùng miền + Freeship đơn từ `300.000 ₫`, Tạo vận đơn & Tracking Timeline |
| **Payment Service** *(Cốt lõi 3)* | `bookstore-payment-service` | `8005` (nội bộ) | `payment_db` | Adapter VNPay Sandbox (`HMAC-SHA512`), Return URL & IPN Callback, Thu hộ & Đối soát COD |
| **PostgreSQL 16** | `bookstore-postgres` | Nội bộ `5432` | 5 DB độc lập | CSDL cho 5 service với 5 user phân quyền cô lập (`infra/postgres/init-databases.sh`) |
| **Nginx Prometheus Exporter** | `bookstore-nginx-exporter` | Nội bộ `9113` | — | Thu thập metrics kết nối và lưu lượng Nginx (`nginx_connections_active`, `nginx_http_requests_total`) |
| **Prometheus** | `bookstore-prometheus` | `9090` | — | Scrape `/metrics` mỗi 10s từ cả 6 targets (Gateway + 5 Microservices) |
| **Grafana** | `bookstore-grafana` | `3000` | — | Tự động provisioning Datasource & Dashboard giám sát hệ thống (`BookStore3P`) |

---

## 2. Bộ tài liệu thiết kế & Sơ đồ

> **Trạng thái dự án:** mã nguồn hiện tại là **baseline** (5 service, commit `dc88e72`). **Thiết kế mục tiêu** (6 service, 6 database) đã được Software Architect phê duyệt và **đóng băng ngày 01/12/2026**; triển khai theo giai đoạn ở [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md). Tiến độ: [docs/PROGRESS.md](docs/PROGRESS.md).

### 2.1. Thiết kế mục tiêu (đã đóng băng)

- Quy tắc nghiệp vụ: [docs/BUSINESS_RULES.md](docs/BUSINESS_RULES.md) · khảo sát miền nghiệp vụ: [docs/BUSINESS_DOMAIN_AUDIT.md](docs/BUSINESS_DOMAIN_AUDIT.md)
- Đặc tả Use Case: [docs/USE_CASE_SPECIFICATION.md](docs/USE_CASE_SPECIFICATION.md)
- Mô hình dữ liệu (ERD): [docs/ERD_SPECIFICATION.md](docs/ERD_SPECIFICATION.md)
- Kiến trúc Microservices: [docs/MICROSERVICES_ARCHITECTURE.md](docs/MICROSERVICES_ARCHITECTURE.md) · REST API: [docs/API_SPECIFICATION.md](docs/API_SPECIFICATION.md)
- Kiểm tra chéo và phê duyệt thiết kế: [docs/DESIGN_REVIEW_GATE.md](docs/DESIGN_REVIEW_GATE.md)
- Sơ đồ (draw.io, PNG nhúng dữ liệu draw.io, PDF A3): [Use Case](docs/diagrams/usecase/) · [ERD](docs/diagrams/erd/) · [Kiến trúc và tuần tự](docs/diagrams/architecture/)

### 2.2. Tài liệu baseline (giữ nguyên để đối chiếu)

- Đề xuất đồ án: [docs/PROPOSAL.md](docs/PROPOSAL.md)
- Phân tích nghiệp vụ & Use Case: [docs/ANALYSIS.md](docs/ANALYSIS.md)
- Quyết định kiến trúc, Saga & Cạnh tranh đồng thời: [docs/DESIGN_DECISIONS.md](docs/DESIGN_DECISIONS.md)
- Đặc tả REST API Contract: [docs/REST_API_Design.md](docs/REST_API_Design.md)
- Kịch bản & kết quả kiểm thử E2E: [docs/TESTING.md](docs/TESTING.md)
- Sơ đồ (`draw.io` và PNG xuất sẵn):
  - Use Case tổng quan: [01_usecase_diagrams.drawio](docs/diagrams/01_usecase_diagrams.drawio) · [PNG](docs/diagrams/01.%20Use%20Case%20Tong%20Quan.drawio.png)
  - Kiến trúc Microservices: [PNG](docs/diagrams/02.%20Kien%20Truc%20Microservices.drawio.png)
  - Sơ đồ ERD 5 Database: [erd.drawio](docs/diagrams/erd.drawio) · [PNG](docs/diagrams/erd.drawio.png)

---

## 3. Yêu cầu cài đặt & Khởi chạy hệ thống

### 3.0. Khởi chạy 1-Click (Khuyên dùng cho Windows & macOS)

Chỉ cần cài sẵn **Docker Desktop**, sau đó nhấp đúp trực tiếp vào tệp tương ứng trong thư mục gốc `BookstoreSOA/`:
- **Windows**: nhấp đúp **[start-windows.bat](start-windows.bat)** để khởi chạy (tự sinh `.env` với mật khẩu ngẫu nhiên nếu chưa có, tự bật Docker Desktop nếu đang tắt, build/chạy `10/10` container và tự mở trình duyệt `http://localhost:8080`). Khi xong nhấp đúp **[stop-windows.bat](stop-windows.bat)** để tắt hệ thống.
- **macOS**: nhấp đúp **[start-mac.command](start-mac.command)** để khởi chạy và **[stop-mac.command](stop-mac.command)** để tắt hệ thống.
  *(Lưu ý trên macOS: nếu tải dự án dạng file `.zip` khiến mất quyền thực thi hoặc bị Gatekeeper chặn lần đầu, chạy một lần trong Terminal: `chmod +x start-mac.command stop-mac.command`, hoặc giữ **Control + bấm chuột** → **Open**).*

### 3.1. Yêu cầu môi trường
- **Docker Desktop** (kèm Docker Compose v2)
- **Python 3.11+** (nếu chạy bộ kiểm thử tự động `pytest`)
- **ngrok** (nếu kiểm thử thanh toán VNPay Sandbox qua Public Internet)

### 3.2. Cấu hình biến môi trường (`.env`)
Từ thư mục gốc dự án, sinh tệp `.env` với mật khẩu và khóa bí mật ngẫu nhiên. Script không ghi đè `.env` đã tồn tại.

Windows:

```powershell
powershell -NoProfile -File infra\scripts\generate-env.ps1
```

macOS/Linux:

```bash
bash infra/scripts/generate-env.sh
```

`.env.example` cố ý để trống mọi giá trị bí mật, nên chỉ sao chép tệp mẫu thì Docker Compose sẽ báo lỗi và không khởi động. Tệp `.env` không được commit và không chia sẻ.

> **Đã chạy dự án từ trước?** Mật khẩu PostgreSQL, Grafana và tài khoản mẫu chỉ được thiết lập khi volume được tạo lần đầu. `.env` mới sẽ không khớp với volume cũ. Nếu cần giữ dữ liệu, hãy sao lưu và đổi mật khẩu trong database trước; chỉ xóa volume khi chắc chắn không cần dữ liệu đó.

Mở `.env` và kiểm tra các biến chính:
- `PUBLIC_BASE_URL`: mặc định `http://localhost:8080` khi chạy nội bộ, hoặc URL HTTPS từ `ngrok` (ví dụ `https://xxxx.ngrok-free.app`) khi test VNPay Sandbox.
- `VNPAY_TMN_CODE` & `VNPAY_HASH_SECRET`: điền thông tin tài khoản VNPay Sandbox của bạn. Khi để trống hoặc là giá trị giữ chỗ, đặt hàng bằng VNPay bị từ chối với `409 VNPAY_NOT_CONFIGURED`, mọi callback VNPay bị coi là sai chữ ký; COD vẫn hoạt động bình thường.
- `SEED_ADMIN_PASSWORD`, `SEED_CUSTOMER_PASSWORD`, `GRAFANA_ADMIN_PASSWORD`: mật khẩu đăng nhập khi demo.
- `VNPAY_RETURN_URL=${PUBLIC_BASE_URL}/payment-result.html` và `VNPAY_IPN_URL=${PUBLIC_BASE_URL}/api/v1/payments/vnpay/ipn`.

### 3.3. Build và khởi chạy bằng Docker Compose

```powershell
docker compose up -d --build
docker compose ps
```

Toàn bộ `10/10` container được cấu hình `healthcheck` và thứ tự phụ thuộc `service_healthy`. Cơ sở dữ liệu tự động tạo 5 database/user từ `infra/postgres/init-databases.sh` (mật khẩu lấy từ `.env`), tạo bảng và nạp sẵn dữ liệu mẫu (`60` đầu sách thuộc `5` thể loại, `5` NXB và tài khoản mẫu).

---

## 4. Địa chỉ truy cập & Tài khoản mẫu

### 4.1. Điểm truy cập hệ thống
- **Trang web khách hàng & Quản trị**: `http://localhost:8080`
- **Tài liệu Swagger UI qua API Gateway**:
  - Auth & User Service: `http://localhost:8080/docs/auth`
  - Catalog & Inventory Service: `http://localhost:8080/docs/catalog`
  - Cart & Order Service: `http://localhost:8080/docs/order`
  - Shipping Service: `http://localhost:8080/docs/shipping`
  - Payment Service: `http://localhost:8080/docs/payment`
- **Prometheus Targets**: `http://localhost:9090/targets` (kiểm tra đủ `6/6` targets trạng thái `UP`)
- **Grafana Monitoring**: `http://localhost:3000` (đăng nhập `admin` / giá trị `GRAFANA_ADMIN_PASSWORD` → Dashboards → `BookStore3P`)

Prometheus và Grafana chỉ lắng nghe trên `127.0.0.1`, không truy cập được từ máy khác trong mạng.

### 4.2. Tài khoản khởi tạo sẵn (Seed Accounts)

| Vai trò | Email | Mật khẩu (biến trong `.env`) | Trang sử dụng |
| --- | --- | --- | --- |
| **Khách hàng (Customer)** | `khachhang@bookstore3p.vn` | `SEED_CUSTOMER_PASSWORD` | Mua sách, Giỏ hàng, Thanh toán, Theo dõi & Hủy đơn |
| **Quản trị viên (Admin)** | `admin@bookstore3p.vn` | `SEED_ADMIN_PASSWORD` | Trang quản trị `http://localhost:8080/admin.html` |

Nút điền nhanh trên trang đăng nhập chỉ điền email; mật khẩu không nằm trong mã nguồn.

Hai tài khoản này được tạo sẵn ở trạng thái đã xác minh email (ngoại lệ có ghi chép, BR-AUTH-11). Địa chỉ email của chúng là địa chỉ minh họa, không phải hộp thư thật.

### 4.3. Dữ liệu sách mẫu (BR-CAT-14)

Database mới được seed 26 ấn bản (5 tiếng Việt, 21 ngoại văn). ISBN, tên sách, NXB, năm và số trang của từng ấn bản đều đối chiếu với bản ghi ISBN trên Open Library (`https://openlibrary.org/isbn/<isbn13>`); không có ISBN tự tạo. Ảnh bìa là ảnh minh họa, không phải bìa thật. Giá và tồn là số liệu demo. Tồn ban đầu được ghi vào sổ kho bằng chứng từ `SEED-OPENING-BALANCE`, tách biệt với phiếu nhập hàng thật. 60 đầu sách mẫu của bản baseline không được dùng lại vì phần lớn ISBN sai checksum và không có nguồn (xem `docs/P6_03_ISBN_MAPPING.md`).

---

## 5. Hướng dẫn Public Internet với `ngrok` & Kiểm thử VNPay Sandbox

Trước khi mở đường hầm: dùng `.env` sinh bằng script trên volume mới, điền khóa VNPay Sandbox của nhóm, và tắt `ngrok` ngay sau khi demo.

1. Mở đường hầm tới cổng API Gateway (`8080`):
   ```powershell
   ngrok http 8080
   ```
2. Sao chép địa chỉ HTTPS do `ngrok` cấp (ví dụ `https://bookstore3p.ngrok-free.app`) và cập nhật vào `.env`:
   ```env
   PUBLIC_BASE_URL=https://bookstore3p.ngrok-free.app
   VNPAY_RETURN_URL=${PUBLIC_BASE_URL}/payment-result.html
   VNPAY_IPN_URL=${PUBLIC_BASE_URL}/api/v1/payments/vnpay/ipn
   ```
3. Khởi động lại container `payment-service` để nhận URL mới:
   ```powershell
   docker compose up -d payment-service
   ```
4. Truy cập cửa hàng qua URL `ngrok` (nếu trình duyệt gặp cảnh báo ngrok free, bấm **Visit Site**), đặt đơn hàng chọn **VNPay Sandbox**, thực hiện thanh toán bằng thẻ test NCB của VNPay Sandbox → trình duyệt tự động quay về `/payment-result.html` xác thực chữ ký `HMAC-SHA512`, chuyển đơn sang `CONFIRMED` và tự động tạo vận đơn bên `Shipping Service`.

---

## 6. Chạy kiểm thử tự động E2E (`pytest`)

Khi toàn bộ stack Docker đang chạy và `http://localhost:8080/gateway/health` sẵn sàng:

```powershell
pip install -r tests/requirements.txt
pytest -v
```

Tùy chọn chỉ định URL Gateway khác (ví dụ qua `ngrok`):

```powershell
$env:GATEWAY_BASE_URL="http://localhost:8080"
pytest -v
```

Bộ test đọc `SEED_ADMIN_PASSWORD` và `VNPAY_HASH_SECRET` từ `.env`. Khi chưa cấu hình VNPay, các test giả lập callback VNPay được đánh dấu `SKIPPED`. Để chạy đủ, dùng một môi trường test riêng có khóa VNPay giả và trỏ tới tệp cấu hình của môi trường đó:

```powershell
$env:TEST_ENV_FILE="C:\duong-dan\test.env"
```

Không dùng khóa giả này cho môi trường demo công khai.
