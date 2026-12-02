# BookStore3P — Quy tắc nghiệp vụ và Thiết kế chức năng (Phase 02)

> **Trạng thái:** Phase 02 — **PASS** (Architect, 01/12/2026; vòng trước CONDITIONAL PASS và các sửa đổi Part A). Cập nhật theo [`DESIGN_REVIEW_GATE.md`](DESIGN_REVIEW_GATE.md) (D-40 … D-46). **Software Architect phê duyệt ngày 01/12/2026 — thiết kế đóng băng.** Danh sách Use Case chính thức ở [`USE_CASE_SPECIFICATION.md`](USE_CASE_SPECIFICATION.md); mô hình dữ liệu ở [`ERD_SPECIFICATION.md`](ERD_SPECIFICATION.md); kiến trúc ở [`MICROSERVICES_ARCHITECTURE.md`](MICROSERVICES_ARCHITECTURE.md), API ở [`API_SPECIFICATION.md`](API_SPECIFICATION.md). **Ngày:** 30/11/2026.
> **Baseline mã nguồn:** commit `dc88e72`. **Tài liệu nền:** [`BUSINESS_DOMAIN_AUDIT.md`](BUSINESS_DOMAIN_AUDIT.md).
> **Phạm vi Phase 02:** chỉ đặc tả. Không sửa code, schema, ba sơ đồ chính thức; không cấu hình Gmail/VNPay; không chạy ngrok.
>
> **Quy tắc thiết kế:** Business Rules → Use Case → ERD → Microservices → Design Review Gate → Code.

## 0. Cách đọc tài liệu

| Ký hiệu | Ý nghĩa |
|---|---|
| **[HT]** | **Hiện trạng** tại commit `dc88e72`, đã kiểm chứng ở Phase 00.1A/01 (test E2E hoặc tái hiện `REPRO-xx`) |
| **[MT]** | **Mục tiêu** thiết kế, **chưa triển khai** |
| `D-xx` | Quyết định nghiệp vụ (mục 2) |
| `O-xx` | Vấn đề còn mở, cần Architect xác nhận (mục 2.3) |
| `FR-…` | Yêu cầu chức năng (mục 3) |
| `BR-…` | Quy tắc nghiệp vụ (mục 5) |
| `INV-…` | Bất biến hệ thống (mục 8) |
| `REC-…` | Quy tắc phục hồi (mục 10) |
| `AC-…` | Tiêu chí nghiệm thu (mục 11) |
| MUST / SHOULD / COULD / OUT | Mức ưu tiên. Mục được Architect duyệt ghi "(duyệt)"; mục do tài liệu này đề xuất ghi "(đề xuất)" |

Mọi quy tắc trong tài liệu là **[MT]** trừ khi ghi [HT]. Khi mã nguồn hiện tại khác quy tắc, tài liệu nêu khác biệt và mã `REPRO`/`EX` của audit.

---

## 1. Mục tiêu, phạm vi, tác nhân, giả định

### 1.1. Tầm nhìn sản phẩm

BookStore3P là **nhà sách trực tuyến thu nhỏ**, tham khảo FAHASA về nghiệp vụ và quy trình quản trị: một nhà sách bán **sách vật lý** từ **một kho**, cho khách hàng cá nhân (B2C), thanh toán **COD** hoặc **VNPay Sandbox**, giao hàng **mô phỏng**, thông báo qua **email thật (Gmail SMTP)**. Đây là đồ án môn Kiến trúc Hướng Dịch vụ: kiến trúc 6 microservice, database riêng cho từng service, Docker Compose, giám sát bằng Prometheus/Grafana, truy cập Internet qua ngrok.

### 1.2. Mục tiêu nghiệp vụ

| Mã | Mục tiêu | Đo bằng |
|---|---|---|
| OBJ-01 | Khách tìm, chọn, mua sách và biết chính xác số tiền phải trả | Tổng tiền trên đơn luôn bằng số tiền khách đã xác nhận (INV-M-01, BR-PRC) |
| OBJ-02 | Không bán quá tồn, không thất thoát tồn kho | INV-S-01…06 |
| OBJ-03 | Mọi đồng tiền đã thu đều gắn với một đơn được giao hoặc một yêu cầu hoàn tiền | INV-M-03…06 |
| OBJ-04 | Không có đơn hay giao dịch kẹt vĩnh viễn ở trạng thái trung gian | REC-01…15 |
| OBJ-05 | Khách được thông báo các mốc quan trọng qua email | BR-NTF |
| OBJ-06 | Quản trị viên vận hành được toàn bộ vòng đời: nhập kho → bán → giao → đối soát → hoàn tiền | FR-ADM, hàng đợi công việc |
| OBJ-07 | Thể hiện rõ nguyên lý SOA: phân rã theo miền, Saga, idempotency, tích hợp ngoài, giám sát | Mục 14 |

### 1.3. Phạm vi

| Trong phạm vi | Ngoài phạm vi |
|---|---|
| Danh mục sách, thể loại, NXB, tìm kiếm, sách mới/nổi bật/bán chạy | Ebook, sách cũ, sách đặt trước, combo/bundle |
| Một kho: nhập kho, điều chỉnh, kiểm kê, giữ kho, xuất kho, nhận hàng hoàn | Nhiều kho, chuyển kho, nhà cung cấp, đơn mua hàng |
| Giỏ hàng, checkout, voucher (một mã/đơn), đặt hàng, hủy đơn | Khuyến mãi tự động, flash sale, điểm thưởng, mã miễn phí vận chuyển |
| COD, VNPay Sandbox, thanh toán lại, đối soát, hoàn tiền **thủ công mô phỏng** | Hoàn tiền tự động qua API, ví điện tử khác, trả góp |
| Vận chuyển **mô phỏng**: bàn giao, hành trình, giao thất bại, giao lại, hoàn hàng | Tích hợp GHN/GHTK, đổi địa chỉ khi đang giao |
| Đánh giá sách của người đã mua và nhận hàng | Hỏi đáp sản phẩm, ảnh trong đánh giá, bình chọn hữu ích |
| Xác thực, xác minh email, quên mật khẩu, email thông báo | Đăng nhập Google, OTP mỗi lần mua, SMS/push |
| Dashboard doanh thu, tiền đã thu, đối soát, hoàn tiền, đơn, tồn kho (SHOULD, duyệt) | Kế toán, hóa đơn VAT điện tử |
| — | Đổi trả sau khi đã giao thành công (D-11), marketplace, Kafka, Kubernetes |

### 1.4. Tác nhân

| Tác nhân | Loại | Mô tả |
|---|---|---|
| Khách vãng lai (Guest) | Người | Người **chưa có tài khoản** (hoặc không đăng nhập): xem, tìm sách, xem đánh giá, tra vận đơn theo mã, đăng ký (UC01, UC07, UC08) |
| Khách hàng (Customer) | Người | Người **có tài khoản khách hàng**. Đăng nhập (UC03) và quên mật khẩu (UC04) thực hiện khi chưa đăng nhập; các Use Case còn lại cần đã đăng nhập. **Không kế thừa** Khách vãng lai (quyết định U-01, `USE_CASE_SPECIFICATION.md`); dùng chức năng công khai qua liên kết trực tiếp tới UC07, UC08. Checkout cần email đã xác minh |
| Quản trị viên (Admin) | Người | Vận hành nhà sách; tài khoản tạo sẵn (BR-AUTH-11); **đóng vai đơn vị vận chuyển** trong nguyên mẫu |
| VNPay Sandbox | Hệ thống ngoài | Cổng thanh toán; gửi Return/IPN; trả lời truy vấn `querydr` |
| Gmail SMTP | Hệ thống ngoài | Nhận thư từ Notification Service và chuyển tới hộp thư khách |
| Thời gian | Tác nhân thời gian **khái niệm** | Không phải service hay hệ thống ngoài. Đại diện mốc hết hạn thanh toán của đơn VNPay (T0 + 30/35) và khởi động UC30. Worker thực thi nằm **trong** Order Service. Các tác vụ định kỳ kỹ thuật (đối soát định kỳ, outbox, phục hồi, gửi lại thư) là cơ chế bên trong ranh giới, không phải tác nhân |

Tác nhân Use Case là **vai trò**; ma trận quyền (mục 4) xét theo **trạng thái xác thực**. Khách hàng và Quản trị viên khi chưa đăng nhập dùng các chức năng của cột "Chưa đăng nhập".

### 1.5. Giả định

| Mã | Giả định | Hệ quả nếu sai |
|---|---|---|
| A-01 | Mọi sách bán có ISBN-13 (hoặc ISBN-10 quy đổi được) | Cần mã hàng nội bộ (SKU) |
| A-02 | Một đơn là một kiện hàng, giao một lần thành công hoặc hoàn về toàn bộ | Cần giao/hoàn một phần |
| A-03 | Tiền tệ VND, số nguyên, không có số lẻ | — |
| A-04 | Admin nhập đúng trạng thái vận chuyển (mô phỏng hãng vận chuyển) | Cần tích hợp hãng thật |
| A-05 | VNPay không chấp nhận thanh toán sau `vnp_ExpireDate` của lần thử. **Chưa kiểm chứng**; thiết kế vẫn an toàn nhờ BR-PAY-13 (tiền đến muộn → hoàn tiền) | Chỉ ảnh hưởng tần suất hoàn tiền |
| A-06 | Khách dùng một email thật, đã xác minh, cho mọi thông báo | — |
| A-07 | Thời gian máy chủ đồng bộ; hạn thanh toán tính theo giờ máy chủ | Hết hạn lệch vài giây |
| A-08 | Tài khoản Gmail gửi thư là tài khoản Google cá nhân dành riêng cho BookStore3P, bật xác minh 2 bước, dùng App Password | Theo Google, App Password không dùng được với tài khoản tổ chức/Advanced Protection |

### 1.6. Ràng buộc

| Mã | Ràng buộc | Nguồn |
|---|---|---|
| C-01 | FastAPI, REST, OpenAPI; database riêng cho từng service; Docker Compose; README | Đề mẫu |
| C-02 | Prometheus + Grafana; truy cập Internet qua ngrok | Phiếu chấm |
| C-03 | 6 microservice: Auth & User, Catalog & Inventory, Cart & Order, Payment, Shipping, Notification. Không thêm service, không Kafka/Kubernetes | Architect |
| C-04 | VNPay: số tiền tối thiểu **5.000 VND**, chỉ VND, số tiền gửi nhân 100 | VNPay FAQ |
| C-05 | VNPay: `vnp_TxnRef` không trùng trong ngày; `vnp_RequestId` của truy vấn không trùng trong ngày | VNPay tài liệu PAY, QueryDR |
| C-06 | VNPay: IPN dùng GET, cần URL công khai có SSL; VNPay ngừng gọi lại khi nhận `RspCode` `00`/`02`; gọi lại tối đa 10 lần, cách 5 phút | VNPay tài liệu PAY |
| C-07 | Google: App Password chỉ dùng khi bật xác minh 2 bước; bị thu hồi khi đổi mật khẩu tài khoản; Google khuyến nghị hạn chế dùng | Google Account Help |
| C-08 | Không xóa volume; thay đổi schema qua Alembic | Architect (D-12, D-20) |
| C-09 | Mailpit chỉ dùng trong kiểm thử tự động; nghiệm thu và demo gửi Gmail thật | Architect |

---

## 2. Sổ quyết định

### 2.1. Đối chiếu 12 mục chờ duyệt tại `BUSINESS_DOMAIN_AUDIT.md` mục 13.4

| # | Mục 13.4 | Quyết định của Architect | Kết quả |
|---|---|---|---|
| 1 | D-16 Notification Service | Duyệt service riêng | **Đã giải quyết** |
| 2 | D-17 Email nào bắt buộc | Duyệt 7 nhóm: xác minh, quên mật khẩu, đặt hàng, thanh toán, hủy đơn, hoàn tiền, **bàn giao vận chuyển**; Gmail thật nằm trong phạm vi được duyệt | **Đã giải quyết.** Thông báo vận chuyển khác (đã giao, giao thất bại) chưa được nêu → không làm |
| 3 | D-18 Xác minh email trước checkout | Bắt buộc; không OTP mỗi lần mua | **Đã giải quyết** |
| 4 | D-19 Hạn 30/15/5 phút | Duyệt; thêm: không mở lần thử mới khi kết quả lần trước chưa rõ | **Đã giải quyết** |
| 5 | D-20 Alembic | Duyệt cho từng database có thay đổi schema | **Đã giải quyết** |
| 6 | D-04 Khách tự hủy đơn VNPay đã trả | Duyệt trước `PROCESSING`; sau đó Admin hủy trước bàn giao, có lý do | **Đã giải quyết** |
| 7 | BR-REF-04 (audit) Trừ phí ship khi giao thất bại | Hoàn toàn bộ, không trừ phí | **Đã giải quyết** |
| 8 | BR-PRC-04 (audit) Giá giảm có xác nhận lại | Architect ghi "giá từng dòng hoặc phí vận chuyển **thay đổi** đều phải xác nhận lại" | **Đã giải quyết:** Architect xác nhận cả tăng và giảm đều phải xác nhận lại (O-03) |
| 9 | Hạn JWT sau đặt lại mật khẩu | Access token 15 phút; vô hiệu phiên cũ bằng cơ chế phù hợp, không tuyên bố thu hồi nếu chưa thiết kế | **Đã giải quyết:** access 15 phút, refresh 7 ngày, xoay vòng, thu hồi; access cũ còn tối đa 15 phút (O-02) |
| 10 | Tài khoản Gmail | Gmail riêng của BookStore3P, gửi tới email đã xác minh của khách | **Đã giải quyết:** chủ dự án chuẩn bị Gmail ở giai đoạn tích hợp; người nhận là email thật đã xác minh của khách (O-04) |
| 11 | Công nghệ seminar | Ghi UNKNOWN | **Đã xác nhận** → O-05: VNPay Sandbox với Python/FastAPI (human operator xác nhận; tham khảo `FogzxJE/vnpay-sandbox-python`) |
| 12 | Quyền repo cho giảng viên | Giữ Private; cấp quyền khi chủ dự án đồng ý hoặc có yêu cầu | **Đã giải quyết** |

### 2.2. Danh sách quyết định cuối cùng

| Mã | Quyết định | Nguồn | Quy tắc chi tiết |
|---|---|---|---|
| D-01 | B2C, một nhà sách, một kho, sách vật lý | Architect | 1.1 |
| D-02 | Giữ kho bằng `stock_reservations`: `HELD` → `CONSUMED` / `RELEASED`. **Tiêu thụ tại thời điểm bàn giao vận chuyển.** Trả giữ kho khác nhập lại hàng hoàn | Architect; thời điểm tiêu thụ do tài liệu này làm rõ | BR-INV |
| D-03 | Lưu đơn `CREATING` trước khi chạy Saga | Architect | BR-CHK |
| D-04 | Khách hủy được đơn (kể cả VNPay đã trả) trước `PROCESSING`; Admin hủy trước bàn giao, bắt buộc lý do | Architect | BR-CAN |
| D-05 | Hoàn tiền thủ công mô phỏng qua bảng `refunds`; hoàn toàn bộ; chống hoàn trùng | Architect | BR-REF |
| D-06 | COD: `COD_PENDING` → `COLLECTED` → `SETTLED` | Architect | BR-COD |
| D-07 | Hàng hoàn chỉ cộng tồn bán được sau khi nhận và kiểm tra | Architect | BR-INV-11, BR-SHP-09 |
| D-08 | Mọi thay đổi giá dòng sách, phí ship, mức giảm voucher → khách xác nhận lại | Architect (+ voucher do tài liệu này mở rộng) | BR-PRC |
| D-09 | Nhiều lần thử thanh toán, mỗi lần một mã giao dịch; lần thành công đầu tiên được tính | Architect | BR-PAY |
| D-10 | Địa chỉ 2 cấp tỉnh/thành – phường/xã | Architect (duyệt D-01…D-15) | BR-AUTH-12 |
| D-11 | Đổi trả sau giao ngoài phạm vi triển khai; không tuyên bố nhà sách từ chối đổi trả | Architect | 1.3 |
| D-12 | Alembic cho từng database có thay đổi; không xóa volume | Architect | BR-MIG |
| D-13 | Vai trò Guest, Customer, Admin (+ tác nhân hệ thống) | Architect | 4 |
| D-14 | Return URL chỉ hiển thị; IPN và `querydr` có chữ ký hợp lệ là căn cứ cập nhật | Architect | BR-PAY, BR-RCN |
| D-15 | 4 nhóm nghiệp vụ cốt lõi | Architect | 14 |
| D-16 | Notification Service riêng | Architect | BR-NTF |
| D-17 | 7 nhóm email | Architect | BR-NTF-01 |
| D-18 | Xác minh email trước checkout | Architect | BR-CHK-01 |
| D-19 | Hạn đơn 30 phút; lần thử ≤ 15 phút, không vượt hạn đơn; ân hạn đối soát 5 phút | Architect | BR-PAY, BR-RCN |
| D-20 | Alembic | Architect | BR-MIG |
| D-21 | Access token 15 phút | Architect | BR-AUTH-06 |
| D-22 | Gmail riêng BookStore3P; Mailpit chỉ trong test tự động | Architect | BR-NTF-11 |
| D-23 | Repo Private; cấp quyền khi chủ dự án đồng ý | Architect | — |
| D-24 | 6 microservice mục tiêu | Architect | C-03 |
| D-25 | Voucher: một mã/đơn, % hoặc số tiền cố định, thời hạn, đơn tối thiểu, giới hạn lượt; thuộc Cart & Order | Architect (chức năng); quy tắc chi tiết đề xuất | BR-VOU |
| D-26 | Đánh giá sách của người đã mua và nhận hàng; thuộc Catalog; Order xác minh quyền | Architect (chức năng); quy tắc chi tiết đề xuất | BR-REV |
| D-27 | Mốc thời gian: hạn đơn T0+30, lần thử ≤ 15 phút, ân hạn đến T0+35; hết hạn thì hủy, trả kho và voucher; tiền thu sau khi hủy → hoàn đúng một lần, không khôi phục đơn | Architect (O-01) | BR-PAY-03, BR-RCN-06, 6.11 |
| D-28 | Access token 15 phút; refresh token 7 ngày, xoay vòng, thu hồi khi đăng xuất/đặt lại mật khẩu | Architect (O-02) | BR-AUTH-06/07 |
| D-29 | Không trả lượt voucher khi đơn hoàn sau bàn giao; hủy trước bàn giao trả lượt đúng một lần | Architect (O-07) | BR-VOU-11/12 |
| D-30 | Ngưỡng miễn phí vận chuyển tính trên tiền hàng sau giảm | Architect (O-08) | BR-VOU-05 |
| D-31 | Mức ưu tiên chức năng | Architect (O-10) | 15.1 |
| D-32 | Bán chạy chỉ tính sách thuộc đơn đã giao thành công | Architect | BR-SRC-06 |
| D-33 | Dashboard tách doanh thu, tiền đã thu, tiền đã đối soát, hoàn tiền; không đọc database service khác | Architect | BR-RPT |
| D-34 | Không có đơn âm hoặc 0 đồng; tổng dưới 5.000 VND chỉ thanh toán COD kèm thông báo | Architect | BR-VOU-06, BR-CHK-09 |
| D-35 | Phân biệt **lần thử được tính** và **khoản dư**; hoàn khoản dư không đổi trạng thái thanh toán của đơn; bằng chứng thành công muộn luôn được ghi nhận | Architect (Review A1) | BR-PAY-08/11/12 |
| D-36 | Phiếu giữ kho theo mã đơn có dấu đã hủy; giữ đến muộn sau khi đã trả bị từ chối; mỗi lần chạy Saga dùng mã đơn mới | Architect (Review A2) | BR-INV-07/08/17 |
| D-37 | Outbox cho Auth, Order, Payment; gửi theo thứ tự từng đối tượng; bên nhận idempotent và xử lý lệnh hủy đến trước | Architect (Review A2/A4) | BR-OBX |
| D-38 | Mốc thời gian phục hồi là mục tiêu khi hệ thống hoạt động bình thường; bất biến tách "luôn đúng" và "sau phục hồi" | Architect (Review A3) | 6.11, 8 |
| D-39 | Tên người đánh giá hiển thị rút gọn (O-09); kiểm quyền đánh giá đồng bộ qua Order (O-13); ưu tiên O-12 | Architect (Review A6) | BR-REV, 15.1 |
| D-40 | IPN/QueryDR mã `07` hoặc hai mã mâu thuẫn → `UNCERTAIN` + đối soát, không mặc định `FAILED` (BR-PAY-07) | Architect (Design Review Gate, **APPROVED**) | BR-PAY-07 |
| D-41 | Order lấy hồ sơ checkout (tài khoản, email đã xác minh, địa chỉ thuộc khách) từ Auth qua API nội bộ; checkout chỉ nhận `address_id` | Design Review Gate 2.1 | BR-CHK-01/02/05 |
| D-42 | Outbox nhận việc bằng lease + mã nhận việc; chọn theo đầu hàng đợi của từng đối tượng | Design Review Gate 2.2 | BR-OBX-08 |
| D-43 | Bù trừ Saga ghi trong outbox cùng transaction đánh dấu `FAILED` | Design Review Gate 2.3 | BR-CHK-06/10, REC-01 |
| D-44 | Order lưu yêu cầu hoàn của mình (`order_refund_requests`) để tính `payment_status`; quy tắc đồng thời của thanh toán | Design Review Gate 2.4 | BR-PAY-11/15 |
| D-45 | `cod_records.user_id` để Payment tự kiểm chủ sở hữu | Design Review Gate 2.5 | INV-A-01 |
| D-46 | Token trong fragment của liên kết; bỏ qua và xóa sự kiện thư chứa token đã hết hạn; nêu rõ giới hạn hủy thư | Design Review Gate 2.6 | BR-NTF-15, BR-OBX-07 |
| D-47 | FIFO toàn đơn giữa các consumer đang bật trong triển khai Order chuyển tiếp, theo opt-in | Design Review Gate §0.1 | BR-OBX-02/08 |
| D-48 | Backfill hạn VNPay legacy từ `created_at` và đối soát kết quả chưa rõ trước job hết hạn | Design Review Gate §0.1 | BR-MIG-04, BR-RCN |
| D-49 | Hợp đồng S5 hợp nhất: `attempt_id`, số tiền, căn cứ, `paid_attempt_id` chỉ trỏ lần thử `PAID` đủ điều kiện tính | Design Review Gate §0.2 (APPROVED WITH CORRECTIONS) | BR-RCN-06, BR-PAY-15 |
| D-50 | Consumer COD tạo/hủy chuyển sang P6-05; chỉ bật đích `payment` khi đủ ba tuyến | Design Review Gate §0.2 (APPROVED) | BR-COD-01/04, BR-OBX-04 |
| D-51 | Thư `PAYMENT_CONFIRMED`, `REFUND_REQUESTED` ở P6-05 | Design Review Gate §0.2 (APPROVED) | BR-NTF-01, BR-REF-08 |
| D-52 | Lưu trữ `payment_db` legacy chỉ đọc; từ chối downgrade làm mất dữ liệu mới | Design Review Gate §0.2 (APPROVED WITH CONDITIONS) | BR-MIG-04 |
| D-53 | Payment dùng Alembic và migration guard, bỏ `create_all` | Design Review Gate §0.2 (APPROVED) | BR-MIG-02/05 |
| D-54 | Idempotency S4 bằng ánh xạ bền vững `request_key` → lần thử | Design Review Gate §0.2 (**APPROVED**) | BR-PAY-02 |
| D-55 | QueryDR: cờ tin cậy, xác minh đầy đủ, giới hạn tần suất an toàn, ngân sách trong S5 | Design Review Gate §0.2 (APPROVED WITH CONDITIONS) | BR-RCN-01/02/09 |
| D-56 | Hết hạn: S5 lỗi, `PAYMENT_UNCONFIRMED`/`PAYMENT_EXPIRED` | Design Review Gate §0.2 (APPROVED WITH CONDITIONS) | BR-RCN-06 |
| D-57 | Thanh toán legacy và cờ bật job hết hạn | Design Review Gate §0.2 (APPROVED WITH CONDITIONS) | BR-MIG-04, D-48 |
| D-58 | Quy tắc bằng chứng thanh toán (callback, merchant, mã, `vnp_TransactionNo`, `vnp_PayDate`, thứ tự muộn, namespace `vnp_TxnRef`) | Design Review Gate §0.2 (APPROVED, gồm chính sách mã 99) | BR-PAY-06/07/08 |
| D-59 | Kiểm thử P6-05: XFAIL, thời gian, vector ký độc lập, mock không phải VNPay | Design Review Gate §0.2 (APPROVED) | — |
| D-60 | Bên nhận không đòi `aggregate_seq` liên tục; sửa tối thiểu frontend Payment | Design Review Gate §0.2 (APPROVED) | BR-OBX-02/03 |

### 2.3. Trạng thái các vấn đề mở

| Mã | Vấn đề | Kết quả | Quy tắc | Còn việc |
|---|---|---|---|---|
| O-01 | Hết hạn đơn mà còn lần thử `UNCERTAIN` | **Duyệt:** hủy, trả kho và voucher; tiếp tục đối soát; tiền thu sau khi hủy → hoàn đúng một lần; không khôi phục đơn, không giữ kho lại | BR-RCN-06, BR-PAY-13, 6.11 | — |
| O-02 | Vô hiệu phiên khi đặt lại mật khẩu | **Duyệt** | BR-AUTH-06/07 | — |
| O-03 | Giá giảm có xác nhận lại | **Duyệt:** cả tăng và giảm | BR-PRC-02 | — |
| O-04 | Tài khoản Gmail | **Duyệt:** chủ dự án chuẩn bị ở giai đoạn tích hợp. **Cập nhật 01/12/2026 (Architect, đóng P6-02):** chấp thuận ngoại lệ dùng Gmail cá nhân do chủ dự án chọn, chỉ cho demo có kiểm soát; địa chỉ và App Password chỉ trong `.env` (`GMAIL_SMTP_SETUP.md`) | BR-NTF-11 | Phase 06 |
| O-05 | Công nghệ seminar | **Đã xác nhận:** VNPay Sandbox với Python/FastAPI (human operator xác nhận; tham khảo `FogzxJE/vnpay-sandbox-python`). `VNPAY_TMN_CODE`/`VNPAY_HASH_SECRET` do operator giữ cục bộ; hiệu lực credentials và cấu hình provider **NOT VERIFIED** | — | — |
| O-06 | Chữ ký `querydr` | **Kiểm chứng ở giai đoạn thiết kế tích hợp; chưa có credentials sandbox thì ghi NOT VERIFIED, không dùng kết quả giả làm bằng chứng.** Đã đối chiếu tài liệu: trang phiên bản/thuật toán của VNPay chỉ định HMAC-SHA512 cho phiên bản 2.1.0; trang QueryDR chỉ ghi `hashWithSecureType` và chuỗi dữ liệu nối bằng `\|` | BR-RCN-09 | Kiểm bằng một lần gọi sandbox trước khi thiết kế API chi tiết (Phase 05) và triển khai |
| O-07 | Voucher khi hoàn sau bàn giao | **Duyệt:** không trả lượt | BR-VOU-11/12 | — |
| O-08 | Ngưỡng miễn phí vận chuyển | **Duyệt:** sau giảm giá | BR-VOU-05 | — |
| O-09 | Tên hiển thị người đánh giá | **Duyệt:** tên rút gọn; không công khai email, SĐT, mã người dùng, mã đơn | BR-REV-04 | — |
| O-10 | Mức ưu tiên chức năng | **Duyệt** | 15.1 | — |
| O-11 | Thực thể Tác giả riêng | **Đã chốt (Phase 04):** `authors` + `book_authors` nhiều-nhiều, có vai trò (tác giả/người dịch) và thứ tự; không duy nhất theo tên (`ERD_SPECIFICATION.md` E-01, E-02) | BR-CAT-05 | — |
| O-12 | Mức ưu tiên các mục không có trong danh sách O-10 | **Duyệt:** MUST gửi lại thư xác minh, nhập kho có chứng từ; SHOULD đổi mật khẩu, chỉ số nghiệp vụ Grafana, theo dõi và gửi lại thư lỗi; COULD hình thức bìa/ngôn ngữ/kích thước; OUT hoàn tiền qua API VNPay | 3, 15.1 | — |
| O-13 | Kiểm quyền đánh giá | **Duyệt:** giữ gọi đồng bộ qua Order, không tạo service mới | BR-REV-01 | — |

**Không còn quyết định nào chặn Phase 03, 04.** Còn mở: O-06 (kiểm chứng ở thiết kế tích hợp), O-04 (Phase 06). O-05 đã xác nhận công nghệ, credentials Seminar NOT VERIFIED. O-11 đã chốt ở Phase 04.

---

## 3. Yêu cầu chức năng

Cột "HT" ghi hiện trạng: **V** đã kiểm chứng · **P** có một phần hoặc có lỗi đã tái hiện · **–** chưa có. Mức ưu tiên ghi (duyệt) hoặc (đề xuất).

