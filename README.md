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
- **Windows**: nhấp đúp **[start-windows.bat](start-windows.bat)** để khởi chạy (tự sinh `.env` với mật khẩu ngẫu nhiên nếu chưa có, tự bật Docker Desktop nếu đang tắt, build stack mặc định và mở `http://localhost:8080`). Khi xong nhấp đúp **[stop-windows.bat](stop-windows.bat)** để tắt hệ thống.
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

Stack mặc định có 11 container, gồm Gateway, sáu microservice, PostgreSQL, Nginx exporter, Prometheus và Grafana. Khi khởi tạo volume mới, `infra/postgres/init-databases.sh` tạo sáu database và các role tương ứng. Các service chạy migration trước khi phục vụ và nạp dữ liệu mẫu theo profile đã chọn.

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
  - Notification Service: `http://localhost:8080/docs/notification`
- **Prometheus Targets**: `http://localhost:9090/targets` (kiểm tra đủ `7/7` targets trạng thái `UP`)
- **Grafana Monitoring**: `http://localhost:3000` (đăng nhập `admin` / giá trị `GRAFANA_ADMIN_PASSWORD` → Dashboards → `BookStore3P`)

Prometheus và Grafana chỉ lắng nghe trên `127.0.0.1`, không truy cập được từ máy khác trong mạng.

Đối với tích hợp P6-10, dùng một Compose project và tệp môi trường riêng cho QA. Thiết lập `ORDER_OUTBOX_DESTINATIONS=catalog,notification,payment,shipping` và `ORDER_OUTBOX_ALLOW_DISABLED_CONSUMERS=false`. Trên database demo mới, đặt `CATALOG_DEMO_PROFILE=true` để nạp 41 ấn bản đã kiểm chứng. Dùng Mailpit và khóa test cho tự động hóa. Môi trường merchant giữ `VNPAY_QUERYDR_TRUSTED=false`.

Stack QA P6-10 dùng `TEST_STACK_PREFIX` và `P605_STACK_PREFIX` cùng giá trị `bs3p-p610-qa`, với các cổng loopback riêng. Dùng `docker compose --env-file .env.p610.test -p bs3p-p610-qa -f docker-compose.yml -f infra/testing/compose.p605-local.yml -f infra/testing/compose.p605.yml -f infra/testing/compose.p606.yml --profile test up -d --build --wait`. Khi chạy pytest trên host, dùng `TEST_ENV_FILE` trỏ tới cấu hình QA, cung cấp các URL loopback cần cho fixtures và giữ các biến cấu hình runtime SMTP/Notification trong Compose. Thông số QA, kết quả và các bước nghiệm thu provider ở [báo cáo P6-10](docs/P6_10_VERIFICATION_REPORT.md).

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

### 5.1. Khởi chạy demo chính thức Phase 07

