# BookStore3P — Đặc tả Use Case (Phase 03)

> **Trạng thái:** Phase 03 — **PASS ở mức thiết kế** (Architect, 01/12/2026; vòng trước CONDITIONAL PASS → sửa Part A). **Ngày:** 30/11/2026. Cập nhật theo [`DESIGN_REVIEW_GATE.md`](DESIGN_REVIEW_GATE.md) (D-40 … D-46). **Software Architect phê duyệt ngày 01/12/2026 — thiết kế đóng băng.**
> **Nguồn:** [`BUSINESS_RULES.md`](BUSINESS_RULES.md) (Phase 02 đã đóng), [`BUSINESS_DOMAIN_AUDIT.md`](BUSINESS_DOMAIN_AUDIT.md), đề mẫu và phiếu chấm trong `SAMPLE & RUBRICS/`, baseline `dc88e72`, ba sơ đồ baseline (chỉ để đối chiếu).
> **Sơ đồ:** [`docs/diagrams/usecase/`](diagrams/usecase/) — nguồn draw.io 7 trang, 7 PNG (có nhúng dữ liệu draw.io), 1 PDF A3.
> Tài liệu chỉ đặc tả. Không sửa mã nguồn, schema, ba sơ đồ baseline.

## 1. Cách đọc

| Ký hiệu | Ý nghĩa |
|---|---|
| **[HT]** | Hiện trạng ở baseline `dc88e72`, đã kiểm chứng (test E2E Phase 00.1A hoặc tái hiện `REPRO-xx` Phase 01) |
| **[MT]** | Thiết kế mục tiêu, **chưa triển khai** |
| `BR-…`, `FR-…`, `AC-…`, `INV-…` | Mã trong `BUSINESS_RULES.md` |
| C / A / E | Luồng chính / thay thế / ngoại lệ |
| Mức | MUST / SHOULD / COULD theo `BUSINESS_RULES.md` mục 15.1 |

Mọi luồng trong tài liệu là **[MT]**. Cột "Hiện trạng" của mỗi Use Case cho biết baseline đang có gì.

---

## 2. Tác nhân và ranh giới hệ thống

**Ranh giới:** "Hệ thống BookStore3P" gồm giao diện web, API Gateway và 6 microservice. Microservice, database, outbox, worker **không** phải tác nhân; chúng nằm trong ranh giới và không xuất hiện trên sơ đồ Use Case.

| Tác nhân | Loại | Vai trò | Ghi chú UML |
|---|---|---|---|
| Khách vãng lai | Người, chính | Người **chưa có tài khoản** (hoặc không đăng nhập): xem/tìm sách, tra vận đơn, đăng ký | Không có quan hệ kế thừa với Khách hàng |
| Khách hàng | Người, chính | Người **có tài khoản khách hàng**: đăng nhập, quên mật khẩu (khi chưa đăng nhập); mua sách, thanh toán, theo dõi, hủy, đánh giá (khi đã đăng nhập) | **Không kế thừa** Khách vãng lai (tránh thừa hưởng "Đăng ký"); liên kết trực tiếp tới UC07, UC08 |
| Quản trị viên | Người, chính | Vận hành danh mục, kho, đơn, vận chuyển, tiền, voucher | Đóng vai đơn vị vận chuyển (mô phỏng); không có tác nhân Shipper; dùng trang công khai (UC07, UC08) như mọi người dùng, không vẽ liên kết vì không phải mục tiêu của vai trò |
| VNPay Sandbox | Hệ thống ngoài, phụ | Cổng thanh toán, gửi IPN, trả lời truy vấn `querydr` | Vẽ hình chữ nhật «actor» |
| Gmail SMTP | Hệ thống ngoài, phụ | Chuyển thư tới hộp thư khách | Chỉ vẽ ở Use Case mà thư là một phần của mục tiêu (UC01, UC02, UC04) |
| Thời gian | Tác nhân thời gian **khái niệm**, chính | Đại diện mốc hết hạn thanh toán T0 + 30/35, khởi động UC30 | Không phải service hay hệ thống ngoài; vẽ hình người kèm chú thích "(tác nhân khái niệm)". Worker thực thi nằm trong Order Service; các tác vụ định kỳ kỹ thuật khác không vẽ |

**Không phải tác nhân:** Order/Payment/… Service, PostgreSQL, Prometheus, Grafana, ngrok, Nginx.

---

## 3. Danh sách Use Case chính thức

| Mã | Use Case | Tác nhân chính | Tác nhân phụ | Quan hệ | Mức | Hiện trạng |
|---|---|---|---|---|---|---|
| UC01 | Đăng ký tài khoản | Khách vãng lai | Gmail SMTP | — | MUST | Có, chưa xác minh email |
| UC02 | Xác minh email | Khách hàng | Gmail SMTP | gồm gửi lại thư | MUST | Chưa có |
| UC03 | Đăng nhập | Khách hàng, Quản trị viên (khi chưa đăng nhập) | — | gồm đăng xuất, làm mới phiên | MUST | Có (JWT 120 phút, chưa có phiên làm mới) |
| UC04 | Đặt lại mật khẩu | Khách hàng (khi chưa đăng nhập) | Gmail SMTP | — | MUST | Chưa có |
| UC05 | Đổi mật khẩu | Khách hàng, Quản trị viên | — | — | SHOULD | Chưa có |
| UC06 | Quản lý hồ sơ và sổ địa chỉ | Khách hàng | — | — | MUST | Có (địa chỉ 3 cấp) |
| UC07 | Tìm kiếm và xem sách | Khách vãng lai, Khách hàng | — | gồm xem đánh giá | MUST | Có (tìm cơ bản) |
| UC08 | Tra cứu vận đơn | Khách vãng lai, Khách hàng | — | — | MUST | Có, lộ dữ liệu cá nhân (`REPRO-10`) |
| UC09 | Quản lý giỏ hàng | Khách hàng | — | — | MUST | Có, ẩn dòng ngừng bán (`REPRO-02`) |
| UC10 | Đặt hàng | Khách hàng | — | điểm mở rộng: Nhập mã giảm giá; Đơn VNPay đã tạo | MUST | Có, lỗi ngoại lệ (`REPRO-01/03/04/11`) |
| UC11 | Áp dụng mã giảm giá | — | — | «extend» UC10 | MUST | Chưa có |
| UC12 | Thanh toán đơn hàng qua VNPay | Khách hàng | VNPay Sandbox | «extend» UC10 tại "Đơn VNPay đã tạo"; khởi động trực tiếp để thanh toán lại | MUST | Có một phần (sandbox mô phỏng) |
| UC13 | Theo dõi đơn hàng | Khách hàng | — | — | MUST | Có, chưa có lịch sử trạng thái |
| UC14 | Hủy đơn hàng | Khách hàng | — | — | MUST | Có (COD) |
| UC15 | Đánh giá sách đã mua | Khách hàng | — | — | MUST | Chưa có |
| UC16 | Mua lại đơn hàng | Khách hàng | — | — | COULD | Chưa có |
| UC17 | Quản lý danh mục sách | Quản trị viên | — | — | MUST | Có một phần |
| UC18 | Nhập kho | Quản trị viên | — | — | MUST | Chưa tách khỏi điều chỉnh |
| UC19 | Điều chỉnh và kiểm kê tồn kho | Quản trị viên | — | gồm cảnh báo tồn thấp (SHOULD) | MUST | Có một phần |
| UC20 | Kiểm duyệt đánh giá | Quản trị viên | — | — | MUST | Chưa có |
| UC21 | Xử lý đơn hàng | Quản trị viên | — | — | MUST | Có một phần |
| UC22 | Cập nhật vận chuyển | Quản trị viên | — | — | MUST | Có một phần (chưa có giao thất bại/giao lại) |
| UC23 | Nhận và kiểm tra hàng hoàn | Quản trị viên | — | — | MUST | Chưa có (đang cộng kho ngay) |
| UC24 | Đối soát giao dịch VNPay | Quản trị viên | — | «include» UC31 | MUST | Chỉ có tra cứu |
| UC25 | Đối soát tiền COD | Quản trị viên | — | — | MUST | Có, sai thời điểm (`REPRO-05`) |
| UC26 | Xử lý hoàn tiền | Quản trị viên | — | — | MUST | Chưa có |
| UC27 | Quản lý voucher | Quản trị viên | — | — | MUST | Chưa có |
| UC28 | Xem dashboard kinh doanh | Quản trị viên | — | — | SHOULD | Chưa có |
| UC29 | Theo dõi và gửi lại thư lỗi | Quản trị viên | — | — | SHOULD | Chưa có |
| UC30 | Hủy đơn quá hạn thanh toán | Thời gian (tác nhân khái niệm) | — | điểm mở rộng: Kiểm tra lần thử chưa chốt | MUST | Chưa có |
| UC31 | Xác minh kết quả thanh toán với VNPay | (không có tác nhân chính) | VNPay Sandbox | được UC24 «include»; «extend» UC30 [còn lần thử chưa chốt] | MUST | Chưa có |

**Tổng:** 31 Use Case — 27 MUST, 3 SHOULD (UC05, UC28, UC29), 1 COULD (UC16). Mọi FR mức MUST đều có Use Case (mục 7).

---

## 4. Quyết định UML quan trọng

| # | Quyết định | Lý do | Phương án bị loại |
|---|---|---|---|
| U-01 | Khách hàng **không** kế thừa Khách vãng lai | Kế thừa làm Khách hàng thừa hưởng "Đăng ký tài khoản" — vô nghĩa. Vẽ liên kết trực tiếp tới UC07, UC08 | Kế thừa máy móc (baseline) |
| U-02 | Không chia ranh giới theo microservice | Use Case mô tả mục tiêu người dùng, không phải kiến trúc (lỗi U-1 của audit) | Khung theo service như baseline |
| U-03 | "Tính phí vận chuyển", "Tạo vận đơn", "Giữ/trả kho", "Gửi email", "Thu thập metrics" **không** là Use Case | Không phải mục tiêu của tác nhân; là bước bên trong UC10, UC12, UC22… | Use Case hóa bước nội bộ (baseline UC-14, UC-14 metrics) |
| U-04 | UC11 «extend» UC10 tại điểm "Nhập mã giảm giá", điều kiện [khách nhập mã] | Đặt hàng hoàn chỉnh khi không có voucher; voucher là phần tùy chọn | «include» (sai vì không bắt buộc) |
| U-05 | UC12 «extend» UC10 tại điểm **"Đơn VNPay đã tạo"** (sau bước 8, khi đơn `PENDING_PAYMENT` đã commit), điều kiện [chọn VNPay; đơn đã tạo]; **đồng thời** UC12 có liên kết trực tiếp với Khách hàng | Không bao giờ bắt đầu thanh toán trước khi có đơn `PENDING_PAYMENT` (BR-CHK-05 bước 7). Thanh toán lại độc lập với đặt hàng: khách mở đơn đang chờ và khởi động UC12, không đặt lại đơn. UML cho phép Use Case mở rộng đồng thời có ý nghĩa độc lập | Điểm mở rộng "Chọn phương thức thanh toán" (bản trước — sai thời điểm); gộp thanh toán lại vào UC10; Use Case "Thanh toán lại" trùng hành vi |
| U-06 | UC31 được UC24 «include»; UC31 «extend» UC30 tại "Kiểm tra lần thử chưa chốt", điều kiện [còn lần thử `PENDING`/`UNCERTAIN`] | Với UC24, truy vấn VNPay là bước bắt buộc của luồng chính. Với UC30, đơn có thể **chưa từng có lần thử** hoặc mọi lần thử đã chốt → không gọi `querydr`; hành vi có điều kiện nên là «extend». Một Use Case vừa được «include» vừa «extend» Use Case khác là hợp lệ trong UML | UC30 «include» UC31 (bản trước — sai vì không bắt buộc); lặp hành vi trong hai Use Case |
| U-07 | Không dùng «include» cho "Đăng nhập" | Đăng nhập là **tiền điều kiện**, không phải hành vi được bao gồm | Vẽ «include» Đăng nhập từ mọi Use Case |
| U-08 | "Thời gian" là tác nhân **khái niệm** của UC30 | Hủy đơn quá hạn là mục tiêu nghiệp vụ của nhà sách (giải phóng hàng), khởi động bởi mốc thời gian chứ không bởi người. Tác nhân không phải service: worker hết hạn chạy **trong** Order Service. Ranh giới hệ thống vẫn chặt: phần mềm nằm trong, chỉ "sự trôi của thời gian" nằm ngoài. Các worker kỹ thuật (outbox, `CREATING`, đối soát định kỳ) **không** vẽ | Gọi là "Bộ hẹn giờ" (bản trước — dễ hiểu nhầm là thành phần phần mềm); bỏ tác nhân và chỉ ghi trigger (kém trực quan khi trình bày) |
| U-09 | Gmail chỉ nối với UC01, UC02, UC04 | Ở đó thư là một phần của mục tiêu (nhận liên kết). Thư đơn hàng là hệ quả phụ của UC10, UC12, UC14, UC22, UC26 — ghi trong đặc tả | Nối Gmail với mọi Use Case có thư |
| U-10 | Hàng đợi việc của Admin **không** là Use Case riêng | Là điểm vào giao diện của UC21–UC26 | Use Case "Xem hàng đợi" |
| U-11 | Đăng xuất, làm mới phiên nằm trong UC03; gửi lại thư nằm trong UC02 | Cùng mục tiêu; tránh Use Case CRUD vụn | Tách nhỏ |
| U-12 | Mức SHOULD/COULD vẽ viền nét đứt kèm nhãn | Phân biệt phạm vi ngay trên sơ đồ | — |
| U-13 | Tác nhân là **vai trò**, ma trận quyền xét **trạng thái xác thực** | Khách hàng và Admin chưa đăng nhập dùng UC03 (và Khách hàng dùng UC04); Khách vãng lai là người chưa có tài khoản. Ma trận quyền (`BUSINESS_RULES.md` mục 4) có cột "Chưa đăng nhập" và cột Use Case để đối chiếu | Vẽ Khách vãng lai đăng nhập (người chưa có tài khoản không đăng nhập được) |

