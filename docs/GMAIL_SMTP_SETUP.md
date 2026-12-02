# Cấu hình Gmail SMTP thật cho Notification Service (môi trường demo riêng)

Quyết định (Architect, 01/12/2026, cập nhật O-04 / BR-NTF-11): dùng **Gmail cá nhân do chủ dự án chọn** làm tài khoản gửi,
ngoại lệ chỉ cho **môi trường demo có kiểm soát**. Địa chỉ và App Password **chỉ** nằm trong file env của môi trường demo
(không commit), và **chỉ** truyền vào `notification-service`. Mailpit chỉ dùng cho test tự động (profile `test`).

Tài liệu này do nhóm phát triển viết và đối chiếu với `docker-compose.yml` ở P6-04.

**Kết quả chạy thật (human operator, 01/12/2026, stack `bs3p-demo`, localhost):** G-01, G-03, G-04a, G-04b, G-05 PASS; G-02/G-02b
PASS với hai sai khác so với bảng mục 4: dùng **quên mật khẩu** thay cho đăng ký tài khoản thứ hai, và lỗi quan sát được là
`SMTPServerDisconnected`, không phải `SMTP 535`. Chi tiết và phạm vi bằng chứng: [`PROGRESS.md`](PROGRESS.md) mục 5. Phần công khai
(ngrok, thiết bị khác) được theo dõi riêng trong báo cáo Phase 07.

## Phase 07 — Gmail cho khách đăng ký công khai

Trong cấu hình demo riêng, đặt `SMTP_ALLOW_PUBLIC_RECIPIENTS=true` để gửi tới địa chỉ email hợp lệ của khách qua luồng ứng dụng. Có thể giữ danh sách cũ trong file env để quay lại chế độ giới hạn bằng `SMTP_ALLOW_PUBLIC_RECIPIENTS=false`. Chế độ mặc định tiếp tục bắt buộc allowlist cụ thể khi dùng Gmail. QA dùng Mailpit với cờ `false` và vẫn có thể cấu hình allowlist khi cần.

Gmail vẫn yêu cầu cổng 587, STARTTLS, kiểm chứng chỉ TLS và cấu hình sender đầy đủ. Hai địa chỉ seed vẫn bị chặn ngay cả ở chế độ công khai. Cổng ngrok phải trỏ tới Gateway lọc 19782. Cổng này giới hạn chung đăng ký 2 yêu cầu/phút, burst 4. Quên mật khẩu và gửi lại xác minh dùng chung giới hạn 6 yêu cầu/phút, burst 6. Mỗi tài khoản vẫn có giới hạn gửi lại 1 lần/60 giây và 5 lần/24 giờ. Quên mật khẩu vẫn có tối đa 3 token/giờ mỗi khách và trả cùng thông báo khi không tạo token. [Báo cáo Phase 07](PHASE_07_DEPLOYMENT_REPORT.md)

Sau khi sửa file env của demo, chỉ cập nhật Notification bằng `docker compose --env-file .env.phase07.demo -p bs3p-phase07-demo -f docker-compose.yml -f compose.demo.yml up -d --no-deps --build --wait notification-service`. Kiểm Gmail thật bằng một hộp thư mới do người vận hành kiểm soát. Giữ địa chỉ, liên kết xác minh và mã token ngoài evidence.

## 0. Ràng buộc của profile lịch sử và QA

1. Không dán App Password vào chat, issue, báo cáo, ảnh chụp màn hình hay commit.
2. Không bật Gmail thật trên stack test (Mailpit, `--profile test`, file env của bộ test, cờ lỗi giả lập).
3. Không chạy regression tự động khi đang cấu hình Gmail thật.
4. Không gửi thư tới địa chỉ seed (`khachhang@…`, `admin@…` là địa chỉ minh họa) hay người ngoài nhóm.
5. Không mở ngrok. Liên kết trong thư là `http://localhost:8080/...`, chỉ mở được trên chính máy chạy demo.

