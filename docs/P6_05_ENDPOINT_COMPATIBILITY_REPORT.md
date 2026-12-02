# P6-05 — Bản sửa tương thích endpoint VNPay Sandbox

Kết quả merchant mới ngày 02/12/2026 nằm trong [báo cáo nghiệm thu P6-05](P6_05_FINAL_ACCEPTANCE_REPORT.md). Hướng dẫn chuẩn bị stack và các ca kiểm trong tài liệu này được giữ để truy vết.

## 1. Tóm tắt

Payment Service chấp nhận chính xác hai URL PAY của Sandbox. URL cũ tiếp tục là mặc định. Operator có thể dùng URL PAY mới được VNPay cấp qua email bằng cách cấu hình ở mục 11. QueryDR tiếp tục dùng endpoint Sandbox hiện hành với `VNPAY_QUERYDR_TRUSTED=false`. Kết quả cục bộ ở mục 8 và bằng chứng còn thiếu ở mục 10 và 14.

## 2. Trạng thái repository

- Trước bản sửa, `main` ở `e453b4aeee07d3c7272eddbf508b56e6f2faf4f0`, đi trước `origin/main` sáu commit. Working tree đã chứa triển khai P6-05 và closure C01-R–C04-R chưa commit. Báo cáo trước ghi 417 collected, 415 PASS, 2 strict XFAIL Shipping, 0 FAIL, 0 SKIP.
- Sau bản sửa, HEAD và nhánh giữ nguyên. Những thay đổi P6-05 đã có vẫn nằm trong working tree, gồm ca TX1 cạnh tranh, bằng chứng thời điểm hủy COD ở C03-R và bản sửa XML ERD-04. Bản sửa hiện tại chạy trên Docker project `bs3p-p605-endpointfix` riêng. Stack `bs3p-p605-sandbox-review` và các volume hiện có được giữ nguyên. [Báo cáo P6-05 và closure](P6_05_VERIFICATION_REPORT.md)

## 3. Nguyên nhân đã xác minh

`payment_url()` lấy endpoint từ `settings.vnpay_payment_url`, nhưng Payment Settings trước đây chỉ chấp nhận đúng `https://sandbox.vnpayment.vn/paymentv2/vpcpay.html`. Startup từ chối URL mà merchant mới nhận được, `https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html`. Đây là lỗi tương thích ở bước xác thực cấu hình.

Operator báo merchant Seminar trả mã 71, “Website này chưa được phê duyệt”, và chưa khôi phục quyền quản trị. Tình trạng đăng ký của merchant cũ chưa được xác minh. Địa chỉ PAY mới trong báo cáo này dựa trên email cấp merchant do operator xác nhận.

## 4. Triển khai