**Kiểm tra sơ đồ:** 7 sơ đồ được kiểm tra tự động (đường nối không cắt qua hình, nhãn không đè hình, chữ vừa ellipse, không chồng hình), dựng lại PNG/PDF từ cùng nguồn sau khi chỉnh U-05, U-06, U-08 và xem trực tiếp bản PNG. Sơ đồ tổng quan còn **2 giao cắt** đường nối (Architect chấp nhận ở Phase 03): Khách vãng lai–UC08 với Khách hàng–UC07, và Khách hàng–UC05 với «extend» UC11–UC10.

---

## 5. Sơ đồ

| File | Nội dung |
|---|---|
| `BookStore3P_UseCase.drawio` | Nguồn chỉnh sửa, 7 trang |
| `UC-00_TongQuan.png` | Tổng quan 31 Use Case, 6 tác nhân |
| `UC-01_TaiKhoan.png` | Tài khoản và xác thực (UC01–UC06) |
| `UC-02_MuaSach.png` | Khám phá, giỏ hàng, đặt hàng, theo dõi, hủy (UC07, UC09–UC14, UC16) |
| `UC-03_DanhMuc_TonKho_DanhGia.png` | UC07, UC15, UC17–UC20 |
| `UC-04_DonHang_VanChuyen.png` | UC08, UC13, UC21–UC23 |
| `UC-05_ThanhToan_HoanTien_DoiSoat.png` | UC12, UC24–UC26, UC30, UC31 |
| `UC-06_Voucher_QuanTri.png` | UC10, UC11, UC27–UC29 |
| `BookStore3P_UseCase.pdf` | 7 trang A3 ngang, dạng vector |

Mỗi PNG nhúng dữ liệu draw.io của trang đó (mở trực tiếp PNG bằng draw.io để sửa). Ba sơ đồ baseline trong `docs/diagrams/` **giữ nguyên** để đối chiếu.

---

## 6. Đặc tả Use Case

Mẫu: mỗi Use Case có bảng thông tin, luồng chính (C), luồng thay thế (A), ngoại lệ (E), hậu điều kiện, quy tắc, yêu cầu, tiêu chí nghiệm thu.

### 6.1. Tài khoản và xác thực

#### UC01 — Đăng ký tài khoản

| Mục | Nội dung |
|---|---|
| Mục tiêu | Khách vãng lai có tài khoản để mua sách |
| Tác nhân | Chính: Khách vãng lai · Phụ: Gmail SMTP |
| Kích hoạt | Khách chọn "Đăng ký" và gửi biểu mẫu |
| Tiền điều kiện | Chưa đăng nhập |
| Hậu điều kiện thành công | Tài khoản Khách hàng **chưa xác minh**, token xác minh (chỉ lưu hash) và sự kiện thư trong outbox được tạo trong **một** transaction |
| Hậu điều kiện thất bại | Không tạo tài khoản, token hay sự kiện thư |
| Mức · Hiện trạng | MUST · [HT] đăng ký được, tài khoản dùng ngay, chưa có xác minh email |

**C.** (1) Khách nhập họ tên, email, SĐT, mật khẩu. (2) Hệ thống kiểm tra định dạng, email chưa tồn tại, mật khẩu ≥ 8 ký tự có chữ và số. (3) Hệ thống tạo tài khoản **chưa xác minh**, tạo token xác minh và ghi sự kiện thư vào outbox trong cùng transaction. (4) Hệ thống báo đăng ký thành công, hướng dẫn kiểm tra hộp thư. (5) Thư xác minh được gửi qua Gmail SMTP.

**A1.** Khách không nhận được thư → UC02 luồng gửi lại.

**E1.** Email đã tồn tại → `409`. **E2.** Dữ liệu sai → `422`, chỉ rõ trường. **E3.** Gmail lỗi → tài khoản vẫn tạo; thư được thử lại; khách có thể gửi lại (UC02).

**Quy tắc:** BR-AUTH-01/02, BR-NTF-05/06/15, BR-OBX-01 · **FR:** FR-AUTH-01 · **AC:** AC-AUTH-06; TC-02 [HT]

#### UC02 — Xác minh email

| Mục | Nội dung |
|---|---|
| Mục tiêu | Chứng minh email thuộc về khách để được đặt hàng và nhận thông báo |
| Tác nhân | Chính: Khách hàng · Phụ: Gmail SMTP |
| Kích hoạt | Khách mở liên kết trong thư và bấm "Xác minh"; hoặc khách đã đăng nhập bấm "Gửi lại thư xác minh" |
| Tiền điều kiện | Tài khoản tồn tại và chưa xác minh (đã xác minh → A2). Gửi lại: đã đăng nhập |
| Hậu điều kiện thành công | Thời điểm xác minh được ghi, token đã dùng; khách được phép checkout. Gửi lại: chỉ token mới có hiệu lực, thư của token cũ chưa gửi bị hủy |
| Hậu điều kiện thất bại | Trạng thái tài khoản và token không đổi |
| Mức · Hiện trạng | MUST · [HT] chưa có |

**C.** (1) Khách mở liên kết; trang web hiển thị nút "Xác minh". (2) Khách bấm nút (POST). (3) Hệ thống kiểm token: đúng hash, chưa hết hạn 24 giờ, chưa dùng, là token mới nhất. (4) Hệ thống ghi thời điểm xác minh, đánh dấu token đã dùng. (5) Hệ thống báo thành công; khách đã có thể checkout.

**A1 — Gửi lại thư.** (1) Khách đã đăng nhập chọn "Gửi lại". (2) Hệ thống kiểm giới hạn 1 lần/60 giây, 5 lần/ngày. (3) Tạo token mới, vô hiệu token cũ, ghi sự kiện thư mới và sự kiện hủy thư của token cũ. (4) Thư mới được gửi; thư cũ còn chờ bị hủy. **A2.** Tài khoản đã xác minh → báo thành công, không đổi gì.

**E1.** Token hết hạn, đã dùng hoặc bị thay thế → báo lỗi, mời gửi lại. **E2.** Vượt giới hạn gửi lại → `429`.

**Quy tắc:** BR-AUTH-02/03/04, BR-NTF-06/15 · **FR:** FR-AUTH-02, FR-AUTH-03 · **AC:** AC-AUTH-01, AC-NTF-04, AC-NTF-05, AC-NTF-07, AC-NTF-08

#### UC03 — Đăng nhập

| Mục | Nội dung |
|---|---|
| Mục tiêu | Truy cập chức năng theo vai trò |
| Tác nhân | Chính: Khách hàng, Quản trị viên |
| Kích hoạt | Người dùng gửi email và mật khẩu; giao diện gửi refresh token khi access token hết hạn; hoặc người dùng chọn "Đăng xuất" |
| Tiền điều kiện | Có tài khoản Khách hàng hoặc Admin. Đăng nhập: chưa có phiên. Làm mới: có refresh token còn hạn. Đăng xuất: có phiên |
| Hậu điều kiện thành công | Đăng nhập: access token 15 phút và phiên làm mới 7 ngày (lưu hash). Làm mới: phiên cũ bị thu hồi, phiên mới thay thế. Đăng xuất: phiên hiện tại bị thu hồi |
| Hậu điều kiện thất bại | Không cấp token; phiên hiện có không đổi; lần đăng nhập sai được tính vào giới hạn (SHOULD) |
| Mức · Hiện trạng | MUST · [HT] đăng nhập JWT 120 phút; chưa có phiên làm mới, chưa giới hạn số lần sai |

**C.** (1) Nhập email, mật khẩu. (2) Hệ thống kiểm tra; cấp access token 15 phút và refresh token 7 ngày. (3) Chuyển tới trang chủ (khách) hoặc trang quản trị (Admin).

**A1 — Làm mới phiên.** Access token hết hạn → giao diện dùng refresh token để lấy cặp token mới; token cũ bị vô hiệu (xoay vòng). **A2 — Đăng xuất.** Thu hồi phiên làm mới hiện tại; access token đã cấp hết hạn trong ≤ 15 phút.

**E1.** Sai thông tin → `401` thông báo chung. **E2.** Tài khoản bị khóa → `403`. **E3.** Vượt 5 lần sai/15 phút → `429` (SHOULD). **E4.** Refresh token đã thu hồi/đã dùng → yêu cầu đăng nhập lại.

**Quy tắc:** BR-AUTH-05/06/07/13/14 · **FR:** FR-AUTH-04 · **AC:** AC-AUTH-07, AC-AUTH-03, AC-AUTH-09; TC-02 [HT]

#### UC04 — Đặt lại mật khẩu

| Mục | Nội dung |
|---|---|
| Mục tiêu | Lấy lại quyền truy cập khi quên mật khẩu |
| Tác nhân | Chính: Khách hàng · Phụ: Gmail SMTP |
| Kích hoạt | Khách chọn "Quên mật khẩu" và nhập email |
| Tiền điều kiện | Chưa đăng nhập; tài khoản là Khách hàng (Admin không dùng luồng này) |
| Hậu điều kiện thành công | Mật khẩu mới (hash) được lưu, thời điểm đổi được ghi, token đã dùng, **mọi** phiên làm mới bị thu hồi |
| Hậu điều kiện thất bại | Mật khẩu không đổi; phản hồi không tiết lộ email có tồn tại hay không |
| Mức · Hiện trạng | MUST · [HT] chưa có |

**C.** (1) Nhập email. (2) Hệ thống luôn hiển thị cùng thông báo. (3) Nếu email tồn tại: tạo token 30 phút (vô hiệu token cũ), ghi sự kiện thư. (4) Khách mở liên kết, nhập mật khẩu mới, bấm xác nhận. (5) Hệ thống kiểm token, đổi mật khẩu, ghi thời điểm đổi, **thu hồi mọi phiên làm mới**. (6) Khách đăng nhập lại (UC03).

**E1.** Token hết hạn/đã dùng/không mới nhất → báo lỗi, mời yêu cầu lại. **E2.** Quá 3 yêu cầu/giờ → vẫn cùng thông báo, không gửi thêm. **E3.** Mật khẩu mới không đạt → `422`.

**Quy tắc:** BR-AUTH-07/08/09, BR-NTF-15 · **FR:** FR-AUTH-05 · **AC:** AC-AUTH-02, AC-AUTH-03, AC-NTF-05, AC-NTF-08

#### UC05 — Đổi mật khẩu

| Mục | Nội dung |
|---|---|
| Mục tiêu | Thay mật khẩu khi đang đăng nhập |
| Tác nhân | Chính: Khách hàng, Quản trị viên |
| Kích hoạt | Người dùng chọn "Đổi mật khẩu" |
| Tiền điều kiện | Đã đăng nhập (Khách hàng hoặc Admin) |
| Hậu điều kiện thành công | Mật khẩu mới; mọi phiên làm mới cũ bị thu hồi; thiết bị đang dùng nhận phiên mới |
| Hậu điều kiện thất bại | Mật khẩu và phiên không đổi |
| Mức · Hiện trạng | SHOULD · [HT] chưa có |

**C.** (1) Nhập mật khẩu hiện tại và mật khẩu mới. (2) Hệ thống kiểm, đổi mật khẩu. (3) Thu hồi **mọi** phiên làm mới rồi cấp phiên mới cho thiết bị đang dùng.

**E1.** Mật khẩu hiện tại sai → `401`. **E2.** Mật khẩu mới không đạt → `422`.

**Quy tắc:** BR-AUTH-10 · **FR:** FR-AUTH-06 · **AC:** AC-AUTH-04

#### UC06 — Quản lý hồ sơ và sổ địa chỉ

| Mục | Nội dung |
|---|---|
| Mục tiêu | Giữ thông tin cá nhân và địa chỉ giao hàng chính xác |
| Tác nhân | Chính: Khách hàng |
| Kích hoạt | Khách mở "Tài khoản" và sửa hồ sơ hoặc sổ địa chỉ |
| Tiền điều kiện | Đã đăng nhập với vai trò Khách hàng |
| Hậu điều kiện thành công | Hồ sơ/địa chỉ được lưu; khách có 0 hoặc đúng 1 địa chỉ mặc định; đơn cũ không bị ảnh hưởng (ảnh chụp) |
| Hậu điều kiện thất bại | Hồ sơ và sổ địa chỉ không đổi; lỗi chỉ rõ trường |
| Mức · Hiện trạng | MUST · [HT] có hồ sơ và sổ địa chỉ 3 cấp; mặc định chưa được database ép |

**C.** (1) Xem/sửa họ tên, SĐT. (2) Thêm địa chỉ 2 cấp (tỉnh/thành từ danh sách 34, phường/xã, số nhà), người nhận, SĐT. (3) Địa chỉ đầu tiên tự thành mặc định. (4) Đặt địa chỉ khác làm mặc định → bỏ mặc định cũ trong cùng transaction.

**A1.** Xóa địa chỉ mặc định khi còn địa chỉ khác → địa chỉ mới nhất còn lại thành mặc định. **A2.** Xóa địa chỉ cuối cùng → khách không có địa chỉ (hợp lệ).

**E1.** Quá 10 địa chỉ → `409`. **E2.** Sửa/xóa địa chỉ của người khác → `403`. **E3.** Đổi email → ngoài phạm vi.

**Quy tắc:** BR-AUTH-01/11/12 · **FR:** FR-AUTH-07, FR-AUTH-08 · **AC:** AC-AUTH-05, AC-AUTH-08; TC-03 [HT]

### 6.2. Khám phá sách, giỏ hàng và đặt hàng

#### UC07 — Tìm kiếm và xem sách

| Mục | Nội dung |
|---|---|
| Mục tiêu | Tìm đúng cuốn sách cần mua và hiểu thông tin, giá, tồn, đánh giá |
| Tác nhân | Chính: Khách vãng lai, Khách hàng |
| Kích hoạt | Người dùng nhập từ khóa, chọn danh mục/bộ lọc, hoặc mở trang chi tiết sách |
| Tiền điều kiện | Không có (chức năng công khai) |
| Hậu điều kiện thành công | Danh sách hoặc chi tiết chỉ gồm dữ liệu công khai được hiển thị; không đổi dữ liệu |
| Hậu điều kiện thất bại | Danh sách rỗng hoặc `404`; không đổi dữ liệu |
| Mức · Hiện trạng | MUST (tìm cơ bản), SHOULD (tìm mở rộng, sách mới/bán chạy) · [HT] tìm theo tên/tác giả/ISBN, lọc, sắp xếp, nổi bật |