## 1. Đối chiếu với Compose: vì sao cần project demo riêng

| Điểm trong `docker-compose.yml` | Hệ quả |
|---|---|
| `SMTP_*` chỉ khai báo trong service `notification-service` | Đúng BR-NTF-11: không service nào khác nhận SMTP credentials |
| `SMTP_HOST` rỗng thì thư được ghi là `SKIPPED` (BR-NTF-08) | Thiếu cấu hình không làm hỏng đăng ký hay đặt hàng |
| `SMTP_ALLOWED_RECIPIENTS` | Gmail mặc định yêu cầu địa chỉ cụ thể và loại địa chỉ seed. Với `SMTP_ALLOW_PUBLIC_RECIPIENTS=false`, thư ngoài danh sách là `SKIPPED` với `RECIPIENT_NOT_ALLOWED`. |
| `container_name: bookstore-*` cố định | Container đã `stop` vẫn giữ tên. Dùng `down` đúng project và cấu hình cũ để giải phóng tên, giữ volume |
| `SMTP_STARTTLS=true` với Gmail | Notification yêu cầu cổng `587`, tạo TLS context xác minh chứng chỉ và hostname, rồi mới đăng nhập. Lỗi xác minh TLS chặn gửi thư |
| Volume `postgres_data` mang tiền tố tên project | `-p bs3p-demo` có volume riêng `bs3p-demo_postgres_data`, database mới, migrate và seed từ đầu |
| Compose chỉ đọc `.env` khi **không** có `--env-file`; biến môi trường trong shell **đè** lên file env | Dùng `--env-file .env.demo` và một cửa sổ PowerShell mới, không còn biến của bộ test |

Hướng dẫn cũ (P6-02) bảo chạy `docker compose up -d notification-service` không kèm `-p`. Lệnh đó dùng project mặc định
theo tên thư mục, và `depends_on` sẽ khởi động `postgres` trên volume của project mặc định. Nếu volume đó là dữ liệu gốc, migrate
sẽ chạy lên volume gốc. Bước này đã được thay bằng mục 3.

## 2. Chuẩn bị một lần (chủ dự án tự làm)