### 3.1. Hỗ trợ — Tài khoản (Auth & User)

| Mã | Yêu cầu | HT | Mức |
|---|---|---|---|
| FR-AUTH-01 | Đăng ký tài khoản khách hàng | V (chưa có trạng thái chưa xác minh) | MUST (duyệt) |
| FR-AUTH-02 | Xác minh email qua liên kết | – | MUST (duyệt) |
| FR-AUTH-03 | Gửi lại email xác minh | – | MUST (duyệt) |
| FR-AUTH-04 | Đăng nhập, đăng xuất, duy trì phiên | V (JWT 120 phút) | MUST (duyệt) |
| FR-AUTH-05 | Quên và đặt lại mật khẩu | – | MUST (duyệt) |
| FR-AUTH-06 | Đổi mật khẩu khi đã đăng nhập | – | SHOULD (duyệt) |
| FR-AUTH-07 | Xem, sửa hồ sơ | V | MUST |
| FR-AUTH-08 | Sổ địa chỉ 2 cấp, một địa chỉ mặc định | P (3 cấp, mặc định chưa ép ở DB) | MUST |

### 3.2. Cốt lõi 1 — Danh mục sách, tìm kiếm, đánh giá, tồn kho (Catalog & Inventory)

| Mã | Yêu cầu | HT | Mức |
|---|---|---|---|
| FR-CAT-01 | Xem danh sách, chi tiết sách | V | MUST |
| FR-CAT-02 | Tìm cơ bản theo tên, tác giả, ISBN | V | MUST (duyệt) |
| FR-CAT-03 | Tìm theo tên NXB; tìm không dấu | – | SHOULD (duyệt) |
| FR-CAT-04 | Lọc theo thể loại, NXB, khoảng giá, còn hàng; sắp xếp | P (thiếu "còn hàng", "bán chạy") | MUST |
| FR-CAT-05 | Khu vực sách mới, nổi bật, bán chạy (đơn đã giao) | P (nổi bật, mới nhất) | SHOULD (duyệt) |
| FR-CAT-06 | Admin thêm, sửa, ngừng/mở bán sách; nhiều ấn bản cùng tên | P (trùng tên bị chặn) | MUST (duyệt) |
| FR-CAT-07 | Admin quản lý thể loại, NXB (thêm, sửa, xóa khi chưa dùng) | P (chỉ thêm) | MUST |
| FR-CAT-08 | Sách nhiều tác giả, người dịch | – | SHOULD (duyệt) |
| FR-INV-01 | Nhập kho có số chứng từ | – (đang gộp vào điều chỉnh) | MUST (duyệt) |
| FR-INV-02 | Điều chỉnh tồn có lý do; kiểm kê | P (lý do tùy chọn) | MUST |
| FR-INV-03 | Giữ, trả, tiêu thụ giữ kho theo đơn | P (lỗi `REPRO-09`, `REPRO-11`) | MUST (duyệt) |
| FR-INV-04 | Nhận và kiểm tra hàng hoàn, nhập lại phần bán được | – | MUST (duyệt) |
| FR-INV-05 | Sổ biến động tồn kho | P | MUST |
| FR-INV-06 | Cảnh báo sách sắp hết hàng | – | SHOULD (duyệt) |
| FR-REV-01 | Khách đã nhận hàng viết đánh giá 1–5 sao kèm nhận xét | – | MUST (duyệt) |
| FR-REV-02 | Sửa, xóa đánh giá của mình | – | MUST (duyệt) |
| FR-REV-03 | Xem đánh giá, điểm trung bình, số lượt | – | MUST (duyệt) |
| FR-REV-04 | Admin ẩn/hiện đánh giá vi phạm | – | MUST (duyệt) |

### 3.3. Cốt lõi 2 — Giỏ hàng, voucher, đơn hàng (Cart & Order)

| Mã | Yêu cầu | HT | Mức |
|---|---|---|---|
| FR-CART-01 | Thêm, sửa số lượng, xóa, xem giỏ | V | MUST |
| FR-CART-02 | Hiển thị dòng không mua được (ngừng bán, hết hàng, vượt tồn) | – (`REPRO-02`) | MUST |
| FR-VOU-01 | Admin tạo, sửa, tắt voucher | – | MUST (duyệt) |
| FR-VOU-02 | Khách áp mã, xem trước mức giảm | – | MUST (duyệt) |
| FR-VOU-03 | Giữ, dùng, trả lượt voucher theo vòng đời đơn | – | MUST (duyệt) |
| FR-ORD-01 | Checkout có xác nhận lại giá, phí, voucher | P (`REPRO-01`) | MUST (duyệt) |
| FR-ORD-02 | Đặt hàng COD | V (luồng thuận) | MUST |
| FR-ORD-03 | Đặt hàng VNPay | V (callback mô phỏng) | MUST |
| FR-ORD-04 | Chống đặt trùng | P (`REPRO-03`, `04`, `11`) | MUST |
| FR-ORD-05 | Xem lịch sử, chi tiết đơn, dòng thời gian trạng thái | P | MUST |
| FR-ORD-06 | Khách hủy đơn | P | MUST (duyệt) |
| FR-ORD-07 | Admin đóng gói, hủy đơn có lý do | P | MUST (duyệt) |
| FR-ORD-08 | Lịch sử trạng thái đơn (ai, khi nào, lý do) | – | MUST (duyệt) |
| FR-ORD-09 | Tự hủy đơn quá hạn thanh toán | – | MUST (duyệt) |
| FR-ORD-10 | Mua lại đơn cũ | – | COULD (duyệt) |

### 3.4. Cốt lõi 3 — Thanh toán (Payment)

| Mã | Yêu cầu | HT | Mức |
|---|---|---|---|
| FR-PAY-01 | Tạo lần thanh toán VNPay | V (sandbox mô phỏng; sai domain `REPRO-12`) | MUST |
| FR-PAY-02 | Thanh toán lại trong hạn | – | MUST (duyệt) |
| FR-PAY-03 | Nhận IPN | P (`REPRO-06`, `08`) | MUST |
| FR-PAY-04 | Trang kết quả từ Return URL, chỉ hiển thị | P (đang đổi trạng thái) | MUST (duyệt) |
| FR-PAY-05 | Truy vấn `querydr` và đối soát giao dịch chưa rõ | – | MUST (duyệt) |
| FR-PAY-06 | COD: thu khi giao, đối soát về nhà sách | P (`REPRO-05`) | MUST (duyệt) |
| FR-PAY-07 | Hoàn tiền thủ công mô phỏng | – (`REPRO-06`, `07`) | MUST (duyệt) |
| FR-PAY-08 | Admin tra cứu giao dịch | V | MUST |

### 3.5. Cốt lõi 4 — Vận chuyển (Shipping)

| Mã | Yêu cầu | HT | Mức |
|---|---|---|---|
| FR-SHP-01 | Tính phí theo vùng, miễn phí từ ngưỡng | V (một vùng) | MUST |
| FR-SHP-02 | Tạo vận đơn khi đơn được xác nhận | P (`REPRO-08`) | MUST |
| FR-SHP-03 | Bàn giao cho đơn vị vận chuyển | P | MUST |
| FR-SHP-04 | Cập nhật hành trình | V | MUST |
| FR-SHP-05 | Giao thất bại, giao lại (tối đa 3 lần) | – | MUST (duyệt) |
| FR-SHP-06 | Chuyển hoàn và nhận hàng hoàn | P (cộng kho ngay) | MUST (duyệt) |
| FR-SHP-07 | Khách theo dõi vận đơn; tra mã công khai không lộ dữ liệu cá nhân | P (`REPRO-10`) | MUST |

### 3.6. Hỗ trợ — Thông báo (Notification)

| Mã | Yêu cầu | HT | Mức |
|---|---|---|---|
| FR-NTF-01…07 | 7 nhóm email (BR-NTF-01) qua Gmail SMTP | – | MUST (duyệt) |
| FR-NTF-08 | Admin theo dõi thư lỗi, yêu cầu gửi lại | – | SHOULD (duyệt) |

### 3.7. Quản trị và báo cáo

| Mã | Yêu cầu | HT | Mức |
|---|---|---|---|
| FR-ADM-01 | Hàng đợi việc: đơn cần đóng gói, giao dịch chưa rõ, hoàn tiền chờ xử lý, COD cần đối soát, hàng hoàn cần kiểm | P (danh sách lọc theo trạng thái) | MUST (duyệt) |
| FR-RPT-01 | Dashboard: doanh thu, tổng tiền đã thu, tiền thu ròng, COD đã/chưa đối soát, hoàn tiền đang chờ/đã hoàn, đơn hàng, tồn kho | – | SHOULD (duyệt) |
| FR-OPS-01 | Chỉ số nghiệp vụ trên Grafana | – | SHOULD (duyệt; mốc 9.0 "dashboard có ý nghĩa") |
| FR-UX-01 | Giao diện responsive, chuyên nghiệp, thông báo lỗi tiếng Việt rõ ràng | P | SHOULD (duyệt) |

### 3.8. Yêu cầu phi chức năng

| Mã | Yêu cầu | Căn cứ | Tiêu chí | HT |
|---|---|---|---|---|
| NFR-SEC-01 | Xác thực JWT, phân quyền và chống truy cập tài nguyên của người khác ở backend từng service | INV-A-01/02, BR-AUTH-13 | TC5 | V |
| NFR-SEC-02 | API nội bộ yêu cầu token nội bộ; Gateway chặn `/internal/*` | INV-A-03 | TC5 | V |
| NFR-SEC-03 | Bí mật chỉ nằm trong `.env`; không ghi token, liên kết chứa token, mật khẩu vào log | INV-A-05, BR-NTF-15 | TC5 | Một phần |
| NFR-SEC-04 | Tối thiểu hóa dữ liệu cá nhân ở API công khai (tra vận đơn, đánh giá) | BR-SHP-12, BR-REV-04 | TC5 | – |
| NFR-SEC-05 | Giới hạn tần suất đăng nhập, quên mật khẩu, gửi lại thư, áp mã | BR-AUTH-04/05/08, BR-VOU-17 | TC5 | – |
| NFR-REL-01 | Chống xử lý trùng: idempotency, khóa dòng, ràng buộc duy nhất | INV-D | TC4, TC5 | Một phần |
| NFR-REL-02 | Saga có bù trừ, outbox bền vững, phục hồi sau khi service ngừng | BR-OBX, REC | TC2, TC4 | – |
| NFR-REL-03 | Service phụ thuộc lỗi/timeout → `503`/`504`, không treo, không nuốt lỗi | BR-CAN-03, REC | TC4 | Một phần |
| NFR-REL-04 | Mục tiêu thời gian phục hồi khi hệ thống hoạt động bình thường (3 phút, 36 phút) | 6.11, INV-S-09 | TC3 | – |
| NFR-DATA-01 | Database riêng cho từng service; không service nào đọc database của service khác | 12, BR-RPT-07 | TC2, TC5 | V (5 service) |
| NFR-DATA-02 | Thay đổi schema bằng migration, không mất dữ liệu | BR-MIG | TC6 | – |
| NFR-API-01 | REST, OpenAPI cho từng service qua Gateway, định dạng lỗi thống nhất | C-01 | TC4 | V |
| NFR-API-02 | Kiểm tra dữ liệu đầu vào | C-01 | TC4, TC8 | V |
| NFR-OPS-01 | Đóng gói và khởi chạy bằng Docker Compose có healthcheck | C-01 | TC6 | V |
| NFR-OPS-02 | Truy cập từ Internet qua ngrok | C-02 | TC6 | Chưa kiểm |
| NFR-OBS-01 | Prometheus thu metrics Gateway + 6 service; Grafana dashboard | C-02, BR-RPT-08 | TC7 | V (5 service) |
| NFR-TST-01 | Test API/E2E cho luồng chính và các ngoại lệ trong mục 11 | 11 | TC8 | Một phần (14 test) |
| NFR-UX-01 | Giao diện responsive, thông báo lỗi tiếng Việt, hiển thị trạng thái rõ ràng | FR-UX-01 | TC3, TC9 | Một phần |

---

## 4. Ma trận quyền

✓ được phép · ✓ᵒ chỉ tài nguyên của mình · ✓ᵛ cần email đã xác minh · — không được.

Cột "Chưa đăng nhập" áp cho mọi người dùng chưa có phiên (Khách vãng lai, Khách hàng hoặc Admin chưa đăng nhập). Cột "Khách hàng", "Admin" là người đã đăng nhập với vai trò đó.

| Chức năng | Use Case | Chưa đăng nhập | Khách hàng | Admin | Hệ thống |
|---|---|---|---|---|---|
| Xem, tìm sách; xem đánh giá; ước tính phí ship | UC07 | ✓ | ✓ | ✓ trang công khai như mọi người dùng (xem cả sách ngừng bán qua UC17) | — |
| Đăng ký | UC01 | ✓ | — | — | — |
| Đăng nhập | UC03 | ✓ (tài khoản Khách hàng, Admin) | — | — | — |
| Đăng xuất, làm mới phiên | UC03 | — | ✓ᵒ | ✓ᵒ | — |
| Xác minh email qua liên kết | UC02 | ✓ (token trong thư) | ✓ | — | — |
| Gửi lại thư xác minh | UC02 | — | ✓ᵒ | — | — |
| Quên và đặt lại mật khẩu | UC04 | ✓ (chỉ tài khoản Khách hàng) | — | — | — |
| Đổi mật khẩu | UC05 | — | ✓ᵒ | ✓ᵒ | — |
| Hồ sơ, sổ địa chỉ | UC06 | — | ✓ᵒ | — | — |
| Giỏ hàng | UC09 | — | ✓ᵒ | — | — |
| Áp voucher, đặt hàng | UC10, UC11 | — | ✓ᵒᵛ | — | — |
| Thanh toán, thanh toán lại | UC12 | — | ✓ᵒ | — | — |
| Xem đơn, thanh toán, vận đơn theo đơn (đầy đủ) | UC13 | — | ✓ᵒ | ✓ (tất cả) | — |
| Hủy đơn | UC14, UC21, UC30 | — | ✓ᵒ (trước `PROCESSING`) | ✓ (trước bàn giao, có lý do) | ✓ (hết hạn, tạo đơn lỗi) |
| Mua lại | UC16 | — | ✓ᵒ | — | — |
| Tra vận đơn theo mã (dữ liệu rút gọn) | UC08 | ✓ | ✓ | ✓ trang công khai (xem đầy đủ qua UC22) | — |
| Viết/sửa/xóa đánh giá | UC15 | — | ✓ᵒᵛ (đã nhận hàng) | — | — |
| Ẩn/hiện đánh giá | UC20 | — | — | ✓ | — |
| Quản lý sách, thể loại, NXB, tác giả | UC17 | — | — | ✓ | — |
| Nhập kho, điều chỉnh, kiểm kê | UC18, UC19 | — | — | ✓ | — |
| Quản lý voucher | UC27 | — | — | ✓ | — |
| Đóng gói, hủy đơn có lý do | UC21 | — | — | ✓ | — |
| Bàn giao, cập nhật hành trình, giao thất bại | UC22 | — | — | ✓ | — |
| Nhận và kiểm tra hàng hoàn | UC23 | — | — | ✓ | — |
| Đối soát VNPay, đối soát COD, hoàn tất hoàn tiền | UC24, UC25, UC26 | — | — | ✓ | ✓ (truy vấn tự động, UC31) |
| Xem dashboard, thư lỗi | UC28, UC29 | — | — | ✓ | — |
| Gọi API `/internal/*` | — | — | — | — | ✓ (token nội bộ; Gateway chặn bên ngoài) |
| Nhận IPN | UC12 | — | — | — | VNPay (kiểm chữ ký) |

Admin dùng trang công khai (UC07, UC08) như mọi người dùng; đây không phải mục tiêu của vai trò Admin nên sơ đồ Use Case không vẽ liên kết Admin–UC07/UC08. Admin không có sổ địa chỉ, giỏ hàng, đơn hàng của mình và không dùng luồng quên mật khẩu (tài khoản do người vận hành cấp lại).

Backend từng service kiểm quyền, lấy `user_id` và vai trò từ JWT. Với API đơn hàng, Design Review Gate G-05 và API §1.1 yêu cầu trả `404` cho đơn thuộc khách khác để che sự tồn tại. TC-12 từng ghi `403` trên baseline.

---
## 5. Quy tắc nghiệp vụ

### 5.1. Danh mục sách (BR-CAT) — Catalog & Inventory

**Rà soát chất lượng dữ liệu [HT]:** 51/60 ISBN trong dữ liệu mẫu sai checksum ISBN-13; `slug` duy nhất theo tên nên **không tạo được hai ấn bản cùng tên**; tác giả là một chuỗi, 60 sách mẫu chưa có sách nhiều tác giả; tìm kiếm phân biệt dấu (gõ "mat biec" không ra "Mắt Biếc"); không tìm theo tên NXB.

| Mã | Quy tắc |
|---|---|
| BR-CAT-01 | Một bản ghi **Sách** là **một ấn bản bán được**, định danh bằng ISBN-13. Tái bản có ISBN mới, bìa cứng/bìa mềm, bản đặc biệt là sách khác. Tái bản giữ ISBN cũ là cùng một sách (chỉ cập nhật năm xuất bản) |
| BR-CAT-02 | ISBN nhập vào được chuẩn hóa: bỏ dấu gạch/khoảng trắng; ISBN-10 quy đổi sang ISBN-13 (tiền tố 978). ISBN-13 phải bắt đầu bằng 978/979 và đúng checksum. Duy nhất theo dạng chuẩn hóa |
| BR-CAT-03 | Sách không có ISBN ngoài phạm vi (A-01) |
| BR-CAT-04 | Nhiều ấn bản cùng tên được phép. Đường dẫn thân thiện (`slug`) = tên không dấu + ISBN-13, nên luôn duy nhất |
| BR-CAT-05 | **Tác giả:** mỗi sách có 1–10 tác giả theo thứ tự, hiển thị nối bằng dấu phẩy; tìm được theo từng tên. **Người dịch:** tùy chọn, 0–5 tên. Mô hình **Tác giả** + **Sách–Tác giả** (nhiều-nhiều, có thứ tự và vai trò tác giả/người dịch) — đã chốt ở Phase 04 (O-11). *(SHOULD, duyệt)* |
| BR-CAT-06 | Mỗi sách thuộc đúng **một** thể loại và **một** NXB. Thể loại phẳng, không phân cấp |
| BR-CAT-07 | Thể loại/NXB: tên duy nhất (không phân biệt hoa thường); đổi tên được; **xóa chỉ khi không còn sách nào tham chiếu**, nếu còn thì Admin phải chuyển sách sang mục khác trước |
| BR-CAT-08 | Giá: `original_price` (giá bìa) > 0; 0 < `sale_price` ≤ `original_price`; số nguyên VND. Phần trăm giảm hiển thị = làm tròn (giá bìa − giá bán)/giá bìa |
| BR-CAT-09 | Đổi giá có hiệu lực ngay với giỏ hàng và checkout mới; đơn đã tạo giữ giá chụp lúc đặt (INV-H-01) |
| BR-CAT-10 | Thuộc tính vật lý: số trang ≥ 1, trọng lượng (gram) ≥ 1, năm xuất bản 1900 → năm hiện tại + 1. Hình thức bìa, ngôn ngữ, kích thước là COULD |
| BR-CAT-11 | Trạng thái kinh doanh `ACTIVE` / `INACTIVE`. Sách `INACTIVE`: ẩn khỏi danh sách và tìm kiếm của khách, không thêm giỏ/đặt được, vẫn hiển thị trong đơn cũ và trang chi tiết (nhãn "Ngừng kinh doanh"), đánh giá cũ được giữ |
| BR-CAT-12 | Không xóa cứng sách qua giao diện; chỉ ngừng kinh doanh |
| BR-CAT-13 | "Nổi bật" do Admin chọn thủ công |
| BR-CAT-14 | Dữ liệu mẫu dùng ISBN đúng checksum; nếu không phải ISBN thật của ấn bản đó thì README ghi rõ là dữ liệu minh họa |
| BR-CAT-15 | Tồn kho **không** sửa được qua chức năng sửa thông tin sách (chỉ qua BR-INV) |

### 5.2. Tìm kiếm và khám phá (BR-SRC)

| Mã | Quy tắc |
|---|---|
| BR-SRC-01 | **Tìm cơ bản (MUST):** khớp tên sách, từng tác giả, ISBN (chấp nhận gạch nối, ISBN-10), không phân biệt hoa thường. **Tìm mở rộng (SHOULD):** thêm người dịch, tên NXB và không phân biệt dấu tiếng Việt (kể cả đ/Đ) |
| BR-SRC-02 | Khách chỉ thấy sách `ACTIVE`; Admin có thể xem cả sách ngừng bán |
| BR-SRC-03 | Bộ lọc: thể loại, NXB, khoảng giá bán, chỉ sách còn hàng, nổi bật |
| BR-SRC-04 | Sắp xếp: mới nhất, giá tăng/giảm, giảm giá nhiều nhất, bán chạy, đánh giá cao |
| BR-SRC-05 | **Sách mới:** sách `ACTIVE` mở bán trong 30 ngày gần nhất (theo ngày tạo trên hệ thống), mới nhất trước |
| BR-SRC-06 | **Bán chạy:** xếp theo tổng số lượng sách thuộc **đơn đã giao thành công** (`DELIVERED`) trong 30 ngày gần nhất, theo thời điểm giao. Không tính đơn hủy, đơn giao thất bại, hàng hoàn. Dữ liệu lấy từ sự kiện `DELIVERED` mà Order gửi sang Catalog (BR-INV-16); Catalog không đọc database của Order |
| BR-SRC-07 | Phân trang tối đa 50 sách/trang |

### 5.3. Đánh giá sách (BR-REV) — Catalog & Inventory, xác minh qua Order

| Mã | Quy tắc |
|---|---|
| BR-REV-01 | **Điều kiện viết:** khách đã đăng nhập, email đã xác minh, và Order Service xác nhận khách có **ít nhất một đơn `DELIVERED` chứa sách đó** |
| BR-REV-02 | Mỗi khách có tối đa **một** đánh giá cho mỗi sách. Viết lần hai → `409`, phải sửa đánh giá cũ. Khách chỉ được viết lại sau khi tự xóa đánh giá **đang hiển thị**. Đánh giá **đang bị ẩn** không xóa được và chặn việc viết đánh giá mới cho sách đó, để không né kiểm duyệt bằng cách xóa rồi đăng lại |
| BR-REV-03 | Số sao nguyên 1–5, bắt buộc. Nhận xét tùy chọn, tối đa 1.000 ký tự, văn bản thuần; hiển thị phải escape (chống XSS) |
| BR-REV-04 | Đánh giá lưu: khách, sách, **mã đơn làm bằng chứng mua**, tên hiển thị chụp lúc viết, thời điểm tạo/sửa. **Công khai chỉ:** tên rút gọn (ví dụ "Nguyễn M. A."), số sao, nhận xét, thời điểm, nhãn "Đã mua hàng". Không công khai email, SĐT, mã người dùng, mã đơn (O-09, duyệt) |
| BR-REV-05 | Khách sửa số sao/nhận xét bất cứ lúc nào; hiển thị nhãn "đã chỉnh sửa". Sửa đánh giá đang bị ẩn thì vẫn ẩn |
| BR-REV-06 | Khách xóa đánh giá **đang hiển thị** của mình: xóa mềm, không còn hiển thị, không tính điểm. Đánh giá đang bị ẩn không xóa được (BR-REV-02) |
| BR-REV-07 | Admin **ẩn** đánh giá vi phạm (bắt buộc lý do) và **hiện lại**; Admin không sửa nội dung. Ghi người thao tác, thời điểm |
| BR-REV-08 | Điểm trung bình (1 chữ số thập phân) và số lượt **chỉ tính đánh giá đang hiển thị**; cập nhật trong cùng transaction với thay đổi đánh giá |
| BR-REV-09 | Mọi đánh giá đều mang nhãn "Đã mua hàng" vì BR-REV-01 bắt buộc |
| BR-REV-10 | Sách ngừng kinh doanh: đánh giá cũ giữ nguyên; người đã mua vẫn viết được |
| BR-REV-11 | Order Service không phản hồi khi kiểm tra quyền → `503`, không lưu gì. Không dùng dữ liệu cũ để cấp quyền |
| BR-REV-12 | Giới hạn tần suất ghi đánh giá theo khách (SHOULD) |
| BR-REV-13 | Đánh giá không ảnh hưởng tiền, kho, đơn |

### 5.4. Tồn kho (BR-INV) — Catalog & Inventory

**Ba con số tồn kho:**
- **Có thể bán** (`available` = `stock_quantity` hiện tại): khách nhìn thấy, dùng khi giữ kho.
- **Đang giữ** (`held`) = tổng số lượng giữ kho `HELD`: hàng còn trong kho nhưng đã gán cho đơn chưa bàn giao.
- **Thực có trong kho** (`on_hand`) = `available` + `held`.

| Mã | Quy tắc |
|---|---|
| BR-INV-01 | Mọi thay đổi tồn ghi vào **sổ biến động** với: loại, số lượng thay đổi, `available` trước/sau, tham chiếu (mã đơn hoặc số chứng từ), lý do, người thao tác, thời điểm |
| BR-INV-02 | Loại biến động: `RECEIPT` (nhập kho), `ADJUSTMENT` (điều chỉnh ±), `RESERVE` (giữ), `RELEASE` (trả giữ), `CONSUME` (xuất kho khi bàn giao, không đổi `available`), `RETURN_RESTOCK` (nhập lại hàng hoàn bán được), `RETURN_WRITE_OFF` (hàng hoàn hỏng, không đổi `available`) |
| BR-INV-03 | **Nhập kho:** Admin; số lượng > 0; bắt buộc **số chứng từ** (phiếu nhập/hóa đơn nhà cung cấp); không quản lý nhà cung cấp |
| BR-INV-04 | **Điều chỉnh:** Admin; ± số lượng; bắt buộc mã lý do (`STOCKTAKE` kiểm kê, `DAMAGED` hư hỏng, `LOST` thất lạc, `CORRECTION` sửa sai) và ghi chú; `available` sau điều chỉnh ≥ 0 |
| BR-INV-05 | **Kiểm kê:** Admin nhập số đếm thực tế `on_hand`; hệ thống tính chênh lệch = số đếm − (`available` + `held`) và ghi một điều chỉnh `STOCKTAKE`. Nếu số đếm < `held` → từ chối, phải xử lý các đơn đang giữ trước |
| BR-INV-06 | **Giữ kho** khi tạo đơn: toàn bộ dòng của đơn, tất cả hoặc không; sách phải `ACTIVE` và `available` ≥ số lượng. Mỗi dòng tạo một bản ghi giữ kho `HELD` kèm **đơn giá tại thời điểm giữ**; đơn giá này là giá của đơn |
| BR-INV-07 | **Phiếu giữ kho theo mã đơn:** mỗi mã đơn có tối đa **một** phiếu giữ kho (đầu phiếu có trạng thái + các dòng). Gọi giữ lại cùng mã, cùng danh sách, phiếu đang `HELD` → trả kết quả cũ, không trừ thêm. Cùng mã khác danh sách → `409`. Phiếu đã `RELEASED` hoặc `CONSUMED` → `409 RESERVATION_CLOSED`, **không giữ lại** (không tái sử dụng phiếu đã kết thúc) |
| BR-INV-08 | **Trả giữ kho** (`RELEASE`): cộng lại đúng số lượng các dòng của phiếu `HELD` rồi chuyển phiếu sang `RELEASED`. Phiếu đã `RELEASED` → không làm gì. **Mã chưa từng giữ** → tạo phiếu `RELEASED` không có dòng (**dấu đã hủy**), trả thành công; nhờ đó lệnh giữ đến muộn (do timeout hoặc gửi lại) bị từ chối theo BR-INV-07. Bên gọi không gửi số lượng. Áp dụng khi: tạo đơn thất bại, hủy trước bàn giao, hết hạn thanh toán, khách phải xác nhận lại giá (BR-PRC) |
| BR-INV-09 | **Tiêu thụ** (`CONSUME`) tại thời điểm **bàn giao vận chuyển** (Order chấp nhận chuyển sang `SHIPPING`): `HELD` → `CONSUMED`. Đóng gói (`PROCESSING`) chưa tiêu thụ vì hàng còn trong kho và Admin còn hủy được. Chuyển `HELD` → `CONSUMED` **không đổi** tồn có thể bán vì đã trừ lúc giữ: mỗi dòng đơn chỉ bị trừ tồn **một lần** (INV-S-08) |
| BR-INV-10 | Sau `CONSUMED` không còn trả giữ kho. Mọi lệnh trả giữ kho cho mã đơn đã tiêu thụ → bỏ qua và ghi cảnh báo |
| BR-INV-11 | **Nhập lại hàng hoàn:** chỉ khi đơn đã bàn giao và hàng đã về kho; Admin kiểm tra từng dòng, khai số **bán được** và số **hỏng**, tổng bằng số đã tiêu thụ. Số bán được → `RETURN_RESTOCK`; số hỏng → `RETURN_WRITE_OFF`. Mỗi dòng của đơn chỉ nhập lại **một lần** |
| BR-INV-12 | Phân biệt: **trả giữ kho** là hủy việc dành hàng chưa rời kho; **nhập lại hàng hoàn** là hàng đã rời kho quay về và đã được kiểm tra. Hai thao tác không thay thế nhau |
| BR-INV-13 | Mọi thao tác tồn khóa dòng sách theo thứ tự mã sách (chống bán lố, chống deadlock); `available` không bao giờ âm (ràng buộc database) |
| BR-INV-14 | Catalog **không tự hết hạn** giữ kho; thời hạn do Order quản lý (BR-PAY-03, REC-01). Lý do: chỉ Order biết đơn đã thanh toán hay chưa. Giữ kho của đơn chưa xác nhận có giới hạn trên (INV-S-09, mục 6.11) |
| BR-INV-15 | **Cảnh báo sắp hết hàng** (SHOULD, duyệt): sách `ACTIVE` có `available` ≤ ngưỡng (mặc định 5, Admin chỉnh theo sách) xuất hiện trong danh sách cảnh báo; hết hàng (`available` = 0) đánh dấu riêng |
| BR-INV-16 | Khi đơn `DELIVERED`, Order gửi sự kiện (outbox) sang Catalog; Catalog ghi **thời điểm giao** lên phiếu giữ kho `CONSUMED` của đơn (một đơn giao một lần, A-02; idempotent, không đổi tồn). Dữ liệu này dùng cho "bán chạy" (BR-SRC-06). Đơn hoàn hàng không bao giờ có thời điểm giao |
| BR-INV-17 | **Mỗi lần chạy Saga dùng một mã đơn mới.** Gửi lại cùng khóa idempotency sau khi lần trước `FAILED` tạo một đơn mới với mã đơn mới, không dùng lại mã hay phiếu giữ kho cũ. Gọi lại do lỗi mạng **trong cùng** một lần chạy dùng đúng mã đơn đó (BR-INV-07 bảo đảm không trừ hai lần) |