- `vnpay.py` giữ `PAY_URL` cũ và định nghĩa `PAY_URLS` dưới dạng `frozenset` chứa hai URL nguyên vẹn. `config.py` so khớp toàn bộ chuỗi khi nạp Settings. Trình tạo PAY tiếp tục ghép endpoint đã xác thực với query được canonicalize và ký HMAC-SHA512.
- QueryDR vẫn trỏ đến `https://sandbox.vnpayment.vn/merchant_webapi/api/transaction`. Test profile vẫn đòi merchant và khóa chuyên dùng cho test cùng endpoint mock chính xác. Base Compose đặt profile Payment thành `false`, còn overlay hồi quy đặt `true` và trỏ đến mock. Giữ nguyên mặc định trust và xác minh phản hồi QueryDR. [Đặc tả QueryDR của VNPay](https://sandbox.vnpayment.vn/apis/docs/truy-van-hoan-tien/querydr%26refund.html)

## 5. Tệp thay đổi trong bản sửa

| Tệp | Lý do |
|---|---|
| `services/payment-service/app/vnpay.py` và `app/config.py` | Danh sách hai URL PAY bất biến và kiểm tra chính xác tại biên cấu hình |
| `docker-compose.yml` và `.env.example` | Cố định Payment test profile ở base Compose và ghi cách chọn PAY mới |
| `tests/p605/test_endpoint_config.py` | Kiểm tra giá trị mặc định, URL hợp lệ và bị từ chối, cô lập QueryDR |
| `tests/p605/test_vnpay_vectors.py` và `tests/test_04_vnpay_flow.py` | Kiểm tra URL và chữ ký cho cả hai host, xác thực endpoint mà checkout thực sự trả về |
| `docs/BUSINESS_RULES.md`, `DESIGN_DECISIONS.md`, `DESIGN_REVIEW_GATE.md`, `API_SPECIFICATION.md`, `MICROSERVICES_ARCHITECTURE.md` | Đồng bộ D-58, giới hạn endpoint và cách dùng QueryDR |
| `docs/IMPLEMENTATION_PLAN.md`, `P6_05_PRE_IMPLEMENTATION_REVIEW.md`, `P6_05_VERIFICATION_REPORT.md`, `PROGRESS.md` và báo cáo này | Truy vết thay đổi, tách bằng chứng lịch sử và cập nhật bàn giao |

## 6. Ảnh hưởng đến kiến trúc và nghiệp vụ

Luồng Seminar vẫn dùng Python/FastAPI, HMAC-SHA512, PAY, Return và IPN. Gateway, frontend, hợp đồng API và schema giữ nguyên. Checkout và trang đơn hàng dùng liên kết từ backend. Return đọc kết quả và tra cứu có giới hạn, còn IPN xác minh và áp dụng kết quả từ VNPay. Các test hồi quy bao phủ idempotency, hạn thanh toán, đối soát, late payment, hoàn tiền mô phỏng, RBAC, xác thực nội bộ, stock/voucher, Durable Outbox và Saga. D-47 tiếp tục chỉ bật consumer `catalog,notification,payment` trong buổi Sandbox.

## 7. Test matrix

| Phạm vi | Bằng chứng tập trung |
|---|---|
| Hai PAY endpoint, mặc định cũ, biến thể URL và cô lập QueryDR | `tests/p605/test_endpoint_config.py`, `test_vnpay_vectors.py` và kiểm tra cấu hình Compose |
| Checkout, Return chỉ đọc, IPN hợp lệ/sai chữ ký, tham số lặp, binding, IPN cạnh tranh và xử lý trùng | `tests/test_04_vnpay_flow.py`, `tests/p605/test_payment_e2e.py` |
| Claim QueryDR qua S5, Admin và worker, 91/94, late payment, hết hạn, refund mô phỏng, phục hồi Outbox | `tests/p605` và `tests/p604/test_saga.py`, gồm closure cạnh tranh TX1 |
| Quyền khách/Admin, quyền nội bộ, chặn Gateway, IDOR, raw secret và idempotency | `tests/gateway`, các test Auth/IDOR/idempotency cấp root và các ca Payment liên quan |
| Vòng đời COD, checkout VNPay, stock, voucher, Notification và migration closure | Các ca trong `tests/p604`, `tests/p602/test_notification_api.py`, `tests/test_03_order_cod_lifecycle.py`, `tests/db/test_payment_migration.py` và Payment Alembic roundtrip trong `tests/db/test_migrations.py` |
| Checkout, Orders, Payment Result, Admin trên frontend | Kiểm cú pháp Node và thực thi luồng với DOM/API giả lập trong VM, không gửi HTTP |

## 8. Kết quả kiểm thử thực tế

| Lượt | Collected | PASS | FAIL | ERROR | SKIP | XFAIL | Thời gian | Exit |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| Focused pytest trên `bs3p-p605-endpointfix` | 180 | 136 | 1 | 41 | 0 | 2 strict | 846,76 giây | 1 |
| Chạy lại S5 và sáu module P6-04 | 45 | 44 | 1 | 0 | 0 | 0 | 369,23 giây | 1 |
| Chạy lại ca reservation ID của đơn legacy với `PYTHONPATH=shared` | 1 | 1 | 0 | 0 | 0 | 0 | 7,57 giây | 0 |
| Full regression trước closure, bằng chứng lịch sử | 417 | 415 | 0 | 0 | 0 | 2 strict | 2029,08 giây | 0 |

Lượt đầu, ca mất Payment đã xác nhận Order hủy sau thời gian ân hạn nhưng lần đọc tồn từ Catalog qua Gateway bị `ReadTimeout`. Sau ca Gateway thay Catalog bằng container kiểm header, API tạo danh mục trả `502`. Fixture tham chiếu dùng chung gặp lỗi giải mã JSON, gây 41 lỗi thiết lập test P6-04. Sau khi khởi động lại riêng Gateway test, ca S5 và 43 ca P6-04 đạt. Ca reservation ID đơn legacy thiếu `bookstore_shared` trong đường dẫn Python của runner. Ca này đạt khi chạy lại với `PYTHONPATH` trỏ đến `shared`. Các assertion và timeout kiểm thử giữ nguyên. Các ca lỗi của lượt đầu đều có lượt kiểm lại đạt và log từng lượt được giữ riêng.

- Kiểm tra Compose qua giá trị đã resolve **PASS**, exit 0, 18,51 giây. Base không có QueryDR mock và ép profile Payment tắt kể cả khi shell đặt `PAYMENT_TEST_PROFILE=true`. Overlay test chọn mock và Mailpit. Cả hai giữ đúng PAY mới. Lượt kiểm cấu hình đầu tiên thất bại vì dùng thao tác xóa biến môi trường để lại giá trị rỗng trong PowerShell. Chạy lại thành công với `Remove-Item Env:…`, cũng là lệnh dùng ở mục 11.
- Kiểm tra frontend **PASS**, exit 0, 1,16 giây. Bốn module qua kiểm cú pháp, hai URL PAY qua Checkout và retry, Return xóa query khỏi thanh địa chỉ và chỉ gọi GET, Admin đọc đúng queue.
- Hướng dẫn operator **PASS** khi phân tích cú pháp chín khối PowerShell. Hai bộ truy vấn thu bằng chứng chạy thành công trong transaction chỉ đọc trên Payment DB và Order DB của stack test, exit 0, 0,83 giây.
- Các lượt pytest chạy lần lượt với một tiến trình, dữ liệu và khóa test riêng, QueryDR mock và Mailpit. Mock bật trust để kiểm các nhánh áp dụng phản hồi đã xác minh. Kiểm tra base Compose xác nhận trust mặc định tắt. Các kiểm tra Node và Compose chạy riêng, không cộng vào số pytest. Log cục bộ trong `evidence/p6-05/endpoint_fix_*.log`. Theo phạm vi đã duyệt, hoãn chạy lại full regression đến cổng nghiệm thu sau Sandbox thật.

## 9. Bằng chứng bảo mật

- So khớp PAY nguyên vẹn từ chối HTTP, Production, domain giả, userinfo, cổng tùy biến kể cả `443` tường minh, sai path, query, fragment và khoảng trắng. QueryDR từ chối URL suy đoán trên host PAY mới và từ chối mock ngoài test profile. Các test tự động không gửi request tới VNPay thật.
- Trong lượt này chỉ dùng cấu hình giả chỉ định rõ. Nhật ký closure trước ghi nhận việc cấu hình mặc định từng gián tiếp đọc tệp `.env` trong một lượt lịch sử. Fixture hiện yêu cầu `TEST_ENV_FILE`, từ chối `.env`/`.env.demo` và đòi khóa test. [Ghi nhận và biện pháp ở closure C01-R](P6_05_VERIFICATION_REPORT.md)
- Giữ nguyên dữ liệu legacy, volume Sandbox review và các volume được bảo vệ `bs3p-sectest_postgres_data`, `bs3p-p600-legacy-copy`, `bs3p-demo_postgres_data`, `bs3p-p604-closure-final-postgres`. Bước operator dưới đây tạo project và volume riêng.

## 10. Hạng mục còn tồn đọng

- Chưa chạy V00–V11 với merchant mới. Chưa có bằng chứng chấp nhận PAY và Return của merchant mới, IPN thật và Order Outbox, retry thật, hoặc QueryDR phản hồi có chữ ký và ràng buộc phù hợp. Khả năng dùng endpoint QueryDR hiện tại với merchant mới vẫn mở. Giữ trust tắt.
- **AC-MIG-01 NOT PASSED.** Hai bản ghi COD PAID trong bản sao legacy vẫn thiếu bằng chứng Shipping được duyệt. Ca migration cục bộ của closure không thay thế nghiệm thu liên service.
- ERD-04 đã có sửa XML ở C04-R. Các bản xuất ERD-00, ERD-04, SEQ-04 và PDF ERD/Architecture vẫn **NOT VERIFIED** ở mức render và kiểm hình. Hai ca strict XFAIL chỉ thuộc phạm vi Shipping chưa hoàn thành. [Chi tiết closure và tên bản xuất](P6_05_VERIFICATION_REPORT.md)

## 11. PowerShell cho operator

Chạy trong một cửa sổ Windows PowerShell riêng trên máy chạy Docker Desktop.

### 11.1. Tạo cấu hình và nhập thông tin merchant

~~~powershell
Set-Location 'C:\Nam3 HK1\Kien Truc Huong Vu\SOA-Final-Project'
$project = 'bs3p-p605-merchant2'
$public = 'https://tactful-bubbly-scenic.ngrok-free.dev'
$reviewDir = Join-Path $env:USERPROFILE $project
$reviewConfig = Join-Path $reviewDir 'sandbox.env'
if (Test-Path -LiteralPath $reviewConfig) {
    throw 'Tep Sandbox da ton tai. Chon thu muc moi cho mot lan khoi tao sach.'
}
New-Item -ItemType Directory -Path $reviewDir -Force | Out-Null
powershell -NoProfile -ExecutionPolicy Bypass -File infra\scripts\generate-env.ps1 -OutputPath $reviewConfig
if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $reviewConfig)) {
    throw 'Khong tao duoc tep cau hinh.'
}