1. App Password đã tạo: Google Account → Security → 2-Step Verification (bật) → App passwords → tên "BookStore3P".
2. Ở thư mục gốc dự án, tạo file env riêng cho demo, với secret ngẫu nhiên mới (script không ghi đè nếu file đã có):

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\infra\scripts\generate-env.ps1 -OutputPath .env.demo
   ```

   ```powershell
   git check-ignore -v -- .env.demo
   if ($LASTEXITCODE -ne 0) { throw 'Kiểm tra quy tắc ignore của .env.demo trước khi nhập App Password.' }
   ```

   Kết quả hiện tại chỉ tới mẫu `.env.*` trong `.gitignore`.
3. Mở `.env.demo` bằng trình soạn thảo trên máy (ví dụ `notepad .env.demo`). Sửa các dòng SMTP:

   ```
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=587
   SMTP_STARTTLS=true
   SMTP_USERNAME=<địa chỉ Gmail đã chọn>
   SMTP_PASSWORD=<App Password 16 ký tự, viết liền không dấu cách>
   SMTP_FROM=<cùng địa chỉ Gmail>
   SMTP_FROM_NAME=BookStore3P
   SMTP_ALLOWED_RECIPIENTS=<hộp thư nhóm 1>,<hộp thư nhóm 2>
   ```

   Trong profile giới hạn người nhận, `SMTP_ALLOWED_RECIPIENTS` cần ít nhất một hộp thư cụ thể do nhóm kiểm soát. Service từ chối danh sách rỗng, mẫu `@tenmien` và địa chỉ seed.
4. Trong demo P6-04 khi chưa có consumer Payment/Shipping, khai báo rõ `ORDER_OUTBOX_DESTINATIONS=catalog,notification` và `ORDER_OUTBOX_ALLOW_DISABLED_CONSUMERS=true` theo D-47. Khi đủ consumer, bật danh sách đầy đủ và tắt opt-in. Các biến test `ORDER_TEST_FAULTS_ENABLED`, `VNPAY_CHECKOUT_ENABLED`, `ORDER_RECOVERY_THRESHOLD_S`, `NOTIFY_RETRY_SCHEDULE_S` và `MAILPIT_UI_PORT` giữ ngoài file demo.

## 3. Chạy môi trường demo

Mở **cửa sổ PowerShell mới** tại thư mục gốc dự án.

1. Kiểm biến của dự án và runner trong shell. Đoạn này chỉ hiển thị **tên biến**. Nếu có kết quả, làm sạch các biến được liệt kê trước khi chạy Compose.

   ```powershell
   $projectKeys = Get-Content -LiteralPath .\.env.example | ForEach-Object {
       if ($_ -match '^([A-Z][A-Z0-9_]*)=') { $Matches[1] }
   }
   Get-ChildItem Env: | Where-Object {
       $_.Name -in $projectKeys -or $_.Name -match '^(SMTP_|ORDER_|VNPAY_|TEST_|NOTIFY_|COMPOSE_|GATEWAY_|MAILPIT_|STACK_DB_|TARGET_DB_)'
   } | Select-Object -ExpandProperty Name
   ```

2. Tìm cả container đang chạy và đã dừng. Xác nhận project, thư mục, file Compose theo thứ tự và file env của stack cũ từ nhãn. Compose 5.6.1 của stack `bs3p-p604` ghi đủ các nhãn sau.

   **PowerShell 5.1:** khi truyền tham số cho chương trình ngoài như `docker`, Windows PowerShell 5.1 **bỏ mất** dấu `"` nằm trong chuỗi. Vì vậy template dạng `'{{.Label "com.docker.compose.project"}}'` tới Docker thành `{{.Label com.docker.compose.project}}` và báo lỗi. Ghi nhận này đến từ máy human operator. Cách truyền tham số đã được kiểm lại trên Windows PowerShell 5.1.26100 bằng một chương trình in tham số, không chạy Docker. Hướng dẫn dưới đây đọc nhãn qua JSON nên không cần dấu `"` trong template. Hàm `Get-ComposeLabel` đã được thử trên PowerShell 5.1 với JSON mẫu có cấu trúc giống `docker inspect`; chưa chạy với Docker thật. Nếu vẫn muốn dùng template trên PowerShell 5.1, phải viết `\"` bên trong chuỗi, ví dụ `'{{.Label \"com.docker.compose.project\"}}'`. Không dùng dạng `\"` trên PowerShell 7.3 trở lên.

   ```powershell
   function Get-ComposeLabel {
       param([string]$Container, [string]$Key)
       $raw = (docker inspect $Container) -join "`n"
       if ($LASTEXITCODE -ne 0 -or -not $raw) { return $null }
       $info = $raw | ConvertFrom-Json
       if (-not $info) { return $null }
       return $info[0].Config.Labels.$Key
   }
   docker ps -a --filter 'name=bookstore-' --format '{{.Names}}' | ForEach-Object {
       '{0} {1}' -f $_, (Get-ComposeLabel $_ 'com.docker.compose.project')
   }
   Get-ComposeLabel 'bookstore-api-gateway' 'com.docker.compose.project.working_dir'
   Get-ComposeLabel 'bookstore-api-gateway' 'com.docker.compose.project.config_files'
   Get-ComposeLabel 'bookstore-api-gateway' 'com.docker.compose.project.environment_file'
   ```

   Nếu có stack cũ, lấy cấu hình từ container Gateway của project vừa xác minh. Nếu Gateway đã bị gỡ, chọn tên container còn lại thuộc chính project đó. Giữ đúng thứ tự file, gồm mọi override cổng và volume. Nếu nhãn hoặc file thiếu, lấy lại thông tin từ lệnh đã tạo stack cũ trước khi chạy `down`. Đoạn dưới dùng hàm `Get-ComposeLabel` vừa khai báo, nên chạy trong cùng cửa sổ PowerShell.

   ```powershell
   $oldRef = 'bookstore-api-gateway'
   $oldProject = Get-ComposeLabel $oldRef 'com.docker.compose.project'
   $oldDir = Get-ComposeLabel $oldRef 'com.docker.compose.project.working_dir'
   $oldFiles = (Get-ComposeLabel $oldRef 'com.docker.compose.project.config_files') -split ','
   $oldEnv = Get-ComposeLabel $oldRef 'com.docker.compose.project.environment_file'
   if (-not $oldProject -or -not $oldDir -or -not $oldEnv -or -not ($oldFiles | Where-Object { $_ })) {
       throw 'Dùng lệnh khởi động gốc để xác minh metadata còn thiếu.'
   }
   if (-not (Test-Path -LiteralPath $oldDir -PathType Container) -or
       -not (Test-Path -LiteralPath $oldEnv -PathType Leaf) -or
       ($oldFiles | Where-Object { -not (Test-Path -LiteralPath $_ -PathType Leaf) })) {
       throw 'Cần khôi phục file cấu hình của stack cũ.'
   }
   $oldCompose = @('--project-directory', $oldDir, '-p', $oldProject, '--env-file', $oldEnv)
   foreach ($file in $oldFiles) { $oldCompose += @('-f', $file) }
   docker compose @oldCompose --profile '*' config --services
   if ($LASTEXITCODE -ne 0) { throw 'Cấu hình stack cũ chưa hợp lệ.' }
   docker compose @oldCompose --profile '*' down
   if ($LASTEXITCODE -ne 0) { throw 'Chưa giải phóng stack cũ.' }
   docker ps -a --filter 'name=bookstore-' --format '{{.Names}}' | ForEach-Object {
       '{0} {1}' -f $_, (Get-ComposeLabel $_ 'com.docker.compose.project')
   }
   ```

   Giữ toàn bộ volume, tuyệt đối không thêm `-v`. Chỉ tiếp tục khi đã giải phóng các tên container dùng chung. Lưu thông tin cấu hình cũ để khởi động lại đúng project sau buổi demo.
3. Kiểm danh sách service của demo. Lệnh chỉ hiện tên service, không in giá trị env.

   ```powershell
   docker compose -p bs3p-demo --env-file .env.demo -f docker-compose.yml config --services
   ```

   Danh sách **không** được có `mailpit`.
4. Khởi động:

   ```powershell
   docker compose -p bs3p-demo --env-file .env.demo -f docker-compose.yml up -d --build
   ```

5. Xác nhận Notification đã nhận cấu hình (log không in địa chỉ hay mật khẩu):

   ```powershell
   docker logs bookstore-notification-service 2>&1 | Select-String "smtp_configured"
   ```

   Kết quả đúng: `notification-service started; smtp_configured=True starttls=True`.

Xem trạng thái thư (không in địa chỉ người nhận):

```powershell
docker exec bookstore-postgres psql -U bookstore_admin -d notification_db -c "SELECT created_at, type, status, attempt_count, last_error FROM notifications ORDER BY created_at DESC LIMIT 10"
```

## 4. Kịch bản kiểm tra (ghi kết quả vào báo cáo của phase đang chạy)

Dùng một tài khoản khách **mới**, đăng ký bằng hộp thư nằm trong `SMTP_ALLOWED_RECIPIENTS`. Không đặt hàng bằng tài khoản seed.

| Mã | Cách làm | Đạt khi |
|---|---|---|
| G-01 | Đăng ký tài khoản bằng hộp thư của nhóm | Thư "Xác minh địa chỉ email" đến hộp thư; dòng `EMAIL_VERIFICATION` là `SENT` |
| G-02 | Sửa `SMTP_PASSWORD` sai trong `.env.demo`, chạy `docker compose -p bs3p-demo --env-file .env.demo up -d notification-service`, đăng ký thêm một tài khoản nhóm | Dòng thư ở `PENDING`, `last_error = SMTP 535 authentication failed`, có lịch thử lại. `docker logs bookstore-notification-service` không chứa mật khẩu, địa chỉ hay liên kết |
| G-02b | Trả lại mật khẩu đúng, chạy lại lệnh `up -d notification-service` | Ở lần thử lại kế tiếp (1 hoặc 5 phút) thư thành `SENT`: Notification hỏng rồi phục hồi mà không mất thư |
| G-03 | Mở liên kết trong thư G-01 trên chính máy demo | Mở `http://localhost:8080/verify-email.html` và xác minh được |
| G-04 | Đăng nhập tài khoản G-01, thêm địa chỉ, đặt một đơn COD; sau đó hủy đơn | Nhận thư "Đặt hàng thành công" đúng mã đơn (AC-NTF-03), sau đó thư "Đơn hàng đã hủy". Mỗi loại đúng **một** thư, không trùng |
| G-05 | Kiểm bộ lọc địa chỉ seed bên trong container, bằng lệnh dưới bảng | Cả hai địa chỉ seed bị từ chối, không tạo đơn hay gửi thư |