### 5.5. Giỏ hàng (BR-CART) — Cart & Order

| Mã | Quy tắc |
|---|---|
| BR-CART-01 | Mỗi khách có một giỏ, lưu bền trên server. Khách vãng lai không có giỏ (phải đăng nhập) |
| BR-CART-02 | Thêm/sửa: sách `ACTIVE`; 1 ≤ số lượng ≤ min(`available`, 99). Giỏ **không giữ kho** |
| BR-CART-03 | Xem giỏ: giá bán hiện hành; mỗi dòng có trạng thái `OK`, `INACTIVE` (ngừng bán), `OUT_OF_STOCK`, `INSUFFICIENT` (vượt tồn). Dòng không `OK` **vẫn hiển thị**, không cộng vào tạm tính, và chặn checkout đến khi khách xóa hoặc giảm số lượng |
| BR-CART-04 | Sau khi đặt hàng thành công, chỉ xóa **đúng các dòng đã vào đơn** (số lượng đã đặt); dòng thêm trong lúc đặt hàng được giữ |
| BR-CART-05 | Tạm tính trong giỏ chỉ là ước tính; số tiền chính thức được tính lại khi đặt hàng |

### 5.6. Voucher (BR-VOU) — Cart & Order

**Căn cứ đặt tại Order:** việc dùng voucher phải nguyên tử với việc tạo đơn; cùng database `order_db` nên dùng được một transaction, không cần Saga riêng (mục 15.2).

| Mã | Quy tắc |
|---|---|
| BR-VOU-01 | Voucher gồm: mã (duy nhất, không phân biệt hoa thường, 4–20 ký tự `A–Z 0–9 -`), tên/mô tả, loại `PERCENT` hoặc `FIXED`, giá trị, mức giảm tối đa (chỉ `PERCENT`, tùy chọn), giá trị đơn tối thiểu, thời gian bắt đầu/kết thúc, tổng lượt tối đa (trống = không giới hạn), lượt tối đa mỗi khách (≥ 1, mặc định 1), trạng thái `ACTIVE`/`INACTIVE`, người tạo |
| BR-VOU-02 | **Ràng buộc khi tạo:** `PERCENT` 1–90; `FIXED` > 0 và **nhỏ hơn** giá trị đơn tối thiểu (để tiền hàng sau giảm luôn > 0); kết thúc > bắt đầu |
| BR-VOU-03 | **Hợp lệ** khi: `ACTIVE`; bắt đầu ≤ hiện tại < kết thúc; tạm tính ≥ giá trị đơn tối thiểu; tổng lượt đang giữ/đã dùng < tổng lượt tối đa; lượt của khách đang giữ/đã dùng < lượt tối đa mỗi khách |
| BR-VOU-04 | **Mức giảm** chỉ áp vào **tiền hàng** (tạm tính), không áp vào phí vận chuyển. `PERCENT`: làm tròn xuống (tạm tính × giá trị / 100), không vượt mức giảm tối đa. `FIXED`: bằng giá trị. Luôn ≤ tạm tính Mức giảm sau làm tròn bằng **0** → voucher **không áp dụng**, báo khách lý do, **không** tạo lượt dùng và không tiêu hao lượt (E-29). |
| BR-VOU-05 | Ngưỡng miễn phí vận chuyển xét trên **tiền hàng sau giảm** (O-08, duyệt) |
| BR-VOU-06 | Tổng tiền = tạm tính − giảm giá + phí vận chuyển. Nhờ BR-VOU-02, tiền hàng sau giảm luôn ≥ 10% tạm tính (`PERCENT`) hoặc ≥ 1 đồng (`FIXED`), nên **không có đơn âm hay 0 đồng**; hệ thống không hỗ trợ đơn 0 đồng. Tổng < 5.000 VND → chỉ COD, có thông báo (BR-CHK-09, C-04) |
| BR-VOU-07 | Mỗi đơn tối đa **một** voucher; không cộng dồn |
| BR-VOU-08 | **Xem trước:** khách áp mã ở trang thanh toán; server kiểm tra và trả mức giảm dự kiến. Xem trước **không** giữ lượt dùng |
| BR-VOU-09 | **Giữ lượt** khi tạo đơn: trong cùng transaction ghi dòng đơn và tổng tiền, khóa dòng voucher, kiểm tra lại BR-VOU-03, tạo bản ghi sử dụng `RESERVED`. Mỗi đơn tối đa một bản ghi sử dụng |
| BR-VOU-10 | Đơn chụp lại: mã, loại, giá trị, mức giảm thực tế. Sửa hoặc tắt voucher sau đó không đổi đơn cũ |
| BR-VOU-11 | Vòng đời lượt dùng: `RESERVED` → `USED` khi đơn được xác nhận (COD lúc tạo; VNPay khi đã trả); `RESERVED` → `RELEASED` khi đơn hủy/hết hạn trước khi trả; `USED` → `RELEASED` khi đơn bị hủy **trước bàn giao** (kể cả đã trả và được hoàn tiền). Mỗi lượt được trả **đúng một lần** (cập nhật có điều kiện từ `RESERVED`/`USED`) |
| BR-VOU-12 | Đơn **hoàn hàng sau bàn giao** (giao thất bại): lượt dùng **giữ `USED`**, không trả lại (O-07, duyệt). Lý do: nhà sách đã thực hiện đơn đến khâu giao; tránh lạm dụng |
| BR-VOU-13 | Lượt được trả có thể dùng lại nếu voucher vẫn còn hạn và `ACTIVE` lúc đặt đơn mới |
| BR-VOU-14 | Voucher không hợp lệ giữa lúc xem trước và lúc đặt → `409 VOUCHER_INVALID` kèm lý do (hết hạn, hết lượt, chưa đạt tối thiểu); không tạo đơn; bù trừ theo BR-CHK-06 |
| BR-VOU-15 | Admin không xóa voucher đã có lượt dùng, chỉ tắt. Sau lượt dùng đầu tiên không đổi được loại, giá trị, mức giảm tối đa, đơn tối thiểu; được gia hạn, tăng giới hạn (không thấp hơn số đã dùng), tắt |
| BR-VOU-16 | Số tiền hoàn = số tiền khách **đã thực trả** (sau giảm). Không phân bổ giảm giá xuống từng dòng vì chỉ hoàn toàn bộ đơn |
| BR-VOU-17 | Giới hạn số lần áp mã sai theo khách (chống dò mã) (SHOULD) |

### 5.7. Checkout và đặt hàng (BR-CHK, BR-PRC, BR-ORD) — Cart & Order

| Mã | Quy tắc |
|---|---|
| BR-CHK-01 | Điều kiện: khách đăng nhập, tài khoản **đang hoạt động**, **email đã xác minh**, giỏ có ≥ 1 dòng, mọi dòng `OK`, địa chỉ hợp lệ (2 cấp) **thuộc khách**, phương thức thanh toán được phép (VNPay cần cấu hình hợp lệ và tổng ≥ 5.000 VND). Trạng thái tài khoản, xác minh email và địa chỉ được Order lấy từ **Auth** (API nội bộ `POST /internal/users/{user_id}/checkout-profile`) tại thời điểm xem trước và đặt hàng — không dựa vào claim JWT có thể cũ tới 15 phút, không đọc auth_db |
| BR-CHK-02 | Yêu cầu đặt hàng gồm: `Idempotency-Key`, **`address_id`** (không nhận địa chỉ tự do từ trình duyệt), phiên bản địa chỉ đã thấy (`address_version` = `updated_at` trả về ở bước xem trước), phương thức thanh toán, mã voucher (tùy chọn), **những gì khách đã thấy**: từng dòng `{sách, số lượng, đơn giá}`, mức giảm, phí vận chuyển. Địa chỉ đã bị sửa sau bước xem trước → `409 CHECKOUT_CHANGED` (kèm địa chỉ mới); bị xóa hoặc không thuộc khách → `422 ADDRESS_NOT_FOUND`; tài khoản bị khóa → `403 ACCOUNT_LOCKED` |
| BR-CHK-03 | Mỗi khách chỉ có **một** lần đặt hàng đang xử lý (khóa giỏ của khách). Yêu cầu thứ hai đồng thời → `409 CHECKOUT_IN_PROGRESS` |
| BR-CHK-04 | **Idempotency:** cùng khóa + cùng nội dung → trả lại kết quả cũ; cùng khóa khác nội dung → `409`; khóa đang chạy → `409`; khóa `FAILED` được thử lại, nhưng chỉ **một** yêu cầu giành được quyền chạy lại (cập nhật có điều kiện). Khóa lưu 24 giờ |
| BR-CHK-05 | **Trình tự Saga** (Order điều phối): (0) lấy hồ sơ checkout từ Auth (tài khoản, email đã xác minh, ảnh chụp địa chỉ thuộc khách) — lỗi ở đây chưa tạo gì nên không cần bù trừ; (1) lưu đơn `CREATING` với mã đơn, liên kết khóa idempotency, khóa giỏ, commit; (2) giữ kho ở Catalog theo mã đơn → đơn giá; (3) kiểm voucher, tính mức giảm; (4) lấy phí vận chuyển từ Shipping; (5) so sánh với những gì khách đã thấy (BR-PRC, địa chỉ); (6) **một transaction** `WHERE status = 'CREATING'`: ghi dòng đơn + ảnh chụp (gồm địa chỉ từ bước 0), tổng tiền, lượt voucher `RESERVED`/`USED`, trạng thái `CONFIRMED` (COD) hoặc `PENDING_PAYMENT` (VNPay) cùng hạn thanh toán, xóa dòng giỏ đã đặt, gỡ khóa giỏ, khóa idempotency `COMPLETED`, sự kiện outbox (tạo bản ghi COD hoặc vận đơn, email đặt hàng); (7) với VNPay, sau khi commit mới gọi Payment tạo lần thử đầu tiên. Nhánh thất bại (BR-CHK-06) và nhánh thành công (6) **loại trừ nhau**: đã ghi `FAILED` thì không bao giờ chạy (6) |
| BR-CHK-06 | **Bù trừ bền vững.** Lỗi ở bước 2–5 (kể cả hết thời gian chờ, Catalog ngừng) → **một transaction** order_db: đơn `CREATING` → `FAILED` (cập nhật có điều kiện), khóa idempotency `FAILED`, gỡ khóa giỏ, ghi sự kiện outbox **trả giữ kho theo mã đơn** (an toàn kể cả khi không chắc đã giữ: Catalog tạo dấu đã hủy). Không gọi trả kho đồng bộ rồi mới ghi trạng thái: lệnh trả kho luôn nằm trong outbox trước khi trả lỗi cho khách, nên không mất khi Order chết sau đó. Không đụng tới voucher và giỏ (giỏ chỉ được gỡ khóa) |
| BR-CHK-07 | Payment lỗi ở bước 7 **không** làm hỏng đơn: đơn vẫn `PENDING_PAYMENT`, phản hồi không có liên kết thanh toán, khách bấm "Thanh toán" để tạo lần thử (BR-PAY-02) |
| BR-CHK-08 | Đơn `FAILED` không hiển thị trong danh sách đơn của khách; Admin xem được để điều tra |
| BR-CHK-09 | Trang thanh toán chỉ hiển thị phương thức hợp lệ với tổng tiền hiện tại. Tổng < 5.000 VND hoặc VNPay chưa cấu hình → chỉ còn COD, kèm thông báo "Đơn dưới 5.000đ chỉ hỗ trợ thanh toán khi nhận hàng" (hoặc lý do tương ứng). Gửi VNPay trong trường hợp đó → `422 PAYMENT_METHOD_NOT_ALLOWED` |
| BR-CHK-10 | **Cạnh tranh worker – Saga:** bước (6) của Saga và worker phục hồi (REC-01) đều dùng cập nhật có điều kiện `WHERE status = 'CREATING'`; chỉ một bên thành công. Worker thắng → chính transaction của worker đã ghi `FAILED` + outbox trả kho; Saga thấy 0 dòng được cập nhật → không ghi gì thêm, trả `503`. Khách gửi lại sẽ chạy một lần Saga mới với mã đơn mới. Ngưỡng của worker (2 phút) lớn hơn tổng thời gian chờ tối đa của các lời gọi trong một lần chạy (≈ 23 giây, mục tiêu ≤ 30 giây) |
| BR-PRC-01 | Server **không** dùng giá khách gửi để tính tiền; chỉ để so sánh |
| BR-PRC-02 | Bất kỳ đơn giá, số lượng, dòng sách, mức giảm voucher hoặc phí vận chuyển nào khác những gì khách đã thấy (tăng **hoặc giảm**, O-03) → bù trừ theo BR-CHK-06 (trả giữ kho qua outbox), `409 CHECKOUT_CHANGED` kèm giá trị mới từng dòng; không tạo đơn |
| BR-PRC-03 | Khách đồng ý giá mới thì gửi lại với giá trị mới và **khóa idempotency mới** |
| BR-ORD-01 | Đơn chụp lại: tên, ISBN, ảnh bìa, đơn giá từng dòng; địa chỉ, người nhận; voucher; phí vận chuyển; email khách (từ JWT, đã xác minh) |
| BR-ORD-02 | Tổng tiền đơn = Σ(đơn giá × số lượng) − giảm giá + phí vận chuyển (INV-M-01) |
| BR-ORD-03 | Mọi chuyển trạng thái đơn ghi **lịch sử**: trạng thái cũ, mới, loại tác nhân (`CUSTOMER`, `ADMIN`, `SYSTEM`, `PAYMENT`, `SHIPPING`), mã tác nhân, lý do, thời điểm |
| BR-ORD-04 | Mọi chuyển trạng thái đơn khóa dòng đơn và kiểm trạng thái nguồn trong cùng transaction; thao tác đến sau thấy trạng thái mới → `409` (riêng tin báo tiền đi theo BR-PAY-13) |
| BR-ORD-05 | **Đóng gói:** Admin chuyển `CONFIRMED` → `PROCESSING`; đơn VNPay phải đã trả |
| BR-ORD-06 | Khách xem đơn của mình kèm dòng thời gian trạng thái, thanh toán, vận đơn, voucher, yêu cầu hoàn tiền (nếu có) |
| BR-ORD-07 | **Mua lại** (COULD): thêm các sách của đơn cũ vào giỏ theo giá hiện hành; bỏ qua sách ngừng bán/hết hàng và báo cho khách; không giữ giá cũ |

### 5.8. Hủy đơn (BR-CAN)

| Trạng thái đơn | Khách tự hủy | Admin hủy | Hệ quả |
|---|---|---|---|
| `CREATING`, `FAILED` | — | — | Hệ thống xử lý (REC-01) |
| `PENDING_PAYMENT` | Có | Có, bắt buộc lý do | Trả giữ kho; voucher `RELEASED`; lần thử đang chờ vẫn có thể được xác nhận đã trả → BR-PAY-13 |
| `CONFIRMED` (COD) | Có | Có, bắt buộc lý do | Trả giữ kho; COD `CANCELLED`; voucher `RELEASED`; hủy vận đơn `READY_TO_SHIP` |
| `CONFIRMED` (VNPay đã trả) | Có | Có, bắt buộc lý do | Như trên + **yêu cầu hoàn toàn bộ** số đã trả |
| `PROCESSING` | **Không** | Có, bắt buộc lý do | Như dòng tương ứng theo phương thức |
| `SHIPPING`, `RETURNING` | Không | Không — dùng giao thất bại/hoàn hàng | — |
| `DELIVERED`, `CANCELLED`, `RETURNED` | Không | Không | — |

| Mã | Quy tắc |
|---|---|
| BR-CAN-01 | Khách chọn lý do từ danh sách (đổi ý, đặt nhầm, muốn đổi địa chỉ, khác); Admin bắt buộc lý do dạng văn bản |
| BR-CAN-02 | Hủy và bàn giao vận chuyển cùng đi qua khóa dòng đơn: chỉ một bên thắng (BR-ORD-04) |
| BR-CAN-03 | Trả giữ kho, hủy vận đơn, hủy COD, yêu cầu hoàn tiền, email hủy đơn được ghi vào **outbox** cùng transaction hủy; worker thực hiện đến khi xong. Không bỏ qua lỗi |
| BR-CAN-04 | Hủy hai lần → `409 ALREADY_CANCELLED`, không phát sinh thêm hoàn tiền/trả kho |

### 5.9. Thanh toán VNPay (BR-PAY) — Payment

| Mã | Quy tắc |
|---|---|
| BR-PAY-01 | Một đơn VNPay có 0..N **lần thử**; mỗi lần thử có `txn_ref` duy nhất toàn hệ thống, số tiền = tổng tiền đơn, thời điểm tạo, thời điểm hết hạn |
| BR-PAY-02 | **Tạo lần thử** khi: đơn `PENDING_PAYMENT`; còn ≥ 2 phút trước hạn đơn; tổng ≥ 5.000 VND; **không có lần thử nào `PENDING` hoặc `UNCERTAIN`**; **không có lần thử nào đã ghi nhận tiền** (`PAID`, `REFUND_PENDING`, `REFUNDED`, D-58). Nếu đang có lần thử `PENDING` còn hạn → trả lại đúng liên kết cũ, không tạo mới. Lần thử `PENDING` đã quá hạn mà chưa đối soát → chưa tạo mới (`409 PAYMENT_UNDER_RECONCILIATION`). **Idempotency (D-54, APPROVED):** gửi lại **cùng** khóa yêu cầu với cùng nội dung luôn trả về **cùng** lần thử với trạng thái hiện tại, kể cả khi lần thử đó đã `FAILED`/`EXPIRED`/`PAID`, không bao giờ tạo giao dịch mới; chỉ yêu cầu mới của khách (khóa mới) mới được tạo lần thử mới; mâu thuẫn chưa giải quyết ở lần thử đóng đưa đơn vào đối soát; chỉ trả URL nếu đơn còn mở, trong hạn, chưa có bằng chứng nhận tiền và chính lần thử được trả còn đủ điều kiện; frontend giữ khóa cho retry kỹ thuật; cùng khóa khác nội dung → `409 IDEMPOTENCY_CONFLICT` |
| BR-PAY-03 | **Mốc thời gian** (T0 = lúc đơn vào `PENDING_PAYMENT`): hạn thanh toán của đơn **T0 + 30 phút**; mỗi lần thử hết hạn tại min(lúc tạo + **15 phút**, T0 + 30), gửi VNPay qua `vnp_ExpireDate`; lần thử mới chỉ tạo trước **T0 + 28**; **ân hạn đối soát** từ T0 + 30 đến **T0 + 35**, lúc đó đơn được chốt (BR-RCN-06). Thanh toán lại không gia hạn đơn hay giữ kho (bảng 6.11) |
| BR-PAY-04 | Payment chỉ nhận cấu hình PAY bằng một trong hai URL chính xác `https://sandbox.vnpayment.vn/paymentv2/vpcpay.html` và `https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html`. Dùng URL VNPay cấp cho merchant. Cấu hình QueryDR độc lập (D-58) |
| BR-PAY-05 | **Return URL** chỉ kiểm chữ ký và **đọc** trạng thái lần thử để hiển thị. Không đổi lần thử, đơn hay kho. Nếu lần thử còn `PENDING`, trang hiển thị "đang xác nhận", hỏi lại định kỳ và có thể kích hoạt một truy vấn (BR-RCN-01) |
| BR-PAY-06 | IPN phân tích tham số một lần. Trùng tên → 99; chữ ký không hợp lệ → 97; sai merchant hoặc thiếu trường bắt buộc → 99; định dạng số tiền sai → 04; không tìm được tham chiếu → 01; số tiền khác amount × 100 → 04. Sai danh tính hoặc số tiền không đổi trạng thái tiền. Sau xác minh, phân loại theo BR-PAY-07/08. Mã 99 cho dữ liệu nghiệp vụ không hợp lệ hoặc lần thử chưa có kết quả cuối là chính sách BookStore3P. Mọi IPN được ghi nhật ký. |
| BR-PAY-07 | Ưu tiên theo thứ tự: 07 hoặc chỉ một mã 00 hoặc trạng thái 05/06/09 → UNCERTAIN; mã không nhận diện → INVALID; 00/00 chỉ thành PAID nếu transaction number dương chưa thuộc lần thử khác và có PayDate hợp lệ; 01 → NOT_FINAL; trạng thái 04 với mã đã biết → FAILED + CUSTOMER_CARE; cặp mã thất bại đã biết (09/10/11/12/13/24/51/65/75/79/99 với 02) → FAILED. Tổ hợp còn lại → INVALID. Sau khi kiểm danh tính và tiền, INVALID giữ lần thử trong đối soát (PENDING → UNCERTAIN) và trả 99. Nếu lần thử cũ FAILED/EXPIRED có bằng chứng chưa đủ, đánh dấu CONFLICT và tiếp tục đối soát mà không mở lại lần thử, kể cả khi đơn đã có lần thử mở. Kết quả và outbox ghi nguyên tử trước khi trả 00. |
| BR-PAY-08 | **Lần thử đã chốt:** tin có cùng bằng chứng hoặc cùng kết quả thất bại đã ghi nhận → IPN trả `02`, không đổi gì. **Bằng chứng thành công hợp lệ** (IPN chữ ký đúng, hoặc `querydr` đã xác minh với `00`/`00`, đúng mã giao dịch và số tiền) cho lần thử `FAILED`/`EXPIRED`/`UNCERTAIN` → lần thử chuyển `PAID`, ghi nhật ký `LATE_SUCCESS` kèm bằng chứng, đưa vào hàng đợi Admin xem xét, gửi sự kiện `PAID` cho Order (BR-PAY-09/13); IPN trả `00`. **Không bỏ sót khoản thu vì trạng thái cục bộ đã kết thúc.** Tin mâu thuẫn hoặc thiếu bằng chứng được ghi nhật ký, đưa vào đối soát và trả 99. Tin thất bại cho lần thử đã `PAID` → không đổi, đưa vào hàng đợi Admin. **Thời điểm thanh toán** (`paid_at`) chỉ lấy từ VNPay (`vnp_PayDate` của IPN/QueryDR) hoặc từ bằng chứng Admin nhập khi chốt thủ công; thời điểm máy chủ nhận tin chỉ nằm trong nhật ký. Tin đến muộn hoặc sai thứ tự được so với trạng thái **hiện tại** dưới khóa dòng lần thử; trạng thái đã ghi nhận tiền không bao giờ lùi. Số giao dịch duy nhất trên mọi đường IPN, QueryDR và Admin (D-58) |
| BR-PAY-09 | Order nhận tin `PAID`: nếu đơn `PENDING_PAYMENT` và chưa có lần thử được tính → lần này là **lần thử được tính** (Order lưu mã lần thử); đơn → `CONFIRMED`, `payment_status` `PAID`, voucher `USED`, outbox tạo vận đơn, thư xác nhận thanh toán. **Tin `PAID` lặp lại của chính lần thử được tính → không làm gì** (không tạo hoàn tiền) |
| BR-PAY-10 | Order nhận tin `FAILED`: đơn giữ `PENDING_PAYMENT` để khách thử lại hoặc tự hủy (thay đổi so với [HT] TC-10) |
| BR-PAY-11 | `payment_status` của đơn chỉ phản ánh **lần thử được tính** (hoặc bản ghi COD): `UNPAID` → `PAID` → `REFUND_PENDING` → `REFUNDED` (khi hoàn chính lần thử được tính); `VOID` khi đơn kết thúc mà không thu tiền. Hoàn **khoản dư** của một đơn đã có lần thử được tính **không đổi** `payment_status`. Đơn **không có** lần thử được tính (đã hủy/hết hạn) mà nhận một hoặc **nhiều** khoản đến muộn/trùng: `REFUND_PENDING` khi còn **bất kỳ** yêu cầu hoàn chưa hoàn tất, `REFUNDED` khi **mọi** yêu cầu đã hoàn tất. Căn cứ là bảng `order_refund_requests` của **Order**: mỗi yêu cầu hoàn được ghi vào bảng này **cùng transaction** với lệnh outbox gửi Payment; sự kiện `REFUND_COMPLETED` chuyển đúng dòng của lần thử đó (`WHERE status = 'REQUESTED'`). Vì yêu cầu được ghi trước khi gửi đi, không có khoảnh khắc nào Order coi là "đã hoàn hết" trong khi một yêu cầu khác đang trên đường. Đơn đã `REFUNDED` mà nhận thêm khoản đến muộn → quay lại `REFUND_PENDING` (có nghĩa vụ hoàn mới). Mọi khoản dư hiển thị riêng trên chi tiết đơn |
| BR-PAY-12 | **Chống thu trùng:** mỗi đơn có tối đa **một lần thử được tính**. Mọi lần thử `PAID` khác của cùng đơn là **khoản dư** → hoàn toàn bộ (lý do `DUPLICATE_PAYMENT`). Vai trò "được tính/khoản dư" do Order quyết định, không phải trạng thái của lần thử |
| BR-PAY-13 | **Tiền đến muộn:** lần thử được xác nhận `PAID` khi đơn đã `CANCELLED`/`FAILED`, hoặc đã có lần thử khác được tính → là **khoản dư**; không mở lại đơn, không giữ kho lại, không giao hàng; Order yêu cầu hoàn toàn bộ **đúng một lần** (lý do `LATE_PAYMENT` hoặc `DUPLICATE_PAYMENT`); thư thông báo hoàn tiền |
| BR-PAY-14 | Trang kết quả và email không hiển thị dữ liệu thẻ/ngân hàng ngoài mã giao dịch VNPay và ngân hàng |
| BR-PAY-15 | **Tình huống đồng thời của thanh toán** (chi tiết `MICROSERVICES_ARCHITECTURE.md` mục 6.5): (a) chỉ IPN có chữ ký hợp lệ, phản hồi QueryDR có chữ ký hợp lệ (đúng `txn_ref`, số tiền) hoặc chốt thủ công của Admin kèm bằng chứng là căn cứ ghi nhận tiền; Return URL không bao giờ là căn cứ; (b) mọi xử lý của Order trên sự kiện thanh toán khóa dòng đơn và dùng cập nhật có điều kiện, nên sự kiện cũ hoặc lặp không ghi đè trạng thái mới; (c) worker hết hạn (UC30) và sự kiện `PAID` cùng khóa dòng đơn: bên nào trước thì bên sau thấy trạng thái mới (`CONFIRMED` → bỏ qua hủy; `CANCELLED` → khoản dư, hoàn tiền); worker nhận kết quả đối soát có `PAID` thì ghi nhận thanh toán theo đúng thủ tục của sự kiện; (d) tạo lần thử song song với hủy đơn: sau khi Payment trả liên kết, Order kiểm lại đơn còn `PENDING_PAYMENT` mới trả liên kết cho khách; tiền vẫn đến sau khi hủy → khoản dư, hoàn đúng một lần (BR-PAY-13); (e) IPN `PAID` cho lần thử đã `PAID`/`REFUND_PENDING`/`REFUNDED` → `02`, không đổi; IPN thất bại cho lần thử đã `PAID` → không đổi, cờ `CONFLICT` |

