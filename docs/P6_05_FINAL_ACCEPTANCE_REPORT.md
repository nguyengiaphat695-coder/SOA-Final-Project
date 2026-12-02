# P6-05 — Báo cáo nghiệm thu cuối

Ngày nghiệm thu 02/12/2026. Giờ trong báo cáo theo UTC+7.

## 1. Quyết định Architect

Ngày 02/12/2026, Architect quyết định **CONDITIONAL PASS — DEVELOPMENT/DEMO CLOSED** và cho phép commit, push lên `origin/main`. Gate này dùng bằng chứng hiện có, không yêu cầu thêm full regression hoặc kiểm thử Sandbox thủ công.

Merchant mới đã thanh toán thành công qua PAY, IPN và Return trên HTTPS. Gmail SMTP thật và xử lý hủy đã được đối soát. QueryDR thật còn **BLOCKED** vì chưa nhận được phản hồi có chữ ký phù hợp và nguyên nhân mã 99 chưa được xác định. Giữ `VNPAY_QUERYDR_TRUSTED=false`, `AC-RCN-05` và O-06 mở, `AC-MIG-01 NOT PASSED`. Điều kiện xử lý ở P6-10 được ghi trong mục 10.

HEAD khi thu thập bằng chứng là `e453b4aeee07d3c7272eddbf508b56e6f2faf4f0` trên `main`, với phần triển khai, test và closure P6-05 trong working tree. Merchant `bs3p-p605-merchant2` được đối soát chỉ đọc. Bản chỉnh IP QueryDR được kiểm ở stack test riêng, chưa triển khai vào merchant đã chạy các giao dịch dưới đây.

## 2. Bằng chứng tích hợp thực tế

- **PASS thực tế.** Operator ghi nhận ngrok HTTPS, Gateway health HTTP 200, trang Return HTTP 200, IPN thiếu chữ ký trả mã ứng dụng 97 và Gateway chặn đường nội bộ với HTTP 403. Kiểm tra Docker tại 04:06 thấy `bs3p-p605-merchant2` có 9/9 healthy. Payment DB ở `0003_contract`.
- **PASS thực tế.** Hai giao dịch dùng PAY ở `sandbox.vnpaytest.vn`. Truy vấn Payment, Order và Notification chạy trong transaction `READ ONLY`, không lấy địa chỉ email, số giao dịch provider, chữ ký hoặc URL đầy đủ. Bằng chứng bổ sung tại `evidence/p6-05/acceptance_merchant_readonly.log`. Tệp bằng chứng SQL do operator lưu tại `%USERPROFILE%\bs3p-p605-merchant2\vnpay-gmail-success.txt` có SHA-256 `537ccfa168881aca39fdd82e2ed1210a0e61f00271166e0b179a258404de207b`.
- Với mỗi đơn thành công, Payment có đúng một `ATTEMPT_PAID DISPATCHED` đến Order, `evidence_source=IPN`. Order phát đúng một `PAYMENT_CONFIRMED DISPATCHED` và một `CREATE_SHIPMENT PENDING` theo D-47. Hai attempt thành công có hai số giao dịch VNPay khác nhau trong mẫu. Audit Return sau IPN, nhất quán với Return chỉ đọc.
- **PASS thực tế, Gmail SMTP qua HTTPS.** Đơn `BS20261201-QWARVL` dùng tài khoản Gmail. Bản ghi `EMAIL_VERIFICATION SENT` lúc 03:42:21, tài khoản xác thực lúc 03:42:45 và `PAYMENT_CONFIRMED SENT` lúc 03:45:54. Operator xác nhận đã nhận cả hai thư, mở liên kết xác thực HTTPS, đăng nhập và thanh toán. Runtime Notification khớp `smtp.gmail.com`, cổng 587 và STARTTLS bật. Audit chỉ xuất cờ miền Gmail và xác nhận các liên kết bí mật đã bị xóa khỏi bản ghi đã gửi.