**C.** (1) Nhập từ khóa hoặc chọn danh mục. (2) Hệ thống trả sách đang bán khớp tên, từng tác giả, ISBN (có/không gạch nối); phân trang ≤ 50. (3) Khách lọc (thể loại, NXB, khoảng giá, còn hàng) và sắp xếp. (4) Mở chi tiết: ISBN, tác giả, người dịch, NXB, năm, số trang, giá bìa/giá bán, tình trạng còn hàng, điểm trung bình, số lượt và danh sách đánh giá hiển thị.

**A1 (SHOULD).** Tìm theo NXB, người dịch, không dấu. **A2 (SHOULD).** Trang chủ: sách mới (30 ngày), nổi bật, bán chạy (đơn đã giao trong 30 ngày). **A3.** Sách ngừng kinh doanh mở qua đường dẫn cũ → hiển thị nhãn "Ngừng kinh doanh", không cho thêm giỏ.

**E1.** Không có kết quả → danh sách rỗng, gợi ý bỏ bộ lọc. **E2.** Mã sách không tồn tại → `404`.

**Quy tắc:** BR-CAT-05/11, BR-SRC-01…07, BR-REV-04/08/09 · **FR:** FR-CAT-01…05, FR-CAT-08, FR-REV-03 · **AC:** AC-SRC-01/02/03/04, AC-CAT-04, AC-REV-03, AC-REV-07; TC-04 [HT]

#### UC08 — Tra cứu vận đơn

| Mục | Nội dung |
|---|---|
| Mục tiêu | Biết đơn đang ở đâu mà không cần đăng nhập |
| Tác nhân | Chính: Khách vãng lai, Khách hàng |
| Kích hoạt | Người dùng nhập mã vận đơn ở trang tra cứu |
| Tiền điều kiện | Không có (chức năng công khai) |
| Hậu điều kiện thành công | Hiển thị trạng thái, hành trình, tỉnh/thành đích, ngày giao dự kiến; không có dữ liệu cá nhân |
| Hậu điều kiện thất bại | `404` hoặc `429`; không lộ dữ liệu nào của đơn |
| Mức · Hiện trạng | MUST · [HT] có, nhưng trả tên, SĐT, địa chỉ, mã khách, mã đơn (`REPRO-10`) |

**C.** (1) Nhập mã vận đơn. (2) Hệ thống trả mã vận đơn, trạng thái, dòng thời gian, tỉnh/thành đích, ngày giao dự kiến.

**E1.** Mã không tồn tại → `404`. **E2 (SHOULD).** Tra quá nhiều lần → `429`.

**Quy tắc:** BR-SHP-12, INV-A-04 · **FR:** FR-SHP-07 · **AC:** AC-SHP-04

#### UC09 — Quản lý giỏ hàng

| Mục | Nội dung |
|---|---|
| Mục tiêu | Gom sách định mua |
| Tác nhân | Chính: Khách hàng |
| Kích hoạt | Khách bấm "Thêm vào giỏ", sửa số lượng hoặc xóa dòng |
| Tiền điều kiện | Đã đăng nhập với vai trò Khách hàng |
| Hậu điều kiện thành công | Giỏ duy nhất của khách được cập nhật; tồn kho **không** đổi |
| Hậu điều kiện thất bại | Giỏ không đổi; khách thấy lý do |
| Mức · Hiện trạng | MUST · [HT] có; dòng ngừng bán bị ẩn (`REPRO-02`) |

**C.** (1) Thêm sách với số lượng. (2) Hệ thống kiểm sách đang bán, 1 ≤ số lượng ≤ min(tồn, 99). (3) Khách xem giỏ: giá hiện hành, tạm tính, trạng thái từng dòng. (4) Sửa số lượng, xóa dòng.

**A1.** Sách đã có trong giỏ → cộng số lượng, kiểm lại giới hạn.

**E1.** Vượt tồn → `409` kèm số còn. **E2.** Sách ngừng bán/hết hàng sau khi thêm → dòng vẫn hiển thị với trạng thái `INACTIVE`/`OUT_OF_STOCK`/`INSUFFICIENT`, không cộng tiền, chặn checkout.

**Quy tắc:** BR-CART-01…05 · **FR:** FR-CART-01, FR-CART-02 · **AC:** AC-CART-01, AC-CART-02; TC-06 [HT]

#### UC10 — Đặt hàng

| Mục | Nội dung |
|---|---|
| Mục tiêu | Tạo đơn với đúng số tiền khách đã đồng ý |
| Tác nhân | Chính: Khách hàng |
| Điểm mở rộng | **Nhập mã giảm giá** (bước 1, UC11) · **Đơn VNPay đã tạo** (sau bước 8, khi đơn `PENDING_PAYMENT` đã commit; UC12) |
| Kích hoạt | Bấm "Đặt hàng" ở trang thanh toán |
| Tiền điều kiện | Đăng nhập; tài khoản đang hoạt động; email đã xác minh; có ≥ 1 địa chỉ đã lưu; giỏ có ≥ 1 dòng, mọi dòng `OK`; không có checkout khác đang chạy |
| Hậu điều kiện thành công | Đơn `CONFIRMED` (COD) hoặc `PENDING_PAYMENT` có hạn T0 + 30 (VNPay); phiếu giữ kho `HELD`; lượt voucher `USED`/`RESERVED`; ảnh chụp sách, địa chỉ, voucher, phí; khóa idempotency `COMPLETED`; các dòng giỏ đã đặt bị xóa; sự kiện outbox đã ghi |
| Hậu điều kiện thất bại | Khách không thấy đơn nào (đơn nội bộ `FAILED` nếu đã lưu `CREATING`); lệnh trả giữ kho theo mã đơn đã nằm trong outbox **cùng transaction** ghi `FAILED`, nên phiếu giữ kho sẽ `RELEASED` (có thể là dấu đã hủy) kể cả khi Catalog đang ngừng; giỏ được gỡ khóa, giỏ và voucher giữ nguyên; khóa idempotency `FAILED` |
| Mức · Hiện trạng | MUST · [HT] COD và VNPay chạy luồng thuận; lỗi `REPRO-01/03/04/11` |

**C.** (1) Khách chọn một **địa chỉ đã lưu** (giao diện chỉ gửi `address_id`, không gửi địa chỉ tự do), xem dòng sách, giá, phí vận chuyển, tổng tiền. *[Điểm mở rộng: Nhập mã giảm giá]* (2) Khách chọn phương thức. Tổng < 5.000 đ hoặc VNPay chưa cấu hình → chỉ hiện COD kèm thông báo. (3) Khách bấm "Đặt hàng"; giao diện gửi khóa idempotency, `address_id` kèm phiên bản địa chỉ đã thấy, và những gì khách đã thấy. (4) Hệ thống hỏi Auth hồ sơ checkout (API nội bộ): tài khoản đang hoạt động, email đã xác minh, địa chỉ thuộc khách và đúng phiên bản → nhận ảnh chụp địa chỉ. Hệ thống khóa giỏ của khách, lưu đơn `CREATING` với **mã đơn mới**. (5) Giữ kho toàn bộ dòng (đơn giá lấy từ phiếu giữ kho). (6) Kiểm voucher, tính giảm giá; lấy phí vận chuyển (miễn phí khi tiền hàng sau giảm ≥ 300.000 đ). (7) So sánh với những gì khách đã thấy — khớp. (8) Một transaction (chỉ khi đơn còn `CREATING`): lưu dòng đơn và ảnh chụp (gồm địa chỉ nhận từ Auth), tổng tiền, lượt voucher, trạng thái `CONFIRMED` (COD) hoặc `PENDING_PAYMENT` + hạn T0+30 (VNPay), xóa đúng các dòng giỏ đã đặt, sự kiện outbox (COD: tạo bản ghi COD, tạo vận đơn; cả hai: thư "Đã nhận đơn"). (9) COD → hiển thị đơn đã xác nhận. VNPay → *[Điểm mở rộng: Đơn VNPay đã tạo]* UC12 bắt đầu với đơn `PENDING_PAYMENT` đã tồn tại. Không lần thanh toán nào được tạo trước thời điểm này.

**A1 — Gửi lại cùng khóa, cùng nội dung** → trả lại kết quả cũ, không tạo đơn mới. **A2 — Lần trước `FAILED`, gửi lại cùng khóa** → chạy Saga mới với mã đơn mới; chỉ một yêu cầu đồng thời được chạy. **A3 — Payment lỗi khi tạo liên kết VNPay** → đơn vẫn `PENDING_PAYMENT`; khách bấm "Thanh toán" (UC12) sau.

**E1.** Email chưa xác minh → `403 EMAIL_NOT_VERIFIED`; tài khoản bị khóa → `403 ACCOUNT_LOCKED`. **E1a.** `address_id` không tồn tại, đã bị xóa hoặc thuộc khách khác → `422 ADDRESS_NOT_FOUND`. **E1b.** Địa chỉ bị sửa sau bước xem trước (phiên bản khác) → `409 CHECKOUT_CHANGED` kèm địa chỉ mới. **E1c.** Auth không phản hồi → `503`. E1–E1c xảy ra trước khi lưu đơn: không giữ kho, không có gì cần bù trừ. **E2.** Checkout khác đang chạy → `409 CHECKOUT_IN_PROGRESS`. **E3.** Giỏ có dòng không mua được → `409`, liệt kê dòng. **E4.** Thiếu tồn → `409 INSUFFICIENT_STOCK`, không giữ dòng nào. **E5.** Giá, số lượng, giảm giá hoặc phí khác (tăng **hoặc giảm**) → bù trừ (dưới đây), `409 CHECKOUT_CHANGED` kèm giá trị mới; khách xác nhận và gửi lại với khóa mới. **E6.** Voucher hết hiệu lực giữa chừng → bù trừ, `409 VOUCHER_INVALID`. **E7.** Catalog/Shipping lỗi hoặc hết thời gian chờ → bù trừ, `503`. **Bù trừ (E4–E7)** là **một transaction** order_db: đơn `FAILED` (có điều kiện `CREATING`), khóa idempotency `FAILED`, gỡ khóa giỏ, lệnh outbox trả giữ kho theo mã đơn; lệnh được gửi lại cho đến khi Catalog nhận. **E8.** Order chết giữa Saga → worker chuyển đơn `FAILED` có điều kiện trong cùng một transaction như trên; Saga chạy tiếp (nếu còn) thấy đơn không còn `CREATING` → `503`, không ghi gì; lệnh giữ đến muộn bị từ chối. **E9.** Cùng khóa khác nội dung → `409 IDEMPOTENCY_CONFLICT`.

**Quy tắc:** BR-CHK-01…10, BR-PRC-01…03, BR-ORD-01…03, BR-INV-06…08/17, BR-VOU-03…09, BR-SHP-01, BR-OBX-01…08, REC-01 · **FR:** FR-ORD-01…04, FR-INV-03, FR-VOU-03, FR-SHP-01, FR-SHP-02 · **AC:** AC-CHK-01…06, AC-INV-01/07/08/09, AC-VOU-01, AC-SHP-05, AC-OBX-01/03; TC-06, TC-13, TC-14 [HT]

#### UC11 — Áp dụng mã giảm giá («extend» UC10)

| Mục | Nội dung |
|---|---|
| Mục tiêu | Được giảm giá hợp lệ cho đơn |
| Tác nhân | Khách hàng (qua UC10) |
| Điều kiện mở rộng | Tại "Nhập mã giảm giá", khi khách nhập mã |
| Kích hoạt | Khách nhập mã tại điểm mở rộng "Nhập mã giảm giá" của UC10 |
| Tiền điều kiện | Đang ở trang thanh toán của UC10 |
| Hậu điều kiện thành công | Mức giảm dự kiến và tổng mới được hiển thị; **không** giữ lượt dùng (lượt được giữ ở bước 8 của UC10) |
| Hậu điều kiện thất bại | Đơn không có giảm giá; lý do cụ thể được hiển thị |
| Mức · Hiện trạng | MUST · [HT] chưa có |

**C.** (1) Khách nhập mã. (2) Hệ thống kiểm voucher `ACTIVE`, trong thời hạn, tạm tính ≥ đơn tối thiểu, còn lượt tổng, còn lượt của khách. (3) Tính giảm giá trên tiền hàng (`PERCENT` làm tròn xuống, có trần; `FIXED`), tính lại phí vận chuyển theo tiền hàng sau giảm. (4) Hiển thị mức giảm và tổng mới. Quay lại UC10. **Xem trước không giữ lượt**; lượt được giữ ở bước 8 của UC10.

**A1.** Khách gỡ mã → tổng trở về không giảm. **A2.** Khách nhập mã khác → thay mã cũ (tối đa 1 mã/đơn).

**E1.** Mã không tồn tại/hết hạn/hết lượt/chưa đạt tối thiểu → báo lý do cụ thể, đơn không giảm. **E2.** Nhập sai quá nhiều → `429` (SHOULD). **E3.** Voucher hợp lệ nhưng mức giảm sau làm tròn = 0 → báo không áp dụng; không giữ lượt.

**Quy tắc:** BR-VOU-03…08, 14, 17 · **FR:** FR-VOU-02 · **AC:** AC-VOU-04, AC-VOU-08, AC-SHP-05

#### UC12 — Thanh toán đơn hàng qua VNPay