### 5.10. Đối soát VNPay bằng truy vấn (BR-RCN) — Payment

| Mã | Quy tắc |
|---|---|
| BR-RCN-01 | Gọi `querydr` khi: (a) trang kết quả thấy `PENDING` (tối đa 1 lần/30 giây cho mỗi lần thử); (b) lần thử `PENDING` đã quá hạn; (c) trong 5 phút ân hạn sau hạn đơn; (d) lần thử `UNCERTAIN`: mỗi 5 phút trong 24 giờ, sau đó mỗi giờ đến 7 ngày; (e) Admin bấm "Đối soát" |
| BR-RCN-02 | Worker, trang kết quả, S5 và Admin đi qua cùng cơ chế claim, giới hạn 30 giây và backoff 94 của lần thử. Mỗi truy vấn có `vnp_RequestId` mới, không trùng trong ngày; gửi `vnp_TxnRef` và `vnp_TransactionDate` = thời điểm tạo của lần thử. Phản hồi chỉ được dùng để đổi trạng thái tiền khi **đủ cả**: chữ ký hợp lệ, `vnp_TmnCode` đúng merchant, khớp `vnp_TxnRef`, khớp số tiền, mã nhận diện được, quy tắc `vnp_TransactionNo`/`vnp_PayDate` của BR-PAY-07, **và** cấu hình `VNPAY_QUERYDR_TRUSTED` đang bật (chỉ bật sau khi V-05 kiểm chứng thuật toán chữ ký với VNPay Sandbox thật, O-06). Phản hồi từ bộ mô phỏng ký bằng secret test không phải bằng chứng tích hợp VNPay. Giới hạn tần suất được giữ bằng cập nhật có điều kiện trên dòng lần thử, commit **trước** khi gọi mạng, nên nhiều worker/yêu cầu đồng thời không vượt giới hạn và không giữ khóa khi gọi VNPay (D-55) |
| BR-RCN-03 | **Bảng diễn giải** (theo tài liệu QueryDR): `vnp_ResponseCode` `00` + `vnp_TransactionStatus` `00` → `PAID`. `00` + `02` → `FAILED`. `00` + `04` (khách bị trừ tiền ở ngân hàng nhưng giao dịch không thành công ở VNPay) → `FAILED`, đánh dấu cần chăm sóc khách. `00` + `01` (chưa hoàn tất) hoặc `91` (không tìm thấy, chỉ khi phản hồi có chữ ký hợp lệ và xác minh đúng yêu cầu, merchant, tham chiếu và số tiền): trước hạn lần thử → giữ `PENDING`; sau hạn lần thử → `EXPIRED` (dựa trên A-05). `00` + `07` (nghi gian lận) hoặc `05`/`06`/`09` (liên quan hoàn tiền) → `UNCERTAIN`, chuyển Admin |
| BR-RCN-04 | Truy vấn **không có kết quả** (`94`, `97`, `99`, `02`, `03`, hết thời gian chờ, chữ ký phản hồi sai): không đổi trạng thái; nếu lần thử đã quá hạn → `UNCERTAIN`. **Không bao giờ** coi là thất bại |
| BR-RCN-05 | Lần thử `UNCERTAIN` chặn việc tạo lần thử mới cho đơn đó (D-19) |
| BR-RCN-06 | **Hết hạn đơn:** sau hạn đơn + 5 phút ân hạn, Order kiểm các lần thử: có `PAID` → xác nhận đơn (khách đã trả trong hạn, tin đến chậm); tất cả đã `FAILED`/`EXPIRED` hoặc không có lần thử → `CANCELLED` (lý do `PAYMENT_EXPIRED`), trả kho, voucher `RELEASED`, email; còn `UNCERTAIN` → **hủy** với lý do `PAYMENT_UNCONFIRMED`, trả kho, trả voucher; lần thử tiếp tục đối soát; nếu sau đó `PAID` → đúng một yêu cầu hoàn (BR-PAY-13, BR-REF-03); **không khôi phục đơn, không giữ kho lại** (O-01, duyệt). Tin `PAID` đến trong ân hạn (T0 + 30 → T0 + 35) vẫn xác nhận đơn. **Làm rõ (D-56):** trong ân hạn, đối soát (S5) lỗi thì không đổi đơn; từ T0 + 35, nếu không xác nhận được lần thử `PAID` đủ điều kiện tính (kể cả khi S5 lỗi) → hủy `PAYMENT_UNCONFIRMED`, trả kho và voucher đúng một lần. `PAYMENT_EXPIRED` chỉ dùng khi đơn **không có lần thử nào** (và không phải đơn chuyển từ legacy, D-57) hoặc **mọi** lần thử đã `FAILED`/`EXPIRED`. Lần thử đã ghi nhận tiền nhưng đang/đã hoàn tiền không bao giờ được dùng để xác nhận đơn |
| BR-RCN-07 | Sau 7 ngày vẫn `UNCERTAIN`: Admin chốt thủ công `PAID` hoặc `FAILED` **kèm bằng chứng** (mã giao dịch trên cổng quản trị VNPay), ghi người xử lý và thời điểm |
| BR-RCN-08 | Mọi phản hồi truy vấn được ghi nhật ký cùng kết quả kiểm chữ ký |
| BR-RCN-09 | **Chữ ký truy vấn (O-06):** chuỗi dữ liệu nối bằng `\|` theo đúng thứ tự trường trong tài liệu QueryDR (khác cách ký của PAY); phản hồi kiểm theo thứ tự trường phản hồi. Tài liệu "Chuyển đổi phiên bản và thuật toán mã hóa" chỉ định HMAC-SHA512 với khóa bí mật cho phiên bản 2.1.0; trang QueryDR không nêu tên thuật toán, nên **phải kiểm bằng một lần gọi sandbox thật** trước khi bật VNPAY_QUERYDR_TRUSTED trên demo |

### 5.11. COD (BR-COD) — Payment

| Mã | Quy tắc |
|---|---|
| BR-COD-01 | Bản ghi COD tạo từ outbox khi đơn COD được xác nhận; idempotent theo mã đơn; số tiền = tổng tiền đơn |
| BR-COD-02 | `COD_PENDING` → `COLLECTED` khi vận đơn `DELIVERED` (khách đã trả cho đơn vị vận chuyển); đơn `payment_status` → `PAID` |
| BR-COD-03 | `COLLECTED` → `SETTLED` khi Admin **đối soát** (tiền đã về nhà sách): ghi số tham chiếu đối soát, người xử lý, thời điểm; cho phép chọn nhiều đơn một lần |
| BR-COD-04 | `COD_PENDING` → `CANCELLED` khi đơn hủy trước giao hoặc hoàn hàng; đơn `payment_status` → `VOID` |
| BR-COD-05 | Bỏ thao tác "xác nhận đã thu COD" trước khi giao (sửa `REPRO-05`) |
| BR-COD-06 | Ghi nhận giao thành công không phụ thuộc Payment: Order ghi outbox, Payment cập nhật sau |

### 5.12. Hoàn tiền (BR-REF) — Payment, khởi tạo bởi Order

| Mã | Quy tắc |
|---|---|
| BR-REF-01 | Chỉ hoàn cho lần thử VNPay `PAID`. COD không phát sinh hoàn tiền trong phạm vi (tiền chỉ thu khi giao thành công, đổi trả sau giao ngoài phạm vi) |
| BR-REF-02 | Tình huống phát sinh: hủy đơn đã trả (`ORDER_CANCELLED`); giao thất bại và hoàn hàng (`DELIVERY_FAILED`); tiền đến muộn (`LATE_PAYMENT`); thu trùng (`DUPLICATE_PAYMENT`) |
| BR-REF-03 | Mỗi lần thử có tối đa **một** yêu cầu hoàn (chống hoàn trùng). Yêu cầu lặp với cùng lần thử trả lại yêu cầu cũ |
| BR-REF-04 | Số tiền hoàn = **toàn bộ** số đã thu của lần thử, không trừ phí vận chuyển |
| BR-REF-05 | Yêu cầu ghi: lần thử, vai trò (được tính/khoản dư), lý do, ghi chú, người yêu cầu (khách, Admin hoặc hệ thống) và thời điểm; trạng thái `REQUESTED`; lần thử → `REFUND_PENDING`; `payment_status` của đơn đổi theo BR-PAY-11; thư "yêu cầu hoàn tiền" |
| BR-REF-06 | Admin **ghi nhận hoàn tất (mô phỏng)**: nhập mã tham chiếu ghi nhận và ghi chú; hệ thống ghi người xử lý, thời điểm; yêu cầu → `COMPLETED`; lần thử → `REFUNDED`; `payment_status` theo BR-PAY-11; thư "đã hoàn tiền". Mã tham chiếu là mã nội bộ của nguyên mẫu, **không phải** mã giao dịch ngân hàng; không có tiền thật được chuyển. Không sửa được sau khi hoàn tất |
| BR-REF-07 | Hoàn tiền không đổi tồn kho hay trạng thái đơn |
| BR-REF-08 | Giao diện, email và tài liệu ghi rõ "Hoàn tiền mô phỏng – không chuyển tiền thật, không gọi API hoàn tiền VNPay". Thư `REFUND_REQUESTED` chỉ báo **đã ghi nhận yêu cầu hoàn**, không diễn đạt như đã hoàn tiền thành công (D-51). Hoàn tiền qua API VNPay **ngoài phạm vi** (O-12) |

### 5.13. Vận chuyển (BR-SHP) — Shipping

| Mã | Quy tắc |
|---|---|
| BR-SHP-01 | Phí: vùng theo tỉnh/thành (danh sách 34 đơn vị sau 01/07/2025); cước cơ bản đến 3 cuốn, phụ phí từ cuốn thứ 4; miễn phí khi tiền hàng sau giảm ≥ 300.000 VND (BR-VOU-05). Phí chụp vào đơn; vận đơn dùng phí của đơn |
| BR-SHP-02 | Vận đơn tạo từ outbox khi đơn được xác nhận; một đơn một vận đơn; idempotent theo mã đơn; mã vận đơn ngẫu nhiên, không đoán được |
| BR-SHP-03 | **Bàn giao** (`READY_TO_SHIP` → `PICKED_UP`): chỉ khi đơn `PROCESSING`. Shipping hỏi Order trước (đồng bộ); Order khóa đơn, chấp nhận thì đơn → `SHIPPING`, outbox tiêu thụ giữ kho, email "đã bàn giao vận chuyển"; Shipping ghi `PICKED_UP`. Order từ chối (đơn đã hủy) → `409`, vận đơn giữ nguyên |
| BR-SHP-04 | Các bước sau: `PICKED_UP` → `IN_TRANSIT` → `OUT_FOR_DELIVERY` → `DELIVERED` hoặc `DELIVERY_FAILED` |
| BR-SHP-05 | **Giao thất bại** ghi lý do: `UNREACHABLE` (không liên lạc được), `ABSENT` (vắng nhà), `WRONG_ADDRESS`, `REFUSED` (khách từ chối nhận) |
| BR-SHP-06 | **Giao lại:** từ `DELIVERY_FAILED` về `OUT_FOR_DELIVERY` nếu số lần giao < 3 và lý do khác `REFUSED`. Lần thất bại thứ 3 hoặc `REFUSED` → `RETURNING` (căn cứ thực tế: FAHASA hủy đơn sau 3 lần liên hệ không thành công) |
| BR-SHP-07 | `DELIVERED`: ghi thời điểm giao; Order → `DELIVERED`; COD → `COLLECTED`; khách đủ điều kiện đánh giá |
| BR-SHP-08 | `RETURNING`: Order → `RETURNING` |
| BR-SHP-09 | **Nhận hàng hoàn:** Admin xác nhận hàng đã về kho và nhập kết quả kiểm tra từng dòng (bán được/hỏng) qua **Order** (điều phối). Order → `RETURNED`; outbox: Catalog nhập lại (BR-INV-11), Shipping → `RETURNED`, Payment hoàn tiền (VNPay) hoặc hủy COD |
| BR-SHP-10 | `READY_TO_SHIP` → `CANCELLED` khi đơn hủy trước bàn giao |
| BR-SHP-11 | Mọi cập nhật trạng thái đồng bộ với Order là **idempotent**: gửi lại cùng chuyển trạng thái → thành công, không đổi thêm. Nếu Order không phản hồi → thao tác của Admin báo lỗi, vận đơn giữ nguyên, Admin thử lại |
| BR-SHP-12 | **Tra cứu công khai** theo mã vận đơn: chỉ mã vận đơn, trạng thái, dòng thời gian (mô tả không chứa dữ liệu cá nhân), tỉnh/thành đích, ngày giao dự kiến. **Không** trả tên người nhận, SĐT, địa chỉ, mã khách, mã đơn (sửa `REPRO-10`). Chủ đơn và Admin xem đầy đủ |
| BR-SHP-13 | Đơn vị vận chuyển là **mô phỏng**: Admin nhập trạng thái; tên hãng cố định |

### 5.14. Tài khoản, xác minh email, mật khẩu (BR-AUTH) — Auth & User

| Mã | Quy tắc |
|---|---|
| BR-AUTH-01 | Đăng ký: họ tên, email (duy nhất, chữ thường), SĐT Việt Nam 10 số, mật khẩu ≥ 8 ký tự có cả chữ và số. Tài khoản tạo ở trạng thái **chưa xác minh**; gửi email xác minh |
| BR-AUTH-02 | Chưa xác minh: đăng nhập, xem, dùng giỏ được; **không checkout** (`403 EMAIL_NOT_VERIFIED`) |
| BR-AUTH-03 | **Xác minh:** token ngẫu nhiên ≥ 32 byte, chỉ lưu hash; hạn 24 giờ; dùng một lần; token mới vô hiệu token cũ. Liên kết mở trang web, việc xác minh chỉ xảy ra khi người dùng bấm nút (POST), tránh trình quét liên kết kích hoạt. Đã xác minh rồi → báo thành công |
| BR-AUTH-04 | **Gửi lại email xác minh (MUST):** mỗi lần tạo token mới và vô hiệu token cũ; tối đa 1 lần/60 giây, 5 lần/ngày; thư của token cũ nếu chưa gửi sẽ bị hủy (BR-NTF-15) |
| BR-AUTH-05 | Đăng nhập sai → `401` thông báo chung. Tài khoản bị khóa → `403`. Giới hạn 5 lần sai/15 phút theo email + IP (SHOULD) |
| BR-AUTH-06 | Access token JWT hạn **15 phút**, chứa mã người dùng, vai trò, email, trạng thái xác minh, tên hiển thị |
| BR-AUTH-07 | **Phiên làm mới (O-02, duyệt):** khi đăng nhập Auth cấp refresh token ngẫu nhiên, lưu hash cùng hạn 7 ngày; mỗi lần làm mới cấp token mới và vô hiệu token cũ. Đăng xuất thu hồi phiên hiện tại. **Đặt lại/đổi mật khẩu thu hồi mọi phiên.** Access token đã cấp vẫn hợp lệ tối đa 15 phút vì các service tự kiểm JWT — tài liệu ghi rõ, không tuyên bố thu hồi tức thì |
| BR-AUTH-08 | **Quên mật khẩu:** luôn trả cùng thông báo dù email có tồn tại; token hạn 30 phút, dùng một lần, chỉ token mới nhất hiệu lực; tối đa 3 yêu cầu/giờ theo email |
| BR-AUTH-09 | **Đặt lại:** mật khẩu mới theo BR-AUTH-01; ghi thời điểm đổi mật khẩu; thu hồi mọi phiên (BR-AUTH-07) |
| BR-AUTH-10 | **Đổi mật khẩu khi đã đăng nhập (SHOULD):** cần mật khẩu hiện tại. Quy tắc thu hồi **thống nhất với đặt lại mật khẩu:** thu hồi **mọi** phiên làm mới; riêng đổi mật khẩu thì cấp ngay một phiên mới cho thiết bị đang dùng. Access token đã cấp còn hiệu lực tối đa 15 phút |
| BR-AUTH-11 | Admin được tạo sẵn (seed), email đã xác minh; không tự đăng ký thành Admin. Đổi email tài khoản ngoài phạm vi |
| BR-AUTH-12 | Sổ địa chỉ: tối đa 10 địa chỉ; **được phép chưa có địa chỉ nào**. Khi có ≥ 1 địa chỉ thì có **đúng một** địa chỉ mặc định: địa chỉ đầu tiên tự thành mặc định; đặt mặc định mới bỏ mặc định cũ trong cùng transaction; xóa địa chỉ mặc định thì địa chỉ mới nhất còn lại thành mặc định; database bảo đảm tối đa một. Địa chỉ 2 cấp: tỉnh/thành (chọn từ danh sách 34), phường/xã, số nhà/đường; người nhận, SĐT. Địa chỉ cũ có quận/huyện được giữ làm dữ liệu cũ |
| BR-AUTH-13 | Mỗi service tự kiểm chữ ký JWT; vai trò và chủ sở hữu kiểm ở backend |
| BR-AUTH-14 | **Làm mới phiên và đặt lại/đổi mật khẩu** khóa dòng `users` trước, rồi tới `refresh_sessions` (cùng thứ tự, không deadlock). Làm mới chỉ thành công khi phiên chưa thu hồi, chưa hết hạn và được tạo **sau** `password_changed_at`. Không có phiên làm mới nào sống sót sau đặt lại mật khẩu (`ERD_SPECIFICATION.md` mục 7.1) |

### 5.15. Thông báo (BR-NTF) — Notification, nguồn phát Auth và Order

| Mã | Quy tắc |
|---|---|
| BR-NTF-01 | Loại thư: `EMAIL_VERIFICATION`, `PASSWORD_RESET` (Auth); `ORDER_PLACED`, `PAYMENT_CONFIRMED`, `ORDER_CANCELLED`, `REFUND_REQUESTED`, `REFUND_COMPLETED`, `SHIPMENT_HANDED_OVER` (Order) |
| BR-NTF-02 | Payment, Shipping, Catalog **không** gửi thư; Order phát thư đơn hàng vì sở hữu vòng đời đơn |
| BR-NTF-03 | Người nhận: thư tài khoản → email của tài khoản; thư đơn hàng → email chụp trên đơn (đã xác minh lúc đặt) |
| BR-NTF-04 | Mỗi thư có `event_key` duy nhất, ví dụ `ORDER_PLACED:<mã đơn>`, `REFUND_COMPLETED:<mã hoàn tiền>`, `PASSWORD_RESET:<mã token>`. Gửi lại cùng khóa → trả bản ghi cũ, không tạo thư mới |
| BR-NTF-05 | **Auth và Order dùng transactional outbox** (BR-OBX): sự kiện thư ghi cùng transaction với thay đổi nghiệp vụ; bộ chuyển phát đưa sang Notification và thử lại nếu Notification ngừng |
| BR-NTF-06 | Auth ghi sự kiện thư xác minh/đặt lại **cùng transaction** tạo token. Gửi lại = token mới (vô hiệu token cũ) + sự kiện thư mới + sự kiện hủy thư của token cũ. Lỗi gửi không ảnh hưởng tài khoản; khách có thể yêu cầu gửi lại Thứ tự trong transaction: vô hiệu token cũ → sự kiện **hủy thư cũ** → token mới → sự kiện thư mới; outbox FIFO theo người dùng nên lệnh hủy luôn đến trước thư mới. |
| BR-NTF-07 | Notification **lưu thư trước khi gửi**; worker gửi; lỗi tạm thời thử lại lùi dần 1, 5, 15, 30, 60 phút, tối đa 6 lần → `FAILED`. Lỗi vĩnh viễn (địa chỉ không tồn tại) → `FAILED` ngay |
| BR-NTF-08 | Thiếu cấu hình SMTP → thư `SKIPPED`, nghiệp vụ không ảnh hưởng |
| BR-NTF-09 | Giao cho SMTP **ít nhất một lần**; có thể trùng một thư nếu service chết sau khi Gmail nhận nhưng trước khi ghi `SENT`. `Message-ID` cố định theo `event_key`. **Không cam kết gửi đúng một lần** |
| BR-NTF-10 | Nội dung: mã đơn, tên người nhận, tổng tiền, trạng thái, liên kết trang đơn. Không có mật khẩu, địa chỉ đầy đủ, SĐT. Log không chứa token hay liên kết đặt lại |
| BR-NTF-11 | Gửi từ tài khoản Gmail riêng của BookStore3P (A-08) qua SMTP với App Password (ngoại lệ đã duyệt 01/12/2026: Gmail cá nhân của chủ dự án cho demo có kiểm soát, O-04). Thông tin đăng nhập SMTP chỉ có trong `.env` và chỉ truyền vào Notification. Khách không cung cấp thông tin Gmail nào |
| BR-NTF-12 | Test tự động dùng Mailpit; nghiệm thu và demo dùng Gmail thật, gửi tới hộp thư do nhóm kiểm soát |
| BR-NTF-13 | Thư lỗi **không bao giờ** làm rollback nghiệp vụ đã thành công |
| BR-NTF-14 | Admin xem thư `FAILED` và yêu cầu gửi lại (SHOULD) |
| BR-NTF-15 | **Thư chứa token:** Notification không gửi nếu token đã hết hạn (hạn đi kèm sự kiện) hoặc đã bị thay thế (đã nhận lệnh hủy) → thư `CANCELLED`. Ngay trước khi gửi SMTP, worker khóa dòng thư và kiểm lại trạng thái và hạn token. **Giới hạn:** nếu lệnh hủy chưa tới Notification (outbox Auth chậm) khi thư cũ đến hạn gửi, thư cũ **có thể** vẫn được gửi — hệ thống **không** bảo đảm tuyệt đối thư cũ không đi; điều được bảo đảm là token cũ đã bị Auth vô hiệu nên liên kết trong thư cũ không dùng được. Lệnh hủy đến sau khi thư đã `SENT` → không làm gì. Liên kết chứa token chỉ tồn tại trong nội dung thư, payload outbox Auth và thư `PENDING`; bị xóa khi thư `SENT`/`FAILED`/`CANCELLED` và khi sự kiện outbox rời hàng đợi (kể cả bị bỏ qua vì token đã hết hạn, BR-OBX-07); **không bao giờ** ghi vào log, kể cả log lỗi. Token đặt trong **phần `#` (fragment)** của liên kết (`/verify-email.html#token=…`, `/reset-password.html#token=…`): trình duyệt không gửi fragment lên máy chủ nên token không xuất hiện trong access log của Nginx, ngrok hay header `Referer`; trang đọc fragment và gửi token trong **thân** `POST`. Rủi ro khi database bị lộ: `ERD_SPECIFICATION.md` mục 7.1. SMTP: ít nhất một lần, không cam kết đúng một lần |

### 5.16. Outbox và thứ tự sự kiện (BR-OBX)

| Mã | Quy tắc |
|---|---|
| BR-OBX-01 | Auth, Order và Payment dùng **transactional outbox**: sự kiện/lệnh gửi service khác được ghi **cùng transaction** với thay đổi nghiệp vụ, rồi bộ chuyển phát gửi đi |
| BR-OBX-02 | **Thứ tự theo đối tượng:** sự kiện của cùng một đơn (Order, Payment) hoặc cùng một người dùng (Auth) được gửi theo thứ tự tạo; sự kiện sau chỉ gửi khi sự kiện trước đã được bên nhận xác nhận. Sự kiện của các đối tượng khác nhau không chờ nhau Thứ tự xác định bằng **số thứ tự theo đối tượng** (`aggregate_seq`) cấp khi đang giữ khóa của đối tượng, không dựa vào thứ tự mã tự tăng (`ERD_SPECIFICATION.md` E-15). |
| BR-OBX-03 | Mỗi sự kiện có khóa duy nhất; bên nhận **idempotent** theo khóa đó: nhận lại không gây tác động lần hai |
| BR-OBX-04 | **Lệnh hủy đến trước lệnh tạo** được xử lý bằng dấu đã hủy: Catalog (BR-INV-08); Shipping: hủy vận đơn chưa tồn tại → ghi vận đơn `CANCELLED`, lệnh tạo đến sau bị bỏ qua; Payment: hủy COD chưa tồn tại → ghi bản ghi COD `CANCELLED`, lệnh tạo đến sau bị bỏ qua; Notification: hủy thư chưa tồn tại → ghi thư `CANCELLED` |
| BR-OBX-05 | Lệnh phụ thuộc trạng thái chưa sẵn sàng (ví dụ "đánh dấu đã giao" khi phiếu giữ kho chưa `CONSUMED`) → bên nhận trả lỗi tạm thời, outbox gửi lại sau; không bỏ lệnh |
| BR-OBX-06 | Sự kiện chưa gửi thành công không bao giờ bị xóa; tồn đọng được giám sát (BR-RPT-08) |
| BR-OBX-07 | Dữ liệu nhạy cảm trong sự kiện (liên kết chứa token) được xóa khỏi payload ngay khi sự kiện rời hàng đợi: gửi thành công (`DISPATCHED`) **hoặc** bị bỏ qua vì token đã hết hạn trước khi gửi được (`SKIPPED` — worker không gửi thư chứa token đã biết hết hiệu lực) (BR-NTF-15) |
| BR-OBX-08 | **Nhận việc bằng lease, không giữ khóa khi gọi mạng.** Worker: (1) transaction ngắn chọn sự kiện **đầu hàng đợi** của từng đối tượng (số `aggregate_seq` nhỏ nhất còn `PENDING`), chỉ nhận nếu sự kiện đầu đó đã đến hạn và không có lease còn hiệu lực — nếu sự kiện đầu đang bị nhận hoặc chưa đến giờ thử lại thì **bỏ qua cả đối tượng**, không gửi sự kiện sau; nhận bằng cập nhật có điều kiện ghi `claim_token` mới và `locked_until` (30 giây), commit; (2) gửi HTTP (timeout 5 giây) **ngoài transaction**; (3) transaction ngắn ghi kết quả `WHERE claim_token = :mã_của_mình` — lease đã bị worker khác lấy thì kết quả cũ không ghi đè. Worker chết → lease hết hạn → worker khác nhận lại; gửi trùng có thể xảy ra, bên nhận idempotent (BR-OBX-03). Sự kiện outbox không bị xóa trong phạm vi dự án, nên `MAX(aggregate_seq)` không bao giờ lùi và số thứ tự không bị dùng lại |

**Trình tự sự kiện theo đơn** (gửi lần lượt theo BR-OBX-02):

**Ngoại lệ D-47 cho Order trong triển khai chuyển tiếp:** chỉ khi bật opt-in, trước khi chọn head theo `aggregate_seq`, bỏ qua hàng `PENDING` dành cho Payment/Shipping bị tắt vì consumer chưa triển khai. Hàng đó vẫn bền vững, được giám sát và không có ACK giả. Mọi đích đang bật dùng chung FIFO của đơn. Head đang backoff, có lease, gặp lỗi mạng hoặc 5xx vẫn chặn các hàng sau đang bật. Bật đủ consumer và tắt opt-in để dùng lại FIFO toàn đơn, bắt buộc tại P6-10. Các sự kiện đã gửi vượt trong quá khứ giữ nguyên lịch sử, xử lý các hàng còn lại bằng thứ tự, khóa nghiệp vụ, điều kiện trạng thái và dấu hủy theo BR-OBX-03/04. Auth giữ FIFO toàn người dùng.

| Thời điểm | Sự kiện từ Order |
|---|---|
| Đơn COD được xác nhận | tạo COD → tạo vận đơn → thư `ORDER_PLACED` |
| Đơn VNPay được tạo | thư `ORDER_PLACED` |
| Lần thử được tính `PAID` | tạo vận đơn → thư `PAYMENT_CONFIRMED` |
| Khoản dư `PAID` | yêu cầu hoàn khoản dư → thư `REFUND_REQUESTED` |
| Hủy đơn | trả giữ kho → hủy vận đơn → hủy COD hoặc yêu cầu hoàn (thư `REFUND_REQUESTED` theo attempt) → thư `ORDER_CANCELLED` |
| Bàn giao | tiêu thụ giữ kho → thư `SHIPMENT_HANDED_OVER` |
| Giao thành công | COD `COLLECTED` → đánh dấu đã giao ở Catalog |
| Nhận hàng hoàn | nhập lại/hủy hỏng ở Catalog → vận đơn `RETURNED` → hoàn tiền hoặc hủy COD |

### 5.17. Quản trị, kiểm toán, báo cáo (BR-ADM, BR-RPT)