1. Cài Docker Desktop và Compose v2 có hỗ trợ `!reset` và `!override`. Chạy `docker version`, `docker ps` và kiểm đủ RAM, dung lượng đĩa. Giữ một stack demo và dừng QA đang rảnh bằng `docker compose ... stop` với đúng project. Khi Engine không phản hồi, lưu công việc và khởi động lại Docker Desktop thủ công vì thao tác này làm gián đoạn mọi stack. [Tài liệu Compose merge](https://docs.docker.com/reference/compose-file/merge/)
2. Tạo cấu hình riêng bằng `pwsh -NoProfile -File infra/scripts/generate-env.ps1 -OutputPath .env.phase07.demo`. Script sinh mật khẩu Admin, JWT, token nội bộ và mật khẩu database ngẫu nhiên. Dùng một project và volume mới cho bộ demo 41 sách. Điền các giá trị sau vào tệp riêng.
   ```env
   GATEWAY_PORT=19780
   PUBLIC_GATEWAY_PORT=19782
   PROMETHEUS_PORT=20790
   GRAFANA_PORT=14700
   CATALOG_DEMO_PROFILE=true
   ORDER_OUTBOX_DESTINATIONS=catalog,notification,payment,shipping
   ORDER_OUTBOX_ALLOW_DISABLED_CONSUMERS=false
   PUBLIC_BASE_URL=https://bookstore3p.ngrok-free.app
   VNPAY_RETURN_URL=${PUBLIC_BASE_URL}/payment-result.html
   VNPAY_IPN_URL=${PUBLIC_BASE_URL}/api/v1/payments/vnpay/ipn
   VNPAY_CHECKOUT_ENABLED=true
   PAYMENT_EXPIRY_ENABLED=true
   VNPAY_QUERYDR_TRUSTED=false
   ```
3. Dùng merchant Sandbox, URL PAY và tài khoản Gmail do nhóm vận hành sở hữu. Đăng ký URL IPN đúng domain với VNPay. Gmail dùng `smtp.gmail.com`, cổng `587`, STARTTLS và App Password. Gmail mặc định dùng allowlist địa chỉ cụ thể. Demo công khai có thể đặt `SMTP_ALLOW_PUBLIC_RECIPIENTS=true` khi dùng cổng Gateway 19782 đã bật giới hạn tần suất. Thành viên chỉ demo local có thể đổi `PUBLIC_BASE_URL` thành `http://127.0.0.1:19780`, để trống credentials Gmail/VNPay và tắt `VNPAY_CHECKOUT_ENABLED`. [Hướng dẫn Gmail SMTP](docs/GMAIL_SMTP_SETUP.md)
4. Build và khởi chạy. Khi dừng, dùng lại cùng bộ tham số. `stop` bảo toàn dữ liệu và lần `up` sau dùng lại volume của project đó.

   ```powershell
   docker compose --env-file .env.phase07.demo -p bs3p-phase07-demo -f docker-compose.yml -f compose.demo.yml up -d --build --wait
   docker compose --env-file .env.phase07.demo -p bs3p-phase07-demo -f docker-compose.yml -f compose.demo.yml ps
   docker compose --env-file .env.phase07.demo -p bs3p-phase07-demo -f docker-compose.yml -f compose.demo.yml stop
   ```

Website local và Swagger của sáu service dùng `http://127.0.0.1:19780`. Prometheus dùng `http://127.0.0.1:20790/targets` và Grafana dùng `http://127.0.0.1:14700`. Grafana có hai dashboard BookStore3P. PostgreSQL, Mailpit và cổng trực tiếp của service không được publish bởi stack demo.

### 5.2. Mở ngrok và kiểm phiên Sandbox

1. Kiểm `http://127.0.0.1:19782/gateway/health` trả 200. Cùng cổng đó, `/docs/auth`, `/openapi/auth.json`, `/internal/payments`, `/metrics` và `/stub_status` phải trả 403. Swagger local tại cổng 19780 vẫn trả 200. Đường hầm chỉ trỏ tới **19782**, nơi Gateway áp dụng danh sách route được phép.
2. Mở domain đã cấu hình với VNPay. Tắt inspect của agent và giữ chế độ ghi toàn bộ request tắt trong tài khoản ngrok. [ngrok Agent CLI](https://ngrok.com/docs/gateway/agent/cli)

   ```powershell
   ngrok http http://127.0.0.1:19782 --url https://bookstore3p.ngrok-free.app --inspect=false
   ```

3. Kiểm lại health, các URL bị chặn và IPN qua public HTTPS trước khi thanh toán. Mở storefront, đăng ký bằng địa chỉ email hợp lệ trong chế độ demo công khai, xác minh qua link email rồi đăng nhập. Đặt đơn VNPay và dùng dữ liệu thẻ Sandbox do VNPay cung cấp. Return kiểm chữ ký và đọc kết quả. IPN hợp lệ ghi nhận thanh toán để Order xác nhận đơn và gửi lệnh tạo vận đơn. Giữ bằng chứng trạng thái đã ẩn danh. Dừng ngrok bằng `Ctrl+C` sau khi demo.

Kịch bản bảo vệ dùng sổ địa chỉ hai cấp, tìm kiếm Phường/Xã theo Tỉnh/Thành phố, và nút **Đánh giá** trên từng sách trong chi tiết đơn đã giao. Bản demo đã đối chiếu một đơn VNPay Sandbox giao thành công và một đơn VNPay Sandbox hủy, hoàn tiền mô phỏng. Chủ dự án đã duyệt đóng Phase 07 với kết luận **CONDITIONAL PASS — READY FOR ACADEMIC DEMONSTRATION**. QueryDR thật tiếp tục BLOCKED, giữ trust tắt. AC-MIG-01 còn NOT PASSED. [Báo cáo nghiệm thu Phase 07](docs/PHASE_07_DEPLOYMENT_REPORT.md)

---

## 6. Chạy kiểm thử tự động E2E (`pytest`)

Khởi chạy stack QA riêng theo mục 4.1. Kiểm `/gateway/health`, Mailpit, mock QueryDR và các cổng loopback của QA trước khi chạy. Các fixture cần cấu hình QA, gồm `TEST_ENV_FILE`, `GATEWAY_BASE_URL`, `TEST_STACK_PREFIX`, các URL dịch vụ/Prometheus và `STACK_DB_ADMIN_URL`/`TARGET_DB_ADMIN_URL` của PostgreSQL QA.

```powershell
pip install -r tests/requirements.txt
$env:TEST_ENV_FILE = (Resolve-Path .env.p610.test).Path
$env:PYTHONPATH = (Resolve-Path shared).Path
python -m pytest -vv -ra tests
```

Trong shell pytest, đặt các biến URL, tên container và tiền tố QA mà fixtures cần. Giữ `SMTP_*` và `NOTIFY_*` trong cấu hình Compose để test in-process có thể kiểm giá trị mặc định. Khóa ký callback tự động có tiền tố `TESTONLY`. Credentials Gmail, merchant thật và các môi trường bên ngoài dành riêng cho demo có người vận hành.