| Đơn | Số tiền (đ) | IPN và Return | Attempt | Order tại lần đọc 04:06 |
|---|---:|---|---|---|
| `BS20261201-6HM4V4` | 106.000 | Cả hai có chữ ký hợp lệ, mã VNPay `00/00` | `PAID`, giờ thanh toán 03:31:29 | `CONFIRMED/PAID` |
| `BS20261201-QWARVL` | 106.000 | Cả hai có chữ ký hợp lệ, mã VNPay `00/00` | `PAID`, giờ thanh toán 03:45:43 | `CONFIRMED/PAID` |
| `BS20261201-958AKV` | 81.000 | Cả hai có chữ ký hợp lệ, mã VNPay `24/02` | `FAILED`, `paid_at NULL` | `PENDING_PAYMENT/UNPAID` |

V03 không tạo `ATTEMPT_PAID`, `PAYMENT_CONFIRMED` hoặc `CREATE_SHIPMENT`. Đây là hủy giao dịch tại cổng, nên Order còn thời gian đặt lại lần thử cho đến hạn.

## 3. Hết hạn và đối soát hai đơn chưa trả

Hạn attempt là tối đa 15 phút và không vượt thời hạn Order. Order hết cửa sổ thanh toán sau 30 phút. Khi chưa có đủ kết quả cuối tại hạn Order, D-56 chờ thêm 5 phút trước khi hủy. Từ thời hạn attempt, phản hồi QueryDR không xác minh được có thể đổi attempt sang `UNCERTAIN`, không ghi nhận tiền.

| Đơn | Hạn attempt | Hạn Order | Hết grace | Quan sát 04:06 | Quan sát sau grace |
|---|---|---|---|---|---|
| `BS20261201-LQSKN5` | 04:03:20 | 04:18:19 | 04:23:19 | `UNCERTAIN`, Order `PENDING_PAYMENT/UNPAID` | Attempt vẫn `UNCERTAIN`. Order `CANCELLED/VOID`, lý do `PAYMENT_UNCONFIRMED` |
| `BS20261201-958AKV` | 04:04:22 | 04:19:22 | 04:24:22 | `FAILED`, Order `PENDING_PAYMENT/UNPAID` | Attempt vẫn `FAILED`. Order `CANCELLED/VOID`, lý do `PAYMENT_EXPIRED` |

Snapshot lúc 04:24:57 xác nhận cả hai đã qua grace period. Mỗi đơn có một `RELEASE_RESERVATION DISPATCHED` và một `ORDER_CANCELLED DISPATCHED`, không có sự kiện tiền hoặc Shipping. Sự kiện trả giữ kho hoàn tất lúc 04:23:34 và 04:24:26 tương ứng. Runtime merchant xác nhận QueryDR trust tắt, test profile tắt và endpoint chính xác. Bằng chứng ở `evidence/p6-05/acceptance_merchant_expiry.log`.