| Mục | Nội dung |
|---|---|
| Mục tiêu | Trả tiền cho đơn đang chờ bằng VNPay |
| Tác nhân | Chính: Khách hàng · Phụ: VNPay Sandbox |
| Kích hoạt | (a) Mở rộng UC10 tại điểm "Đơn VNPay đã tạo" — chỉ sau khi đơn `PENDING_PAYMENT` đã commit; (b) Khách bấm "Thanh toán" trên đơn `PENDING_PAYMENT` (thanh toán lại, độc lập với UC10) |
| Tiền điều kiện | Đơn VNPay của khách **đã tồn tại** ở `PENDING_PAYMENT`; còn ≥ 2 phút trước hạn đơn (T0 + 30); tổng ≥ 5.000 đ; không có lần thử `PENDING`/`UNCERTAIN` khác (nếu có lần `PENDING` còn hạn → A1) |
| Hậu điều kiện thành công | Lần thử là **lần được tính** `PAID`; đơn `CONFIRMED`, `payment_status` `PAID`; voucher `USED`; lệnh tạo vận đơn và thư trong outbox |
| Hậu điều kiện thất bại | Đơn vẫn `PENDING_PAYMENT` đến khi hết hạn (UC30); lần thử `FAILED`/`EXPIRED`/`UNCERTAIN`. Mọi khoản đã thu đều được ghi nhận; khoản dư được hoàn đúng một lần |
| Mức · Hiện trạng | MUST · [HT] tạo URL và nhận callback (mô phỏng); Return URL đang đổi trạng thái; sai domain sandbox; chưa có thanh toán lại |

**C.** (1) Hệ thống tạo lần thử: `txn_ref` mới, số tiền = tổng đơn, hạn = min(+15 phút, T0+30). (2) Chuyển khách sang VNPay. (3) Khách thanh toán. (4) VNPay gửi IPN (server-to-server): hệ thống kiểm chữ ký, mã giao dịch, số tiền; ghi lần thử `PAID` cùng sự kiện outbox trong một transaction; trả `00`. (5) Order nhận tin: lần thử này là **lần được tính** → đơn `CONFIRMED`, voucher `USED`, tạo vận đơn, thư "Thanh toán thành công". (6) Trình duyệt về Return URL: hệ thống chỉ kiểm chữ ký và **đọc** trạng thái để hiển thị.

**A1 — Lần thử còn `PENDING` trong hạn** → trả lại đúng liên kết cũ. **A2 — Trang kết quả còn "đang xác nhận"** → hỏi lại định kỳ; có thể kích hoạt truy vấn (UC31) tối đa 1 lần/30 giây. **A3 — Thanh toán thất bại/khách hủy trên VNPay** → lần thử `FAILED`, đơn vẫn chờ; khách thử lại (kích hoạt b) nếu còn hạn. **A4 — IPN `PAID` lặp lại của lần được tính** → trả `02`, không làm gì.

**E1.** Chữ ký sai → `97`, không đổi. **E2.** Sai số tiền → `04`. **E3.** Có lần thử `UNCERTAIN` → `409 PAYMENT_UNDER_RECONCILIATION`. **E4.** Còn < 2 phút → `409 PAYMENT_WINDOW_CLOSED`. **E5.** Tiền đến khi đơn đã hủy/hết hạn, hoặc lần thử khác đã được tính → **khoản dư**: ghi nhận `PAID`, không mở lại đơn, yêu cầu hoàn đúng một lần (UC26). **E6.** Order ngừng → IPN vẫn `00`; outbox cập nhật đơn khi Order hồi phục. **E7.** Lần thử đã `FAILED`/`EXPIRED` nhận IPN thành công hợp lệ → `PAID`, ghi `LATE_SUCCESS`, vào hàng đợi Admin, xử lý như (5) hoặc E5.

**Quy tắc:** BR-PAY-01…15, BR-RCN-01/05, BR-CHK-07/09, BR-REF-02 · **FR:** FR-PAY-01…04, FR-ORD-03 · **AC:** AC-PAY-01…09, AC-CHK-04, AC-OPS-01; TC-07…TC-10 [HT]

#### UC13 — Theo dõi đơn hàng

| Mục | Nội dung |
|---|---|
| Mục tiêu | Biết tình trạng đơn, tiền và giao hàng |
| Tác nhân | Chính: Khách hàng |
| Kích hoạt | Khách mở "Đơn hàng của tôi" hoặc một đơn |
| Tiền điều kiện | Đã đăng nhập; là chủ đơn |
| Hậu điều kiện thành công | Thông tin đơn được hiển thị; không đổi dữ liệu |
| Hậu điều kiện thất bại | `404 ORDER_NOT_FOUND` cho đơn của người khác hoặc ID không tồn tại |
| Mức · Hiện trạng | MUST · [HT] danh sách, chi tiết, vận đơn; chưa có lịch sử trạng thái; nút thanh toán ở danh sách không hiện |

**C.** (1) Xem danh sách đơn của mình (không gồm đơn `FAILED`), lọc theo trạng thái. (2) Mở chi tiết: ảnh chụp sách, địa chỉ, voucher, phí, tổng; **dòng thời gian trạng thái**; thanh toán (lần được tính, khoản dư nếu có); hoàn tiền (nhãn "mô phỏng"); vận đơn và hành trình.

**A1.** Đơn `PENDING_PAYMENT` → nút "Thanh toán" (UC12). **A2.** Đơn hủy được → nút "Hủy" (UC14). **A3 (COULD).** Đơn đã kết thúc → "Mua lại" (UC16).

**E1.** Đơn của người khác → `404 ORDER_NOT_FOUND`. **E2.** Không tồn tại → cùng phản hồi `404 ORDER_NOT_FOUND`.

**Quy tắc:** BR-ORD-03/06, BR-CHK-08, BR-PAY-11, INV-A-01 · **FR:** FR-ORD-05, FR-ORD-08, FR-SHP-07 · **AC:** AC-ORD-01, AC-ORD-02, AC-PAY-12; TC-12 [HT]

#### UC14 — Hủy đơn hàng

| Mục | Nội dung |
|---|---|
| Mục tiêu | Khách hủy đơn khi chưa đóng gói |
| Tác nhân | Chính: Khách hàng |
| Kích hoạt | Khách bấm "Hủy đơn" và chọn lý do |
| Tiền điều kiện | Đơn của khách ở `PENDING_PAYMENT` hoặc `CONFIRMED` |
| Hậu điều kiện thành công | Đơn `CANCELLED`, lịch sử ghi; outbox: trả giữ kho, hủy vận đơn, hủy COD hoặc yêu cầu hoàn toàn bộ, thư; voucher `RELEASED` (các bước outbox: sau phục hồi) |
| Hậu điều kiện thất bại | Đơn và mọi dữ liệu liên quan không đổi |
| Mức · Hiện trạng | MUST · [HT] hủy được đơn COD `CONFIRMED` và `PENDING_PAYMENT`; không hủy được VNPay đã trả; lỗi không được thử lại |

**C.** (1) Chọn "Hủy", chọn lý do. (2) Hệ thống khóa dòng đơn, kiểm trạng thái. (3) Đơn → `CANCELLED`, ghi lịch sử. (4) Outbox theo thứ tự: trả giữ kho → hủy vận đơn → hủy COD **hoặc** yêu cầu hoàn toàn bộ (đơn VNPay đã trả) → thư "Đơn đã hủy". (5) Lượt voucher trả về đúng một lần.

**A1.** Đơn `PENDING_PAYMENT` có lần thử đang chờ → vẫn hủy; nếu tiền đến sau → khoản dư, hoàn (UC12 E5).

**E1.** Đơn `PROCESSING` trở đi → `409`. **E2.** Đã hủy → `409 ALREADY_CANCELLED`. **E3.** Hủy cùng lúc với bàn giao → chỉ một thao tác thắng. **E4.** Service phụ thuộc ngừng → đơn vẫn hủy; lệnh trong outbox thực hiện khi service hồi phục. **E5.** Đơn của khách khác hoặc ID không tồn tại → `404 ORDER_NOT_FOUND` theo G-05.

**Quy tắc:** BR-CAN-01…04, BR-VOU-11, BR-REF-02, BR-OBX-02 · **FR:** FR-ORD-06, FR-INV-03, FR-VOU-03 · **AC:** AC-CAN-01/02/03, AC-VOU-02/05/07, AC-OBX-02; TC-11 [HT]

#### UC16 — Mua lại đơn hàng

| Mục | Nội dung |
|---|---|
| Mục tiêu | Đặt lại nhanh các sách đã mua |
| Tác nhân | Chính: Khách hàng |
| Kích hoạt | Khách bấm "Mua lại" trên đơn |
| Tiền điều kiện | Đơn của khách đã kết thúc |
| Hậu điều kiện thành công | Giỏ có các sách còn bán theo giá hiện hành; không tạo đơn mới |
| Hậu điều kiện thất bại | Giỏ không đổi |
| Mức · Hiện trạng | COULD · [HT] chưa có |

**C.** (1) Chọn "Mua lại". (2) Hệ thống thêm sách còn bán vào giỏ theo **giá hiện hành**, số lượng tối đa theo tồn. (3) Báo sách bị bỏ qua.

**E1.** Không sách nào còn bán → báo, giỏ không đổi.

**Quy tắc:** BR-ORD-07 · **FR:** FR-ORD-10 · **AC:** AC-ORD-04

### 6.3. Danh mục, tồn kho và đánh giá

#### UC15 — Đánh giá sách đã mua

| Mục | Nội dung |
|---|---|
| Mục tiêu | Chia sẻ nhận xét về sách đã nhận |
| Tác nhân | Chính: Khách hàng |
| Kích hoạt | Khách chọn "Viết đánh giá", "Sửa" hoặc "Xóa" trên trang sách |
| Tiền điều kiện | Đăng nhập; email đã xác minh; có đơn `DELIVERED` chứa sách |
| Hậu điều kiện thành công | Đánh giá `VISIBLE` lưu kèm mã đơn bằng chứng; điểm trung bình và số lượt cập nhật trong cùng transaction |
| Hậu điều kiện thất bại | Không lưu gì; điểm trung bình không đổi |
| Mức · Hiện trạng | MUST · [HT] chưa có |

**C.** (1) Mở sách, chọn "Viết đánh giá". (2) Catalog hỏi Order (đồng bộ) khách có đơn đã giao chứa sách không. (3) Khách chọn 1–5 sao, nhận xét ≤ 1.000 ký tự. (4) Lưu đánh giá `VISIBLE` kèm mã đơn bằng chứng, tên rút gọn; cập nhật điểm trung bình và số lượt trong cùng transaction.

**A1 — Sửa.** Đổi sao/nhận xét; nhãn "đã chỉnh sửa"; đánh giá đang ẩn vẫn ẩn. **A2 — Xóa.** Chỉ đánh giá đang hiển thị; xóa mềm; được viết lại sau đó.

**E1.** Chưa nhận sách → `403 REVIEW_NOT_ELIGIBLE`. **E2.** Đã có đánh giá → `409`. **E3.** Đánh giá đang bị ẩn → không xóa được, không viết mới được. **E4.** Order ngừng → `503`, không lưu. **E5.** Gửi đồng thời hai đánh giá → một thành công.

**Quy tắc:** BR-REV-01…13 · **FR:** FR-REV-01, FR-REV-02 · **AC:** AC-REV-01/02/04/05/06/07

#### UC17 — Quản lý danh mục sách

| Mục | Nội dung |
|---|---|
| Mục tiêu | Danh mục chính xác, đủ thông tin để khách chọn sách |
| Tác nhân | Chính: Quản trị viên |
| Kích hoạt | Admin mở "Quản lý sách" (thêm, sửa, ngừng bán) hoặc quản lý thể loại, NXB, tác giả |
| Tiền điều kiện | Đã đăng nhập Admin |
| Hậu điều kiện thành công | Sách lưu với ISBN-13 chuẩn hóa duy nhất, slug duy nhất, tác giả theo thứ tự; đơn cũ không đổi |
| Hậu điều kiện thất bại | Không lưu; lỗi chỉ rõ trường |
| Mức · Hiện trạng | MUST · [HT] thêm/sửa/ngừng bán sách, thêm thể loại/NXB; chặn sách trùng tên; ISBN không kiểm checksum |

**C.** (1) Thêm sách: ISBN (chuẩn hóa, kiểm checksum, ISBN-10 quy đổi), tên, tác giả theo thứ tự, người dịch, thể loại, NXB, năm, số trang, trọng lượng, giá bìa, giá bán, ảnh, mô tả. (2) Hệ thống tạo đường dẫn = tên không dấu + ISBN (cho phép nhiều ấn bản cùng tên). (3) Sửa thông tin, giá (đơn cũ không đổi). (4) Ngừng/mở bán. (5) Quản lý thể loại, NXB (thêm, đổi tên, xóa khi không còn sách). (6) Đánh dấu nổi bật.

**E1.** ISBN sai/trùng → `422`/`409`. **E2.** Giá bán > giá bìa → `422`. **E3.** Xóa thể loại/NXB còn sách → `409`. **E4.** Sửa tồn qua màn hình sách → không cho phép (dùng UC18/UC19).

**Quy tắc:** BR-CAT-01…15 · **FR:** FR-CAT-06, FR-CAT-07, FR-CAT-08 · **AC:** AC-CAT-01/02/03, AC-SRC-03; TC-05 [HT]

#### UC18 — Nhập kho

| Mục | Nội dung |
|---|---|
| Mục tiêu | Ghi nhận hàng mới về kho có chứng từ |
| Tác nhân | Chính: Quản trị viên |
| Kích hoạt | Admin chọn "Nhập kho" cho một sách |
| Tiền điều kiện | Đã đăng nhập Admin; sách tồn tại |
| Hậu điều kiện thành công | Tồn có thể bán tăng; sổ biến động có dòng `RECEIPT` với số chứng từ, người thao tác |
| Hậu điều kiện thất bại | Tồn và sổ biến động không đổi |
| Mức · Hiện trạng | MUST · [HT] chỉ có điều chỉnh tồn chung, lý do tùy chọn |

**C.** (1) Chọn sách, nhập số lượng > 0 và số chứng từ. (2) Hệ thống khóa dòng sách, tăng tồn có thể bán, ghi biến động `RECEIPT` (trước/sau, chứng từ, người thao tác).

**E1.** Thiếu số chứng từ → `422`. **E2.** Số lượng ≤ 0 → `422`.