```powershell
docker compose -p bs3p-demo --env-file .env.demo -f docker-compose.yml exec -T notification-service python -c "from app.config import get_settings; s = get_settings(); assert not any(s.recipient_allowed(a) for a in ('admin@bookstore3p.vn', 'khachhang@bookstore3p.vn')); print('Seed recipients blocked')"
```

Gửi lại thư lỗi (UC29) đã được kiểm tự động trên Mailpit ở P6-04. Nếu trong demo có thư `FAILED` (không phải thư chứa token),
admin gửi lại được bằng API (mật khẩu admin được đọc từ `.env.demo` trên máy, không in ra màn hình):

```powershell
$pw = ((Get-Content .env.demo) -match '^SEED_ADMIN_PASSWORD=') -replace '^SEED_ADMIN_PASSWORD=', ''
$tok = (Invoke-RestMethod -Method Post http://localhost:8080/api/v1/auth/login -ContentType 'application/json' -Body (@{ email = 'admin@bookstore3p.vn'; password = "$pw" } | ConvertTo-Json)).access_token
Invoke-RestMethod "http://localhost:8080/api/v1/admin/notifications?status=FAILED" -Headers @{ Authorization = "Bearer $tok" }
```

```powershell
Invoke-RestMethod -Method Post "http://localhost:8080/api/v1/admin/notifications/<notification_id>/resend" -Headers @{ Authorization = "Bearer $tok" }
```