| Mã | Quy tắc |
|---|---|
| BR-ADM-01 | Mọi thao tác ghi của Admin lưu người thao tác và thời điểm: lịch sử đơn, sổ biến động kho, hoàn tiền, đối soát COD, kiểm duyệt đánh giá, thay đổi voucher, chốt giao dịch chưa rõ |
| BR-ADM-02 | Bắt buộc lý do cho: hủy đơn, điều chỉnh kho, ẩn đánh giá, chốt thủ công giao dịch chưa rõ |
| BR-ADM-03 | Hàng đợi việc (FR-ADM-01): đơn `CONFIRMED` cần đóng gói; vận đơn cần cập nhật; giao dịch `UNCERTAIN`; hoàn tiền `REQUESTED`; COD `COLLECTED` chưa đối soát; vận đơn `RETURNING` chờ nhận; thư `FAILED`; sách sắp hết hàng |
| BR-RPT-01 | **Dashboard** (SHOULD) ghép từ API tóm tắt của từng service ở giao diện quản trị, **không** tạo service báo cáo |
| BR-RPT-02 | **Doanh thu** (Order) = Σ tổng tiền đơn `DELIVERED`, theo ngày giao; tách tiền hàng sau giảm và phí vận chuyển. Đơn hủy, đơn hoàn không tính |
| BR-RPT-03 | **Tổng tiền đã thu** (Payment) = Σ mọi lần thử VNPay đạt `PAID` (theo thời điểm thanh toán, gồm cả khoản dư sẽ hoàn) + Σ COD `COLLECTED` và `SETTLED` (theo thời điểm thu) |
| BR-RPT-04 | **COD đã đối soát** = Σ COD `SETTLED`; **COD chưa đối soát** = Σ COD `COLLECTED` chưa `SETTLED`. Đối soát tiền VNPay với sao kê của VNPay ngoài phạm vi; khoản VNPay `PAID` hiển thị riêng là "đã thu qua cổng" |
| BR-RPT-05 | **Hoàn tiền đang chờ** = Σ `REQUESTED`; **Hoàn tiền đã hoàn (mô phỏng)** = Σ `COMPLETED`; **Tiền thu ròng** = tổng tiền đã thu − hoàn tiền đã hoàn. Mục hoàn tiền luôn ghi nhãn "mô phỏng", không trình bày như giao dịch ngân hàng |
| BR-RPT-06 | **Đơn hàng** (Order): số đơn theo trạng thái và theo ngày. **Tồn kho** (Catalog): số sách đang bán, sắp hết, hết hàng, giá trị tồn theo giá bìa |
| BR-RPT-07 | Dashboard **không** truy cập trực tiếp database của service khác; mỗi chỉ số lấy qua API tóm tắt quản trị của service sở hữu dữ liệu |
| BR-RPT-08 | Grafana bổ sung chỉ số nghiệp vụ (SHOULD, O-12): đơn tạo/hủy, thanh toán thành công/thất bại/chưa rõ, outbox tồn đọng, thư lỗi |

### 5.18. Thay đổi schema (BR-MIG)

| Mã | Quy tắc |
|---|---|
| BR-MIG-01 | Không xóa volume, không `docker compose down -v` |
| BR-MIG-02 | Mỗi database có thay đổi schema dùng Alembic với lịch sử riêng; bản đầu mô tả đúng schema hiện tại |
| BR-MIG-03 | Database đang có dữ liệu: sao lưu từng database, đánh dấu (`stamp`) ở bản đầu, rồi nâng cấp. Thử trên bản sao trước |
| BR-MIG-04 | Chuyển dữ liệu cũ có quy tắc: COD `PAID` của đơn đã giao → `COLLECTED`; đơn `CANCELLED` có thanh toán `PAID` đã xác minh → tạo yêu cầu hoàn `system`; đơn VNPay `PENDING_PAYMENT` cũ không có hạn → `created_at + 30 phút` (D-48). Kết quả chưa rõ phải đối soát trước khi bật job hết hạn. Cần bằng chứng để kết luận thành công hoặc thất bại. **Chữ ký tạo bằng secret test/giả lập không phải bằng chứng có giao dịch tiền thật:** lần thử VNPay legacy không chứng minh được secret ký là secret Sandbox của merchant → `UNCERTAIN` hoặc danh sách đối soát; dữ liệu vi phạm ràng buộc → dừng migration có kiểm soát, không tạo lịch sử giả (D-57) |
| BR-MIG-05 | Service nâng cấp schema trước khi nhận request; seed vẫn idempotent |

---
## 6. Bảng chuyển trạng thái

Mọi chuyển trạng thái không có trong bảng là **không hợp lệ** và bị từ chối (`409`). Cột "Tác nhân": C = Customer, A = Admin, S = hệ thống/worker, P = tin từ Payment, H = tin từ Shipping (Admin đóng vai hãng vận chuyển).

### 6.1. Đơn hàng (Order)

| Từ | Sự kiện | Điều kiện | Đến | Tác nhân | Tác động kèm theo |
|---|---|---|---|---|---|
| — | Bắt đầu checkout | BR-CHK-01 | `CREATING` | C | Lưu mã đơn, liên kết khóa idempotency |
| `CREATING` | Lỗi bước 2–5 hoặc quá 2 phút chưa xong (REC-01) | `WHERE status = 'CREATING'` | `FAILED` | S | Cùng một transaction (TX-F): khóa idempotency `FAILED`, gỡ khóa giỏ, outbox trả giữ kho theo mã đơn (BR-CHK-06) |
| `CREATING` | Saga thành công, COD | — | `CONFIRMED` | S | Voucher `USED`; outbox: tạo COD, vận đơn, thư `ORDER_PLACED` |
| `CREATING` | Saga thành công, VNPay | — | `PENDING_PAYMENT` | S | Voucher `RESERVED`; hạn = +30 phút; outbox: thư `ORDER_PLACED` |
| `PENDING_PAYMENT` | Lần thử đầu tiên `PAID` | Chưa có lần thử được tính | `CONFIRMED` | P | Voucher `USED`; outbox: vận đơn, thư `PAYMENT_CONFIRMED` |
| `PENDING_PAYMENT` | Lần thử `FAILED`/`EXPIRED` | — | (giữ nguyên) | P | Khách thử lại được trong hạn |
| `PENDING_PAYMENT` | Khách/Admin hủy | Admin có lý do | `CANCELLED` | C/A | Trả kho; voucher `RELEASED`; `payment_status` `VOID`; thư `ORDER_CANCELLED` |
| `PENDING_PAYMENT` | Hết hạn + ân hạn (BR-RCN-06) | Không có lần thử `PAID` | `CANCELLED` | S | Như trên; lý do `PAYMENT_EXPIRED` hoặc `PAYMENT_UNCONFIRMED` (O-01) |
| `CONFIRMED` | Admin bắt đầu đóng gói | VNPay đã trả | `PROCESSING` | A | — |
| `CONFIRMED` | Khách/Admin hủy | Admin có lý do | `CANCELLED` | C/A | Trả kho; hủy vận đơn; COD `CANCELLED` hoặc hoàn tiền VNPay; voucher `RELEASED`; thư |
| `PROCESSING` | Admin hủy | Có lý do | `CANCELLED` | A | Như dòng trên |
| `PROCESSING` | Bàn giao vận chuyển | Vận đơn `READY_TO_SHIP` | `SHIPPING` | H | Outbox: tiêu thụ giữ kho; thư `SHIPMENT_HANDED_OVER` |
| `SHIPPING` | Giao thành công | — | `DELIVERED` | H | Outbox: COD `COLLECTED` |
| `SHIPPING` | Chuyển hoàn | Lần thất bại thứ 3 hoặc `REFUSED` | `RETURNING` | H | — |
| `RETURNING` | Admin nhận và kiểm tra hàng | Số bán được + hỏng = số đã giao | `RETURNED` | A | Outbox: nhập lại/hủy hàng hỏng, vận đơn `RETURNED`, hoàn tiền (VNPay) hoặc COD `CANCELLED`; voucher giữ `USED` |

Trạng thái kết thúc: `FAILED`, `DELIVERED`, `CANCELLED`, `RETURNED`. Giao lại sau thất bại không đổi trạng thái đơn (`SHIPPING`).

### 6.2. Lần thử thanh toán VNPay (Payment Attempt)

| Từ | Sự kiện | Điều kiện | Đến |
|---|---|---|---|
| — | Tạo lần thử | BR-PAY-02 | `PENDING` |
| `PENDING` | IPN hoặc truy vấn: `00`/`00` | Chữ ký, mã, số tiền hợp lệ | `PAID` |
| `PENDING` | IPN thất bại; truy vấn `00`/`02` hoặc `00`/`04` | Như trên | `FAILED` |
| `PENDING` | Truy vấn `00`/`01` hoặc `91` | Sau hạn lần thử | `EXPIRED` |
| `PENDING` | Truy vấn không có kết quả | Sau hạn lần thử | `UNCERTAIN` |
| `PENDING` | Truy vấn `00`/`07`, `05`, `06`, `09` | — | `UNCERTAIN` |
| `UNCERTAIN` | IPN/truy vấn có kết quả xác định | — | `PAID` / `FAILED` / `EXPIRED` |
| `UNCERTAIN` | Admin chốt có bằng chứng (BR-RCN-07) | Sau 7 ngày | `PAID` / `FAILED` |
| `FAILED` / `EXPIRED` | Bằng chứng thành công hợp lệ (IPN chữ ký đúng hoặc truy vấn đã xác minh) | Đúng mã, số tiền | `PAID` (ghi `LATE_SUCCESS`, Admin xem xét) |
| `PAID` | Yêu cầu hoàn tiền | BR-REF-02 | `REFUND_PENDING` |
| `REFUND_PENDING` | Admin hoàn tất | Có mã tham chiếu | `REFUNDED` |

`FAILED`/`EXPIRED` chỉ chuyển sang `PAID` khi có bằng chứng thành công đã xác minh (BR-PAY-08); không có chiều `PAID` → `FAILED`. Hủy đơn **không** đổi trạng thái lần thử. Vai trò "được tính" hay "khoản dư" do Order quyết định (BR-PAY-12), không phải trạng thái của lần thử.

### 6.3. COD

| Từ | Sự kiện | Đến |
|---|---|---|
| — | Đơn COD xác nhận (outbox) | `COD_PENDING` |
| `COD_PENDING` | Vận đơn `DELIVERED` | `COLLECTED` |
| `COLLECTED` | Admin đối soát, có số tham chiếu | `SETTLED` |
| `COD_PENDING` | Đơn hủy hoặc hoàn hàng | `CANCELLED` |

### 6.4. Hoàn tiền (Refund)

| Từ | Sự kiện | Đến |
|---|---|---|
| — | Order yêu cầu hoàn cho một lần thử `PAID` (chưa có yêu cầu) | `REQUESTED` |
| `REQUESTED` | Admin hoàn tất, có mã tham chiếu | `COMPLETED` |
| `REQUESTED`/`COMPLETED` | Yêu cầu lặp cho cùng lần thử | (không đổi, trả bản ghi cũ) |

### 6.5. Phiếu giữ kho (Stock Reservation, theo mã đơn; trạng thái áp cho cả phiếu)

| Từ | Sự kiện | Đến | Tồn có thể bán |
|---|---|---|---|
| — | Giữ kho khi tạo đơn | `HELD` | − số lượng |
| — | Lệnh trả đến **trước** lệnh giữ | `RELEASED` (dấu đã hủy, không có dòng) | không đổi |
| `RELEASED` / `CONSUMED` | Lệnh giữ đến muộn hoặc gửi lại | (từ chối `409 RESERVATION_CLOSED`) | không đổi |
| `HELD` | Tạo đơn lỗi, hủy trước bàn giao, hết hạn, giá đổi | `RELEASED` | + số lượng |
| `HELD` | Bàn giao vận chuyển | `CONSUMED` | không đổi (đã trừ lúc giữ) |
| `CONSUMED` | Đơn `DELIVERED` (sự kiện từ Order) | (không đổi trạng thái; ghi thời điểm giao, dùng cho bán chạy) | không đổi |
| `CONSUMED` | (hàng hoàn được kiểm tra) | (không đổi trạng thái; ghi biến động `RETURN_RESTOCK`/`RETURN_WRITE_OFF` một lần) | + số bán được |

### 6.6. Vận đơn (Shipment)

| Từ | Sự kiện | Điều kiện | Đến |
|---|---|---|---|
| — | Đơn được xác nhận (outbox) | — | `READY_TO_SHIP` |
| `READY_TO_SHIP` | Bàn giao | Order chấp nhận (đơn `PROCESSING`) | `PICKED_UP` |
| `READY_TO_SHIP` | Đơn bị hủy | — | `CANCELLED` |
| `PICKED_UP` | Trung chuyển | — | `IN_TRANSIT` |
| `IN_TRANSIT` | Đi giao | — | `OUT_FOR_DELIVERY` |
| `OUT_FOR_DELIVERY` | Giao thành công | — | `DELIVERED` |
| `OUT_FOR_DELIVERY` | Giao không thành công (có lý do) | — | `DELIVERY_FAILED` |
| `DELIVERY_FAILED` | Giao lại | Số lần < 3 và lý do ≠ `REFUSED` | `OUT_FOR_DELIVERY` |
| `DELIVERY_FAILED` | Chuyển hoàn | Lần thứ 3 hoặc `REFUSED` | `RETURNING` |
| `RETURNING` | Order xác nhận đã nhận hàng hoàn (outbox) | — | `RETURNED` |

### 6.7. Thư thông báo (Notification)

| Từ | Sự kiện | Đến |
|---|---|---|
| — | Nhận yêu cầu (`event_key` mới) | `PENDING` |
| `PENDING` | Gmail chấp nhận | `SENT` |
| `PENDING` | Lỗi tạm thời, còn lượt | `PENDING` (hẹn giờ thử lại) |
| `PENDING` | Lỗi vĩnh viễn hoặc hết 6 lượt | `FAILED` |
| `PENDING` | SMTP chưa cấu hình | `SKIPPED` |
| `PENDING` | Token trong thư hết hạn hoặc bị thay thế | `CANCELLED` |
| `FAILED` | Admin yêu cầu gửi lại (SHOULD); **không áp dụng cho thư chứa token** — khách tự yêu cầu gửi lại để có token mới | `PENDING` |

### 6.8. Lượt dùng voucher (Voucher Redemption)

| Từ | Sự kiện | Đến |
|---|---|---|
| — | Tạo đơn COD | `USED` |
| — | Tạo đơn VNPay | `RESERVED` |
| `RESERVED` | Đơn VNPay được xác nhận | `USED` |
| `RESERVED` | Đơn hủy/hết hạn trước khi trả | `RELEASED` |
| `USED` | Đơn hủy **trước** bàn giao | `RELEASED` (đúng một lần) |
| `USED` | Đơn hoàn hàng **sau** bàn giao | (giữ `USED`, O-07 duyệt) |

### 6.9. Đánh giá (Review)

| Từ | Sự kiện | Đến | Tính vào điểm |
|---|---|---|---|
| — | Khách đủ điều kiện viết | `VISIBLE` | Có |
| `VISIBLE` | Admin ẩn (có lý do) | `HIDDEN` | Không |
| `HIDDEN` | Admin hiện lại | `VISIBLE` | Có |
| `VISIBLE` | Chủ đánh giá xóa | `DELETED` | Không |

Sửa nội dung không đổi trạng thái. `HIDDEN` không xóa được bởi khách và chặn đánh giá mới của khách đó cho sách đó (BR-REV-02).

### 6.10. Tài khoản và sự kiện outbox

| Đối tượng | Chuyển trạng thái |
|---|---|
| Tài khoản | `UNVERIFIED` → `VERIFIED` (xác minh email). Khóa tài khoản là COULD |
| Sự kiện outbox (kỹ thuật) | `PENDING` → `DISPATCHED`; hoặc `PENDING` → `SKIPPED` (chỉ sự kiện thư chứa token đã hết hạn trước khi gửi được, BR-OBX-07). Lỗi thì thử lại lùi dần, tối đa cách nhau 10 phút, **không bao giờ bỏ** sự kiện nghiệp vụ; worker nhận việc bằng lease (BR-OBX-08); tồn đọng lâu được báo trên Grafana |

### 6.11. Mốc thời gian thanh toán và giữ kho (D-27)

T0 = thời điểm đơn VNPay vào `PENDING_PAYMENT`. Worker chạy mỗi ≤ 1 phút.

| Mốc | Sự kiện | Quy tắc |
|---|---|---|
| T0 | Đơn tạo, kho đã giữ, voucher `RESERVED`; lần thử đầu tiên (hạn T0 + 15) | BR-CHK-05, BR-PAY-03 |
| T0 → T0 + 28 | Khách được tạo lần thử mới khi lần trước `FAILED`/`EXPIRED` và không có lần nào `PENDING`/`UNCERTAIN` | BR-PAY-02 |
| ≤ T0 + 30 | Mọi lần thử hết hạn (min(tạo + 15, T0 + 30)) | BR-PAY-03 |
| T0 + 30 → T0 + 35 | Ân hạn: truy vấn các lần thử chưa chốt; tin `PAID` đến vẫn xác nhận đơn | BR-RCN-06 |
| T0 + 35 | Chốt: có `PAID` → `CONFIRMED`; không → `CANCELLED`, trả kho và voucher | BR-RCN-06 |
| Sau T0 + 35 | Lần thử `UNCERTAIN` tiếp tục đối soát đến 7 ngày; `PAID` → hoàn đúng một lần; đơn không khôi phục | BR-PAY-13, BR-RCN-07 |

**Mục tiêu thời gian giữ kho** (khi các service và database hoạt động bình thường): đơn `CREATING` ≤ 2 phút + 1 chu kỳ worker (≈ 3 phút); đơn VNPay chưa thanh toán ≤ T0 + 35 + 1 chu kỳ worker (≈ 36 phút). Đây là **mục tiêu**, không phải bảo đảm tuyệt đối: khi Order, Catalog hoặc database ngừng, việc trả kho diễn ra khi chúng hoạt động trở lại, vì mọi tác vụ phục hồi dựa trên trạng thái đã lưu (REC-16). Đơn đã xác nhận (COD hoặc đã trả) giữ kho đến khi bàn giao hoặc hủy, vì đó là đơn đang được thực hiện.

---

## 7. Ma trận trạng thái liên miền

### 7.1. Tổ hợp hợp lệ (sau khi các tác vụ nền đã chạy xong)

| Đơn | Giữ kho | Thanh toán | Vận đơn | Hoàn tiền | Voucher |
|---|---|---|---|---|---|
| `CREATING` | không có hoặc `HELD` | không có | không có | không có | không có |
| `FAILED` | không có hoặc `RELEASED` | không có | không có | không có | không có |
| `PENDING_PAYMENT` | `HELD` | 0..N lần thử, không lần nào được tính; ≤ 1 lần `PENDING`/`UNCERTAIN` | không có | chỉ cho lần thử đến muộn/trùng | `RESERVED` |
| `CONFIRMED` / `PROCESSING` (VNPay) | `HELD` | đúng 1 lần thử được tính `PAID` | `READY_TO_SHIP` | chỉ cho lần thử trùng | `USED` |
| `CONFIRMED` / `PROCESSING` (COD) | `HELD` | `COD_PENDING` | `READY_TO_SHIP` | không có | `USED` |
| `SHIPPING` | `CONSUMED` | VNPay `PAID` / COD `COD_PENDING` | `PICKED_UP`…`DELIVERY_FAILED` | như trên | `USED` |
| `DELIVERED` | `CONSUMED` | VNPay `PAID` / COD `COLLECTED` hoặc `SETTLED` | `DELIVERED` | như trên | `USED` |
| `CANCELLED` | `RELEASED` | VNPay: mọi lần thử `PAID` đều có hoàn tiền; có thể còn `UNCERTAIN` (O-01, duyệt). COD: `CANCELLED` | không có hoặc `CANCELLED` | 1 cho mỗi lần thử `PAID` | `RELEASED` |
| `RETURNING` | `CONSUMED` | VNPay `PAID` / COD `COD_PENDING` | `RETURNING` | như `SHIPPING` | `USED` |
| `RETURNED` | `CONSUMED` + đã ghi nhập lại/hủy hỏng | VNPay `REFUND_PENDING`/`REFUNDED`; COD `CANCELLED` | `RETURNED` | 1 cho lần thử được tính (+ trùng) | `USED` |

### 7.2. Tổ hợp không hợp lệ (phải không bao giờ xảy ra)

| Mã | Tổ hợp | Quy tắc ngăn chặn | Hiện trạng |
|---|---|---|---|
| X-01 | Đơn `CANCELLED`/`RETURNED` có lần thử `PAID` mà không có hoàn tiền | BR-PAY-13, BR-REF-02 | **Có xảy ra** (`REPRO-05`, `06`, `07`) |
| X-02 | Hai lần thử `PAID` cùng được tính cho một đơn | BR-PAY-12 | Chưa kiểm |
| X-03 | Đơn `CANCELLED`/`FAILED` còn giữ kho `HELD` | BR-CAN-03, REC-01 | **Có xảy ra** (`REPRO-11`) |
| X-04 | Giữ kho `CONSUMED` cho đơn bị hủy | BR-SHP-03 (hủy và bàn giao qua khóa đơn) | — |
| X-05 | Vừa `RELEASED` vừa nhập lại hàng hoàn | BR-INV-10, BR-INV-12 | — |
| X-06 | Đơn `DELIVERED` mà COD vẫn `COD_PENDING` | BR-COD-06 | Có thể (lỗi đồng bộ) |
| X-07 | COD `SETTLED`/`COLLECTED` khi đơn chưa giao | BR-COD-05 | **Có xảy ra** (`REPRO-05`) |
| X-08 | Đơn `SHIPPING` mà vận đơn `READY_TO_SHIP` hoặc `CANCELLED` | BR-SHP-03, REC-10 | — |
| X-09 | Đơn `CONFIRMED` trở đi không có vận đơn | REC-04 | **Có xảy ra** (`REPRO-08`) |
| X-10 | Số tiền thanh toán ≠ tổng tiền đơn | INV-M-02 | — |
| X-11 | Lượt voucher `USED` cho đơn `FAILED` | BR-CHK-06 | — |
| X-12 | Đánh giá không có đơn `DELIVERED` tương ứng | BR-REV-01 | — |
| X-13 | Hai đơn từ một giỏ do gửi đồng thời | BR-CHK-03 | **Có xảy ra** (`REPRO-03`) |

### 7.3. Trạng thái trung gian cần phục hồi

| Trạng thái trung gian | Nguyên nhân | Phát hiện | Phục hồi |
|---|---|---|---|
| Đơn `CREATING` > 2 phút | Order chết giữa Saga | Worker Order | REC-01 |
| Đơn `CONFIRMED` chưa có vận đơn | Shipping ngừng | Outbox tồn đọng | REC-04 |
| Đơn COD chưa có bản ghi COD | Payment ngừng | Outbox tồn đọng | REC-04 |
| Đơn `CANCELLED` còn `HELD` | Catalog ngừng | Outbox tồn đọng | REC-04 |
| Đơn `SHIPPING` còn `HELD` | Catalog ngừng | Outbox tồn đọng | REC-04 |
| Lần thử `PAID` chưa phản ánh lên đơn | Order ngừng | Outbox Payment | REC-06 |
| Lần thử `PENDING` quá hạn | Không nhận IPN | Worker Payment | REC-07 |
| Lần thử `UNCERTAIN` | Truy vấn không có kết quả | Worker Payment, hàng đợi Admin | REC-08 |
| Đơn `PENDING_PAYMENT` quá hạn + ân hạn | Khách bỏ dở | Worker Order | REC-09 |
| Đơn đã hủy/hoàn có tiền mà chưa có hoàn tiền | Payment ngừng | Outbox Order | REC-04 |
| Đơn `SHIPPING` mà vận đơn `READY_TO_SHIP` | Shipping ghi lỗi sau khi Order chấp nhận | Hàng đợi Admin | REC-10 |
| Thư `PENDING` | Gmail lỗi | Worker Notification | REC-12 |

---

## 8. Bất biến hệ thống

**Loại:** *Luôn đúng* = đúng tại mọi thời điểm, bảo đảm bằng ràng buộc database, transaction hoặc khóa. *Sau phục hồi* = có thể tạm sai khi service/kết nối gián đoạn, trở lại đúng khi tác vụ nền và outbox đã xử lý xong (mục 7.3, mục 10). *Mục tiêu* = mục tiêu thời gian khi hệ thống hoạt động bình thường, không phải bảo đảm tuyệt đối.

### 8.1. Tiền (INV-M)

| Mã | Loại | Bất biến |
|---|---|---|
| INV-M-01 | Luôn đúng | Tổng tiền đơn = Σ(đơn giá × số lượng) − giảm giá + phí vận chuyển; 0 ≤ giảm giá ≤ tạm tính; tổng > 0 |
| INV-M-02 | Luôn đúng | Số tiền mỗi lần thử VNPay và bản ghi COD = tổng tiền đơn |
| INV-M-03 | Luôn đúng | Mỗi đơn có tối đa một lần thử được tính |
| INV-M-04 | Sau phục hồi | Mỗi lần thử `PAID` hoặc là lần được tính của đơn chưa hủy/chưa hoàn, hoặc có đúng một yêu cầu hoàn |
| INV-M-05 | Luôn đúng | Số tiền hoàn = số tiền lần thử; tối đa một hoàn tiền mỗi lần thử; `COMPLETED` không sửa được |
| INV-M-06 | Luôn đúng | COD `COLLECTED`/`SETTLED` ⇒ đơn `DELIVERED`; `SETTLED` ⇒ đã từng `COLLECTED` |
| INV-M-07 | Luôn đúng | Đơn VNPay có tổng ≥ 5.000 VND |
| INV-M-08 | Luôn đúng | Return URL không bao giờ thay đổi trạng thái tiền |
| INV-M-09 | Luôn đúng | Giá khách gửi lên không bao giờ dùng để tính tiền |
| INV-M-10 | Luôn đúng | Không có đơn âm hoặc 0 đồng; tiền hàng sau giảm ≥ 1 đồng |
| INV-M-11 | Luôn đúng | Đơn có tổng < 5.000 VND không có lần thử VNPay |
| INV-M-12 | Luôn đúng | Hoàn khoản dư không đổi `payment_status` của đơn đã có lần thử được tính; tin `PAID` lặp của lần thử được tính không tạo hoàn tiền |
| INV-M-13 | Sau phục hồi | Mọi bằng chứng thanh toán thành công hợp lệ đều dẫn tới một lần thử `PAID` được tính hoặc một yêu cầu hoàn |

### 8.2. Tồn kho (INV-S)

| Mã | Loại | Bất biến |
|---|---|---|
| INV-S-01 | Luôn đúng | Tồn có thể bán ≥ 0 |
| INV-S-02 | Luôn đúng | Tồn có thể bán của mỗi sách = tổng các thay đổi trong sổ biến động |
| INV-S-03 | Luôn đúng | Giữ kho của một đơn khớp đúng sách và số lượng của đơn |
| INV-S-04 | Luôn đúng | Mỗi bản ghi giữ kho rời `HELD` tối đa một lần |
| INV-S-05 | Sau phục hồi | Đơn `CANCELLED`/`FAILED` không còn `HELD`; đơn `SHIPPING` trở đi có giữ kho `CONSUMED` (sau phục hồi) |
| INV-S-06 | Luôn đúng | Với mỗi dòng đơn `RETURNED`: số nhập lại + số hủy hỏng = số đã tiêu thụ, ghi đúng một lần |
| INV-S-07 | Luôn đúng | Tồn thực có (có thể bán + đang giữ) ≥ 0 |
| INV-S-08 | Luôn đúng | Mỗi dòng đơn trừ tồn có thể bán đúng một lần (lúc giữ); `HELD` → `CONSUMED` không trừ thêm |
| INV-S-09 | Mục tiêu | Giữ kho của đơn chưa xác nhận được trả trong khoảng 3 phút (`CREATING`) hoặc 36 phút (VNPay chưa thanh toán) khi hệ thống hoạt động bình thường |
| INV-S-10 | Luôn đúng | Phiếu giữ kho `RELEASED`/`CONSUMED` không bao giờ quay lại `HELD`; lệnh giữ đến sau dấu đã hủy không trừ tồn |

### 8.3. Quyền truy cập (INV-A)

| Mã | Loại | Bất biến |
|---|---|---|
| INV-A-01 | Luôn đúng | Khách chỉ đọc/ghi giỏ, đơn, thanh toán, vận đơn, địa chỉ, đánh giá của mình |
| INV-A-02 | Luôn đúng | Thao tác quản trị chỉ thực hiện được với vai trò Admin, kiểm ở backend |
| INV-A-03 | Luôn đúng | API nội bộ chỉ nhận token nội bộ; Gateway chặn `/internal/*` |
| INV-A-04 | Luôn đúng | Tra vận đơn công khai không lộ dữ liệu cá nhân |
| INV-A-05 | Luôn đúng | Bí mật (JWT, token nội bộ, SMTP, VNPay) không có trong mã nguồn, log, email |
| INV-A-06 | Luôn đúng | Chỉ email đã xác minh mới checkout được |

### 8.4. Chống trùng (INV-D)