**Quy tắc:** BR-INV-01…03, 13 · **FR:** FR-INV-01, FR-INV-05 · **AC:** AC-INV-10

#### UC19 — Điều chỉnh và kiểm kê tồn kho

| Mục | Nội dung |
|---|---|
| Mục tiêu | Tồn trên hệ thống khớp thực tế |
| Tác nhân | Chính: Quản trị viên |
| Kích hoạt | Admin chọn "Điều chỉnh tồn", "Kiểm kê" hoặc mở danh sách cảnh báo |
| Tiền điều kiện | Đã đăng nhập Admin |
| Hậu điều kiện thành công | Tồn có thể bán mới ≥ 0; sổ biến động có dòng `ADJUSTMENT` kèm mã lý do và ghi chú |
| Hậu điều kiện thất bại | Tồn và sổ biến động không đổi |
| Mức · Hiện trạng | MUST (cảnh báo tồn thấp: SHOULD) · [HT] điều chỉnh có khóa dòng, chưa bắt buộc lý do, chưa có kiểm kê |

**C — Điều chỉnh.** Nhập ± số lượng, mã lý do (kiểm kê, hư hỏng, thất lạc, sửa sai), ghi chú → biến động `ADJUSTMENT`.

**A1 — Kiểm kê.** Nhập số đếm thực tế; hệ thống tính chênh lệch = số đếm − (có thể bán + đang giữ) và ghi điều chỉnh. **A2 (SHOULD).** Xem danh sách sách dưới ngưỡng tồn thấp, chỉnh ngưỡng theo sách.

**E1.** Tồn có thể bán sau điều chỉnh < 0 → `422`. **E2.** Số đếm < số đang giữ → từ chối.

**Quy tắc:** BR-INV-01/02/04/05/13/15 · **FR:** FR-INV-02, FR-INV-05, FR-INV-06 · **AC:** AC-INV-05, AC-INV-11

#### UC20 — Kiểm duyệt đánh giá

| Mục | Nội dung |
|---|---|
| Mục tiêu | Loại nội dung vi phạm khỏi trang sách |
| Tác nhân | Chính: Quản trị viên |
| Kích hoạt | Admin mở danh sách đánh giá và chọn "Ẩn" hoặc "Hiện lại" |
| Tiền điều kiện | Đã đăng nhập Admin |
| Hậu điều kiện thành công | Trạng thái đánh giá đổi; lịch sử kiểm duyệt ghi người, lý do, thời điểm; điểm trung bình tính lại |
| Hậu điều kiện thất bại | Đánh giá và điểm không đổi |
| Mức · Hiện trạng | MUST · [HT] chưa có |

**C.** (1) Xem danh sách đánh giá, lọc theo sách/số sao. (2) Ẩn đánh giá với lý do bắt buộc. (3) Điểm trung bình và số lượt tính lại không gồm đánh giá ẩn.

**A1.** Hiện lại đánh giá đã ẩn.

**E1.** Thiếu lý do → `422`. Admin không sửa nội dung đánh giá.

**Quy tắc:** BR-REV-07/08, BR-ADM-01/02 · **FR:** FR-REV-04 · **AC:** AC-REV-03

### 6.4. Xử lý đơn hàng và vận chuyển

#### UC21 — Xử lý đơn hàng

| Mục | Nội dung |
|---|---|
| Mục tiêu | Chuẩn bị đơn để giao, hoặc hủy đơn không thể thực hiện |
| Tác nhân | Chính: Quản trị viên |
| Kích hoạt | Đơn xuất hiện trong hàng đợi "cần đóng gói" |
| Tiền điều kiện | Đã đăng nhập Admin. Đóng gói: đơn `CONFIRMED`. Hủy: đơn `PENDING_PAYMENT`, `CONFIRMED` hoặc `PROCESSING` |
| Hậu điều kiện thành công | Đơn `PROCESSING` hoặc `CANCELLED`; lịch sử ghi người, lý do; hệ quả hủy nằm trong outbox |
| Hậu điều kiện thất bại | Đơn không đổi |
| Mức · Hiện trạng | MUST · [HT] đổi `CONFIRMED` → `PROCESSING`, hủy đơn chưa trả; chưa có lịch sử; không hủy được đơn đã trả |

**C.** (1) Lọc đơn `CONFIRMED`. (2) Chọn "Bắt đầu đóng gói" → `PROCESSING` (đơn VNPay phải đã trả), ghi lịch sử. (3) Đóng gói rồi chuyển sang UC22 để bàn giao.

**A1 — Hủy.** Đơn `PENDING_PAYMENT`, `CONFIRMED` hoặc `PROCESSING`, lý do bắt buộc → `CANCELLED`; hệ quả như UC14 bước 4–5 (gồm hoàn toàn bộ nếu đã trả).

**E1.** Đóng gói đơn VNPay chưa trả → `409`. **E2.** Hủy đơn đã bàn giao → `409` (dùng UC22/UC23). **E3.** Hủy cùng lúc với bàn giao → một thao tác thắng.

**Quy tắc:** BR-ORD-03/04/05, BR-CAN-01…04, BR-ADM-01/02 · **FR:** FR-ORD-07, FR-ORD-08, FR-ADM-01 · **AC:** AC-ORD-03, AC-CAN-03, AC-ADM-01

#### UC22 — Cập nhật vận chuyển

| Mục | Nội dung |
|---|---|
| Mục tiêu | Ghi nhận hành trình giao hàng (Admin đóng vai đơn vị vận chuyển) |
| Tác nhân | Chính: Quản trị viên |
| Kích hoạt | Admin chọn vận đơn và chọn bước tiếp theo |
| Tiền điều kiện | Đã đăng nhập Admin; vận đơn đã được hệ thống tạo khi đơn được xác nhận |
| Hậu điều kiện thành công | Vận đơn và đơn chuyển trạng thái nhất quán; có đúng một sự kiện hành trình cho mỗi bước; khi giao: COD `COLLECTED`, Catalog ghi thời điểm giao (sau phục hồi) |
| Hậu điều kiện thất bại | Vận đơn và đơn giữ nguyên; Admin thử lại (cập nhật idempotent) |
| Mức · Hiện trạng | MUST · [HT] 5 bước đến `DELIVERED`/`RETURNED`; chưa có giao thất bại, giao lại; Order cập nhật trước khi vận đơn ghi |

**C.** (1) **Bàn giao:** chọn vận đơn `READY_TO_SHIP` của đơn `PROCESSING` → Shipping hỏi Order; Order khóa đơn, chuyển `SHIPPING`, outbox tiêu thụ giữ kho (không trừ tồn lần hai) và thư "Đã bàn giao vận chuyển"; Shipping ghi `PICKED_UP`. (2) `IN_TRANSIT` → `OUT_FOR_DELIVERY`. (3) `DELIVERED` → đơn `DELIVERED`, COD `COLLECTED`, Catalog đánh dấu đã giao (bán chạy), khách đủ điều kiện đánh giá.

**A1 — Giao thất bại.** Ghi lý do (`UNREACHABLE`, `ABSENT`, `WRONG_ADDRESS`, `REFUSED`). Lý do khác `REFUSED` và < 3 lần → giao lại. **A2 — Chuyển hoàn.** Lần thứ 3 hoặc `REFUSED` → `RETURNING`; đơn `RETURNING`; tiếp UC23.

**E1.** Bàn giao đơn đã hủy → `409`, vận đơn giữ nguyên. **E2.** Bước không hợp lệ → `409`. **E3.** Order không phản hồi → báo lỗi, vận đơn giữ nguyên, Admin thử lại (cập nhật idempotent). **E4.** Order đã chấp nhận nhưng Shipping ghi lỗi → hàng đợi Admin, bấm lại.

**Quy tắc:** BR-SHP-03…08/11/13, BR-INV-09/16, BR-COD-02 · **FR:** FR-SHP-03/04/05, FR-INV-03, FR-PAY-06 · **AC:** AC-SHP-01/02/03/06, AC-INV-03/06; TC-06 [HT]

#### UC23 — Nhận và kiểm tra hàng hoàn

| Mục | Nội dung |
|---|---|
| Mục tiêu | Đưa hàng hoàn về kho đúng số lượng bán được và xử lý tiền |
| Tác nhân | Chính: Quản trị viên |
| Kích hoạt | Admin chọn đơn trong hàng đợi "hàng hoàn chờ kiểm" |
| Tiền điều kiện | Đã đăng nhập Admin; vận đơn `RETURNING`; hàng đã về kho |
| Hậu điều kiện thành công | Đơn `RETURNED`; mỗi dòng nhập lại/ghi hỏng đúng một lần; vận đơn `RETURNED`; hoàn toàn bộ (VNPay) hoặc COD `CANCELLED` (sau phục hồi); voucher giữ `USED` |
| Hậu điều kiện thất bại | Đơn giữ `RETURNING`; không ghi biến động kho |
| Mức · Hiện trạng | MUST · [HT] chọn `RETURNED` thì cộng kho ngay, đơn VNPay đã trả không có hoàn tiền (`REPRO-07`) |

**C.** (1) Chọn đơn trong hàng đợi "hàng hoàn chờ kiểm". (2) Nhập từng dòng: số bán được, số hỏng (tổng = số đã giao). (3) Order: đơn `RETURNED`, lịch sử. (4) Outbox theo thứ tự: Catalog nhập lại phần bán được (`RETURN_RESTOCK`) và ghi hàng hỏng (`RETURN_WRITE_OFF`) — một lần mỗi dòng → vận đơn `RETURNED` → đơn VNPay: yêu cầu hoàn **toàn bộ**, đơn COD: COD `CANCELLED`. (5) Lượt voucher giữ `USED`.

**E1.** Tổng số không khớp → từ chối. **E2.** Nhập lại lần hai → từ chối.

**Quy tắc:** BR-SHP-09, BR-INV-11/12, BR-REF-02/04, BR-VOU-12, BR-COD-04 · **FR:** FR-INV-04, FR-SHP-06 · **AC:** AC-INV-04, AC-VOU-03

### 6.5. Thanh toán, hoàn tiền và đối soát

#### UC24 — Đối soát giao dịch VNPay

| Mục | Nội dung |
|---|---|
| Mục tiêu | Không còn giao dịch chưa rõ kết quả hay mâu thuẫn |
| Tác nhân | Chính: Quản trị viên |
| Quan hệ | «include» UC31 |
| Kích hoạt | Admin mở hàng đợi giao dịch cần đối soát, chọn "Đối soát" hoặc "Chốt thủ công" |
| Tiền điều kiện | Đã đăng nhập Admin; lần thử thuộc hàng đợi (`UNCERTAIN`, `LATE_SUCCESS`, tin mâu thuẫn, mã `04`) |
| Hậu điều kiện thành công | Lần thử có trạng thái đã xác minh, nhật ký ghi; nếu `PAID`: đơn được xác nhận hoặc khoản dư được yêu cầu hoàn |
| Hậu điều kiện thất bại | Lần thử giữ nguyên trạng thái và vẫn trong hàng đợi |
| Mức · Hiện trạng | MUST · [HT] chỉ có danh sách giao dịch |

**C.** (1) Xem hàng đợi: lần thử `UNCERTAIN`, `LATE_SUCCESS`, tin mâu thuẫn, mã `04` (cần chăm sóc khách). (2) Chọn giao dịch, bấm "Đối soát" → **UC31**. (3) Hệ thống cập nhật theo kết quả đã xác minh; nếu `PAID` thì Order xử lý như UC12 bước 5 hoặc E5.

**A1 — Chốt thủ công.** Lần thử `UNCERTAIN` quá 7 ngày: Admin chốt `PAID`/`FAILED` kèm bằng chứng từ cổng quản trị VNPay; ghi người, thời điểm.

**E1.** Truy vấn không có kết quả → giữ nguyên, thử lại sau. **E2.** Thiếu bằng chứng khi chốt → `422`.

**Quy tắc:** BR-RCN-01…09, BR-PAY-08 · **FR:** FR-PAY-05, FR-PAY-08, FR-ADM-01 · **AC:** AC-RCN-01/05, AC-PAY-07/08, AC-ADM-01

#### UC25 — Đối soát tiền COD

| Mục | Nội dung |
|---|---|
| Mục tiêu | Xác nhận tiền khách trả khi nhận hàng đã về nhà sách |
| Tác nhân | Chính: Quản trị viên |
| Kích hoạt | Admin mở "Đối soát COD" |
| Tiền điều kiện | Đã đăng nhập Admin; có bản ghi COD `COLLECTED` |
| Hậu điều kiện thành công | Bản ghi được chọn `SETTLED` với số tham chiếu, người, thời điểm |
| Hậu điều kiện thất bại | Bản ghi COD không đổi |
| Mức · Hiện trạng | MUST · [HT] có nút "xác nhận thu COD" dùng được **trước** khi giao (`REPRO-05`) |

**C.** (1) Lọc COD `COLLECTED`. (2) Đối chiếu bảng kê của đơn vị vận chuyển, chọn một hoặc nhiều bản ghi. (3) Nhập số tham chiếu → `SETTLED`, ghi người, thời điểm.

**E1.** Chọn bản ghi chưa `COLLECTED` → bỏ qua và báo; không có thao tác thu COD trước khi giao.

**Quy tắc:** BR-COD-01…06 · **FR:** FR-PAY-06, FR-PAY-08 · **AC:** AC-COD-01, AC-COD-02

#### UC26 — Xử lý hoàn tiền

| Mục | Nội dung |
|---|---|
| Mục tiêu | Trả lại tiền đã thu cho đơn bị hủy, hoàn hàng, hoặc khoản dư |
| Tác nhân | Chính: Quản trị viên |
| Kích hoạt | Yêu cầu hoàn `REQUESTED` xuất hiện trong hàng đợi |
| Tiền điều kiện | Đã đăng nhập Admin; yêu cầu hoàn ở `REQUESTED` |
| Hậu điều kiện thành công | Yêu cầu `COMPLETED` với mã tham chiếu; lần thử `REFUNDED`; `payment_status` theo BR-PAY-11; thư "Đã hoàn tiền"; tồn kho và trạng thái đơn không đổi |
| Hậu điều kiện thất bại | Yêu cầu giữ `REQUESTED` |
| Mức · Hiện trạng | MUST · [HT] chưa có (`REPRO-06`, `07`) |