Timestamp lịch sử hủy của LQSKN5 là 04:23:14.734, sớm hơn mốc grace 5,24 giây. Cột này dùng `now()`, tức thời điểm bắt đầu transaction. Worker đọc `clock_timestamp()` sau khi khóa dòng Order để quyết định hết hạn. PostgreSQL không bật `track_commit_timestamp`, nên bằng chứng thật xác nhận trạng thái sau grace và sự kiện trả giữ kho, còn thời điểm commit chính xác không thể phục hồi từ cột lịch sử. [Ngữ nghĩa thời gian trong PostgreSQL 16](https://www.postgresql.org/docs/16/functions-datetime.html#FUNCTIONS-DATETIME-CURRENT)

## 4. Điều tra QueryDR 2.1.0

### Hiện tượng đã xác minh

- Attempt `aa79b80a-b724-471a-b877-9b41f9e6da28` của `BS20261201-LQSKN5`. Operator ghi nhận BookStore3P trả HTTP 502 với `NO_RESULT` và provider gửi hai trường `ResponseCode=99`, `Message=Unexpected error`, thiếu chữ ký. Hai trường nằm ngoài tên khóa phản hồi `vnp_*` được công bố. 502 là HTTP của API BookStore3P do thiếu kết quả có thể xác minh. Hồ sơ hiện có chưa xác định HTTP status của phản hồi provider.
- Dữ liệu lưu xác nhận ba lần `UNVERIFIED` trước hạn vẫn `PENDING`. Lần chạy lúc 04:03:20 sau hạn ghi `UNCERTAIN`. Các dòng có `signature_valid=false`, mã provider không được ghi và `raw_payload={}`. Hai trường lỗi do operator quan sát không được coi là kết quả giao dịch.
- Tài liệu chính thức 2.1.0 vẫn chỉ ra `POST application/json` tới `https://sandbox.vnpayment.vn/merchant_webapi/api/transaction` cho QueryDR. Tìm kiếm tài liệu VNPay cho host PAY mới chưa tìm được endpoint QueryDR có thể xác nhận. PAY/IPN thành công chỉ chứng minh phạm vi thanh toán. Khả năng merchant mới sử dụng QueryDR tại endpoint hiện hành còn BLOCKED. [API QueryDR chính thức](https://sandbox.vnpayment.vn/apis/docs/truy-van-hoan-tien/querydr%26refund.html)

### Đối chiếu request

| Trường | Kết quả đối chiếu |
|---|---|
| `vnp_RequestId` | Sinh UUID ngẫu nhiên dạng 32 ký tự hex không gạch nối cho mỗi request sau claim. Khớp định dạng 1–32 ký tự và mục đích phân biệt request trong ngày |
| `vnp_Version` và `vnp_Command` | `2.1.0` và `querydr` đúng hợp đồng |
| `vnp_TmnCode` | Lấy từ cùng Payment Settings với PAY. Hợp đồng công bố mã 8 ký tự. Quyền QueryDR cho merchant cụ thể cần VNPay xác nhận |
| `vnp_TxnRef` | Dùng ref đã lưu khi tạo PAY. Mỗi attempt nhận ref riêng |
| `vnp_TransactionDate` | Dùng nguyên `vnp_create_date` của PAY, không lấy giờ thanh toán hoặc giờ hiện tại. Audit cả bốn attempt cho thấy định dạng 14 số và khớp giờ tạo tại UTC+7 |
| `vnp_CreateDate` | Lấy thời điểm claim theo đồng hồ DB, định dạng `yyyyMMddHHmmss` theo UTC+7. Vector kiểm chuyển ngày và giờ |
| `vnp_OrderInfo` | Mô tả ASCII tạo từ mã đơn. Không mang email, tên khách hoặc dữ liệu thẻ |
| `vnp_TransactionNo` | Tùy chọn. Bản triển khai không gửi trường này khi truy vấn lần thử mở. Trường này không nằm trong thứ tự ký request QueryDR |
| `vnp_IpAddr` | Tài liệu yêu cầu địa chỉ máy chủ gọi API. Trước đây luồng tra cứu từ khách hàng truyền IP request qua Gateway, còn Admin và worker dùng loopback. Đã chỉnh mọi đường gọi lấy địa chỉ máy chủ từ `VNPAY_QUERYDR_IP_ADDR`, xác thực IPv4/IPv6, bỏ zone identifier. Loopback là mặc định local. Dùng giá trị VNPay xác nhận cho máy chủ merchant |
| `vnp_SecureHash` | Nối chín trường request theo thứ tự công bố bằng ký tự `\|`, ký HMAC-SHA512 bằng khóa merchant. Vector OpenSSL cục bộ kiểm kết quả. Chữ ký PAY dùng canonicalization riêng và giữ nguyên |

Chữ ký phản hồi QueryDR được kiểm theo thứ tự trường công bố, gồm các trường khuyến mại tùy chọn. BookStore3P vẫn đòi chữ ký, phản hồi nhận diện được, merchant, ref, số tiền và các điều kiện giao dịch trước khi áp dụng kết quả. Cờ trust tiếp tục tắt trên merchant. Không ghi hoặc dùng nghiệp vụ các trường chưa xác minh. [Đặc tả VNPay 2.1.0, mục 2.5.4](https://sandbox.vnpayment.vn/apis/files/VNPAY%20Payment%20Gateway_Techspec%20Post%20method%202.1.0-VN.pdf#page=16)

### Giới hạn và điều kiện mở lại ở P6-10

Đã sửa khác biệt nguồn `vnp_IpAddr`. Chưa có bằng chứng cho thấy khác biệt này gây mã 99. Tài liệu công khai chưa xác nhận endpoint dành riêng cho PAY host mới, quyền QueryDR của merchant hoặc địa chỉ IP mà VNPay mong nhận qua NAT. Trong lượt nghiệm thu này không phát sinh request Sandbox thủ công thêm. Worker của merchant tiếp tục theo lịch nghiệp vụ đang cấu hình.

Hồ sơ gửi VNPay khi được duyệt gồm thời điểm lỗi theo UTC+7, endpoint công bố, mã lỗi, kết quả thiếu chữ ký và mã định danh merchant/ref qua kênh hỗ trợ phù hợp. Cần VNPay xác nhận endpoint và quyền QueryDR của merchant, IP máy chủ hoặc quy tắc allowlist nếu có, và phản hồi chuẩn cho ref thành công/không tồn tại. Sau xác nhận, cấu hình IP máy chủ ở stack riêng được duyệt, thực hiện một lần tra cứu giới hạn theo claim với trust tắt, rồi mới đánh giá chữ ký và V05/V06/V11. Giữ nguyên hạn tối thiểu 30 giây và lịch hoãn 5 phút nếu nhận `94` hợp lệ. Chỉ xem xét bật trust khi có phản hồi hợp lệ, đủ binding và Architect duyệt.

## 5. Ma trận nghiệm thu V00–V11

| Ca | Sandbox thật | Tự động hoặc bằng chứng bổ sung |
|---|---|---|
| V00 PAY và đường HTTPS | **PASS thực tế.** Merchant mới mở cổng trên host được cấp, Gateway và trang Return qua HTTPS | Allowlist PAY chính xác, từ chối HTTP, Production, host giả, sai path, query, fragment, cổng và userinfo |
| V01 Thanh toán và IPN | **PASS thực tế.** Hai thanh toán đều `00/00`, Payment PAID, Order CONFIRMED/PAID, Outbox theo D-47 | `tests/test_04_vnpay_flow.py`, `tests/p605/test_payment_e2e.py`, gồm idempotency nhận tiền và chuyển Outbox |
| V02 Chữ ký Return và IPN | **PASS thực tế.** `signature_valid=true` cho hai giao dịch thành công và ca hủy | Vector HMAC-SHA512, bản ghi Return mở sau IPN, chỉ IPN phát `ATTEMPT_PAID` trong mẫu |
| V03 Hủy trên VNPay | **PASS thực tế.** `24/02`, attempt FAILED, Order ban đầu vẫn PENDING_PAYMENT/UNPAID | Ca phân loại IPN failure code, không phát sự kiện tiền |
| V04 IPN gửi lại | **NOT VERIFIED** với lượt gửi lại thật của provider | **PASS tự động.** Callback đã ký được gửi lặp và cạnh tranh. Mã `02`, một lần ghi tiền và một sự kiện |
| V05 QueryDR hợp lệ | **BLOCKED.** Ca thật nhận phản hồi không có chữ ký. Chưa đóng O-06 hoặc AC-RCN-05 | **PASS mock** và vector checksum. Có phản hồi fixture ký hợp lệ và ca lỗi unsigned 99 |
| V06 TxnRef không tìm thấy | **BLOCKED** bởi kết quả QueryDR hiện tại. Phản hồi unsigned 99 chưa chứng minh mã `91` | **PASS mock.** `91` hợp lệ trước hạn còn chờ, sau hạn EXPIRED. Sai chữ ký dẫn đến UNCERTAIN sau hạn |
| V07 Thanh toán sau hạn trên cổng | **NOT VERIFIED** đối với hành vi provider và giả định A-05. Thời hạn và trạng thái hai đơn chưa trả theo mục 3 | **PASS tự động.** Tiền đến muộn sau hủy tạo một yêu cầu hoàn mô phỏng, tồn đã trả |
| V08 Return bị sửa | **NOT VERIFIED** với Return thật bị sửa | **PASS tự động.** Từ chối chữ ký sai, tham số lặp. Return hợp lệ chỉ đọc |
| V09 Đơn dưới 5.000 đ | **NOT VERIFIED** bằng giao dịch provider. Phí ship demo vượt ngưỡng | **PASS tự động** cho rule Checkout ở 4.999/5.000 đ |
| V10 Số giao dịch duy nhất | **PASS thực tế trong mẫu hai giao dịch**, E-28 **NOT VERIFIED** ở phạm vi provider | Unique index và khóa cạnh tranh cho IPN, QueryDR, Admin. Kiểm qua đủ các nguồn ghi tiền |
| V11 QueryDR lặp lại và mã 94 | **BLOCKED**. Chưa quan sát phản hồi `94` có chữ ký hoặc phạm vi rate limit của provider | **PASS mock.** `94` có chữ ký, các đường gọi chia sẻ claim và lùi `next_query_at` ít nhất 5 phút |

## 6. Full regression và kiểm ngoại lệ

Lượt nghiệm thu chạy toàn bộ `tests` trên `bs3p-p605-acceptance`, PostgreSQL riêng, host PAY mới, merchant và khóa giả, QueryDR mock, Mailpit. Khởi tạo Docker đầu tiên chưa qua health của Auth. Stack đạt 13/13 healthy sau khi rút ngắn mật khẩu seed của test runner.

Launcher venv cũ thiếu tệp thực thi. Lượt thử dùng Python hệ thống được dừng tại nhóm Outbox vì fixture đặt lại `PYTHONPATH` và tiến trình con thiếu `sqlalchemy`. Log của lượt dừng trước summary được giữ riêng ở `evidence/p6-05/acceptance_full_regression_runner_failed.log`. Venv mới nạp các thư viện đã pin kể cả khi fixture đặt lại `PYTHONPATH`. Full regression được khởi chạy lại từ đầu bằng venv này.

Giữ toàn bộ ca trong một tiến trình. Ca Gateway thay tạm Catalog được chạy cuối để tránh để lại DNS/upstream cũ cho fixture tiếp theo. Không bỏ test, thay timeout hoặc hạ assertion. Kiểm trước chạy xác nhận Payment dùng mock với khóa giả và Notification dùng Mailpit. Cấu hình test dùng IP `192.0.2.37` để phân biệt IP máy chủ cấu hình với IP gọi vào Gateway.

| Lượt | Collected | PASS | FAIL | ERROR | SKIP | XFAIL | XPASS | Thời gian | Exit |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|
| Full regression nghiệm thu | 459 | 450 | 7 | 0 | 0 | 2 strict | 0 | 3143,32 s (52:23) | 1 |
| Kiểm lại khi Docker đang khởi động | 7 | 0 | 3 | 4 | 0 | 0 | 0 | 12,82 s | 1 |
| Kiểm lại sau khi xác nhận 13/13 healthy | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 119,38 s (1:59) | 0 |
| Full regression trước vòng closure, lịch sử | 417 | 415 | 0 | 0 | 0 | 2 strict | 0 | 2029,08 s | 0 |

Log nghiệm thu ở `evidence/p6-05/acceptance_full_regression.log`. Lượt full có một cảnh báo thread. Hai strict XFAIL giữ đúng phạm vi Shipping chưa triển khai. Các ca Payment P6-05, gồm nguồn IP QueryDR, HMAC, mock `91/94` và phản hồi unsigned `99`, đều đạt trong lượt full.

Lượt full ghi bảy lỗi. Ca Outbox gửi chậm ghi 32 claim cho 30 sự kiện. Ca bỏ qua thư hết hạn có thêm lần nhận do retry. Ca Auth login/reset thất bại khi thread gặp `ReadTimeout`. Đối soát chỉ đọc tám tài khoản test cho thấy token reset đã được dùng và không còn refresh session chưa thu hồi. Ca Auth crash chưa thấy bản ghi Notification ở bước kiểm. Ca SMTP mặc định nhận cấu hình retry của stack test từ môi trường tiến trình. Ca Catalog giữ kho đồng thời vẫn nhận đúng năm lần `201`, nhưng bảy yêu cầu trả `500` thay vì `409`. Log Catalog cùng khoảng thời gian có `TimeoutError`. Ca Saga dừng ở bước lấy thư xác thực từ Mailpit.

Lượt kiểm lại đầu tiên gặp `502` và lỗi thiết lập trong khi các service đang khởi động. Lượt tiếp theo xác nhận đủ 13 container healthy và bỏ các override SMTP/retry khỏi **tiến trình pytest** để ca kiểm mặc định đọc đúng Settings. Docker test vẫn dùng Mailpit và QueryDR mock. **Cả bảy ca đều PASS khi kiểm lại.** Giữ nguyên assertion, timeout và code nghiệp vụ của các ca này. Kết quả từng lượt lưu riêng tại `evidence/p6-05/acceptance_failed_cases_wakeup.log` và `evidence/p6-05/acceptance_failed_cases_rerun.log`. Full regression vẫn được ghi nhận với exit 1 và bảy ca FAIL.

## 7. Truy vết nghiệp vụ và giới hạn

| Mục | Bằng chứng và phạm vi |
|---|---|
| D-47, D-58, BR-PAY-04/06/07/08 | Hai giao dịch có IPN hợp lệ, một lần ghi nhận tiền mỗi đơn, một thông báo và một công việc Shipping trì hoãn. V03 xác minh nhánh hủy |
| D-55, D-56, AC-RCN-01…07 | Hết hạn, QueryDR unverified và trạng thái quan sát ở mục 3–4, các đường claim và xử lý muộn kiểm tự động. AC-RCN-05 và O-06 giữ mở |
| D-51, BR-NTF-03/04/09 | Gmail thực nhận xác thực và xác nhận thanh toán qua HTTPS. Notification log và Outbox xác nhận gửi. Các thiết bị hoặc tình huống ngoài mẫu này giữ theo phạm vi nghiệm thu P6-10 |
| C01-R–C04-R, AC-MIG-01 | Closure giữ ca TX1 cạnh tranh thật, redaction evidence, và sửa timestamp COD CANCELLED theo bằng chứng. Kiểm migration tự động chạy trên PostgreSQL test. Bản sao legacy vẫn thiếu bằng chứng Shipping cho 2 COD PAID. AC-MIG-01 **NOT PASSED** |
| E-28 | Hai số giao dịch provider khác nhau trong mẫu. Duy nhất phía BookStore3P kiểm bằng constraint và cạnh tranh giữa ba nguồn. Phạm vi số giao dịch từ provider giữ mở |

## 8. Sơ đồ và bảo mật trước khi đề xuất stage

- Hai tệp Draw.io parse được, ERD có bảy trang và Architecture có mười trang. Tìm thấy nguồn ERD-00, ERD-04 và SEQ-04. Máy hiện có công cụ đọc/render PDF Poppler, chưa tìm thấy trình xuất Draw.io trong PATH, vị trí cài mặc định hoặc registry. Thiếu trình xuất nên bản PNG ERD-00/ERD-04/SEQ-04 và hai PDF **NOT VERIFIED** sau thay đổi XML. Giữ các bản xuất đang có.
- Rà soát 78 tệp hiện có trong đề xuất stage tìm JWT, khóa riêng, token nền tảng, URL PAY ký sẵn, token trong link xác thực và dòng cấu hình secret. Kết quả không có dấu hiệu khớp các mẫu kiểm. Ba đường dẫn còn lại là tệp đã xóa. Công cụ chỉ xuất tên tệp và loại dấu hiệu. Git index trống tại thời điểm rà soát này.
- Loại khỏi đề xuất `.env`, `.env.demo`, `sandbox.env`, toàn bộ `evidence/`, log thô, tệp SQL thực tế ngoài repo và tệp lạc tên `ervicespayment-serviceappreconcile.py'`. Tệp lạc được giữ nguyên để người tạo đối chiếu. Giữ hai tệp evidence Gmail chưa theo dõi Git ở máy operator.

## 9. Danh sách tệp đề xuất stage

Danh sách gồm 81 đường dẫn, tính cả ba tệp Payment cũ đã xóa được thay bởi triển khai mới. Chọn từng đường dẫn sau review. Hai tệp Draw.io là nguồn đã sửa. Các bản PNG/PDF giữ nguyên cho đến khi xuất lại và kiểm hình.

~~~text
.env.example
docker-compose.yml
docs/API_SPECIFICATION.md
docs/BUSINESS_RULES.md
docs/DESIGN_DECISIONS.md
docs/DESIGN_REVIEW_GATE.md
docs/ERD_SPECIFICATION.md
docs/GMAIL_SMTP_SETUP.md
docs/IMPLEMENTATION_PLAN.md
docs/MICROSERVICES_ARCHITECTURE.md
docs/P6_05_ENDPOINT_COMPATIBILITY_REPORT.md
docs/P6_05_FINAL_ACCEPTANCE_REPORT.md
docs/P6_05_PRE_IMPLEMENTATION_REVIEW.md
docs/P6_05_VERIFICATION_REPORT.md
docs/PROGRESS.md
docs/diagrams/architecture/BookStore3P_Architecture.drawio
docs/diagrams/erd/BookStore3P_ERD.drawio
frontend/admin.html
frontend/js/admin.js
frontend/js/checkout.js
frontend/js/orders.js
frontend/js/payment-result.js
frontend/payment-result.html
infra/db/README.md
infra/db/target/expected_schema.json
infra/db/target/payment_db.sql
infra/testing/compose.p605-local.yml
infra/testing/compose.p605.yml
services/notification-service/app/templates.py
services/order-service/app/clients.py
services/order-service/app/config.py
services/order-service/app/events.py
services/order-service/app/main.py
services/order-service/app/orders.py
services/order-service/app/payments.py
services/order-service/app/routers/customer.py
services/order-service/app/routers/internal.py
services/order-service/app/saga.py
services/payment-service/Dockerfile
services/payment-service/app/attempts.py
services/payment-service/app/clients.py
services/payment-service/app/config.py
services/payment-service/app/consumers.py
services/payment-service/app/database.py
services/payment-service/app/exceptions.py
services/payment-service/app/main.py
services/payment-service/app/migrate.py
services/payment-service/app/models.py
services/payment-service/app/reconcile.py
services/payment-service/app/routers/admin.py
services/payment-service/app/routers/internal.py
services/payment-service/app/routers/payments.py
services/payment-service/app/schemas.py
services/payment-service/app/vnpay.py
services/payment-service/app/vnpay_adapter.py
services/payment-service/migrations/sql/0003_contract.sql
services/payment-service/migrations/sql/0003_contract_down.sql
services/payment-service/migrations/versions/0003_contract.py
services/payment-service/requirements.txt
shared/bookstore_shared/contracts.py
tests/conftest.py
tests/db/test_migrations.py
tests/db/test_payment_migration.py
tests/db/test_target_schema.py
tests/gateway/test_gateway.py
tests/p602/test_auth_flows.py
tests/p602/test_faults.py
tests/p602/test_notification_api.py
tests/p602/test_zz_no_secrets.py
tests/p604/conftest.py
tests/p604/test_orders.py
tests/p604/test_saga.py
tests/p604/test_vouchers.py
tests/p604/test_zz_faults.py
tests/p605/query_mock.py
tests/p605/test_endpoint_config.py
tests/p605/test_payment_e2e.py
tests/p605/test_vnpay_vectors.py
tests/test_01_auth_rbac.py
tests/test_04_vnpay_flow.py
tests/test_05_cancel_idor.py
~~~

## 10. Điều kiện chuyển tiếp

- **P6-06.** Gate này đóng phạm vi development/demo P6-05. Việc triển khai Shipping, thu COD và hoàn tất hoàn tiền mô phỏng thực hiện trong lượt P6-06 riêng. Giữ D-47 và hai strict XFAIL cho đến khi consumer Shipping và nghiệp vụ tương ứng có kiểm hồi quy.
- **P6-10.** Làm việc với VNPay để xác nhận endpoint, quyền merchant và IP máy chủ của QueryDR. Chạy giới hạn V05/V06/V11 với trust tắt. Hoàn tất V04, V07 và các ca thật còn phù hợp trong ma trận, mở rộng bằng chứng E-28 và các thiết bị/thư HTTPS. Kiểm FIFO khi bỏ ngoại lệ D-47. Đối soát hai COD PAID và diễn tập AC-MIG-01 trên bản sao được duyệt. Xuất và kiểm PNG/PDF.
- Phát hành theo danh sách 81 đường dẫn đã review ở mục 9 lên `main` của `nguyengiaphat695-coder/SOA-Final-Project`. Chủ repository xác nhận giữ chế độ public khi phát hành. Các volume và dữ liệu merchant2 giữ nguyên. P6-06 chưa bắt đầu tại gate này.