$settings = [ordered]@{
    P605_STACK_PREFIX = $project
    GATEWAY_PORT = '8080'
    MAILPIT_UI_PORT = '8026'
    PUBLIC_BASE_URL = $public
    VNPAY_RETURN_URL = "$public/payment-result.html"
    VNPAY_IPN_URL = "$public/api/v1/payments/vnpay/ipn"
    VNPAY_PAYMENT_URL = 'https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html'
    VNPAY_QUERY_URL = 'https://sandbox.vnpayment.vn/merchant_webapi/api/transaction'
    VNPAY_CHECKOUT_ENABLED = 'true'
    VNPAY_QUERYDR_TRUSTED = 'false'
    PAYMENT_TEST_PROFILE = 'false'
    PAYMENT_EXPIRY_ENABLED = 'true'
    ORDER_TEST_FAULTS_ENABLED = 'false'
    ORDER_OUTBOX_DESTINATIONS = 'catalog,notification,payment'
    ORDER_OUTBOX_ALLOW_DISABLED_CONSUMERS = 'true'
    SMTP_HOST = 'mailpit'
    SMTP_PORT = '1025'
    SMTP_STARTTLS = 'false'
    SMTP_USERNAME = ''
    SMTP_PASSWORD = ''
    SMTP_FROM = 'review@bookstore3p.test'
    SMTP_ALLOWED_RECIPIENTS = ''
}
$lines = @([IO.File]::ReadAllLines($reviewConfig) | Where-Object {
    $_ -notmatch '^([A-Z_][A-Z0-9_]*)=' -or -not $settings.Contains($Matches[1])
})
foreach ($key in $settings.Keys) { $lines += "$key=$($settings[$key])" }
[IO.File]::WriteAllLines($reviewConfig, [string[]]$lines, (New-Object Text.UTF8Encoding($false)))
foreach ($line in $lines) {
    if ($line -match '^([A-Z_][A-Z0-9_]*)=') {
        Remove-Item -LiteralPath "Env:$($Matches[1])" -ErrorAction SilentlyContinue
    }
}
Remove-Variable lines
Remove-Item -LiteralPath Env:COMPOSE_PROFILES -ErrorAction SilentlyContinue
notepad.exe $reviewConfig
~~~