**C.** (1) Xem yêu cầu: lần thử, vai trò (được tính/khoản dư), lý do, số tiền (toàn bộ số đã thu). (2) Thực hiện hoàn **ngoài hệ thống (mô phỏng)**. (3) Nhập mã tham chiếu ghi nhận, ghi chú → `COMPLETED`; lần thử `REFUNDED`; trạng thái thanh toán của đơn theo BR-PAY-11 (không đổi nếu là khoản dư của đơn đã trả); thư "Đã hoàn tiền".

**E1.** Thiếu mã tham chiếu → `422`. **E2.** Hoàn tất lần hai → `409`. **E3.** Yêu cầu lặp cho cùng lần thử → không tạo mới.

**Quy tắc:** BR-REF-01…08, BR-PAY-11/12 · **FR:** FR-PAY-07, FR-PAY-08 · **AC:** AC-REF-01/02, AC-PAY-05, AC-PAY-10

#### UC30 — Hủy đơn quá hạn thanh toán

| Mục | Nội dung |
|---|---|
| Mục tiêu | Giải phóng hàng và voucher của đơn không được thanh toán |
| Tác nhân | Chính: Thời gian — tác nhân thời gian **khái niệm**, không phải service; worker hết hạn trong Order Service thực thi |
| Điểm mở rộng | **Kiểm tra lần thử chưa chốt** (UC31 «extend», điều kiện: đơn còn lần thử `PENDING`/`UNCERTAIN`) |
| Kích hoạt | **Sự kiện thời gian:** đơn VNPay `PENDING_PAYMENT` đạt T0 + 30 (bắt đầu ân hạn) và T0 + 35 (chốt); worker trong Order Service quét mỗi ≤ 1 phút |
| Tiền điều kiện | Đơn `PENDING_PAYMENT` đã quá hạn T0 + 30 |
| Hậu điều kiện thành công | Đơn `CONFIRMED` (đã có lần thử `PAID`) hoặc `CANCELLED` với lý do `PAYMENT_EXPIRED`/`PAYMENT_UNCONFIRMED`; giữ kho và voucher được trả (sau phục hồi) |
| Hậu điều kiện thất bại | Đơn giữ `PENDING_PAYMENT` và được xử lý ở lần quét kế tiếp; không có trạng thái trung gian sai |
| Mức · Hiện trạng | MUST · [HT] chưa có (`REPRO-12`) |

**C.** (1) T0+30 → T0+35: *[Điểm mở rộng: Kiểm tra lần thử chưa chốt]* nếu đơn còn lần thử `PENDING`/`UNCERTAIN` → **UC31** cho từng lần thử; đơn chưa từng có lần thử hoặc mọi lần thử đã chốt → bỏ qua bước này. (2) Tại T0+35: có `PAID` → xác nhận đơn (khách đã trả trong hạn). (3) Không có `PAID` → `CANCELLED` (`PAYMENT_EXPIRED` hoặc `PAYMENT_UNCONFIRMED` nếu còn `UNCERTAIN`), trả kho, trả voucher, thư "Đơn đã hủy".

**A1.** Lần thử `UNCERTAIN` tiếp tục đối soát đến 7 ngày; nếu sau đó `PAID` → khoản dư, hoàn đúng một lần; đơn **không** khôi phục, kho **không** giữ lại.

**A2 — Sự kiện `PAID` đến đúng lúc worker chốt.** Worker và việc ghi nhận thanh toán cùng khóa dòng đơn và dùng cập nhật có điều kiện: bên nào trước thì bên sau thấy trạng thái mới — đơn đã `CONFIRMED` thì worker bỏ qua; đơn đã `CANCELLED` thì khoản tiền là khoản dư, hoàn đúng một lần. Không bao giờ vừa hủy vừa xác nhận (BR-PAY-15).

**E1.** Order/Catalog ngừng → xử lý ở lần quét đầu tiên sau khi hồi phục (mục tiêu khoảng 36 phút khi hệ thống bình thường).

**Quy tắc:** BR-PAY-03/13/15, BR-RCN-06, BR-VOU-11, INV-S-09, REC-09/16 · **FR:** FR-ORD-09, FR-PAY-05, FR-VOU-03, FR-INV-03 · **AC:** AC-RCN-02/03/04, AC-VOU-02, AC-PAY-11

#### UC31 — Xác minh kết quả thanh toán với VNPay

| Mục | Nội dung |
|---|---|
| Mục tiêu | Biết chắc lần thử đã trả hay chưa khi không có IPN rõ ràng |
| Tác nhân | Phụ: VNPay Sandbox. Không có tác nhân chính: là hành vi dùng chung |
| Quan hệ | Được UC24 «include»; «extend» UC30 tại "Kiểm tra lần thử chưa chốt" [còn lần thử chưa chốt] |
| Kích hoạt | UC24 bao gồm khi Admin đối soát; UC30 mở rộng tại "Kiểm tra lần thử chưa chốt"; UC12 A2 có thể kích hoạt khi khách chờ kết quả |
| Tiền điều kiện | Lần thử tồn tại với `txn_ref` và thời điểm tạo |
| Hậu điều kiện thành công | Lần thử chuyển trạng thái theo bảng diễn giải; phản hồi và kết quả kiểm chữ ký được ghi nhật ký |
| Hậu điều kiện thất bại | Trạng thái không đổi (thành `UNCERTAIN` nếu đã quá hạn); **không bao giờ** thành `FAILED` chỉ vì không có kết quả |
| Mức · Hiện trạng | MUST · [HT] chưa có. Hợp đồng chữ ký **NOT VERIFIED** (O-06) |

**C.** (1) Gửi `querydr` với `vnp_RequestId` mới, `vnp_TxnRef`, `vnp_TransactionDate` của lần thử, chữ ký. (2) Kiểm chữ ký phản hồi, mã giao dịch, số tiền. (3) Diễn giải: `00`/`00` → `PAID`; `00`/`02`, `00`/`04` → `FAILED`; `00`/`01` hoặc `91`: trước hạn → giữ `PENDING`, sau hạn → `EXPIRED`; `00`/`07`, `05`, `06`, `09` → `UNCERTAIN` (Admin). (4) Ghi nhật ký.

**E1.** `94`, `97`, `99`, lỗi mạng, chữ ký phản hồi sai → không đổi; sau hạn → `UNCERTAIN`. **Không bao giờ** coi là thất bại.

**Quy tắc:** BR-RCN-01…09 · **FR:** FR-PAY-05 · **AC:** AC-RCN-01, AC-RCN-05, AC-PAY-08

### 6.6. Voucher và quản trị

#### UC27 — Quản lý voucher

| Mục | Nội dung |
|---|---|
| Mục tiêu | Tạo và kiểm soát chương trình giảm giá |
| Tác nhân | Chính: Quản trị viên |
| Kích hoạt | Admin mở "Voucher" và tạo, sửa, tắt hoặc gia hạn |
| Tiền điều kiện | Đã đăng nhập Admin |
| Hậu điều kiện thành công | Voucher được lưu; đơn cũ giữ ảnh chụp voucher |
| Hậu điều kiện thất bại | Voucher không đổi; lỗi chỉ rõ ràng buộc |
| Mức · Hiện trạng | MUST · [HT] chưa có |

**C.** (1) Tạo voucher: mã, loại (`PERCENT` 1–90 có trần / `FIXED` nhỏ hơn đơn tối thiểu), đơn tối thiểu, thời hạn, giới hạn tổng, giới hạn mỗi khách. (2) Xem số lượt đang giữ/đã dùng. (3) Tắt/bật, gia hạn, tăng giới hạn.

**E1.** Vi phạm ràng buộc → `422`. **E2.** Đổi loại/giá trị/trần/tối thiểu sau khi đã dùng → `409`. **E3.** Xóa voucher đã dùng → `409` (chỉ tắt). **E4.** Giảm giới hạn dưới số đã dùng → `409`.

**Quy tắc:** BR-VOU-01/02/10/15, BR-ADM-01 · **FR:** FR-VOU-01 · **AC:** AC-VOU-06

#### UC28 — Xem dashboard kinh doanh

| Mục | Nội dung |
|---|---|
| Mục tiêu | Nắm doanh thu, tiền, đơn, tồn kho |
| Tác nhân | Chính: Quản trị viên |
| Kích hoạt | Admin mở dashboard và chọn khoảng thời gian |
| Tiền điều kiện | Đã đăng nhập Admin |
| Hậu điều kiện thành công | Các chỉ số được hiển thị; không đổi dữ liệu |
| Hậu điều kiện thất bại | Ô của service lỗi báo "không có dữ liệu"; các ô khác vẫn hiển thị |
| Mức · Hiện trạng | SHOULD · [HT] chưa có |

**C.** (1) Chọn khoảng thời gian. (2) Giao diện gọi API tóm tắt của Order, Payment, Catalog (không đọc database chéo). (3) Hiển thị: doanh thu (đơn đã giao), tổng tiền đã thu, tiền thu ròng, COD đã/chưa đối soát, hoàn tiền đang chờ/đã hoàn (mô phỏng), đơn theo trạng thái, sách sắp hết/hết hàng.

**E1.** Một service ngừng → các ô khác vẫn hiển thị, ô lỗi báo "không có dữ liệu".

**Quy tắc:** BR-RPT-01…07, BR-INV-15 · **FR:** FR-RPT-01, FR-INV-06 · **AC:** AC-RPT-01, AC-RPT-02, AC-INV-11

#### UC29 — Theo dõi và gửi lại thư lỗi

| Mục | Nội dung |
|---|---|
| Mục tiêu | Không bỏ sót thông báo quan trọng tới khách |
| Tác nhân | Chính: Quản trị viên |
| Kích hoạt | Admin mở "Thư lỗi" và chọn "Gửi lại" |
| Tiền điều kiện | Đã đăng nhập Admin; thư `FAILED` không chứa token |
| Hậu điều kiện thành công | Thư về `PENDING` và được worker gửi |
| Hậu điều kiện thất bại | Thư giữ `FAILED` |
| Mức · Hiện trạng | SHOULD · [HT] chưa có |

**C.** (1) Xem thư `FAILED` (loại, người nhận rút gọn, lỗi cuối, số lần thử). (2) Chọn "Gửi lại" → `PENDING`.

**E1.** Thư chứa token (xác minh, đặt lại mật khẩu) → không có nút gửi lại; khách tự yêu cầu để có token mới.

**Quy tắc:** BR-NTF-07/14/15 · **FR:** FR-NTF-08 · **AC:** AC-NTF-06

---

## 7. Truy vết

Chuỗi truy vết: **FR → BR → UC → AC → Tiêu chí chấm**. Nguồn dữ liệu duy nhất dùng chung với `BUSINESS_RULES.md` mục 13–14. Tiêu chí: **TC1** Phân tích và thiết kế · **TC2** Kiến trúc · **TC3** Chức năng · **TC4** Tích hợp · **TC5** Dữ liệu và bảo mật · **TC6** Triển khai · **TC7** Giám sát · **TC8** Kiểm thử · **TC9** Báo cáo, demo. `TC-xx [HT]` là test E2E đã đạt ở baseline (hiện trạng); mọi `AC-…` là tiêu chí **mục tiêu**, chưa kiểm được trên mã hiện tại.

### 7.1. Use Case → yêu cầu, quy tắc, nghiệm thu