| Mã | Loại | Bất biến |
|---|---|---|
| INV-D-01 | Luôn đúng | Một đơn cho mỗi (khách, khóa idempotency) |
| INV-D-02 | Luôn đúng | Tối đa một checkout đang chạy mỗi khách |
| INV-D-03 | Luôn đúng | Tối đa một lần thử `PENDING`/`UNCERTAIN` mỗi đơn |
| INV-D-04 | Luôn đúng | `txn_ref` duy nhất toàn hệ thống |
| INV-D-05 | Luôn đúng | Một vận đơn, một bản ghi COD cho mỗi đơn |
| INV-D-06 | Luôn đúng | Một lượt voucher mỗi đơn; lượt `RESERVED`+`USED` không vượt giới hạn tổng và giới hạn mỗi khách |
| INV-D-07 | Luôn đúng | Một hoàn tiền mỗi lần thử |
| INV-D-08 | Luôn đúng | Một thư mỗi `event_key` |
| INV-D-09 | Luôn đúng | Một đánh giá chưa xóa cho mỗi (khách, sách) |
| INV-D-10 | Luôn đúng | Một bộ giữ kho cho mỗi mã đơn |
| INV-D-11 | Luôn đúng | Mỗi lượt voucher được trả tối đa một lần |
| INV-D-12 | Luôn đúng | Mỗi đơn bị tính vào "bán chạy" tối đa một lần, và chỉ khi `DELIVERED` |
| INV-D-13 | Luôn đúng | Một khách không có hai đánh giá chưa xóa cho một sách; đánh giá bị ẩn chặn việc viết lại |

### 8.5. Lịch sử (INV-H)

| Mã | Loại | Bất biến |
|---|---|---|
| INV-H-01 | Luôn đúng | Ảnh chụp dòng đơn, địa chỉ, voucher, phí không đổi sau khi tạo đơn |
| INV-H-02 | Luôn đúng | Lịch sử trạng thái đơn chỉ thêm, không sửa/xóa |
| INV-H-03 | Luôn đúng | Sổ biến động kho chỉ thêm |
| INV-H-04 | Luôn đúng | Nhật ký thanh toán (IPN, Return, truy vấn) chỉ thêm |

---

## 9. Luồng nghiệp vụ

Ký hiệu: **C** luồng chính, **A** luồng thay thế, **E** ngoại lệ.

### F-01. Checkout COD

- **C:** (1) Khách mở trang thanh toán; hệ thống hiển thị dòng sách, giá, phí, voucher đã áp. (2) Khách xác nhận. (3) Order lưu đơn `CREATING`. (4) Catalog giữ kho, trả đơn giá. (5) Order tính giảm giá, Shipping báo phí. (6) Khớp với những gì khách đã thấy → đơn `CONFIRMED`, voucher `USED`, xóa dòng giỏ đã đặt. (7) Outbox: tạo COD, vận đơn, thư `ORDER_PLACED`. (8) Khách thấy mã đơn.
- **A1:** Khách gửi lại cùng khóa → nhận lại kết quả cũ.
- **E1:** Thiếu tồn → `409 INSUFFICIENT_STOCK`, không giữ kho dòng nào. **E2:** Giá/phí/voucher khác → `409 CHECKOUT_CHANGED`, trả kho. **E3:** Voucher không hợp lệ → `409 VOUCHER_INVALID`, trả kho. **E4:** Catalog/Shipping ngừng → `503`, trả kho, đơn `FAILED`. **E5:** Order chết giữa chừng → REC-01. **E6:** Email chưa xác minh → `403`. **E7:** Đang có checkout khác → `409 CHECKOUT_IN_PROGRESS`.

### F-02. Checkout VNPay và IPN

- **C:** Bước 1–5 như F-01. (6) Đơn `PENDING_PAYMENT`, hạn 30 phút, voucher `RESERVED`. (7) Order gọi Payment tạo lần thử → liên kết. (8) Khách thanh toán trên VNPay. (9) VNPay gửi IPN → Payment ghi `PAID` + outbox, trả `00`. (10) Order nhận tin → đơn `CONFIRMED`, voucher `USED`, outbox vận đơn, thư `PAYMENT_CONFIRMED`. (11) Trình duyệt về Return URL → trang hiển thị trạng thái đọc được.
- **A1:** Trang kết quả thấy `PENDING` → hiển thị "đang xác nhận", truy vấn (BR-RCN-01), hỏi lại định kỳ.
- **E1:** Payment ngừng ở bước 7 → đơn vẫn `PENDING_PAYMENT`, khách bấm "Thanh toán" sau (F-03). **E2:** IPN sai chữ ký → `97`, không đổi. **E3:** Sai số tiền → `04`. **E4:** Order ngừng ở bước 10 → REC-06. **E5:** Tổng < 5.000 VND → không cho chọn VNPay.

### F-03. Thanh toán lại

- **C:** Đơn `PENDING_PAYMENT`, lần thử trước `FAILED`/`EXPIRED`, còn ≥ 2 phút → khách bấm "Thanh toán" → lần thử mới (mã mới, hạn ≤ hạn đơn) → F-02 từ bước 8.
- **A1:** Lần thử trước còn `PENDING` trong hạn → trả lại liên kết cũ.
- **E1:** Có lần thử `UNCERTAIN` → `409 PAYMENT_UNDER_RECONCILIATION`. **E2:** Còn < 2 phút → `409 PAYMENT_WINDOW_CLOSED`.

### F-04. Hết hạn thanh toán và đối soát

- **C:** Hết hạn lần thử → worker truy vấn → `EXPIRED`/`FAILED`/`PAID`/`UNCERTAIN` (BR-RCN-03/04). Hết hạn đơn → 5 phút ân hạn, truy vấn mọi lần thử chưa chốt → áp BR-RCN-06.
- **A1:** IPN thành công đến trong ân hạn → đơn được xác nhận bình thường.
- **E1:** Tiền xác nhận sau khi đơn đã hủy → BR-PAY-13 (hoàn tiền).

### F-05. Hủy đơn

- **C:** Khách (trước `PROCESSING`) hoặc Admin (trước bàn giao, có lý do) hủy → khóa đơn, kiểm trạng thái → `CANCELLED` + lịch sử + outbox (trả kho, hủy vận đơn, COD hủy hoặc yêu cầu hoàn, trả voucher, thư).
- **E1:** Đơn đã sang trạng thái không hủy được (ví dụ vừa bàn giao) → `409`. **E2:** Hủy lặp → `409 ALREADY_CANCELLED`.

### F-06. Đóng gói và bàn giao

- **C:** Admin chọn đơn `CONFIRMED` → `PROCESSING` → in phiếu, đóng gói → bấm "Bàn giao" trên vận đơn → Shipping hỏi Order → Order chuyển `SHIPPING`, outbox tiêu thụ giữ kho, thư `SHIPMENT_HANDED_OVER` → Shipping ghi `PICKED_UP`.
- **E1:** Đơn đã bị hủy → Order từ chối, vận đơn giữ nguyên. **E2:** Order ngừng → Admin nhận lỗi, thử lại. **E3:** Shipping ghi lỗi sau khi Order chấp nhận → REC-10.

### F-07. Giao hàng, giao thất bại, giao lại, hoàn hàng

- **C:** `IN_TRANSIT` → `OUT_FOR_DELIVERY` → `DELIVERED` → đơn `DELIVERED`, COD `COLLECTED`.
- **A1:** `DELIVERY_FAILED` (có lý do) → giao lại tối đa 3 lần.
- **A2:** Thất bại lần 3 hoặc khách từ chối → `RETURNING` → hàng về kho → Admin nhận và kiểm từng dòng → đơn `RETURNED`, nhập lại phần bán được, ghi hàng hỏng, vận đơn `RETURNED`, VNPay yêu cầu hoàn toàn bộ / COD `CANCELLED`.
- **E1:** Số bán được + hỏng ≠ số đã giao → từ chối.

### F-08. Hoàn tiền

- **C:** Yêu cầu tự động từ F-05/F-07/BR-PAY-13 → `REQUESTED`, thư → Admin chuyển tiền ngoài hệ thống → nhập mã tham chiếu → `COMPLETED`, thư.
- **E1:** Yêu cầu lặp → trả yêu cầu cũ. **E2:** Hoàn tất thiếu mã tham chiếu → `422`.

### F-09. Đối soát COD

- **C:** Admin lọc COD `COLLECTED`, đối chiếu bảng kê của hãng vận chuyển, chọn các đơn, nhập số tham chiếu → `SETTLED`.
- **E1:** Chọn bản ghi chưa `COLLECTED` → bỏ qua và báo.

### F-10. Đăng ký và xác minh email

- **C:** Khách đăng ký → tài khoản chưa xác minh → thư xác minh → khách mở liên kết, bấm "Xác minh" → đã xác minh.
- **A1:** Không nhận được thư → gửi lại (giới hạn).
- **E1:** Token hết hạn/đã dùng → báo và cho gửi lại. **E2:** Email đã tồn tại → `409`.

### F-11. Quên và đặt lại mật khẩu

- **C:** Nhập email → thông báo chung → thư (nếu email tồn tại) → mở liên kết, nhập mật khẩu mới → cập nhật, thu hồi mọi phiên.
- **E1:** Token hết hạn/đã dùng/không phải mới nhất → báo lỗi, cho yêu cầu lại.

### F-12. Đánh giá sách

- **C:** Khách mở sách đã nhận → "Viết đánh giá" → Catalog hỏi Order quyền → hợp lệ → lưu `VISIBLE`, cập nhật điểm.
- **A1:** Sửa/xóa đánh giá của mình. **A2:** Admin ẩn/hiện.
- **E1:** Chưa nhận hàng → `403 REVIEW_NOT_ELIGIBLE`. **E2:** Đã có đánh giá → `409`. **E3:** Order ngừng → `503`.

### F-13. Voucher

- **C (Admin):** tạo voucher theo BR-VOU-01/02 → `ACTIVE`.
- **C (Khách):** nhập mã ở trang thanh toán → xem trước mức giảm → đặt hàng (F-01/F-02).
- **E1:** Mã không tồn tại/hết hạn/hết lượt/chưa đủ tối thiểu → báo lý do cụ thể. **E2:** Hết lượt giữa lúc xem trước và đặt → `409 VOUCHER_INVALID`, trả kho.

### F-14. Nhập kho, điều chỉnh, kiểm kê

- **C:** Admin nhập kho (số chứng từ) / điều chỉnh (lý do) / kiểm kê (số đếm) → sổ biến động, tồn mới.
- **E1:** Kết quả âm hoặc số đếm < đang giữ → từ chối.

---

## 10. Quy tắc phục hồi

| Mã | Tình huống | Phát hiện | Hành động | Người thực hiện | Vì sao an toàn khi chạy lại |
|---|---|---|---|---|---|
| REC-01 | Đơn `CREATING` > 2 phút | Worker quét | **Một transaction**: `UPDATE … SET status = 'FAILED' WHERE status = 'CREATING'`; nếu cập nhật được thì cùng lúc đánh dấu khóa idempotency `FAILED`, gỡ khóa giỏ, ghi outbox trả giữ kho theo mã đơn | Order | Cập nhật có điều kiện (BR-CHK-10); trả kho qua outbox, idempotent, có dấu đã hủy (BR-INV-08) |
| REC-02 | Timeout khi gọi giữ kho | Saga | Coi như có thể đã giữ → TX-F: đơn `FAILED` + outbox trả kho theo mã đơn (BR-CHK-06) | Order | Như trên |
| REC-03 | Hai yêu cầu cùng chạy lại khóa `FAILED` | Cập nhật có điều kiện | Chỉ một bên chạy | Order | Database bảo đảm |
| REC-04 | Lệnh liên service chưa thực hiện (vận đơn, COD, trả kho, tiêu thụ, hoàn tiền, thư) | Outbox `PENDING` | Bộ chuyển phát gửi lại đến khi thành công | Order | Bên nhận idempotent theo mã đơn/lần thử/`event_key` |
| REC-05 | Payment ngừng khi tạo lần thử đầu | Saga | Đơn vẫn `PENDING_PAYMENT`; khách tạo lần thử sau | Order | BR-PAY-02 |
| REC-06 | Tin `PAID`/`FAILED` chưa tới Order | Outbox Payment | Gửi lại | Payment | Order xử lý theo trạng thái hiện tại (BR-PAY-09/13) |
| REC-07 | Lần thử `PENDING` quá hạn | Worker | Truy vấn VNPay | Payment | Chỉ đổi trạng thái khi có kết quả xác định |
| REC-08 | Lần thử `UNCERTAIN` | Worker | Truy vấn theo lịch BR-RCN-01(d); sau 7 ngày Admin chốt | Payment, Admin | Như trên |
| REC-09 | Đơn `PENDING_PAYMENT` quá hạn + ân hạn | Worker | BR-RCN-06 | Order | Khóa dòng đơn, kiểm trạng thái nguồn |
| REC-10 | Đơn `SHIPPING` mà vận đơn `READY_TO_SHIP` | Hàng đợi Admin | Admin bấm lại "Bàn giao"; Order trả thành công vì đã ở `SHIPPING` | Admin | BR-SHP-11 |
| REC-11 | Order ngừng khi Admin cập nhật vận chuyển | Lỗi trả về | Vận đơn giữ nguyên; Admin thử lại | Admin | BR-SHP-11 |
| REC-12 | Gmail lỗi/ngừng | Thư `PENDING` | Thử lại lùi dần; hết lượt → `FAILED`, Admin gửi lại | Notification | `event_key`, `Message-ID` cố định |
| REC-13 | Notification ngừng | Outbox Order tồn đọng | Gửi lại | Order | `event_key` |
| REC-14 | Auth không gửi được yêu cầu thư | Lỗi khi gọi | Khách bấm gửi lại | Khách | Token mới vô hiệu token cũ |
| REC-15 | Database một service ngừng | Healthcheck | Service trả `503`; các service khác tiếp tục; khi hồi phục, outbox tiếp tục | — | Không có trạng thái nửa vời ngoài outbox |
| REC-16 | Service hoặc database ngừng lâu | Khi khởi động lại và theo chu kỳ | Worker quét toàn bộ trạng thái trung gian (mục 7.3) và outbox tồn đọng ngay khi khởi động; không dùng hẹn giờ trong bộ nhớ | Service sở hữu | Mọi quyết định dựa trên trạng thái trong database |

**Hành vi khi từng service ngừng:**

| Service ngừng | Ảnh hưởng | Không bị ảnh hưởng |
|---|---|---|
| Catalog | Không xem sách, không checkout (`503`), không đánh giá | Xem đơn, thanh toán đơn đã tạo, vận chuyển |
| Order | Không giỏ/checkout/xem đơn; Admin không cập nhật vận chuyển | IPN vẫn được ghi nhận ở Payment; xem sách |
| Payment | Không tạo liên kết VNPay; COD/hoàn tiền chờ outbox | Checkout vẫn tạo đơn; VNPay gửi lại IPN tối đa 10 lần |
| Shipping | Không tính phí → không checkout; vận đơn chờ outbox | Thanh toán, xem đơn |
| Auth | Không đăng nhập/đăng ký | Phiên còn hạn vẫn dùng được (service tự kiểm JWT) |
| Notification | Thư chậm | Mọi nghiệp vụ |
| Gmail | Thư chậm hoặc `FAILED` | Mọi nghiệp vụ |

---

## 11. Tiêu chí nghiệm thu

### 11.1. Theo nhóm nghiệp vụ

Mục tiêu hiện hành gồm 111 AC (104 AC baseline và 7 AC được duyệt cho P6-05).

| Mã | Quy tắc | Cho / Khi | Kết quả mong đợi |
|---|---|---|---|
| AC-CAT-01 | BR-CAT-02 | Tạo sách với ISBN sai checksum | `422` |
| AC-CAT-02 | BR-CAT-04 | Tạo hai sách cùng tên, khác ISBN | Cả hai `201`, slug khác nhau |
| AC-CAT-03 | BR-CAT-07 | Xóa thể loại còn sách | `409` |
| AC-CAT-04 | BR-CAT-11, BR-SRC-02 | Admin ngừng bán một sách; khách xem danh sách, tìm theo tên sách đó, mở đường dẫn cũ, gọi API thêm giỏ | Không xuất hiện trong danh sách và tìm kiếm; trang chi tiết có nhãn "Ngừng kinh doanh", không có nút thêm giỏ; API thêm giỏ `409`; Admin vẫn thấy sách trong trang quản trị |
| AC-SRC-01 | BR-SRC-01 | Tìm "mat biec", "nha nam", ISBN có gạch nối | Ra đúng sách |
| AC-SRC-02 | BR-SRC-06 | Cùng một sách: một đơn giao thành công, một đơn hoàn hàng, một đơn hủy | Chỉ đơn giao thành công được tính vào bán chạy |
| AC-SRC-03 | BR-SRC-01, BR-CAT-05 | Tìm theo tên sách, theo từng tác giả của sách nhiều tác giả, theo ISBN có gạch nối | Ra đúng sách |
| AC-SRC-04 | BR-SRC-03/04/07 | Lọc thể loại X, giá 50.000–150.000, "chỉ còn hàng"; sắp xếp giá tăng; yêu cầu 100 sách/trang | Mọi kết quả `ACTIVE`, thuộc X, giá bán trong khoảng, tồn có thể bán > 0; thứ tự giá không giảm; tối đa 50 sách/trang. Sách có tồn 0 không xuất hiện |
| AC-REV-01 | BR-REV-01 | Khách chưa có đơn `DELIVERED` chứa sách viết đánh giá | `403 REVIEW_NOT_ELIGIBLE` |
| AC-REV-02 | BR-REV-02 | Viết đánh giá thứ hai cho cùng sách | `409` |
| AC-REV-03 | BR-REV-08 | Admin ẩn một đánh giá 1 sao | Điểm trung bình và số lượt tính lại không gồm đánh giá đó |
| AC-REV-04 | BR-REV-11 | Order ngừng khi viết đánh giá | `503`, không lưu |
| AC-REV-05 | BR-REV-02 | Gửi đồng thời hai yêu cầu viết đánh giá cho cùng sách | Một thành công, một `409` |
| AC-REV-06 | BR-REV-02/06 | Khách xóa đánh giá đang bị ẩn, hoặc viết đánh giá mới cho sách đó | Bị từ chối |
| AC-REV-07 | BR-REV-04 | Gọi API công khai danh sách đánh giá | Chỉ có tên rút gọn, số sao, nhận xét, thời điểm, nhãn; không có email, SĐT, mã người dùng, mã đơn |
| AC-INV-01 | BR-INV-07 | Gọi giữ kho hai lần cùng mã đơn | Tồn chỉ giảm một lần |
| AC-INV-02 | BR-INV-08 | Trả kho cho mã chưa từng giữ | Tồn không đổi |
| AC-INV-03 | BR-INV-09/10 | Đơn đã bàn giao rồi gửi lệnh trả kho | Tồn không đổi |
| AC-INV-04 | BR-INV-11 | Hàng hoàn: 2 bán được, 1 hỏng | Tồn +2; sổ ghi `RETURN_RESTOCK` 2, `RETURN_WRITE_OFF` 1; làm lại → bị từ chối |
| AC-INV-05 | BR-INV-05 | Kiểm kê với số đếm < đang giữ | Bị từ chối |
| AC-INV-06 | BR-INV-09, INV-S-08 | Bàn giao đơn có dòng 2 cuốn | Tồn có thể bán không đổi khi bàn giao; tổng trừ của dòng đó = 2 |
| AC-INV-07 | BR-INV-08 | Lệnh trả cho mã M đến trước; sau đó lệnh giữ cho M đến muộn | Lệnh giữ `409 RESERVATION_CLOSED`; tồn không đổi |
| AC-INV-08 | BR-INV-17 | Gửi lại cùng khóa idempotency sau khi lần trước `FAILED` | Đơn mới có mã đơn mới; phiếu cũ vẫn `RELEASED` |
| AC-INV-09 | BR-CHK-10 | Worker và Saga cùng kết thúc một đơn `CREATING` | Đúng một bên thành công; tồn cuối cùng đúng (giữ một lần hoặc trả hết) |
| AC-INV-10 | BR-INV-03 | Nhập kho không có số chứng từ; nhập kho 20 cuốn có số chứng từ | Lần đầu `422`; lần sau tồn +20 và sổ ghi `RECEIPT` với số chứng từ, người thao tác |
| AC-INV-11 | BR-INV-15 | Sách còn 3 cuốn, ngưỡng 5 | Xuất hiện trong danh sách cảnh báo tồn thấp |
| AC-OBX-01 | BR-OBX-04 | Lệnh hủy vận đơn đến trước lệnh tạo vận đơn | Không có vận đơn hoạt động; lệnh tạo đến sau bị bỏ qua |
| AC-OBX-02 | BR-OBX-02 | Order ngừng giữa chuỗi sự kiện hủy đơn | Sau khi khởi động lại, các sự kiện được gửi đủ và đúng thứ tự |
| AC-OBX-03 | BR-OBX-08 | Dừng worker outbox của Order ngay sau khi gửi HTTP, trước khi ghi kết quả; chờ hết lease | Worker khác gửi lại đúng sự kiện đó; bên nhận không tạo tác động lần hai; sự kiện sau của cùng đơn chỉ được gửi sau sự kiện này |
| AC-CART-01 | BR-CART-03 | Sách trong giỏ bị ngừng bán | Dòng vẫn hiển thị với `INACTIVE`, không cộng tiền, checkout bị chặn |
| AC-CART-02 | BR-CART-01/02 | Chưa đăng nhập gọi API giỏ; thêm sách `INACTIVE`; thêm số lượng 0 và 100; thêm vượt tồn; thêm lại sách đã có | `401`; `409`; `422`; `409` kèm số còn; số lượng được cộng dồn và kiểm lại giới hạn. Giỏ không làm giảm tồn có thể bán |
| AC-VOU-01 | BR-VOU-09 | Voucher còn 1 lượt, 5 khách đặt đồng thời | Đúng 1 đơn dùng được; 4 yêu cầu `409 VOUCHER_INVALID`, tồn kho của họ được trả |
| AC-VOU-02 | BR-VOU-11 | Đơn VNPay có voucher hết hạn thanh toán | Lượt `RELEASED`, dùng lại được |
| AC-VOU-03 | BR-VOU-12 | Đơn có voucher bị hoàn hàng | Lượt giữ `USED` |
| AC-VOU-04 | BR-VOU-04/06 | `PERCENT` 10%, tối đa 30.000, tạm tính 500.000 | Giảm 30.000; tổng = 470.000 + phí |
| AC-VOU-05 | BR-VOU-16 | Hủy đơn đã trả có voucher | Hoàn đúng số đã trả sau giảm |
| AC-VOU-06 | BR-VOU-02 | Tạo voucher `FIXED` 50.000 với đơn tối thiểu 50.000 | `422` (giá trị phải nhỏ hơn đơn tối thiểu) |
| AC-VOU-07 | BR-VOU-11 | Hủy đơn rồi outbox gửi lại lệnh trả lượt | Lượt đã dùng của voucher chỉ giảm một lần |
| AC-VOU-08 | BR-VOU-04 | Voucher `PERCENT` 1% hợp lệ áp cho tạm tính 90 đồng (dữ liệu kiểm thử) | Mức giảm làm tròn = 0 → báo "không áp dụng"; đặt hàng thành công **không** có lượt dùng, `redeemed_count` không đổi |
| AC-CHK-01 | BR-CHK-01 | Email chưa xác minh checkout | `403 EMAIL_NOT_VERIFIED` |
| AC-CHK-02 | BR-CHK-03 | Hai checkout đồng thời, khác khóa | Một `201`, một `409` |
| AC-CHK-03 | BR-PRC-02 | Giá giảm từ 100.000 xuống 90.000 trước khi đặt | `409 CHECKOUT_CHANGED` kèm giá mới |
| AC-CHK-04 | BR-CHK-09 | Tổng sau giảm 4.000 VND | Trang chỉ hiện COD kèm thông báo; gửi VNPay → `422 PAYMENT_METHOD_NOT_ALLOWED` |
| AC-CHK-05 | BR-CHK-01/02 | (a) Gửi `address_id` của khách khác; (b) sửa địa chỉ sau khi xem trước rồi đặt hàng với phiên bản cũ; (c) xóa địa chỉ rồi đặt; (d) Admin khóa tài khoản sau khi khách đăng nhập | (a), (c) `422 ADDRESS_NOT_FOUND`; (b) `409 CHECKOUT_CHANGED` kèm địa chỉ mới; (d) `403 ACCOUNT_LOCKED`. Không giữ kho, không tạo đơn trong cả bốn trường hợp |
| AC-CHK-06 | BR-CHK-06/10, REC-01 | Dừng Catalog; đặt hàng (giữ kho hết thời gian chờ); bật lại Catalog | Khách nhận `503`; đơn `FAILED`; sau khi Catalog sống lại, lệnh trả kho trong outbox được gửi; tồn về như trước; không có nhánh thành công nào chạy sau đó |
| AC-ORD-01 | BR-ORD-03 | Bất kỳ chuyển trạng thái nào | Có dòng lịch sử với tác nhân, thời điểm, lý do |
| AC-ORD-02 | BR-ORD-06, BR-CHK-08 | Khách xem danh sách đơn | Chỉ thấy đơn của mình, không thấy đơn `FAILED`; chi tiết có dòng thời gian, thanh toán, vận đơn, hoàn tiền |
| AC-ORD-03 | BR-ORD-05 | Admin đóng gói đơn VNPay chưa thanh toán | `409` |
| AC-ORD-04 | BR-ORD-07 | Mua lại đơn có một sách đã ngừng bán | Các sách còn bán vào giỏ theo giá hiện hành; khách được báo sách bị bỏ qua |
| AC-CAN-01 | BR-CAN | Khách hủy đơn `PROCESSING` | `409` |
| AC-CAN-02 | BR-CAN | Khách hủy đơn VNPay đã trả ở `CONFIRMED` | Đơn `CANCELLED`, yêu cầu hoàn toàn bộ, kho trả, voucher trả |
| AC-CAN-03 | BR-CAN-02 | Hủy và bàn giao gửi đồng thời | Đúng một thao tác thành công |
| AC-PAY-01 | BR-PAY-05 | Mở Return URL với tham số thành công, IPN chưa tới | Lần thử vẫn `PENDING`; trang hiển thị "đang xác nhận" |
| AC-PAY-02 | BR-PAY-07 | Order ngừng, IPN thành công tới | IPN `00`; lần thử `PAID`; Order cập nhật khi hồi phục |
| AC-PAY-03 | BR-PAY-02 | Có lần thử `UNCERTAIN`, khách bấm thanh toán lại | `409 PAYMENT_UNDER_RECONCILIATION` |
| AC-PAY-04 | BR-PAY-12 | Hai lần thử của một đơn cùng báo `PAID` | Một được tính, một có yêu cầu hoàn `DUPLICATE_PAYMENT` |
| AC-PAY-05 | BR-PAY-11/12 | Đơn đã `PAID` bằng lần thử A; lần thử B cũng `PAID` rồi được hoàn | `payment_status` của đơn vẫn `PAID`; chi tiết đơn hiển thị khoản dư B đang hoàn/đã hoàn |
| AC-PAY-06 | BR-PAY-09 | IPN `PAID` của lần thử được tính gửi lại 3 lần | Không có yêu cầu hoàn nào; đơn không đổi |
| AC-PAY-07 | BR-PAY-08 | Lần thử đã `FAILED`; sau đó IPN thành công có chữ ký đúng | IPN `00`; lần thử `PAID` có nhật ký `LATE_SUCCESS` và vào hàng đợi Admin; đơn còn chờ thì được xác nhận, đơn đã hủy thì có đúng một yêu cầu hoàn |
| AC-PAY-08 | BR-PAY-08 | Lần thử `EXPIRED`; truy vấn sau đó trả `00`/`00` đã xác minh | Như AC-PAY-07; không có khoản thu nào không được ghi nhận |
| AC-PAY-09 | BR-PAY-02/03 | Khách bấm "Thanh toán" hai lần khi lần thử còn `PENDING`; sau khi lần thử `FAILED` bấm lại | Lần đầu trả cùng liên kết; lần sau tạo lần thử mới với `txn_ref` mới, hạn không vượt hạn đơn |
| AC-PAY-10 | BR-PAY-11/13 | Đơn VNPay đã hủy nhận hai khoản `PAID` đến muộn; Admin hoàn tất yêu cầu hoàn thứ nhất | `payment_status` `REFUND_PENDING` cho đến khi **cả hai** yêu cầu `COMPLETED`, rồi `REFUNDED`; chi tiết đơn liệt kê đủ hai khoản |
| AC-PAY-11 | BR-PAY-15, BR-RCN-06 | Đơn VNPay đến T0+35 đúng lúc QueryDR xác nhận `PAID` | Chỉ một kết quả: hoặc đơn `CONFIRMED` (không hủy), hoặc đơn `CANCELLED` với đúng một yêu cầu hoàn khoản dư; không bao giờ vừa hủy vừa xác nhận |
| AC-PAY-12 | INV-A-01, BR-PAY-15 | Khách A gọi API thanh toán, vận đơn, hoàn tiền với mã đơn (COD và VNPay) của khách B | `403`/`404` cho mọi endpoint; không có dữ liệu nào của B trong phản hồi |
| AC-PAY-13 | BR-PAY-06/07, D-58 (P6-05) | IPN có chữ ký đúng nhưng: tham số lặp tên; `vnp_TmnCode` khác; thiếu `vnp_TransactionStatus`; mã không nhận diện; `00/00` thiếu `vnp_PayDate` | Không lần thử nào thành `PAID`/`FAILED`; lần thử `PENDING` chỉ chuyển `UNCERTAIN` ở hai trường hợp cuối; mọi tin được ghi nhật ký; không có sự kiện `ATTEMPT_PAID` |
| AC-PAY-14 | BR-PAY-07, D-58 (P6-05) | Hai lần thử khác nhau nhận IPN `00/00` cùng một `vnp_TransactionNo` | Chỉ lần đầu `PAID`; lần sau `UNCERTAIN` + cờ `CONFLICT`, không phát `ATTEMPT_PAID`, vào hàng đợi đối soát |
| AC-PAY-15 | BR-PAY-02, D-54 (P6-05) | Gửi lại cùng khóa yêu cầu sau khi lần thử `FAILED`, `EXPIRED`, `PAID`; hai yêu cầu cùng khóa song song; cùng khóa khác nội dung; khóa mới khi đã có lần thử `PAID` | Cùng khóa luôn trả cùng lần thử, không tạo giao dịch mới; khác nội dung `409 IDEMPOTENCY_CONFLICT`; khóa mới khi đã có tiền `409 PAYMENT_ALREADY_RECEIVED` |
| AC-RCN-01 | BR-RCN-04 | Truy vấn trả `99` sau hạn lần thử | Lần thử `UNCERTAIN`, không `FAILED` |
| AC-RCN-02 | BR-RCN-06 | Đơn quá hạn + 5 phút, lần thử `EXPIRED` | Đơn `CANCELLED` `PAYMENT_EXPIRED`, kho và voucher trả |
| AC-RCN-03 | BR-RCN-06, BR-PAY-13 | Đơn hủy lúc T0 + 35 với lần thử `UNCERTAIN`; 1 giờ sau truy vấn trả `PAID`; IPN lặp | Đơn vẫn `CANCELLED`, tồn không bị giữ lại, đúng một yêu cầu hoàn `LATE_PAYMENT` |
| AC-RCN-04 | INV-S-09 | Khách bỏ dở đơn VNPay, hệ thống hoạt động bình thường | Tồn được trả trong khoảng T0 + 35 đến T0 + 36 phút; nếu Order ngừng, được trả ở lần quét đầu tiên sau khi khởi động lại |
| AC-RCN-05 | BR-RCN-09 | Gọi `querydr` sandbox với một lần thử thật | Chữ ký yêu cầu được chấp nhận; chữ ký phản hồi kiểm đúng |
| AC-RCN-06 | BR-RCN-06, D-49, D-56 (P6-05) | (a) S5 lỗi trong ân hạn; (b) S5 lỗi tại T0 + 35; (c) S5 trả `has_paid = true`, `paid_attempt_id = null` (chỉ còn lần thử đang/đã hoàn); (d) S5 và `ATTEMPT_PAID` cùng lúc | (a) đơn không đổi; (b), (c) `CANCELLED` `PAYMENT_UNCONFIRMED`, kho và voucher trả đúng một lần, không xác nhận bằng lần thử đã hoàn; (d) đúng một kết quả theo AC-PAY-11 |
| AC-RCN-07 | BR-RCN-01/02, D-55 (P6-05) | Hai worker và trang kết quả cùng kích hoạt QueryDR cho một lần thử trong cùng cửa sổ giới hạn; `VNPAY_QUERYDR_TRUSTED = false` | Tối đa một lời gọi VNPay; không giữ khóa khi gọi mạng; khi cờ tắt, phản hồi chỉ được ghi nhật ký, không đổi trạng thái tiền |
| AC-COD-01 | BR-COD-05 | Admin đối soát COD trước khi giao | Không có thao tác; API trả `409` |
| AC-COD-02 | BR-COD-02/03 | Giao thành công rồi đối soát | `COLLECTED` rồi `SETTLED`, có số tham chiếu và người xử lý |
| AC-COD-03 | BR-COD-01/04, BR-OBX-04, D-50 (P6-05) | Gửi `CREATE_COD` hai lần; gửi `CANCEL_COD` trước `CREATE_COD` của một đơn khác | Một bản ghi COD; dấu đã hủy được ghi và lệnh tạo đến sau bị bỏ qua, trả `200` |
| AC-REF-01 | BR-REF-03 | Yêu cầu hoàn hai lần cho một lần thử | Một bản ghi hoàn tiền |
| AC-REF-02 | BR-REF-06 | Hoàn tất thiếu mã tham chiếu | `422` |
| AC-SHP-01 | BR-SHP-06 | 3 lần giao thất bại `ABSENT` | Lần 3 chuyển `RETURNING`; đơn `RETURNING` |
| AC-SHP-02 | BR-SHP-06 | Khách từ chối nhận ở lần 1 | Chuyển `RETURNING` ngay |
| AC-SHP-03 | BR-SHP-03 | Bàn giao đơn đã hủy | `409`, vận đơn giữ nguyên |
| AC-SHP-04 | BR-SHP-12 | Tra mã vận đơn công khai | Không có tên người nhận, SĐT, địa chỉ, mã khách, mã đơn |
| AC-SHP-05 | BR-VOU-05, BR-SHP-01 | Tạm tính 320.000, voucher giảm 30.000 | Tiền hàng sau giảm 290.000 < 300.000 → có phí vận chuyển |
| AC-SHP-06 | BR-SHP-04/11 | Admin chuyển vận đơn `PICKED_UP` thẳng sang `OUT_FOR_DELIVERY`; chuyển đúng sang `IN_TRANSIT` hai lần liên tiếp | Lần đầu `409`; chuyển hợp lệ thành công, lần gửi lại trả thành công nhưng **không** tạo thêm sự kiện hành trình; mỗi bước hợp lệ có đúng một sự kiện hành trình ghi người thao tác |
| AC-AUTH-01 | BR-AUTH-03 | Dùng token xác minh lần hai | Báo đã dùng; tài khoản vẫn đã xác minh |
| AC-AUTH-02 | BR-AUTH-08 | Quên mật khẩu với email không tồn tại | Cùng thông báo như email tồn tại; không gửi thư |
| AC-AUTH-03 | BR-AUTH-07/09 | Đặt lại mật khẩu | Refresh token cũ bị từ chối; access token cũ hết hiệu lực trong ≤ 15 phút |
| AC-AUTH-04 | BR-AUTH-10 | Đổi mật khẩu trên thiết bị A khi đang đăng nhập ở A và B | Phiên làm mới của B bị từ chối; A nhận phiên mới và tiếp tục dùng |
| AC-AUTH-05 | BR-AUTH-12 | Khách không có địa chỉ; thêm địa chỉ đầu tiên; xóa địa chỉ mặc định khi còn địa chỉ khác | Không địa chỉ là hợp lệ; địa chỉ đầu tiên thành mặc định; địa chỉ còn lại mới nhất thành mặc định |
| AC-AUTH-06 | BR-AUTH-01 | Đăng ký với email mới | `201`; tài khoản chưa xác minh; có sự kiện thư xác minh trong outbox |
| AC-AUTH-07 | BR-AUTH-05 | Đăng nhập sai mật khẩu 6 lần trong 15 phút | `401` thông báo chung; lần vượt giới hạn `429` (SHOULD) |
| AC-AUTH-08 | BR-AUTH-01/11, INV-A-01 | Khách sửa họ tên và SĐT hợp lệ; sửa SĐT 9 số; gửi kèm trường email mới; gọi API hồ sơ không có token | Lần đầu `200`, dữ liệu mới được lưu; SĐT sai `422`; email **không đổi**; không token `401`. Không có API đọc/sửa hồ sơ của người khác |
| AC-AUTH-09 | BR-AUTH-14 | Gửi đồng thời: làm mới phiên bằng refresh token R và đặt lại mật khẩu của cùng tài khoản | Sau khi cả hai hoàn tất **không** còn phiên làm mới nào hiệu lực; R và mọi token cấp từ R đều bị từ chối `401` |
| AC-NTF-01 | BR-NTF-04 | Order gửi cùng sự kiện thư hai lần | Một thư |
| AC-NTF-02 | BR-NTF-13 | Notification ngừng khi đặt hàng | Đặt hàng thành công; thư gửi sau khi Notification hồi phục |
| AC-NTF-03 | BR-NTF-12 | Nghiệm thu thủ công | Thư `ORDER_PLACED` tới hộp thư Gmail thật đã xác minh |
| AC-NTF-04 | BR-NTF-15 | Khách yêu cầu gửi lại thư xác minh khi thư cũ còn chờ | Thư cũ `CANCELLED`, chỉ thư mới được gửi; token cũ không dùng được |
| AC-NTF-05 | BR-NTF-15 | Rà soát log các service và nội dung outbox sau khi gửi | Không có token hay liên kết chứa token |
| AC-NTF-06 | BR-NTF-14 | Admin yêu cầu gửi lại một thư đơn hàng `FAILED` | Thư về `PENDING` và được gửi; thư chứa token không có nút gửi lại |
| AC-NTF-07 | BR-NTF-06/15 | Khách bấm "Gửi lại thư xác minh" khi thư cũ còn `PENDING` (Gmail lỗi tạm thời) | Thư cũ `CANCELLED` và không được gửi; chỉ thư mới được gửi; không log nào chứa liên kết |
| AC-NTF-08 | BR-NTF-15, BR-OBX-07 | Đăng ký, mở liên kết xác minh, đặt lại mật khẩu qua ngrok; đọc access log Nginx, log service, payload outbox sau khi gửi | Không nơi nào chứa token hay liên kết chứa token; sự kiện thư hết hạn trước khi gửi ở trạng thái `SKIPPED` và đã xóa liên kết |
| AC-NTF-09 | BR-NTF-04, BR-REF-08, D-51 (P6-05) | Order gửi lặp sự kiện `PAYMENT_CONFIRMED` và `REFUND_REQUESTED` | Mỗi loại đúng một thư theo `event_key`; thư hoàn tiền ghi "đã ghi nhận yêu cầu hoàn (mô phỏng)", không ghi đã hoàn; sự kiện sau của đơn không bị chặn |
| AC-RPT-01 | BR-RPT-02…05 | Một đơn VNPay đã giao; một đơn COD đã giao chưa đối soát; một đơn VNPay đã trả rồi hủy, đã ghi nhận hoàn tất | Doanh thu = 2 đơn giao; tổng đã thu = 3 khoản; COD đã đối soát = 0, chưa đối soát = 1 khoản; hoàn đang chờ = 0, đã hoàn (mô phỏng) = 1 khoản; tiền thu ròng = tổng đã thu − đã hoàn |
| AC-RPT-02 | BR-RPT-07 | Rà soát cấu hình và mã nguồn | Không service nào có thông tin kết nối database của service khác |
| AC-ADM-01 | BR-ADM-03 | Có đơn chờ đóng gói, lần thử `UNCERTAIN`, hoàn tiền `REQUESTED`, COD `COLLECTED`, vận đơn `RETURNING` | Mỗi mục xuất hiện đúng hàng đợi; xử lý xong thì rời hàng đợi |
| AC-UX-01 | FR-UX-01 | Mở trang chủ, chi tiết sách, giỏ, thanh toán ở chiều rộng 375 px | Không cuộn ngang; nút và thông báo đọc được |
| AC-OPS-01 | NFR-OPS-02 | Truy cập trang web và gửi IPN qua URL ngrok | Trang tải được; IPN tới Payment |
| AC-OBS-01 | NFR-OBS-01 | Mở Prometheus và Grafana | Gateway và 6 service `UP`; dashboard có panel kỹ thuật và nghiệp vụ |
| AC-API-01 | NFR-API-01 | Mở Swagger của 6 service qua Gateway | Mỗi service có tài liệu OpenAPI |
| AC-MIG-01 | BR-MIG-03 | Nâng cấp bản sao volume cũ | Không mất đơn, thanh toán, sách; dữ liệu được chuyển theo BR-MIG-04 |