Điền trực tiếp `VNPAY_TMN_CODE=` và `VNPAY_HASH_SECRET=` của merchant mới trong Notepad, sau đó lưu và đóng. Giữ tệp ngoài repository và không chia sẻ. Compose ưu tiên biến shell hơn env-file, kể cả `PUBLIC_BASE_URL`. Khối trên xóa các override trong phiên hiện tại trước khi nhập credentials. Thư buổi kiểm này vào Mailpit cục bộ.

### 11.2. Kiểm tra cổng, project và volume

~~~powershell
$dc = @('compose', '--env-file', $reviewConfig, '-p', $project,
        '-f', 'docker-compose.yml', '-f', 'infra/testing/compose.p605-local.yml')
docker @dc config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Compose config khong hop le.' }

docker ps -a --filter "label=com.docker.compose.project=$project" --format '{{.Names}}'
docker volume ls --filter "label=com.docker.compose.project=$project" --format '{{.Name}}'
docker ps --filter publish=8080 --format '{{.Names}} {{.Ports}}'
Get-NetTCPConnection -LocalPort 8080,8026 -State Listen -ErrorAction SilentlyContinue
~~~

Ở lần khởi tạo đầu tiên, project mới chưa có container hay volume. Nếu đã có dữ liệu dưới tên đó, chọn tên project mới và đồng bộ `P605_STACK_PREFIX` trước khi chạy. Giữ một database riêng cho merchant mới và bảo toàn volume legacy, test và Sandbox review.

Nếu cổng 8080 do đúng Gateway review cũ giữ và buổi review cũ đã kết thúc, operator có thể dừng riêng container đó. Kiểm tên trước khi nhập lệnh dừng.