| UC | Tên | Mức | FR | BR | AC / test | Tiêu chí |
|---|---|---|---|---|---|---|
| UC01 | Đăng ký tài khoản | MUST | FR-AUTH-01, FR-NTF-01…07 | BR-AUTH-01/02, BR-NTF-05/06/15, BR-OBX-01 | AC-AUTH-06; TC-02 [HT] | TC3, TC4, TC5 |
| UC02 | Xác minh email | MUST | FR-AUTH-02, FR-AUTH-03, FR-NTF-01…07 | BR-AUTH-02/03/04, BR-NTF-06/15 | AC-AUTH-01, AC-NTF-04, AC-NTF-05, AC-NTF-07, AC-NTF-08 | TC3, TC4, TC5 |
| UC03 | Đăng nhập | MUST | FR-AUTH-04 | BR-AUTH-05/06/07/13/14 | AC-AUTH-07, AC-AUTH-03, AC-AUTH-09; TC-02 [HT] | TC5 |
| UC04 | Đặt lại mật khẩu | MUST | FR-AUTH-05, FR-NTF-01…07 | BR-AUTH-07/08/09, BR-NTF-15 | AC-AUTH-02, AC-AUTH-03, AC-NTF-05, AC-NTF-08 | TC3, TC4, TC5 |
| UC05 | Đổi mật khẩu | SHOULD | FR-AUTH-06 | BR-AUTH-10 | AC-AUTH-04 | TC5 |
| UC06 | Quản lý hồ sơ và sổ địa chỉ | MUST | FR-AUTH-07, FR-AUTH-08 | BR-AUTH-01/11/12 | AC-AUTH-05, AC-AUTH-08; TC-03 [HT] | TC3, TC5 |
| UC07 | Tìm kiếm và xem sách | MUST | FR-CAT-01, FR-CAT-02, FR-CAT-03, FR-CAT-04, FR-CAT-05, FR-CAT-08, FR-REV-03 | BR-CAT-05/11, BR-SRC-01…07, BR-REV-04/08/09 | AC-SRC-01/02/03/04, AC-CAT-04, AC-REV-03, AC-REV-07; TC-04 [HT] | TC1, TC3, TC5 |
| UC08 | Tra cứu vận đơn | MUST | FR-SHP-07 | BR-SHP-12, INV-A-04 | AC-SHP-04 | TC3, TC5 |
| UC09 | Quản lý giỏ hàng | MUST | FR-CART-01, FR-CART-02 | BR-CART-01…05 | AC-CART-01, AC-CART-02; TC-06 [HT] | TC3 |
| UC10 | Đặt hàng | MUST | FR-INV-03, FR-VOU-03, FR-ORD-01, FR-ORD-02, FR-ORD-03, FR-ORD-04, FR-SHP-01, FR-SHP-02, FR-NTF-01…07 | BR-CHK-01…10, BR-PRC-01…03, BR-ORD-01…03, BR-INV-06…08/17, BR-VOU-03…09, BR-SHP-01, BR-OBX-01…08, REC-01 | AC-CHK-01…06, AC-INV-01/07/08/09, AC-VOU-01, AC-SHP-05, AC-OBX-01/03; TC-06, TC-13, TC-14 [HT] | TC2, TC3, TC4, TC5 |
| UC11 | Áp dụng mã giảm giá | MUST | FR-VOU-02 | BR-VOU-03…08, 14, 17 | AC-VOU-04, AC-VOU-08, AC-SHP-05 | TC3 |
| UC12 | Thanh toán đơn hàng qua VNPay | MUST | FR-ORD-03, FR-PAY-01, FR-PAY-02, FR-PAY-03, FR-PAY-04, FR-SHP-02, FR-NTF-01…07 | BR-PAY-01…15, BR-RCN-01/05, BR-CHK-07/09, BR-REF-02 | AC-PAY-01…09, AC-CHK-04, AC-OPS-01; TC-07…TC-10 [HT] | TC2, TC3, TC4 |
| UC13 | Theo dõi đơn hàng | MUST | FR-ORD-05, FR-ORD-08, FR-SHP-07 | BR-ORD-03/06, BR-CHK-08, BR-PAY-11, INV-A-01 | AC-ORD-01, AC-ORD-02, AC-PAY-12; TC-12 [HT] | TC1, TC3, TC5 |
| UC14 | Hủy đơn hàng | MUST | FR-INV-03, FR-VOU-03, FR-ORD-06, FR-NTF-01…07 | BR-CAN-01…04, BR-VOU-11, BR-REF-02, BR-OBX-02 | AC-CAN-01/02/03, AC-VOU-02/05/07, AC-OBX-02; TC-11 [HT] | TC2, TC3, TC4, TC5 |
| UC15 | Đánh giá sách đã mua | MUST | FR-REV-01, FR-REV-02 | BR-REV-01…13 | AC-REV-01/02/04/05/06/07 | TC3, TC4 |
| UC16 | Mua lại đơn hàng | COULD | FR-ORD-10 | BR-ORD-07 | AC-ORD-04 | TC3 |
| UC17 | Quản lý danh mục sách | MUST | FR-CAT-06, FR-CAT-07, FR-CAT-08 | BR-CAT-01…15 | AC-CAT-01/02/03, AC-SRC-03; TC-05 [HT] | TC1, TC3 |
| UC18 | Nhập kho | MUST | FR-INV-01, FR-INV-05 | BR-INV-01…03, 13 | AC-INV-10 | TC3 |
| UC19 | Điều chỉnh và kiểm kê tồn kho | MUST | FR-INV-02, FR-INV-05, FR-INV-06 | BR-INV-01/02/04/05/13/15 | AC-INV-05, AC-INV-11 | TC3, TC7 |
| UC20 | Kiểm duyệt đánh giá | MUST | FR-REV-04 | BR-REV-07/08, BR-ADM-01/02 | AC-REV-03 | TC3 |
| UC21 | Xử lý đơn hàng | MUST | FR-INV-03, FR-ORD-07, FR-ORD-08, FR-ADM-01 | BR-ORD-03/04/05, BR-CAN-01…04, BR-ADM-01/02 | AC-ORD-03, AC-CAN-03, AC-ADM-01 | TC1, TC2, TC3, TC5 |
| UC22 | Cập nhật vận chuyển | MUST | FR-INV-03, FR-PAY-06, FR-SHP-03, FR-SHP-04, FR-SHP-05, FR-NTF-01…07, FR-ADM-01 | BR-SHP-03…08/11/13, BR-INV-09/16, BR-COD-02 | AC-SHP-01/02/03/06, AC-INV-03/06; TC-06 [HT] | TC2, TC3, TC4, TC5 |
| UC23 | Nhận và kiểm tra hàng hoàn | MUST | FR-INV-04, FR-SHP-06, FR-ADM-01 | BR-SHP-09, BR-INV-11/12, BR-REF-02/04, BR-VOU-12, BR-COD-04 | AC-INV-04, AC-VOU-03 | TC3 |
| UC24 | Đối soát giao dịch VNPay | MUST | FR-PAY-05, FR-PAY-08, FR-ADM-01 | BR-RCN-01…09, BR-PAY-08 | AC-RCN-01/05, AC-PAY-07/08, AC-ADM-01 | TC3, TC4 |
| UC25 | Đối soát tiền COD | MUST | FR-PAY-06, FR-PAY-08, FR-ADM-01 | BR-COD-01…06 | AC-COD-01, AC-COD-02 | TC3 |
| UC26 | Xử lý hoàn tiền | MUST | FR-PAY-07, FR-PAY-08, FR-NTF-01…07, FR-ADM-01 | BR-REF-01…08, BR-PAY-11/12 | AC-REF-01/02, AC-PAY-05, AC-PAY-10 | TC3, TC4 |
| UC27 | Quản lý voucher | MUST | FR-VOU-01 | BR-VOU-01/02/10/15, BR-ADM-01 | AC-VOU-06 | TC3 |
| UC28 | Xem dashboard kinh doanh | SHOULD | FR-INV-06, FR-RPT-01 | BR-RPT-01…07, BR-INV-15 | AC-RPT-01, AC-RPT-02, AC-INV-11 | TC3, TC7 |
| UC29 | Theo dõi và gửi lại thư lỗi | SHOULD | FR-NTF-08 | BR-NTF-07/14/15 | AC-NTF-06 | TC4 |
| UC30 | Hủy đơn quá hạn thanh toán | MUST | FR-INV-03, FR-VOU-03, FR-ORD-09, FR-PAY-05 | BR-PAY-03/13/15, BR-RCN-06, BR-VOU-11, INV-S-09, REC-09/16 | AC-RCN-02/03/04, AC-VOU-02, AC-PAY-11 | TC2, TC3, TC4, TC5 |
| UC31 | Xác minh kết quả thanh toán với VNPay | MUST | FR-PAY-05 | BR-RCN-01…09 | AC-RCN-01, AC-RCN-05, AC-PAY-08 | TC4 |

### 7.2. Yêu cầu chức năng → Use Case

| FR | Mức | BR | UC | AC / test | Tiêu chí |
|---|---|---|---|---|---|
| FR-AUTH-01 | MUST | BR-AUTH-01/02 | UC01 | AC-AUTH-06; TC-02 [HT] | TC3, TC5 |
| FR-AUTH-02 | MUST | BR-AUTH-03 | UC02 | AC-AUTH-01 | TC3, TC5 |
| FR-AUTH-03 | MUST | BR-AUTH-04, BR-NTF-06/15 | UC02 | AC-NTF-04, AC-NTF-07 | TC3, TC4 |
| FR-AUTH-04 | MUST | BR-AUTH-05/06/07/14 | UC03 | AC-AUTH-07, AC-AUTH-03, AC-AUTH-09; TC-02 [HT] | TC5 |
| FR-AUTH-05 | MUST | BR-AUTH-08/09 | UC04 | AC-AUTH-02, AC-AUTH-03 | TC3, TC5 |
| FR-AUTH-06 | SHOULD | BR-AUTH-10 | UC05 | AC-AUTH-04 | TC5 |
| FR-AUTH-07 | MUST | BR-AUTH-01/11 | UC06 | AC-AUTH-08; TC-03 [HT] | TC3, TC5 |
| FR-AUTH-08 | MUST | BR-AUTH-12 | UC06 | AC-AUTH-05 | TC3 |
| FR-CAT-01 | MUST | BR-CAT-11, BR-SRC-02 | UC07 | AC-CAT-04; TC-04 [HT] | TC3 |
| FR-CAT-02 | MUST | BR-SRC-01/02 | UC07 | AC-SRC-03; TC-04 [HT] | TC3 |
| FR-CAT-03 | SHOULD | BR-SRC-01 | UC07 | AC-SRC-01 | TC3 |
| FR-CAT-04 | MUST | BR-SRC-03/04/07 | UC07 | AC-SRC-04; TC-04 [HT] | TC3 |
| FR-CAT-05 | SHOULD | BR-SRC-05/06, BR-CAT-13, BR-INV-16 | UC07 | AC-SRC-02 | TC3 |
| FR-CAT-06 | MUST | BR-CAT-01…04, 08…12, 14, 15 | UC17 | AC-CAT-01, AC-CAT-02; TC-05 [HT] | TC1, TC3 |
| FR-CAT-07 | MUST | BR-CAT-06/07 | UC17 | AC-CAT-03 | TC3 |
| FR-CAT-08 | SHOULD | BR-CAT-05 | UC17, UC07 | AC-SRC-03 | TC1, TC3 |
| FR-INV-01 | MUST | BR-INV-01/02/03 | UC18 | AC-INV-10 | TC3 |
| FR-INV-02 | MUST | BR-INV-04/05/13 | UC19 | AC-INV-05 | TC3 |
| FR-INV-03 | MUST | BR-INV-06…10, 14, 17 | UC10, UC14, UC21, UC22, UC30 | AC-INV-01/02/03/06/07/08/09; TC-14 [HT] | TC2, TC3, TC5 |
| FR-INV-04 | MUST | BR-INV-11/12 | UC23 | AC-INV-04 | TC3 |
| FR-INV-05 | MUST | BR-INV-01/02 | UC18, UC19 | AC-INV-04, AC-INV-10 | TC3 |
| FR-INV-06 | SHOULD | BR-INV-15 | UC19, UC28 | AC-INV-11 | TC3, TC7 |
| FR-REV-01 | MUST | BR-REV-01/02/03/04/09/11/12 | UC15 | AC-REV-01/02/04/05 | TC3, TC4 |
| FR-REV-02 | MUST | BR-REV-05/06 | UC15 | AC-REV-06 | TC3 |
| FR-REV-03 | MUST | BR-REV-08/09/10/13 | UC07 | AC-REV-03, AC-REV-07 | TC3, TC5 |
| FR-REV-04 | MUST | BR-REV-07 | UC20 | AC-REV-03 | TC3 |
| FR-CART-01 | MUST | BR-CART-01/02/04/05 | UC09 | AC-CART-02; TC-06 [HT] | TC3 |
| FR-CART-02 | MUST | BR-CART-03 | UC09 | AC-CART-01 | TC3 |
| FR-VOU-01 | MUST | BR-VOU-01/02/15 | UC27 | AC-VOU-06 | TC3 |
| FR-VOU-02 | MUST | BR-VOU-03…08, 14, 17 | UC11 | AC-VOU-04, AC-VOU-08, AC-SHP-05 | TC3 |
| FR-VOU-03 | MUST | BR-VOU-09…13, 16 | UC10, UC14, UC30 | AC-VOU-01/02/03/05/07 | TC3, TC5 |
| FR-ORD-01 | MUST | BR-CHK-01/02/05/09, BR-PRC-01…03 | UC10 | AC-CHK-01/03/04/05 | TC3, TC5 |
| FR-ORD-02 | MUST | BR-CHK-05, BR-COD-01, BR-ORD-01/02 | UC10 | AC-CHK-02; TC-06 [HT] | TC3 |
| FR-ORD-03 | MUST | BR-CHK-05/07 | UC10, UC12 | AC-PAY-01; TC-08 [HT] | TC3, TC4 |
| FR-ORD-04 | MUST | BR-CHK-03/04/06/10, BR-INV-17 | UC10 | AC-CHK-02, AC-CHK-06, AC-INV-08, AC-INV-09; TC-13 [HT] | TC2, TC5 |
| FR-ORD-05 | MUST | BR-ORD-06, BR-CHK-08 | UC13 | AC-ORD-02; TC-12 [HT] | TC3, TC5 |
| FR-ORD-06 | MUST | BR-CAN-01…04 | UC14 | AC-CAN-01, AC-CAN-02; TC-11 [HT] | TC3 |
| FR-ORD-07 | MUST | BR-ORD-04/05, BR-CAN-01…04 | UC21 | AC-ORD-03, AC-CAN-03 | TC3 |
| FR-ORD-08 | MUST | BR-ORD-03 | UC13, UC21 | AC-ORD-01 | TC1, TC3 |
| FR-ORD-09 | MUST | BR-RCN-06, BR-PAY-03/15 | UC30 | AC-RCN-02/03/04, AC-PAY-11 | TC3 |
| FR-ORD-10 | COULD | BR-ORD-07 | UC16 | AC-ORD-04 | TC3 |
| FR-PAY-01 | MUST | BR-PAY-01…04, C-04 | UC12 | AC-PAY-09, AC-CHK-04 | TC4 |
| FR-PAY-02 | MUST | BR-PAY-02/10, BR-RCN-05 | UC12 | AC-PAY-03, AC-PAY-09 | TC3, TC4 |
| FR-PAY-03 | MUST | BR-PAY-06…09, 11…13 | UC12 | AC-PAY-02/04/05/06/07; TC-07, TC-08 [HT] | TC4 |
| FR-PAY-04 | MUST | BR-PAY-05/14 | UC12 | AC-PAY-01 | TC4 |
| FR-PAY-05 | MUST | BR-RCN-01…09 | UC31, UC24, UC30 | AC-RCN-01, AC-RCN-05, AC-PAY-08 | TC4 |
| FR-PAY-06 | MUST | BR-COD-01…06 | UC25, UC22 | AC-COD-01, AC-COD-02 | TC3 |
| FR-PAY-07 | MUST | BR-REF-01…08, BR-PAY-11 | UC26 | AC-REF-01, AC-REF-02, AC-PAY-05, AC-PAY-10 | TC3 |
| FR-PAY-08 | MUST | BR-ADM-01 | UC24, UC25, UC26 | AC-ADM-01 | TC3 |
| FR-SHP-01 | MUST | BR-SHP-01, BR-VOU-05 | UC10 | AC-SHP-05; TC-06 [HT] | TC3 |
| FR-SHP-02 | MUST | BR-SHP-02, BR-OBX-01…08 | UC10, UC12 | AC-OBX-01, AC-OBX-03; REPRO-08 | TC2, TC4 |
| FR-SHP-03 | MUST | BR-SHP-03, BR-INV-09 | UC22 | AC-SHP-03, AC-INV-06 | TC3 |
| FR-SHP-04 | MUST | BR-SHP-04/07/11/13 | UC22 | AC-SHP-06; TC-06 [HT] | TC3 |
| FR-SHP-05 | MUST | BR-SHP-05/06/08 | UC22 | AC-SHP-01, AC-SHP-02 | TC3 |
| FR-SHP-06 | MUST | BR-SHP-09/10 | UC23 | AC-INV-04 | TC3 |
| FR-SHP-07 | MUST | BR-SHP-12 | UC08, UC13 | AC-SHP-04 | TC3, TC5 |
| FR-NTF-01…07 | MUST | BR-NTF-01…13, 15; BR-OBX | UC01, UC02, UC04 (+ hệ quả của UC10, UC12, UC14, UC22, UC26) | AC-NTF-01…05 | TC4 |
| FR-NTF-08 | SHOULD | BR-NTF-14 | UC29 | AC-NTF-06 | TC4 |
| FR-ADM-01 | MUST | BR-ADM-01…03 | UC21…UC26 | AC-ADM-01 | TC3 |
| FR-RPT-01 | SHOULD | BR-RPT-01…07 | UC28 | AC-RPT-01, AC-RPT-02 | TC3, TC7 |
| FR-OPS-01 | SHOULD | BR-RPT-08 | — (giám sát, không phải Use Case) | AC-OBS-01 | TC7 |
| FR-UX-01 | SHOULD | — | mọi Use Case của Khách | AC-UX-01 | TC3, TC9 |