### 11.2. Mười hai tình huống đã tái hiện ở Phase 01

| Mã | Hiện trạng đã tái hiện [HT] | Kết quả mục tiêu [MT] | Quy tắc |
|---|---|---|---|
| REPRO-01 | Giá tăng 100.000 → 180.000 giữa lúc xem và đặt; đơn tạo với 180.000 | `409 CHECKOUT_CHANGED` kèm giá mới; không tạo đơn; tồn kho trả lại | BR-PRC-02 |
| REPRO-02 | Sách ngừng bán bị ẩn khỏi giỏ; checkout `409 BOOK_INACTIVE` | Giỏ hiển thị dòng `INACTIVE`; checkout bị chặn với danh sách dòng cần xử lý; sau khi xóa dòng, đặt được | BR-CART-03 |
| REPRO-03 | Hai checkout đồng thời khác khóa tạo 2 đơn (6/6 lần) | Đúng 1 đơn; yêu cầu còn lại `409 CHECKOUT_IN_PROGRESS`; tồn trừ một lần | BR-CHK-03 |
| REPRO-04 | Hai yêu cầu cùng khóa `FAILED` tạo 2 đơn (4/6 lần) | Đúng 1 yêu cầu chạy; 20/20 lần không tạo đơn thứ hai | BR-CHK-04 |
| REPRO-05 | Xác nhận COD trước giao rồi hủy → `CANCELLED/PAID` | Không xác nhận được trước giao; hủy → COD `CANCELLED`, `payment_status` `VOID` | BR-COD-05 |
| REPRO-06 | Hủy rồi IPN thành công → `RspCode 02`, tiền không ghi nhận | IPN `00`; lần thử `PAID` → `REFUND_PENDING`; hoàn tiền `LATE_PAYMENT`; đơn giữ `CANCELLED`; thư hoàn tiền | BR-PAY-13 |
| REPRO-07 | Đơn VNPay đã trả bị hoàn → `CANCELLED/PAID`, cộng kho ngay | Đơn `RETURNED` sau khi Admin kiểm hàng; hoàn toàn bộ; tồn chỉ tăng phần bán được | BR-SHP-09, BR-INV-11 |
| REPRO-08 | Shipping ngừng khi IPN → đơn `CONFIRMED/PAID` không có vận đơn vĩnh viễn | IPN `00`; vận đơn tự được tạo sau khi Shipping hồi phục | BR-PAY-07, REC-04 |
| REPRO-09 | Tồn: `[10, 8, 6, 11, 61]` | Tồn: `[10, 8, 8, 8, 10]` | BR-INV-07, BR-INV-08 |
| REPRO-10 | Tra mã vận đơn công khai trả tên, SĐT, địa chỉ, mã khách, mã đơn | Chỉ mã vận đơn, trạng thái, dòng thời gian, tỉnh/thành, ngày giao dự kiến; không có tên người nhận | BR-SHP-12 |
| REPRO-11 | Order chết sau giữ kho: tồn 10 → 7, không có đơn, gửi lại `409 ORDER_IN_PROGRESS` mãi | Sau khi Order khởi động lại, ở lần quét phục hồi đầu tiên (mục tiêu ≤ 3 phút): tồn về 10, đơn `FAILED` (ẩn); gửi lại cùng khóa → `201` với **mã đơn mới**; lệnh giữ đến muộn của mã cũ bị từ chối | REC-01, BR-CHK-04, BR-INV-17 |
| REPRO-12 | Đơn VNPay chưa trả giữ kho vô thời hạn; không có liên kết ở chi tiết đơn; domain `sandbox.vnpaytest.vn` | Chi tiết đơn có nút "Thanh toán" (tạo/lấy lần thử); URL PAY theo allowlist của BR-PAY-04; quá 30 + 5 phút → `CANCELLED`, tồn trả lại. Giỏ vẫn được xóa khi tạo đơn (D-09) | BR-PAY-02/04, BR-RCN-06 |

---
## 12. Dữ liệu nghiệp vụ cần quản lý (đầu vào Phase 04)

Đây là danh sách dữ liệu theo nghiệp vụ, **chưa phải ERD**. Cột "So với [HT]": Có = bảng đã có, Sửa = cần thêm/đổi thuộc tính, Mới = chưa có.

| Service | Dữ liệu | Thông tin nghiệp vụ chính | So với [HT] |
|---|---|---|---|
| Auth & User | Người dùng | Họ tên, email, SĐT, vai trò, thời điểm xác minh email, thời điểm đổi mật khẩu | Sửa |
| | Địa chỉ | Người nhận, SĐT, tỉnh/thành, phường/xã, số nhà; mặc định (duy nhất); quận/huyện cũ (tùy chọn) | Sửa |
| | Token tài khoản | Mục đích (xác minh/đặt lại), hash, hạn, thời điểm dùng | Mới |
| | Phiên làm mới (O-02, duyệt) | Hash refresh token, hạn 7 ngày, thời điểm thu hồi, token trước đó | Mới |
| | Outbox | Như Order (BR-OBX-01) | Mới |
| Catalog & Inventory | Thể loại, NXB | Tên, slug | Có |
| | Sách | ISBN-13 chuẩn hóa, tên, slug (tên + ISBN), danh sách tác giả, người dịch, NXB, thể loại, năm, số trang, trọng lượng, giá bìa, giá bán, tồn có thể bán, ngưỡng sắp hết, nổi bật, đang bán, chuỗi tìm kiếm không dấu, điểm trung bình, số lượt đánh giá | Sửa |
| | Phiếu giữ kho | Đầu phiếu: mã đơn (duy nhất), trạng thái, hash nội dung, thời điểm giữ/trả/tiêu thụ, thời điểm đơn được giao (cho bán chạy); dòng: sách, số lượng, đơn giá lúc giữ. Phiếu `RELEASED` không dòng là dấu đã hủy | Mới |
| | Sổ biến động kho | Loại, thay đổi, trước/sau, tham chiếu, mã lý do, ghi chú, người thao tác | Sửa (`inventory_logs`) |
| | Đánh giá | Khách, sách, mã đơn bằng chứng, số sao, nhận xét, tên hiển thị, trạng thái, lý do ẩn, người kiểm duyệt | Mới |
| Cart & Order | Giỏ, dòng giỏ | Khách, sách, số lượng | Có |
| | Đơn hàng | Mã đơn, khách, email khách, trạng thái, phương thức, trạng thái thanh toán tóm tắt, tạm tính, giảm giá, phí, tổng, hạn thanh toán, lần thử được tính, ảnh chụp địa chỉ, ảnh chụp voucher, lý do hủy | Sửa |
| | Dòng đơn | Ảnh chụp sách, đơn giá, số lượng, thành tiền | Có |
| | Lịch sử trạng thái đơn | Trạng thái cũ/mới, tác nhân, lý do, thời điểm | Mới |
| | Khóa idempotency | Khách, khóa, hash nội dung, trạng thái, đơn, phản hồi, hạn | Có |
| | Voucher | BR-VOU-01 | Mới |
| | Lượt dùng voucher | Voucher, đơn, khách, mức giảm, trạng thái | Mới |
| | Outbox | Loại sự kiện, khóa idempotency của sự kiện, nội dung, trạng thái, số lần thử | Mới |
| Payment | Lần thanh toán | Mã giao dịch, đơn, phương thức, số tiền, trạng thái, thời điểm tạo/hết hạn, mã VNPay, mã ngân hàng; COD: thời điểm thu, thời điểm/người/số tham chiếu đối soát | Sửa |
| | Nhật ký thanh toán | Loại (tạo, Return, IPN, truy vấn, COD, hoàn tiền), dữ liệu gốc, chữ ký hợp lệ | Sửa |
| | Hoàn tiền | Lần thanh toán, số tiền, lý do, người/thời điểm yêu cầu, người/thời điểm xử lý, mã tham chiếu, ghi chú, trạng thái | Mới |
| | Outbox | Như Order | Mới |
| Shipping | Vận đơn | Mã vận đơn, đơn, người nhận, tỉnh, địa chỉ, phí, trạng thái, số lần giao, lý do thất bại gần nhất, thời điểm bàn giao/giao/hoàn | Sửa |
| | Sự kiện hành trình | Trạng thái, địa điểm, mô tả, lý do thất bại, tác nhân, thời điểm | Sửa |
| Notification | Thư | `event_key`, loại, người nhận, dữ liệu mẫu, trạng thái, số lần thử, thời điểm thử lại, lỗi cuối, `Message-ID`, thời điểm gửi | Mới (database mới) |

Không thêm: ấn bản, kho, nhà cung cấp, phiếu nhập riêng (số chứng từ nằm trong sổ biến động), bảng báo cáo (dashboard đọc qua API, BR-RPT-07). **Tác giả:** thực thể riêng `authors` + `book_authors` (O-11, đã chốt). Mô hình dữ liệu mục tiêu đầy đủ: [`ERD_SPECIFICATION.md`](ERD_SPECIFICATION.md).

**Quyền sở hữu dữ liệu:** mỗi dòng trong bảng thuộc đúng một service; service khác chỉ tham chiếu bằng mã (UUID/mã đơn) và truy cập qua API hoặc sự kiện. Ngoại lệ có chủ đích là dữ liệu chụp lại (ảnh chụp sách trên đơn, email khách trên đơn, thời điểm giao trên giữ kho), không phải đọc chéo database.

---

## 13. Use Case chính thức (Phase 03)

Danh sách 26 Use Case dự kiến ở bản trước được thay bằng 31 Use Case dưới đây, đặc tả đầy đủ trong [`USE_CASE_SPECIFICATION.md`](USE_CASE_SPECIFICATION.md), sơ đồ trong `docs/diagrams/usecase/`.

| Mã | Use Case | Tác nhân chính | Tác nhân phụ | Quan hệ / phạm vi | Mức | FR |
|---|---|---|---|---|---|---|
| UC01 | Đăng ký tài khoản | Khách vãng lai | Gmail SMTP | — | MUST | FR-AUTH-01, FR-NTF-01…07 |
| UC02 | Xác minh email | Khách hàng | Gmail SMTP | gồm gửi lại thư xác minh | MUST | FR-AUTH-02, FR-AUTH-03, FR-NTF-01…07 |
| UC03 | Đăng nhập | Khách hàng, Quản trị viên (khi chưa đăng nhập) | — | gồm đăng xuất, làm mới phiên | MUST | FR-AUTH-04 |
| UC04 | Đặt lại mật khẩu | Khách hàng (khi chưa đăng nhập) | Gmail SMTP | — | MUST | FR-AUTH-05, FR-NTF-01…07 |
| UC05 | Đổi mật khẩu | Khách hàng, Quản trị viên | — | — | SHOULD | FR-AUTH-06 |
| UC06 | Quản lý hồ sơ và sổ địa chỉ | Khách hàng | — | — | MUST | FR-AUTH-07, FR-AUTH-08 |
| UC07 | Tìm kiếm và xem sách | Khách vãng lai, Khách hàng | — | gồm xem đánh giá; sách mới/nổi bật/bán chạy | MUST | FR-CAT-01, FR-CAT-02, FR-CAT-03, FR-CAT-04, FR-CAT-05, FR-CAT-08, FR-REV-03 |
| UC08 | Tra cứu vận đơn | Khách vãng lai, Khách hàng | — | — | MUST | FR-SHP-07 |
| UC09 | Quản lý giỏ hàng | Khách hàng | — | — | MUST | FR-CART-01, FR-CART-02 |
| UC10 | Đặt hàng | Khách hàng | — | điểm mở rộng: Nhập mã giảm giá; Đơn VNPay đã tạo | MUST | FR-INV-03, FR-VOU-03, FR-ORD-01, FR-ORD-02, FR-ORD-03, FR-ORD-04, FR-SHP-01, FR-SHP-02, FR-NTF-01…07 |
| UC11 | Áp dụng mã giảm giá | (mở rộng UC10) | — | «extend» UC10 | MUST | FR-VOU-02 |
| UC12 | Thanh toán đơn hàng qua VNPay | Khách hàng | VNPay Sandbox | «extend» UC10 tại "Đơn VNPay đã tạo"; khách khởi động trực tiếp để thanh toán lại | MUST | FR-ORD-03, FR-PAY-01, FR-PAY-02, FR-PAY-03, FR-PAY-04, FR-SHP-02, FR-NTF-01…07 |
| UC13 | Theo dõi đơn hàng | Khách hàng | — | — | MUST | FR-ORD-05, FR-ORD-08, FR-SHP-07 |
| UC14 | Hủy đơn hàng | Khách hàng | — | — | MUST | FR-INV-03, FR-VOU-03, FR-ORD-06, FR-NTF-01…07 |
| UC15 | Đánh giá sách đã mua | Khách hàng | — | — | MUST | FR-REV-01, FR-REV-02 |
| UC16 | Mua lại đơn hàng | Khách hàng | — | — | COULD | FR-ORD-10 |
| UC17 | Quản lý danh mục sách | Quản trị viên | — | sách, ấn bản, tác giả, thể loại, NXB | MUST | FR-CAT-06, FR-CAT-07, FR-CAT-08 |
| UC18 | Nhập kho | Quản trị viên | — | — | MUST | FR-INV-01, FR-INV-05 |
| UC19 | Điều chỉnh và kiểm kê tồn kho | Quản trị viên | — | gồm xem cảnh báo tồn thấp (SHOULD) | MUST | FR-INV-02, FR-INV-05, FR-INV-06 |
| UC20 | Kiểm duyệt đánh giá | Quản trị viên | — | — | MUST | FR-REV-04 |
| UC21 | Xử lý đơn hàng | Quản trị viên | — | đóng gói, hủy có lý do | MUST | FR-INV-03, FR-ORD-07, FR-ORD-08, FR-ADM-01 |
| UC22 | Cập nhật vận chuyển | Quản trị viên | — | bàn giao, hành trình, giao thất bại, giao lại | MUST | FR-INV-03, FR-PAY-06, FR-SHP-03, FR-SHP-04, FR-SHP-05, FR-NTF-01…07, FR-ADM-01 |
| UC23 | Nhận và kiểm tra hàng hoàn | Quản trị viên | — | — | MUST | FR-INV-04, FR-SHP-06, FR-ADM-01 |
| UC24 | Đối soát giao dịch VNPay | Quản trị viên | — | «include» UC31 | MUST | FR-PAY-05, FR-PAY-08, FR-ADM-01 |
| UC25 | Đối soát tiền COD | Quản trị viên | — | — | MUST | FR-PAY-06, FR-PAY-08, FR-ADM-01 |
| UC26 | Xử lý hoàn tiền | Quản trị viên | — | — | MUST | FR-PAY-07, FR-PAY-08, FR-NTF-01…07, FR-ADM-01 |
| UC27 | Quản lý voucher | Quản trị viên | — | — | MUST | FR-VOU-01 |
| UC28 | Xem dashboard kinh doanh | Quản trị viên | — | — | SHOULD | FR-INV-06, FR-RPT-01 |
| UC29 | Theo dõi và gửi lại thư lỗi | Quản trị viên | — | — | SHOULD | FR-NTF-08 |
| UC30 | Hủy đơn quá hạn thanh toán | Thời gian (tác nhân khái niệm) | — | điểm mở rộng: Kiểm tra lần thử chưa chốt (UC31 «extend») | MUST | FR-INV-03, FR-VOU-03, FR-ORD-09, FR-PAY-05 |
| UC31 | Xác minh kết quả thanh toán với VNPay | (không có tác nhân chính) | VNPay Sandbox | được UC24 «include»; «extend» UC30 [còn lần thử chưa chốt] | MUST | FR-PAY-05 |

**Không là Use Case:** tính phí vận chuyển, tạo vận đơn, giữ/trả kho, gửi email, outbox, giám sát, JWT. Đây là hành vi bên trong các Use Case trên.

---

## 14. Ma trận truy vết

Tiêu chí phiếu chấm: **TC1** Phân tích và thiết kế (1.5) · **TC2** Kiến trúc Microservices (1.5) · **TC3** Chức năng và nghiệp vụ (1.5) · **TC4** Giao tiếp và tích hợp (1.0) · **TC5** Dữ liệu và bảo mật (1.0) · **TC6** Đóng gói và triển khai (1.0) · **TC7** Giám sát (1.0) · **TC8** Kiểm thử và chất lượng mã (0.5) · **TC9** Báo cáo, demo, hỏi đáp (1.0). `TC-xx [HT]` là test E2E đã đạt ở baseline; `AC-…` là tiêu chí mục tiêu.

### 14.1. Yêu cầu chức năng