~~~powershell
$oldGateway = @(docker ps --filter publish=8080 `
    --filter 'label=com.docker.compose.project=bs3p-p605-sandbox-review' `
    --filter 'label=com.docker.compose.service=api-gateway' --format '{{.Names}}')
$oldGateway
if ($oldGateway.Count -eq 1 -and $oldGateway[0] -ceq 'bs3p-p605-sandbox-review-api-gateway') {
    docker stop $oldGateway[0]
}
Get-NetTCPConnection -LocalPort 8080,8026 -State Listen -ErrorAction SilentlyContinue
~~~

Nếu cổng do thành phần khác giữ, chọn cổng loopback trống trong `GATEWAY_PORT` hoặc `MAILPIT_UI_PORT` và dùng cổng Gateway đó cho ngrok ở mục 11.4. Các URL HTTPS công khai giữ nguyên.

### 11.3. Build, health và kiểm tra runtime

~~~powershell
docker @dc up -d --build --wait --wait-timeout 150 api-gateway notification-service mailpit
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose chua dat health.' }
docker @dc ps --format 'table {{.Name}}\t{{.Status}}\t{{.Ports}}'
docker @dc exec -T postgres psql -U bookstore_admin -d payment_db -X -v ON_ERROR_STOP=1 -Atc 'SELECT version_num FROM alembic_version;'
if ($LASTEXITCODE -ne 0) { throw 'Khong doc duoc Payment migration.' }
~~~

Payment migration phải là `0003_contract`. Gateway, service có healthcheck và Postgres phải healthy. Mailpit chạy theo tên service được yêu cầu riêng. Chỉ Gateway và Mailpit được publish ra loopback trong stack này. Các lệnh dùng base và `compose.p605-local.yml`. Trong `ps` không có `vnpay-query-mock`.

~~~powershell
@'
from app.config import get_settings
s = get_settings()
base = "https://tactful-bubbly-scenic.ngrok-free.dev"
assert s.vnpay_configured
assert not s.payment_test_profile and not s.vnpay_querydr_trusted
assert s.vnpay_payment_url == "https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html"
assert s.vnpay_query_url == "https://sandbox.vnpayment.vn/merchant_webapi/api/transaction"
assert s.public_base_url == base
assert s.vnpay_return_url == base + "/payment-result.html"
assert s.vnpay_ipn_url == base + "/api/v1/payments/vnpay/ipn"
print("Payment: merchant configured, exact endpoints and callbacks, test and trust disabled")
'@ | docker @dc exec -T payment-service python -
if ($LASTEXITCODE -ne 0) { throw 'Payment runtime config khong khop.' }

@'
from app.config import get_settings
s = get_settings()
assert s.vnpay_checkout_enabled and s.payment_expiry_enabled and not s.test_faults_enabled
assert set(s.enabled_destinations) == {"catalog", "notification", "payment"}
assert s.deferred_destinations == {"shipping"}
print("Order: checkout and expiry enabled, fault injection disabled, D-47 verified")
'@ | docker @dc exec -T order-service python -
if ($LASTEXITCODE -ne 0) { throw 'Order runtime config khong khop.' }
~~~

### 11.4. HTTPS và Gateway