Yêu cầu phi chức năng (NFR) truy vết tại `BUSINESS_RULES.md` mục 14.2; chúng áp lên nhiều Use Case và không sinh Use Case riêng.

### 7.3. Kết quả kiểm tra độ phủ

| Kiểm tra | Kết quả |
|---|---|
| Use Case theo mức | 27 MUST, 3 SHOULD, 1 COULD |
| FR theo mức (dòng ma trận) | 52 MUST, 9 SHOULD, 1 COULD |
| FR MUST không có Use Case | không có |
| FR MUST không có AC mục tiêu | không có (FR-AUTH-07, FR-CAT-01, FR-CAT-04, FR-CART-01, FR-SHP-04 đã bổ sung AC mục tiêu ở bước đóng Phase 03; test `TC-xx [HT]` giữ làm kiểm thử hồi quy) |
| Use Case không có FR hoặc AC | không có |
| FR không thuộc Use Case nào | FR-OPS-01 (giám sát Grafana, SHOULD) — cố ý; FR-UX-01 áp cho mọi Use Case của Khách |
| Mã BR/FR/AC/INV trong tài liệu chưa định nghĩa ở `BUSINESS_RULES.md` | 0 (kiểm tra tự động khi lập tài liệu) |

---

## 8. Đối chiếu với Use Case baseline

Baseline: `docs/ANALYSIS.md` mục Use Case và `docs/diagrams/01. Use Case Tong Quan.drawio.png` (15 Use Case, khung theo service, Khách hàng kế thừa Khách vãng lai). File `docs/diagrams/01_usecase_diagrams.drawio` là bản cũ hơn (14 Use Case, có "Thu thập Metrics"). Cả ba file **giữ nguyên**.

| Baseline | Use Case mục tiêu | Thay đổi và lý do |
|---|---|---|
| UC-01 Đăng ký tài khoản | UC01, UC02 | Thêm xác minh email trước khi đặt hàng (D-05) |
| UC-02 Đăng nhập & Đăng xuất | UC03 (+ UC04, UC05) | Tác nhân là người **có** tài khoản (Khách hàng, Quản trị viên); đăng xuất, làm mới phiên là luồng thay thế (U-11) |
| UC-03 Quản lý hồ sơ & Sổ địa chỉ | UC06 | Địa chỉ 2 cấp, đúng một mặc định |
| UC-04 Tìm kiếm, lọc & xem chi tiết sách | UC07 | Bỏ kế thừa Khách hàng → Khách vãng lai (U-01); gồm đánh giá, sách mới/bán chạy |
| UC-05 Quản lý sách, NXB, thể loại & tồn kho | UC17, UC18, UC19 | Tách danh mục khỏi tồn kho; nhập kho cần chứng từ, điều chỉnh cần lý do |
| UC-06 Quản lý giỏ hàng | UC09 | Dòng không mua được vẫn hiển thị (`REPRO-02`) |
| UC-07 Đặt hàng | UC10 | Bỏ «include» "Tính phí vận chuyển"; khai báo hai điểm mở rộng |
| UC-08 Xem lịch sử & chi tiết đơn | UC13 | Thêm dòng thời gian trạng thái, thanh toán, hoàn tiền |
| UC-09 Hủy đơn & hoàn kho tự động | UC14 | Bỏ hành vi hệ thống khỏi tên (U-9); hủy được cả đơn VNPay đã trả (hoàn tiền) |
| UC-10 Quản lý & cập nhật trạng thái đơn | UC21 | Chỉ đóng gói và hủy; giao hàng chuyển sang UC22 |
| UC-11 Thanh toán VNPay («extend» UC-07) | UC12 | Khai báo điểm mở rộng, điều kiện; thêm liên kết trực tiếp để thanh toán lại (U-05) |
| UC-12 Xác nhận thu COD & đối soát | UC25, UC24 | COD được ghi nhận **khi giao**; Admin chỉ đối soát (U-8); tách đối soát VNPay |
| UC-13 Theo dõi hành trình vận đơn | UC08, UC13 | Mở cho Khách vãng lai, không lộ dữ liệu cá nhân (`REPRO-10`) |
| UC-14 Tính phí vận chuyển | — (bước trong UC10) | Không phải mục tiêu của tác nhân (U-03) |
| UC-15 Tạo & cập nhật vận đơn | UC22, UC23 | Vận đơn do hệ thống tạo; thêm giao thất bại, giao lại, hàng hoàn |
| "Thu thập Metrics" (bản `.drawio` cũ) | — (NFR-OBS-01) | Giám sát là yêu cầu phi chức năng; Prometheus/Grafana không phải tác nhân |
| — | UC11, UC15, UC16, UC20, UC26, UC27, UC28, UC29, UC30, UC31 | Use Case mới theo phạm vi Phase 02 (voucher, đánh giá, hoàn tiền, đối soát, hết hạn thanh toán, dashboard, thư lỗi, mua lại) |

**Số lượng:** 15 → 31. Tăng chủ yếu do bổ sung các nhánh nghiệp vụ còn thiếu (U-10 của audit) và tách Use Case gộp nhiều mục tiêu.

---

## 9. Câu hỏi phản biện Use Case

| # | Câu hỏi | Trả lời ngắn |
|---|---|---|
| Q1 | Vì sao Khách hàng không kế thừa Khách vãng lai như sách giáo khoa hay vẽ? | Kế thừa làm Khách hàng có Use Case "Đăng ký" — vô nghĩa với người đã có tài khoản. Hai liên kết trực tiếp (UC07, UC08) rõ hơn một quan hệ kế thừa sai ngữ nghĩa (U-01). |
| Q2 | Thanh toán VNPay vừa «extend» Đặt hàng vừa nối trực tiếp với Khách hàng — có mâu thuẫn không? | Không. UML cho phép Use Case mở rộng có giá trị độc lập. Điểm mở rộng mô tả lần thanh toán đầu; liên kết trực tiếp mô tả thanh toán lại từ đơn đang chờ mà không tạo đơn mới (U-05, AC-PAY-09). |
| Q3 | Vì sao mã giảm giá là «extend», không phải «include»? | Đơn hoàn chỉnh khi không có voucher. «include» chỉ dùng cho hành vi bắt buộc (U-04). |
| Q4 | Vì sao "Tính phí vận chuyển" bị bỏ khỏi sơ đồ? | Không tác nhân nào có mục tiêu "tính phí". Đó là bước 6 của UC10, do Shipping Service đảm nhận (U-03). Use Case mô tả mục tiêu, không mô tả lời gọi service. |
| Q5 | "Thời gian" là tác nhân — vậy worker outbox có phải tác nhân không? Thời gian có phải một service? | Không, và không. "Thời gian" là tác nhân **khái niệm**: đại diện mốc hết hạn T0 + 30/35 nằm ngoài quyền kiểm soát của người dùng. Phần mềm thực thi (worker hết hạn) nằm **trong** Order Service. Worker outbox, worker phục hồi `CREATING` là cơ chế kỹ thuật, không phục vụ mục tiêu của ai nên không vẽ (U-08). |
| Q6 | Vì sao UC24 «include» UC31 nhưng UC31 lại «extend» UC30? | Với UC24, truy vấn VNPay là bước **bắt buộc** khi Admin đối soát. Với UC30, đơn có thể chưa từng có lần thử (khách bỏ trang thanh toán) hoặc mọi lần thử đã chốt — khi đó không gọi `querydr`. Hành vi có điều kiện là «extend», khai báo điểm mở rộng "Kiểm tra lần thử chưa chốt" và điều kiện [còn lần thử chưa chốt] (U-06). |
| Q7 | Đăng nhập có phải «include» của mọi Use Case của Khách hàng không? | Không. Đăng nhập là tiền điều kiện. Vẽ «include» khắp nơi làm sơ đồ rối và sai nghĩa (U-07). |
| Q8 | Khách trả tiền VNPay đúng lúc đơn vừa bị hủy vì quá hạn thì sao? | Khoản tiền được ghi nhận `PAID`, đơn không mở lại, kho không giữ lại, tạo đúng một yêu cầu hoàn (UC12 E5, UC30 A1, BR-PAY-13). Nhà sách không bao giờ "nuốt" tiền của khách. |
| Q9 | Admin bấm "Đã giao" thì tiền COD tính là đã về nhà sách chưa? | Chưa. Giao hàng chỉ chuyển COD sang `COLLECTED` (đơn vị vận chuyển đã thu). Chỉ khi đối chiếu bảng kê (UC25) mới `SETTLED`. Đó là lý do tách UC25 khỏi UC22. |
| Q10 | Hoàn tiền có thật không? | Không. UC26 ghi nhận hoàn tiền thực hiện ngoài hệ thống, giao diện ghi rõ "mô phỏng". Hoàn qua API VNPay là OUT (O-12). Trạng thái và số tiền vẫn được kiểm soát chặt (BR-REF). |
| Q11 | Ai được đánh giá sách, làm sao chống đánh giá ảo? | Chỉ khách có đơn `DELIVERED` chứa sách; Catalog hỏi Order đồng bộ (O-13). Mỗi khách một đánh giá mỗi sách; Admin chỉ ẩn, không sửa nội dung (UC15, UC20). |
| Q12 | Khách giữ hàng bằng cách bỏ giỏ thì sao? | Giỏ **không** giữ kho. Kho chỉ giữ khi đặt hàng; đơn VNPay không trả trong 30 phút bị hủy, trả kho (UC09, UC30). |
| Q13 | Hàng hoàn về có cộng ngay vào tồn không? | Không. Admin kiểm từng dòng (UC23): phần bán được nhập lại, phần hỏng ghi giảm. Baseline cộng ngay là lỗi đã ghi nhận. |
| Q14 | Tra vận đơn không cần đăng nhập có lộ thông tin không? | Chỉ trả trạng thái, hành trình, tỉnh/thành đích, ngày dự kiến; không tên, SĐT, địa chỉ, mã đơn (UC08, AC-SHP-04). |
| Q15 | Vì sao không có tác nhân Shipper hay đơn vị vận chuyển? | Đề không yêu cầu tích hợp hãng vận chuyển. Quản trị viên đóng vai đơn vị vận chuyển trong mô phỏng; ghi rõ ở UC22. Thêm tác nhân không có hệ thống thật đứng sau là mô hình hóa sai. |
| Q16 | 31 Use Case có quá nhiều cho đồ án? | 27 MUST, 3 SHOULD, 1 COULD. Mỗi MUST tương ứng ít nhất một FR MUST và một AC kiểm được (mục 7). Sơ đồ tổng quan để định hướng, 6 sơ đồ nhóm để đọc chi tiết. |
| Q17 | Điểm mở rộng của thanh toán VNPay nằm ở đâu trong luồng đặt hàng? | Sau bước 8 của UC10, khi đơn `PENDING_PAYMENT` đã commit ("Đơn VNPay đã tạo"). Không lần thử thanh toán nào được tạo trước khi có đơn; nếu tạo liên kết lỗi, đơn vẫn chờ và khách tự khởi động UC12 (BR-CHK-05/07, U-05). |

---

## 10. Vấn đề còn mở

| Mã | Nội dung | Ảnh hưởng Use Case | Xử lý |
|---|---|---|---|
| O-11 | Thực thể Tác giả riêng | Không đổi Use Case (UC07, UC17) | **Đã chốt ở Phase 04:** authors + book_authors (ERD_SPECIFICATION.md E-01) |
| O-06 | Chữ ký `querydr` | UC31 — **NOT VERIFIED** (chưa có credentials sandbox; không dùng kết quả giả) | Kiểm bằng một lần gọi sandbox trước thiết kế API chi tiết |
| O-04 | Tài khoản Gmail | UC01, UC02, UC04, UC29 | Phase 06 |
| O-05 | Công nghệ seminar | Chưa biết | UNKNOWN |
| D-UC-1 | Sơ đồ tổng quan còn 2 giao cắt đường nối | Chỉ thẩm mỹ; sơ đồ nhóm không có giao cắt | **Architect chấp nhận** ở Phase 03 |
| D-UC-2 | PDF Use Case | Đã dựng lại từ cùng SVG với PNG | Xem kết quả kiểm tra PDF trong báo cáo bàn giao Phase 04 |
| D-UC-3 | File draw.io | Sinh từ cùng hình học với PNG; mỗi PNG nhúng trang draw.io tương ứng | Người duyệt mở `.drawio` để chỉnh sửa khi cần |