| FR | BR | UC | AC / test | Tiêu chí |
|---|---|---|---|---|
| FR-AUTH-01 | BR-AUTH-01/02 | UC01 | AC-AUTH-06; TC-02 [HT] | TC3, TC5 |
| FR-AUTH-02 | BR-AUTH-03 | UC02 | AC-AUTH-01 | TC3, TC5 |
| FR-AUTH-03 | BR-AUTH-04, BR-NTF-06/15 | UC02 | AC-NTF-04, AC-NTF-07 | TC3, TC4 |
| FR-AUTH-04 | BR-AUTH-05/06/07/14 | UC03 | AC-AUTH-07, AC-AUTH-03, AC-AUTH-09; TC-02 [HT] | TC5 |
| FR-AUTH-05 | BR-AUTH-08/09 | UC04 | AC-AUTH-02, AC-AUTH-03 | TC3, TC5 |
| FR-AUTH-06 | BR-AUTH-10 | UC05 | AC-AUTH-04 | TC5 |
| FR-AUTH-07 | BR-AUTH-01/11 | UC06 | AC-AUTH-08; TC-03 [HT] | TC3, TC5 |
| FR-AUTH-08 | BR-AUTH-12 | UC06 | AC-AUTH-05 | TC3 |
| FR-CAT-01 | BR-CAT-11, BR-SRC-02 | UC07 | AC-CAT-04; TC-04 [HT] | TC3 |
| FR-CAT-02 | BR-SRC-01/02 | UC07 | AC-SRC-03; TC-04 [HT] | TC3 |
| FR-CAT-03 | BR-SRC-01 | UC07 | AC-SRC-01 | TC3 |
| FR-CAT-04 | BR-SRC-03/04/07 | UC07 | AC-SRC-04; TC-04 [HT] | TC3 |
| FR-CAT-05 | BR-SRC-05/06, BR-CAT-13, BR-INV-16 | UC07 | AC-SRC-02 | TC3 |
| FR-CAT-06 | BR-CAT-01…04, 08…12, 14, 15 | UC17 | AC-CAT-01, AC-CAT-02; TC-05 [HT] | TC1, TC3 |
| FR-CAT-07 | BR-CAT-06/07 | UC17 | AC-CAT-03 | TC3 |
| FR-CAT-08 | BR-CAT-05 | UC17, UC07 | AC-SRC-03 | TC1, TC3 |
| FR-INV-01 | BR-INV-01/02/03 | UC18 | AC-INV-10 | TC3 |
| FR-INV-02 | BR-INV-04/05/13 | UC19 | AC-INV-05 | TC3 |
| FR-INV-03 | BR-INV-06…10, 14, 17 | UC10, UC14, UC21, UC22, UC30 | AC-INV-01/02/03/06/07/08/09; TC-14 [HT] | TC2, TC3, TC5 |
| FR-INV-04 | BR-INV-11/12 | UC23 | AC-INV-04 | TC3 |
| FR-INV-05 | BR-INV-01/02 | UC18, UC19 | AC-INV-04, AC-INV-10 | TC3 |
| FR-INV-06 | BR-INV-15 | UC19, UC28 | AC-INV-11 | TC3, TC7 |
| FR-REV-01 | BR-REV-01/02/03/04/09/11/12 | UC15 | AC-REV-01/02/04/05 | TC3, TC4 |
| FR-REV-02 | BR-REV-05/06 | UC15 | AC-REV-06 | TC3 |
| FR-REV-03 | BR-REV-08/09/10/13 | UC07 | AC-REV-03, AC-REV-07 | TC3, TC5 |
| FR-REV-04 | BR-REV-07 | UC20 | AC-REV-03 | TC3 |
| FR-CART-01 | BR-CART-01/02/04/05 | UC09 | AC-CART-02; TC-06 [HT] | TC3 |
| FR-CART-02 | BR-CART-03 | UC09 | AC-CART-01 | TC3 |
| FR-VOU-01 | BR-VOU-01/02/15 | UC27 | AC-VOU-06 | TC3 |
| FR-VOU-02 | BR-VOU-03…08, 14, 17 | UC11 | AC-VOU-04, AC-VOU-08, AC-SHP-05 | TC3 |
| FR-VOU-03 | BR-VOU-09…13, 16 | UC10, UC14, UC30 | AC-VOU-01/02/03/05/07 | TC3, TC5 |
| FR-ORD-01 | BR-CHK-01/02/05/09, BR-PRC-01…03 | UC10 | AC-CHK-01/03/04/05 | TC3, TC5 |
| FR-ORD-02 | BR-CHK-05, BR-COD-01, BR-ORD-01/02 | UC10 | AC-CHK-02; TC-06 [HT] | TC3 |
| FR-ORD-03 | BR-CHK-05/07 | UC10, UC12 | AC-PAY-01; TC-08 [HT] | TC3, TC4 |
| FR-ORD-04 | BR-CHK-03/04/06/10, BR-INV-17 | UC10 | AC-CHK-02, AC-CHK-06, AC-INV-08, AC-INV-09; TC-13 [HT] | TC2, TC5 |
| FR-ORD-05 | BR-ORD-06, BR-CHK-08 | UC13 | AC-ORD-02; TC-12 [HT] | TC3, TC5 |
| FR-ORD-06 | BR-CAN-01…04 | UC14 | AC-CAN-01, AC-CAN-02; TC-11 [HT] | TC3 |
| FR-ORD-07 | BR-ORD-04/05, BR-CAN-01…04 | UC21 | AC-ORD-03, AC-CAN-03 | TC3 |
| FR-ORD-08 | BR-ORD-03 | UC13, UC21 | AC-ORD-01 | TC1, TC3 |
| FR-ORD-09 | BR-RCN-06, BR-PAY-03/15 | UC30 | AC-RCN-02/03/04/06, AC-PAY-11 | TC3 |
| FR-ORD-10 | BR-ORD-07 | UC16 | AC-ORD-04 | TC3 |
| FR-PAY-01 | BR-PAY-01…04, C-04 | UC12 | AC-PAY-09, AC-CHK-04 | TC4 |
| FR-PAY-02 | BR-PAY-02/10, BR-RCN-05 | UC12 | AC-PAY-03/09/15 | TC3, TC4 |
| FR-PAY-03 | BR-PAY-06…09, 11…13 | UC12 | AC-PAY-02/04/05/06/07/13/14; TC-07, TC-08 [HT] | TC4 |
| FR-PAY-04 | BR-PAY-05/14 | UC12 | AC-PAY-01 | TC4 |
| FR-PAY-05 | BR-RCN-01…09 | UC31, UC24, UC30 | AC-RCN-01/07, AC-RCN-05, AC-PAY-08 | TC4 |
| FR-PAY-06 | BR-COD-01…06 | UC25, UC22 | AC-COD-01, AC-COD-02 | TC3 |
| FR-PAY-07 | BR-REF-01…08, BR-PAY-11 | UC26 | AC-REF-01, AC-REF-02, AC-PAY-05, AC-PAY-10 | TC3 |
| FR-PAY-08 | BR-ADM-01 | UC24, UC25, UC26 | AC-ADM-01 | TC3 |
| FR-SHP-01 | BR-SHP-01, BR-VOU-05 | UC10 | AC-SHP-05; TC-06 [HT] | TC3 |
| FR-SHP-02 | BR-SHP-02, BR-OBX-01…08 | UC10, UC12 | AC-OBX-01, AC-OBX-03; REPRO-08 | TC2, TC4 |
| FR-SHP-03 | BR-SHP-03, BR-INV-09 | UC22 | AC-SHP-03, AC-INV-06 | TC3 |
| FR-SHP-04 | BR-SHP-04/07/11/13 | UC22 | AC-SHP-06; TC-06 [HT] | TC3 |
| FR-SHP-05 | BR-SHP-05/06/08 | UC22 | AC-SHP-01, AC-SHP-02 | TC3 |
| FR-SHP-06 | BR-SHP-09/10 | UC23 | AC-INV-04 | TC3 |
| FR-SHP-07 | BR-SHP-12 | UC08, UC13 | AC-SHP-04 | TC3, TC5 |
| FR-NTF-01…07 | BR-NTF-01…13, 15; BR-OBX | UC01, UC02, UC04 (+ hệ quả của UC10, UC12, UC14, UC22, UC26) | AC-NTF-01…05, AC-NTF-09 | TC4 |
| FR-NTF-08 | BR-NTF-14 | UC29 | AC-NTF-06 | TC4 |
| FR-ADM-01 | BR-ADM-01…03 | UC21…UC26 | AC-ADM-01 | TC3 |
| FR-RPT-01 | BR-RPT-01…07 | UC28 | AC-RPT-01, AC-RPT-02 | TC3, TC7 |
| FR-OPS-01 | BR-RPT-08 | — (giám sát, không phải Use Case) | AC-OBS-01 | TC7 |
| FR-UX-01 | — | mọi Use Case của Khách | AC-UX-01 | TC3, TC9 |

### 14.2. Yêu cầu phi chức năng

| NFR | Căn cứ | UC | AC / test | Tiêu chí |
|---|---|---|---|---|
| NFR-SEC-01 | INV-A-01/02, BR-AUTH-13 | mọi UC | TC-02, TC-12 [HT]; AC-ORD-02, AC-PAY-12 | TC5 |
| NFR-SEC-02 | INV-A-03 | — | TC-01 [HT] | TC5 |
| NFR-SEC-03 | INV-A-05, BR-NTF-15 | UC01, UC02, UC04 | AC-NTF-05, AC-NTF-08 | TC5 |
| NFR-SEC-04 | BR-SHP-12, BR-REV-04 | UC08, UC07 | AC-SHP-04, AC-REV-07 | TC5 |
| NFR-SEC-05 | BR-AUTH-04/05/08, BR-VOU-17 | UC02, UC03, UC04, UC11 | AC-AUTH-07 | TC5 |
| NFR-REL-01 | INV-D | UC10, UC12 | AC-CHK-02, AC-PAY-06, AC-VOU-01 | TC4, TC5 |
| NFR-REL-02 | BR-OBX, REC | UC10, UC14, UC30 | AC-OBX-02, AC-INV-09, AC-PAY-02 | TC2, TC4 |
| NFR-REL-03 | BR-CAN-03, REC | UC10, UC15 | AC-REV-04, AC-NTF-02 | TC4 |
| NFR-REL-04 | 6.11, INV-S-09 | UC30 | AC-RCN-04 | TC3 |
| NFR-DATA-01 | BR-RPT-07, mục 12 | — | AC-RPT-02 | TC2, TC5 |
| NFR-DATA-02 | BR-MIG-01…05 | — | AC-MIG-01 | TC6 |
| NFR-API-01 | C-01 | — | AC-API-01 | TC4 |
| NFR-API-02 | C-01 | mọi UC | AC-CAT-01, AC-REF-02 | TC4, TC8 |
| NFR-OPS-01 | C-01 | — | Phase 00.1A [HT] | TC6 |
| NFR-OPS-02 | C-02 | UC12 | AC-OPS-01 | TC6 |
| NFR-OBS-01 | C-02, BR-RPT-08 | — | AC-OBS-01 | TC7 |
| NFR-TST-01 | mục 11 | — | toàn bộ AC | TC8 |
| NFR-UX-01 | FR-UX-01 | mọi UC của Khách | AC-UX-01 | TC3, TC9 |

### 14.3. Tóm tắt theo tiêu chí chấm

| Tiêu chí | Phase 02–04 đóng góp | Còn cần |
|---|---|---|
| TC1 | Yêu cầu, quy tắc, Use Case, đặc tả, ERD và từ điển dữ liệu, kiến trúc, sơ đồ tuần tự, API | Báo cáo tổng hợp |
| TC2 | Ranh giới service, Saga, outbox, database-per-service, sơ đồ kiến trúc (Phase 05) | Triển khai đúng ranh giới (Phase 06) |
| TC3 | Quy tắc nghiệp vụ, tiêu chí nghiệm thu | Triển khai (Phase 06) |
| TC4 | Ma trận giao tiếp, hợp đồng VNPay đối chiếu tài liệu, SMTP, ngrok | Kiểm chứng VNPay, Gmail thật (NOT VERIFIED) |
| TC5 | Bất biến quyền, tối thiểu hóa dữ liệu, bảo mật JWT/nội bộ | Triển khai, kiểm thử |
| TC6 | Quy tắc và kế hoạch migration, sơ đồ triển khai Compose | ngrok, container Notification, Alembic |
| TC7 | Chỉ số kỹ thuật + nghiệp vụ, log có request ID | Grafana nghiệp vụ |
| TC8 | Tiêu chí nghiệm thu đo được | Bộ test mới |
| TC9 | Câu hỏi phản biện, giải thích quyết định | SAD, slide, demo |

---

## 15. Đánh giá chức năng bổ sung và vị trí kiến trúc

### 15.1. Mức ưu tiên (Architect đã duyệt, O-10)

| Chức năng | Mức | Ghi chú |
|---|---|---|
| Voucher, đánh giá sách đã mua | **MUST (duyệt)** | Theo phạm vi BR-VOU, BR-REV |
| Lịch sử trạng thái đơn | **MUST (duyệt)** | BR-ORD-03 |
| Hàng đợi việc cho Admin | **MUST (duyệt)** | BR-ADM-03 |
| Nhiều ấn bản cùng tên | **MUST (duyệt)** | BR-CAT-01/04 |
| Gmail SMTP thật, VNPay Sandbox thật khi nghiệm thu | **MUST (duyệt)** | AC-NTF-03, AC-RCN-05 |
| Sách mới, nổi bật, bán chạy (đơn đã giao) | SHOULD (duyệt) | BR-SRC-05/06 |
| Tìm cơ bản theo tên, tác giả, ISBN | **MUST (duyệt)** | BR-SRC-01 (đã có [HT]) |
| Tìm mở rộng theo NXB, người dịch, không dấu | SHOULD (duyệt) | BR-SRC-01 |
| Sách nhiều tác giả | SHOULD (duyệt) | BR-CAT-05; lưu bằng `authors` + `book_authors` (O-11, đã chốt Phase 04) |
| Dashboard quản trị | SHOULD (duyệt) | BR-RPT-01…07 |
| Cảnh báo tồn kho thấp | SHOULD (duyệt) | BR-INV-15 |
| Giao diện responsive, chuyên nghiệp | SHOULD (duyệt) | FR-UX-01 |
| Mua lại đơn cũ | COULD (duyệt) | BR-ORD-07 |
| Thực thể Tác giả riêng | Đã chốt: Tác giả + Sách–Tác giả (Phase 04) | O-11 |
| Gửi lại thư xác minh, nhập kho có chứng từ | **MUST (duyệt, O-12)** | — |
| Đổi mật khẩu, chỉ số nghiệp vụ Grafana, theo dõi và gửi lại thư lỗi | SHOULD (duyệt, O-12) | — |
| Hình thức bìa/ngôn ngữ/kích thước | COULD (duyệt, O-12) | — |
| Hoàn tiền qua API VNPay | **OUT (duyệt, O-12)** | Hoàn tiền chỉ mô phỏng |
| Wishlist, hỏi đáp, điểm thưởng, flash sale, mã freeship | OUT | — |

### 15.2. Vị trí kiến trúc của chức năng mới

| Chức năng | Đề xuất của Architect | Đánh giá | Lý do |
|---|---|---|---|
| Voucher | Cart & Order | **Đồng ý** | Lượt dùng phải nguyên tử với việc tạo đơn; cùng `order_db` → một transaction, không cần Saga. Catalog sai vì giảm giá theo đơn chứ không theo sách. Payment sai vì giảm giá phải biết **trước** khi tạo số tiền thanh toán. Service khuyến mãi riêng sẽ cần Saga giữ/trả lượt, không đáng với phạm vi |
| Đánh giá | Catalog & Inventory | **Đồng ý** | Đánh giá là nội dung của sách, đọc cùng trang sách và điểm trung bình dùng để sắp xếp danh sách. Đặt ở Order thì mỗi trang sách phải gọi Order |
| Xác minh quyền đánh giá | Order Service, gọi đồng bộ | **Đồng ý, Architect giữ phương án này (O-13)** | Order sở hữu sự thật "đã giao". Gọi đồng bộ đơn giản; tần suất thấp; lỗi thì từ chối an toàn (`503`). **Lưu ý:** tạo phụ thuộc Catalog → Order, trong khi đã có Order → Catalog. Không gây vòng gọi trong cùng một luồng, nhưng phải nêu khi bảo vệ. **Phương án thay thế:** Order phát sự kiện "đã giao" qua outbox, Catalog lưu bảng quyền đánh giá cục bộ → bỏ phụ thuộc lúc chạy, đổi lại thêm một bảng và một sự kiện. Đề xuất giữ gọi đồng bộ |
| Bán chạy | Đơn đã giao thành công | Catalog, từ sự kiện `DELIVERED` của Order ghi lên dòng giữ kho | Không đọc database Order, không cần service báo cáo. Kiểm quyền đánh giá vẫn gọi đồng bộ (O-13) |
| Dashboard | Không đọc database service khác | Ghép ở giao diện quản trị | Không tạo service báo cáo; mỗi service trả tóm tắt dữ liệu của mình qua API (BR-RPT-07) |
| Lịch sử đơn | MUST (duyệt) | Cart & Order | Dữ liệu của đơn |

**Kết luận:** giữ 6 microservice; không cần service mới.

---

## 16. Câu hỏi phản biện và giải thích quyết định

| Mã | Câu hỏi của giảng viên | Trả lời và căn cứ |
|---|---|---|
| DQ-01 | Vì sao trừ "tồn có thể bán" ngay khi đặt mà chưa thanh toán? | Để không bán một cuốn cho hai người. Giữ kho có hạn: đơn VNPay quá 30 + 5 phút tự hủy và trả kho (BR-RCN-06) |
| DQ-02 | Vì sao tiêu thụ giữ kho lúc bàn giao, không phải lúc đóng gói? | Trước bàn giao hàng còn trong kho, Admin còn hủy được; hủy lúc đó là trả giữ kho. Sau bàn giao hàng đã rời kho; quay về phải kiểm tra rồi mới nhập lại (BR-INV-09/11/12) |
| DQ-03 | Trả giữ kho và nhập lại hàng hoàn khác gì nhau? | Trả giữ kho: hủy việc dành hàng chưa rời kho, cộng lại đúng số đã giữ. Nhập lại: hàng đã đi rồi quay về, chỉ cộng phần còn bán được sau kiểm tra |
| DQ-04 | Nếu Order chết giữa Saga thì sao? | Đơn đã được lưu `CREATING` trước; worker phát hiện sau 2 phút và trong **một** transaction ghi `FAILED`, gỡ khóa giỏ, ghi lệnh trả kho vào outbox; trả kho idempotent nên an toàn kể cả khi chưa từng giữ; Catalog ngừng thì lệnh chờ trong outbox (REC-01, BR-CHK-06) |
| DQ-05 | Bấm đặt hàng ở hai tab cùng lúc? | Khóa giỏ của khách: chỉ một checkout chạy (BR-CHK-03). Cùng khóa idempotency thì trả kết quả cũ (BR-CHK-04) |
| DQ-06 | Vì sao Return URL không cập nhật thanh toán? | Return đi qua trình duyệt, có thể không tới hoặc bị sửa; VNPay định nghĩa nó để hiển thị. Cập nhật dựa vào IPN (server-to-server) và truy vấn có chữ ký (D-14) |
| DQ-07 | Không có IPN (chưa có ngrok) thì sao? | Truy vấn `querydr` khi trang kết quả còn chờ và khi hết hạn lần thử (BR-RCN-01). Demo thật vẫn dùng ngrok |
| DQ-08 | Truy vấn VNPay lỗi thì coi là thất bại? | Không. Không có kết quả → `UNCERTAIN`, chặn thanh toán lại, tiếp tục đối soát (BR-RCN-04/05) |
| DQ-09 | Khách hủy rồi mới trả tiền xong? | Ghi nhận tiền (`PAID`), không mở lại đơn, tạo hoàn tiền `LATE_PAYMENT` (BR-PAY-13) |
| DQ-10 | Làm sao không thu tiền hai lần? | Một đơn tối đa một lần thử đang chờ; lần thành công đầu tiên được tính; lần sau tự động hoàn (BR-PAY-02/12) |
| DQ-11 | Vì sao IPN trả `00` dù Order đang ngừng? | Payment là nơi ghi sự thật về tiền; kết quả và sự kiện cho Order được lưu trong một transaction (outbox) rồi gửi lại khi Order hồi phục. Nếu trả lỗi, VNPay chỉ gọi lại 10 lần rồi dừng |
| DQ-12 | Hoàn tiền có thật không? | Không. Ghi nhận thủ công: Admin chuyển tiền ngoài hệ thống, nhập mã tham chiếu. VNPay có API hoàn tiền; để dành làm mở rộng (BR-REF-08) |
| DQ-13 | COD "đã thu" và "đã đối soát" khác gì? | Đã thu: khách trả cho đơn vị vận chuyển khi nhận hàng. Đã đối soát: tiền đã về nhà sách theo bảng kê (D-06) |
| DQ-14 | Vì sao voucher nằm ở Order? | Lượt dùng phải cùng transaction với tạo đơn để không vượt giới hạn khi đặt đồng thời (BR-VOU-09) |
| DQ-15 | Hai người dùng lượt voucher cuối cùng? | Khóa dòng voucher trong transaction tạo đơn; người sau thấy hết lượt → `409`, tồn kho của họ được trả (AC-VOU-01) |
| DQ-16 | Hủy đơn có voucher thì sao? Hoàn bao nhiêu? | Hủy trước bàn giao → trả lượt; hoàn đúng số đã trả sau giảm (BR-VOU-11/16) |
| DQ-17 | Ai được đánh giá? Kiểm tra thế nào? | Chỉ khách có đơn `DELIVERED` chứa sách; Catalog hỏi Order lúc viết; một đánh giá mỗi sách (BR-REV-01/02) |
| DQ-18 | Catalog gọi Order, Order gọi Catalog — có vòng phụ thuộc không? | Có phụ thuộc hai chiều nhưng ở hai luồng khác nhau, không có lời gọi vòng. Phương án tách hẳn: chiếu dữ liệu "đã giao" sang Catalog bằng sự kiện (15.2) |
| DQ-19 | Email lỗi có làm hỏng đơn? | Không. Thư là sự kiện outbox sau khi nghiệp vụ đã commit; Notification thử lại; không cam kết gửi đúng một lần (BR-NTF-05/09/13) |
| DQ-20 | Vì sao tách Notification thành service? | Bí mật SMTP ở một chỗ; chống trùng và thử lại tập trung; lỗi thư cô lập khỏi đơn; đề mẫu gợi ý (D-16) |
| DQ-21 | Đổi mật khẩu có đăng xuất ngay mọi nơi? | Thu hồi mọi phiên làm mới ngay; access token đã cấp còn tối đa 15 phút vì các service tự kiểm JWT. Không tuyên bố thu hồi tức thì (BR-AUTH-07) |
| DQ-22 | Một cuốn sách có nhiều ấn bản thì sao? | Mỗi ấn bản một ISBN, một bản ghi, giá và tồn riêng; slug gồm ISBN nên không trùng (BR-CAT-01/04) |
| DQ-23 | Có bảng Tác giả không? | Có (Phase 04, O-11): `authors` + `book_authors` nhiều-nhiều, có vai trò và thứ tự; tác giả trùng tên là hai bản ghi. Lý do: tìm theo từng tên, sách nhiều tác giả/người dịch, chuẩn hóa 1NF (`ERD_SPECIFICATION.md` E-01, E-02). |
| DQ-24 | Bán chạy tính thế nào? Có đọc database Order không? | Theo số sách thuộc đơn đã giao thành công 30 ngày gần nhất. Order gửi sự kiện `DELIVERED` sang Catalog; Catalog ghi thời điểm giao lên giữ kho và tự tính. Không đọc database Order; đơn hủy, giao thất bại, hoàn hàng không được tính (BR-SRC-06, BR-INV-16) |
| DQ-25 | Giao thất bại thì sao? | Tối đa 3 lần giao; khách từ chối thì hoàn ngay; hàng về được kiểm tra; VNPay hoàn toàn bộ, COD không thu (BR-SHP-05…09) |
| DQ-26 | Tại sao giảm giá cũng bắt khách xác nhận lại? | Để số tiền khách thấy luôn là số tiền trên đơn (O-03, INV-M-01) |
| DQ-27 | Vận chuyển có thật không? | Mô phỏng: Admin đóng vai hãng; thiết kế để thay bằng API hãng thật mà không đổi Order (BR-SHP-13) |
| DQ-28 | Nếu hai Admin cùng hủy và bàn giao một đơn? | Cùng đi qua khóa dòng đơn; một bên thắng, bên kia `409` (BR-CAN-02) |
| DQ-29 | Doanh thu, tiền đã thu, tiền đã đối soát khác gì nhau? | Doanh thu: đơn đã giao. Tiền đã thu: mọi khoản khách đã trả (VNPay, COD đã thu). Đã đối soát: COD đã về nhà sách. Hoàn tiền hiển thị riêng (BR-RPT-02…05) |
| DQ-30 | Đơn dưới 5.000 đồng thanh toán thế nào? | VNPay yêu cầu tối thiểu 5.000 VND, nên chỉ hiển thị COD kèm thông báo; không có đơn 0 đồng vì voucher không thể giảm hết tiền hàng (BR-CHK-09, BR-VOU-06) |
| DQ-31 | Giữ kho tối đa bao lâu nếu khách không trả tiền? | Mục tiêu khoảng 36 phút với đơn VNPay và 3 phút với đơn đang tạo bị lỗi, khi hệ thống hoạt động bình thường. Nếu service ngừng, kho được trả ngay khi hoạt động trở lại vì phục hồi dựa trên dữ liệu đã lưu; không tuyên bố thời gian tuyệt đối (6.11, REC-16) |
| DQ-32 | Chuyển giữ kho sang đã xuất kho có trừ tồn lần nữa không? | Không. Tồn trừ một lần lúc giữ; xuất kho chỉ đổi trạng thái (INV-S-08) |

---

## 17. Hiện trạng, giới hạn và nội dung chưa biết

| Nội dung | Tình trạng |
|---|---|
| Toàn bộ quy tắc trong tài liệu | **[MT]**, chưa triển khai |
| 14 test E2E | [HT] đạt ở Phase 00.1A với callback mô phỏng; nhiều test sẽ phải đổi (TC-09, TC-10, TC-12) |
| 12 lỗi `REPRO` | [HT] đã tái hiện ở Phase 01 |
| VNPay Sandbox thật, ngrok, Gmail SMTP | Chưa kiểm chứng |
| A-05 (VNPay từ chối thanh toán sau hạn) | Chưa kiểm chứng |
| Thuật toán băm `querydr` | Trang phiên bản/thuật toán chỉ định HMAC-SHA512 cho 2.1.0; trang QueryDR không nêu tên → kiểm bằng gọi sandbox (O-06, AC-RCN-05) |
| Hạn mức gửi thư của Gmail | Chưa xác nhận trên trang Google |
| Công nghệ đã giới thiệu ở seminar | VNPay Sandbox với Python/FastAPI (human operator xác nhận; tham khảo `FogzxJE/vnpay-sandbox-python`) (O-05); hiệu lực credentials và cấu hình provider **NOT VERIFIED** |
| Trang FAHASA | Bị chặn khi truy cập tự động; thông tin tham khảo lấy gián tiếp |

**Nguồn chính thức đã đọc ở Phase 02:** [VNPay QueryDR/Refund](https://sandbox.vnpayment.vn/apis/docs/truy-van-hoan-tien/querydr%26refund.html), [VNPay FAQ](https://sandbox.vnpayment.vn/apis/docs/faqs/), [Google App Passwords](https://support.google.com/accounts/answer/185833), [VNPay phiên bản và thuật toán mã hóa](https://sandbox.vnpayment.vn/apis/docs/chuyen-doi-thuat-toan/changeTypeHash.html). Đã đọc ở Phase 01: [VNPay PAY](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html).

---

## 18. Kết luận

- Phase 02 đóng sau Architect Review (CONDITIONAL PASS) và các sửa đổi Part A: tách lần thử được tính và khoản dư; ghi nhận bằng chứng thanh toán thành công muộn; phiếu giữ kho có dấu đã hủy; mỗi lần chạy Saga dùng mã đơn mới; outbox cho Auth, Order, Payment với thứ tự theo đối tượng; mốc thời gian phục hồi là mục tiêu; bất biến phân loại "luôn đúng"/"sau phục hồi"; thư chứa token không gửi khi hết hạn hoặc bị thay thế; thống nhất thu hồi phiên; địa chỉ mặc định; chống né kiểm duyệt đánh giá; tra vận đơn không có tên người nhận; dashboard 7 chỉ số tiền.
- Truy vết đầy đủ FR, NFR → BR → UC → AC → tiêu chí chấm (mục 14), đã kiểm tra tự động: mọi FR, NFR, UC, nhóm BR và AC đều được truy vết.
- **Design Review Gate (01/12/2026):** Architect phê duyệt Phase 00–02 PASS, Phase 03–05 PASS ở mức thiết kế; phạm vi sản phẩm đóng băng (không thêm chức năng, không thêm service); bắt đầu P6-00 (`IMPLEMENTATION_PLAN.md`).
- **Còn mở:** O-06 (kiểm chứng ở thiết kế tích hợp, NOT VERIFIED nếu chưa có credentials), O-04 (Phase 06), O-05 (công nghệ đã xác nhận; credentials Seminar NOT VERIFIED).