Trong cửa sổ khác, operator dùng agent ngrok đã xác thực của mình. Tắt ghi toàn bộ request ở ngrok Dashboard nếu đang bật và dùng `--inspect=false` cho agent. Chỉ forward Gateway loopback. [Tài liệu ngrok CLI](https://ngrok.com/docs/gateway/agent/cli)

~~~powershell
ngrok http http://127.0.0.1:8080 --url https://tactful-bubbly-scenic.ngrok-free.dev --inspect=false
~~~

Quay lại cửa sổ PowerShell của project và kiểm tra:

~~~powershell
$probeHeaders = @{ 'ngrok-skip-browser-warning' = '1' }
$health = Invoke-WebRequest -UseBasicParsing -Uri "$public/gateway/health" -Headers $probeHeaders
$page = Invoke-WebRequest -UseBasicParsing -Uri "$public/payment-result.html" -Headers $probeHeaders
$ipn = Invoke-RestMethod -Uri "$public/api/v1/payments/vnpay/ipn" -Headers $probeHeaders
$internal = curl.exe --silent --show-error --output NUL --write-out '%{http_code}' `
    -H 'ngrok-skip-browser-warning: 1' "$public/internal/payment-attempts"
if ($health.StatusCode -ne 200 -or $page.StatusCode -ne 200 -or
    $ipn.RspCode -cne '97' -or "$internal" -cne '403') {
    throw 'Kiem tra Gateway cong khai chua dat.'
}
'Gateway HTTPS OK, Return page 200, unsigned IPN 97, internal API 403'
~~~

IPN `97` xác nhận route công khai từ chối callback thiếu chữ ký. V01 mới xác nhận được IPN thật. Nếu ngrok hiện trang cảnh báo ở trình duyệt, operator xử lý ở trình duyệt trước khi đăng nhập. Dùng cùng origin HTTPS cho đăng nhập, Checkout và Return để dùng cookie Secure. Mở Mailpit ở `http://127.0.0.1:8026` nếu kiểm thông báo.

## 12. Kiểm thử VNPay Sandbox thật

Dùng thẻ test chính thức và dữ liệu demo của stack mới. Đăng nhập khách `khachhang@bookstore3p.vn` từ URL HTTPS bằng `SEED_CUSTOMER_PASSWORD` trong tệp riêng. Thêm địa chỉ giao hàng demo. Ghi giờ, mã đơn và mã kết quả. Giữ URL ký, payload nguyên gốc, JWT và thông tin thẻ ngoài artifact. [Dữ liệu thẻ test chính thức của VNPay](https://sandbox.vnpayment.vn/apis/vnpay-demo/)

### 12.1. Bằng chứng và QueryDR qua Admin

Các truy vấn chỉ đọc cột cần kiểm. `bs3p_code` ở Return và IPN là mã do BookStore3P trả. Với QueryDR, nó lưu mã phản hồi VNPay khi chữ ký hợp lệ. Callback thiếu chữ ký có thể chưa gắn được `attempt_id`.

~~~powershell
$paymentAudit = @'
SELECT p.order_code, p.id AS attempt_id, p.amount, p.status, p.paid_at, p.expires_at,
       p.last_query_at, p.next_query_at, l.event_type, l.signature_valid,
       l.response_code AS bs3p_code, l.raw_payload->>'vnp_ResponseCode' AS vnp_code,
       l.raw_payload->>'vnp_TransactionStatus' AS vnp_status, l.result_status, l.note, l.created_at
FROM payment_logs l LEFT JOIN payment_attempts p ON p.id = l.attempt_id
WHERE p.txn_ref LIKE 'BS3P%' OR (l.attempt_id IS NULL AND l.event_type IN ('RETURN','IPN'))
ORDER BY l.id DESC LIMIT 40;
SELECT p.order_code, p.id AS attempt_id, p.status, p.expires_at, p.next_query_at
FROM payment_attempts p WHERE p.txn_ref LIKE 'BS3P%' ORDER BY p.created_at DESC LIMIT 12;
SELECT p.order_code, e.event_type, e.destination, e.status,
       e.payload->>'evidence' AS evidence_source, count(*) AS events
FROM outbox_events e JOIN payment_attempts p ON p.id::text = e.payload->>'attempt_id'
WHERE e.event_type = 'ATTEMPT_PAID'
GROUP BY p.order_code, e.event_type, e.destination, e.status, e.payload->>'evidence';
WITH observations AS (
    SELECT DISTINCT attempt_id, raw_payload->>'vnp_TransactionNo' AS provider_number
    FROM payment_logs
    WHERE event_type = 'IPN' AND signature_valid AND attempt_id IS NOT NULL
      AND raw_payload->>'vnp_ResponseCode' = '00' AND raw_payload->>'vnp_TransactionStatus' = '00'
      AND raw_payload ? 'vnp_TransactionNo'
)
SELECT count(*) AS attempt_number_pairs, count(DISTINCT attempt_id) AS attempts,
       count(DISTINCT provider_number) AS unique_provider_numbers FROM observations;
'@
$orderAudit = @'
SELECT order_code, status, payment_status, cancel_reason_code, updated_at
FROM orders WHERE payment_method = 'VNPAY' ORDER BY created_at DESC LIMIT 12;
SELECT o.order_code, e.event_type, e.destination, e.status, count(*) AS events
FROM outbox_events e JOIN orders o ON o.id = e.aggregate_id
WHERE o.payment_method = 'VNPAY' AND e.event_type IN ('CREATE_SHIPMENT','PAYMENT_CONFIRMED')
GROUP BY o.order_code, e.event_type, e.destination, e.status;
'@
function Save-Evidence([ValidatePattern('^v[0-9]{2}(-[a-z0-9]+)?$')][string]$Name) {
    $file = Join-Path $reviewDir "$Name.txt"
    $paymentAudit | docker @dc exec -T postgres psql -U bookstore_admin -d payment_db -X -v ON_ERROR_STOP=1 | Out-File -Encoding utf8 $file
    if ($LASTEXITCODE -ne 0) { throw 'Payment audit failed.' }
    $orderAudit | docker @dc exec -T postgres psql -U bookstore_admin -d order_db -X -v ON_ERROR_STOP=1 | Out-File -Encoding utf8 -Append $file
    if ($LASTEXITCODE -ne 0) { throw 'Order audit failed.' }
    Get-Content -LiteralPath $file
}
~~~

Khi cần V05/V06/V11, đăng nhập Admin qua loopback trong cùng cửa sổ. Khối lệnh giữ access token trong bộ nhớ. Nếu hết phiên, chạy lại khối đăng nhập. Đặt `$local` theo cổng Gateway thực tế.

~~~powershell
$local = 'http://127.0.0.1:8080'
$seedLine = Get-Content -LiteralPath $reviewConfig | Where-Object { $_ -like 'SEED_ADMIN_PASSWORD=*' }
$adminLogin = Invoke-RestMethod -Method Post -Uri "$local/api/v1/auth/login" -ContentType 'application/json' -Body (@{
    email = 'admin@bookstore3p.vn'
    password = ($seedLine -split '=', 2)[1]
} | ConvertTo-Json)
$adminHeaders = @{ Authorization = "Bearer $($adminLogin.access_token)" }
Remove-Variable seedLine, adminLogin

function Invoke-Reconcile([guid]$AttemptId) {
    try {
        Invoke-RestMethod -Method Post -Uri "$local/api/v1/admin/payments/attempts/$AttemptId/reconcile" -Headers $adminHeaders |
            Select-Object status, querydr
    } catch {
        if (!$_.Exception.Response) { throw 'Khong ket noi duoc Gateway cuc bo.' }
        $statusCode = [int]$_.Exception.Response.StatusCode
        if ($statusCode -eq 502) { "HTTP 502 VNPAY_NO_RESULT"; return }
        "HTTP $statusCode"
    }
}
~~~

### 12.2. Kịch bản và tiêu chí

| Mã | Thao tác | Bằng chứng cần ghi |
|---|---|---|
| V00 | Checkout một đơn VNPay từ website HTTPS | Trang PAY mở ở đúng `https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html`, có attempt mới. Ghi host/path và mã đơn, bỏ query |
| V01 | Thanh toán bằng ca NCB thành công rồi chạy `Save-Evidence 'v01'` | IPN khớp chữ ký, merchant, attempt và số tiền, `vnp_code/vnp_status = 00/00`. Payment `PAID` có `paid_at`, một `ATTEMPT_PAID`, Order `CONFIRMED/PAID`, một `PAYMENT_CONFIRMED` và `CREATE_SHIPMENT` đang chờ theo D-47. Nếu kiểm thư, Mailpit nhận đúng một thông báo |
| V02 | Đối chiếu Return V01 với dấu thời gian IPN, `Save-Evidence 'v02'` | Return về đúng HTTPS, dòng `RETURN` có chữ ký hợp lệ và khớp ref/số tiền. UI có thể đang xác nhận trước IPN hoặc đã thanh toán sau IPN. Xác nhận `ATTEMPT_PAID` từ kết quả ghi nhận và Return chỉ đọc |
| V03 | Tạo đơn khác, chọn Hủy tại VNPay, `Save-Evidence 'v03'` | Ghi mã thực tế, thường là `24`. IPN hủy hợp lệ có thể chuyển attempt sang `FAILED` trong khi đơn vẫn chờ. Nếu chỉ có Return hủy, ghi trạng thái quan sát được |
| V04 | Quan sát VNPay tự gửi lại IPN hoặc dùng chức năng Sandbox nếu merchant có quyền, `Save-Evidence 'v04'` | IPN trùng trả `02`, không thêm `ATTEMPT_PAID` hoặc `PAYMENT_CONFIRMED`. Nếu provider không gửi lại, giữ NOT VERIFIED |
| V05 | Sau V01, xem trang kết quả đã gọi QueryDR khi attempt còn mở chưa. Nếu đã thanh toán tại VNPay và attempt còn đủ điều kiện, gọi `Invoke-Reconcile '<attempt_id>'` rồi `Save-Evidence 'v05'` | Thấy chữ ký hợp lệ, khớp merchant/ref/amount và `00/00`. `UNTRUSTED` là kết quả mong đợi khi trust tắt và trạng thái chưa đổi trong lúc chờ kết quả. `502 VNPAY_NO_RESULT` có thể đi cùng phản hồi ký hợp lệ. Chỉ có HTTP 200, chữ ký sai hoặc thiếu binding chưa đủ. Nếu IPN đã đưa attempt sang `PAID`, claim chuẩn sẽ bỏ qua và V05 vẫn thiếu bằng chứng |
| V06 | Trong DevTools Network request blocking, chặn đúng host/path PAY mới rồi Checkout đơn riêng. Bỏ chặn sau khi PAY không tải, lấy ID với `Save-Evidence 'v06-before'`, gọi Admin, rồi `Save-Evidence 'v06'` | TxnRef BookStore3P chưa tới PAY. Nếu provider trả `91` có chữ ký, kiểm trạng thái còn chờ trước hạn. Ghi mã quan sát được |
| V07 | Mở PAY của đơn riêng, chờ qua `vnp_ExpireDate` rồi thử tiếp tục bằng thẻ test | Kiểm giả định A-05. Nếu provider từ chối, ghi mã. Nếu IPN tiền đến muộn, đối chiếu Payment/Order và refund request mô phỏng theo D-56 |
| V08 | Trong DevTools, sửa một chữ số `vnp_Amount` của Return giao dịch test, giữ nguyên chữ ký, gọi một lần và chạy `Save-Evidence 'v08'` | `400 INVALID_SIGNATURE`, dòng `RETURN` có `signature_valid = false` và mã `97`. Trạng thái không đổi. Xóa URL tạm và không lưu URL ký |
| V09 | Kiểm ngưỡng 5.000 đ qua ca Checkout regression. Phí giao hàng demo khiến UI không tạo được đơn 4.999 đ | VNPay không khả dụng dưới ngưỡng và API từ chối đặt. Ghi phần UI/provider chưa kiểm trực tiếp |
| V10 | Hoàn tất nhiều giao dịch test độc lập rồi chạy `Save-Evidence 'v10'` | Số giao dịch là duy nhất trong mẫu. Ghi số lượng và chênh lệch nếu có. E-28 cần thêm bằng chứng provider để kết luận phạm vi rộng hơn |
| V11 | Chọn attempt còn đủ điều kiện sau V05 hoặc V06. Sau ít nhất 30 giây và khi `next_query_at` cho phép, gọi lại trước mốc 5 phút. Chạy `Save-Evidence 'v11'` | Nếu nhận `94` có chữ ký, lịch lùi ít nhất 5 phút và trạng thái không đổi trước hạn. Ghi mã thực tế. Nếu attempt đã đóng hoặc được hẹn sau khung kiểm, giữ phần chưa quan sát ở NOT VERIFIED |

Nếu merchant mới bị từ chối ở endpoint QueryDR hiện hành hoặc V05 thiếu bằng chứng do IPN tới trước claim, gửi reviewer mã và dấu thời gian đã lọc để chọn bước xác minh tiếp theo. Chỉ đề xuất bật trust sau khi xác minh chữ ký, binding và có quyết định review. Dừng tunnel sau buổi kiểm, xóa token khỏi phiên bằng `Remove-Variable adminHeaders` nếu đã đăng nhập, và giữ volume để đối soát.

## 13. Đánh giá

**Bản sửa endpoint đạt focused regression sau các lượt chạy lại. P6-05 đề xuất CONDITIONAL PASS, chờ Architect review.** Bằng chứng cục bộ bao phủ cấu hình, chữ ký và nghiệp vụ với dữ liệu test. Khả năng chấp nhận merchant mới cần VNPay Sandbox thật.

## 14. Điều kiện đóng P6-05

1. Reviewer xác nhận bản sửa và kết quả focused regression trên working tree hiện tại. Operator vận hành stack mới và lưu bằng chứng PAY, Return, IPN, Order Outbox và QueryDR ở mục 12.
2. Ghi các ca provider chưa tái hiện được và xử lý blocker QueryDR nếu có. Giữ yêu cầu xác minh đầy đủ trước khi đổi policy trust.
3. Sau Sandbox thật, chạy full regression trên revision nghiệm thu. Xử lý AC-MIG-01 và bản xuất sơ đồ theo cổng đã xác định trong hồ sơ closure. [Báo cáo P6-05 và closure](P6_05_VERIFICATION_REPORT.md)

## 15. Kiểm soát thay đổi

Không commit, không push, không sửa repository gốc hoặc Seminar và chưa triển khai P6-06.