Bằng chứng cần lưu: ảnh hộp thư (che địa chỉ nếu cần), kết quả câu `SELECT` ở mục 3, dòng log `smtp_configured`. Không lưu file
`.env.demo` hay bất kỳ dòng nào chứa mật khẩu.

## 5. Sau buổi demo

```powershell
docker compose -p bs3p-demo --env-file .env.demo -f docker-compose.yml down
```

Lệnh giữ volume demo để dùng lại. Khi quay về test, dựng lại stack cũ với project, các file cấu hình và profile ban đầu. Bật Mailpit và opt-in D-47 trên profile P6-04 tương ứng trước khi chạy kiểm thử. Xóa hoặc thu hồi App Password khi không còn nhu cầu demo.

## 6. Bằng chứng Gmail qua HTTPS tại P6-05

Ngày 02/12/2026, operator nhận email xác thực, hoàn thành xác thực qua HTTPS và nhận email xác nhận thanh toán VNPay cho `BS20261201-QWARVL`. Notification ghi `SENT` cho `EMAIL_VERIFICATION` và `PAYMENT_CONFIRMED`. Runtime xác nhận Gmail SMTP cổng 587 và STARTTLS. Full regression dùng Mailpit. Phạm vi thiết bị và tình huống bổ sung theo cổng P6-10. [Báo cáo nghiệm thu P6-05](P6_05_FINAL_ACCEPTANCE_REPORT.md)
