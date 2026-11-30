# BookStore3P — Kiểm định miền nghiệp vụ và hệ thống (Phase 01)

> **Trạng thái:** đã được Architect chấp thuận định hướng ở Phase 02; quyết định cuối ghi ở mục 13.5–13.6.
>
> **Cách đọc (sau Phase 02):** tài liệu này là **hồ sơ kiểm định lịch sử**. Mục 1–12 và 14–16 mô tả hiện trạng và đề xuất tại thời điểm Phase 01/01.1; các mục có nhãn **[LỊCH SỬ]** đã được thay thế. Phạm vi mục tiêu, quy tắc, mức ưu tiên và Use Case chính thức nằm ở [`BUSINESS_RULES.md`](BUSINESS_RULES.md) và [`USE_CASE_SPECIFICATION.md`](USE_CASE_SPECIFICATION.md). Kết quả tái hiện lỗi `REPRO-01…12` vẫn là bằng chứng hiện trạng hợp lệ của baseline `dc88e72`. Quy tắc chính thức nằm ở [`BUSINESS_RULES.md`](BUSINESS_RULES.md); khi hai tài liệu khác nhau, `BUSINESS_RULES.md` có hiệu lực.
> **Ngày:** 30/11/2026 · **Baseline được kiểm định:** commit `dc88e72`.
> Tài liệu chỉ phân tích và đề xuất. Source code, schema và sơ đồ chính thức không thay đổi.
>
> **Thay đổi ở Phase 01.1** (không chạy lại audit):
> - Đối chiếu 8 ảnh đề mẫu và phiếu chấm trong `SAMPLE & RUBRICS/` (mục 12).
> - Cập nhật quyết định D-01 → D-15 theo điều chỉnh của Architect, bổ sung D-16 → D-20 (mục 13).
> - Thêm đề xuất email qua Gmail SMTP (mục 13.3).
> - Nâng chống giữ và hoàn kho sai lên MUST/P0 (mục 6.B, 7, 11).
> - Thứ tự Phase mới: Business Rules → Use Case → ERD → Microservices → Design Review Gate → Code (mục 16).

## 0. Phương pháp và quy ước

**Đã làm**
- Đọc `PROPOSAL.md`, `ANALYSIS.md`, `DESIGN_DECISIONS.md`, `REST_API_Design.md`, `TESTING.md`, phần Q&A trong file Word giải thích dự án, 3 sơ đồ (PNG và nguồn Draw.io).
- Đọc model, schema, router và client của 5 service; kiểm tra các điểm liên quan ở frontend, Nginx, Compose, dashboard Grafana.
- Tái hiện 12 tình huống (`REPRO-01` … `REPRO-12`) trên một stack tạm: project riêng, database đặt trên `tmpfs` (mất khi tắt), khóa VNPay giả. Không đụng dữ liệu có sẵn.
- Lần chạy đầu của `REPRO-08` và `REPRO-11` hỏng do script kiểm định tạo lại container database; đã sửa script và chạy lại.

**Các kịch bản tái hiện**

| Mã | Các bước | Kết quả quan sát |
|---|---|---|
| REPRO-01 | Thêm sách giá 100.000đ vào giỏ, xem giỏ; Admin đổi giá 180.000đ; đặt COD | `201`, `subtotal` = 180.000đ |
| REPRO-02 | Giỏ 2 sách; Admin ngừng bán 1; xem giỏ; đặt hàng | Giỏ chỉ hiện 1 dòng; `409 BOOK_INACTIVE` |
| REPRO-03 | Giỏ 1 sách × 2; gửi đồng thời 2 `POST /orders` khác key; lặp 6 lần | 6/6 lần tạo 2 đơn, trừ 4 cuốn |
| REPRO-04 | Đặt với giỏ rỗng (key thành `FAILED`); thêm sách × 2; gửi đồng thời 2 request cùng key; lặp 6 lần | 4/6 lần tạo 2 đơn |
| REPRO-05 | Đơn COD; Admin `confirm-cod` ngay; khách hủy | Đơn `CANCELLED/PAID`, payment `PAID`, kho trả lại |
| REPRO-06 | Đơn VNPay; khách hủy; gửi IPN thành công có chữ ký đúng | `RspCode 02`; payment `CANCELLED` |
| REPRO-07 | Đơn VNPay đã trả; đưa vận đơn tới `RETURNED` | Đơn `CANCELLED/PAID`, payment `PAID` |
| REPRO-08 | Đơn VNPay; dừng `shipping-service`; gửi IPN thành công; bật lại; gửi IPN lần nữa | `00` rồi `02`; đơn `CONFIRMED/PAID`; vận đơn `404` |
| REPRO-09 | Từ mạng nội bộ: `reserve` 2 lần cùng mã; `release` mã chưa từng giữ ×5; `release` mã đã giữ ×50 | Tồn: 10 → 8 → 6 → 11 → 61 |
| REPRO-10 | Gọi `GET /shipments/track/{mã}` không đăng nhập | `200`, có tên, SĐT, địa chỉ, `user_id`, `order_id` |
| REPRO-11 | Đơn 3 cuốn; tạm dừng `shipping-service`; đặt hàng; kill `order-service`; bật lại; gửi lại cùng key | Tồn 10 → 7, 0 đơn, `409 ORDER_IN_PROGRESS` |
| REPRO-12 | Đơn VNPay chưa trả; xem giỏ, tồn, chi tiết đơn, `payment_url` | Giỏ rỗng; tồn 10 → 9; chi tiết đơn không có `payment_url`; host `sandbox.vnpaytest.vn` |

**Mức độ chắc chắn**

| Nhãn | Ý nghĩa |
|---|---|
| **Lỗi xác nhận** | Đã tái hiện khi chạy, hoặc suy ra tất định từ code/tài liệu |
| **Rủi ro tiềm ẩn** | Có đường dẫn lỗi trong code nhưng chưa tái hiện |
| **Thiếu quy tắc** | Hệ thống chưa quyết định phải xử lý thế nào |

**Ưu tiên:** `P0` sai tiền, sai kho hoặc chặn demo · `P1` giảng viên dễ bắt lỗi · `P2` hoàn thiện.

**Trạng thái yêu cầu:** Implemented · Verified · Partially Implemented · Simulated · Sandbox · Not Verified · Missing · Out of Scope.

---

## 1. Executive Summary

1. **Đề tài hợp lý** với môn SOA: nhà sách trực tuyến B2C có đủ bốn miền nghiệp vụ tách được thành service, có giao tiếp liên service thật, có tích hợp ngoài và có giao dịch phân tán để bàn luận.
2. **Luồng thuận (happy path) chạy được** và có nền tảng tốt: giá và phí ship do server quyết định, khóa dòng chống bán lố, snapshot đơn hàng, chặn IDOR, database-per-service được ép bằng quyền.
3. **Chưa đủ sức bảo vệ.** Các nhánh ngoại lệ liên quan tiền, kho và vận đơn có lỗi đã tái hiện:
   - Đơn đã hủy nhưng thanh toán vẫn `PAID` (hai đường khác nhau).
   - VNPay báo thành công sau khi khách hủy thì hệ thống không ghi nhận.
   - Đã thu tiền nhưng không có vận đơn và không có cách tạo lại.
   - Hai request đồng thời tạo hai đơn từ một giỏ.
   - Service chết giữa Saga làm mất tồn kho vĩnh viễn.
4. **Cấu hình VNPay trỏ sai domain:** `.env.example` dùng `sandbox.vnpaytest.vn`, tài liệu chính thức của VNPay dùng `sandbox.vnpayment.vn`.
5. **Tài liệu và sơ đồ chưa khớp nhau**, và vài câu trả lời vấn đáp soạn sẵn mô tả bảo đảm mà hệ thống không có.
6. **Khuyến nghị:** giữ 4 nhóm nghiệp vụ cốt lõi và 5 service nghiệp vụ hiện có. Nếu Architect duyệt email thật, thêm **Notification Service** là service hỗ trợ thứ sáu (mục 13.3). Không thêm message broker hay Kubernetes.
7. **Đối chiếu đề bài (Phase 01.1):** đề tài và cách phân nhóm khớp đề mẫu. Rủi ro điểm lớn nhất là chưa kiểm chứng ngrok: không có thì điểm tối đa 8.5, và mốc 8.0 trở lên yêu cầu truy cập được từ Internet.
8. **Thứ tự làm tiếp:** chốt quy tắc nghiệp vụ, rồi Use Case, ERD, Microservices; chỉ sửa code sau Design Review Gate.

---

## 2. Đánh giá sự phù hợp của đề tài

| Tiêu chí | Đánh giá |
|---|---|
| Có miền nghiệp vụ rõ ràng, thực tế | Đạt. Bán sách vật lý: danh mục, kho, giỏ, đơn, thanh toán, giao hàng |
| Phân rã service có lý do | Đạt phần lớn (mục 10). Auth là miền phụ trợ |
| Cần giao tiếp liên service | Đạt. Checkout đi qua 4 service |
| Cần xử lý nhất quán phân tán | Đạt, đây là điểm mạnh để trình bày, nhưng hiện cũng là điểm yếu |
| Tích hợp dịch vụ ngoài | VNPay Sandbox: có adapter, **chưa kiểm chứng với cổng thật** |
| Phạm vi vừa sức đại học | Đạt, nếu không mở rộng sang marketplace, đổi trả đầy đủ, kế toán |

**Mô hình kinh doanh đề xuất:** B2C, một nhà sách bán trực tiếp sách vật lý, một kho tập trung, thanh toán COD hoặc VNPay Sandbox, vận chuyển mô phỏng. Mô hình này phù hợp và không cần đổi.

**Cách phân bốn nhóm cốt lõi** (Catalog & Inventory · Cart & Order · Payment · Shipping) là hợp lý. Auth/Profile là chức năng hỗ trợ, đúng. Tìm kiếm có thể giải thích là một phần của Catalog.

**Đối chiếu đề mẫu (Phase 01.1):**
- Đề mẫu yêu cầu **ít nhất bốn** nghiệp vụ cốt lõi và khuyên làm tốt 3–4 nghiệp vụ hơn là nhiều chức năng dở dang. BookStore3P có đúng bốn.
- Gợi ý cho miền E-commerce là *Product Management, Shopping Cart, Order Management, Payment*. BookStore3P gộp giỏ và đơn, tách vận chuyển thành nghiệp vụ riêng, giống gợi ý cho Food Ordering (*… Order Management, Payment, Delivery*). Cách tách này giải thích được: giỏ chỉ là tiền đề của đơn, còn giao hàng có vòng đời và dữ liệu riêng.
- Đề mẫu xếp đăng ký, xác thực, JWT, **quên mật khẩu**, tìm kiếm, hồ sơ, **email notification**, logging, tài liệu API vào chức năng hỗ trợ.
- Gợi ý cho miền Library là *Borrowing, Returning, Fine Management*. Đây là miền khác, không áp dụng cho nhà sách bán lẻ.

---

## 3. Tham chiếu nghiệp vụ thực tế

### 3.1. Giới hạn nguồn

`fahasa.com` trả **HTTP 403** cho cả 7 URL được giao khi truy cập tự động. Không thử lách chặn. Thông tin dưới đây lấy **gián tiếp qua bản tóm tắt của công cụ tìm kiếm**, độ tin cậy thấp hơn đọc trực tiếp. Chủ dự án nên mở bằng trình duyệt và lưu ảnh để đối chiếu.

### 3.2. Quan sát được (gián tiếp)

| Chủ đề | Ghi nhận | Nguồn |
|---|---|---|
| Thuộc tính sách | Mã hàng, ISBN, tác giả, NXB, nhà cung cấp, năm xuất bản, ngôn ngữ, trọng lượng, kích thước, số trang, hình thức bìa | Trang sản phẩm trên fahasa.com |
| Đổi trả | Đa số ngành hàng đổi trả trong 30 ngày; có ngành hàng không áp dụng | [fahasa.com/doi-tra-hang](https://www.fahasa.com/doi-tra-hang) |
| Phí đổi trả | Lỗi do người bán thì người bán chịu; khách đổi ý thì không hoàn phí vận chuyển | [fahasa.com/doi-tra-hang](https://www.fahasa.com/doi-tra-hang) |
| Giao thất bại | Sau 3 lần liên hệ không thành công thì hủy đơn; tiền hoàn trừ phí vận chuyển phát sinh | [Phương thức vận chuyển](https://www.fahasa.com/phuong-thuc-van-chuyen-mobile) |
| Giao chậm | Khách không còn nhu cầu có thể được hủy, hoàn tiền sau vài ngày làm việc | như trên |
| Đặt hàng, COD, đồng kiểm | **Không lấy được** | — |

Không suy đoán gì về kiến trúc hay database của FAHASA.

### 3.3. Quy tắc từ tài liệu VNPay (đọc trực tiếp, bị cắt một phần)

Nguồn: [sandbox.vnpayment.vn — tài liệu thanh toán PAY](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html)

- URL thanh toán sandbox: `https://sandbox.vnpayment.vn/paymentv2/vpcpay.html`.
- Return URL chỉ kiểm tra chữ ký và hiển thị; cập nhật đơn thực hiện ở IPN. *(Dựa trên phần tóm tắt, chưa đọc nguyên văn.)*
- IPN dùng `GET`, cần SSL. `RspCode` `00`, `02` làm VNPay ngừng gọi; mã khác hoặc timeout thì gọi lại, tối đa 10 lần, cách nhau 5 phút.
- `vnp_TxnRef` không trùng trong ngày; `vnp_ExpireDate` bắt buộc.
- Có API truy vấn và hoàn tiền (trang riêng, chưa đọc).

### 3.4. Địa giới hành chính

Từ 01/07/2025 Việt Nam bỏ cấp huyện và còn 34 đơn vị cấp tỉnh ([VCCI](https://www.vcci.com.vn/tin-tuc/ket-thuc-hoat-dong-cua-don-vi-hanh-chinh-cap-huyen-tu-ngay-1-7-2025), [Báo Chính phủ](https://en.baochinhphu.vn/historic-milestone-in-modern-viet-nam-111250701123506887.htm)). Hệ thống vẫn bắt buộc `district` và bảng vùng phí còn tên tỉnh đã sáp nhập.

### 3.5. Phân biệt bốn loại yêu cầu

| Nghiệp vụ | Thực tế quan sát | Rubric | BookStore3P hiện có | Đề xuất |
|---|---|---|---|---|
| Tìm/xem sách | Nhiều thuộc tính | Chức năng | Có, ít thuộc tính hơn | Giữ; thêm hình thức bìa nếu còn thời gian |
| Đặt hàng COD/online | Có | Chức năng, tích hợp | Có | Giữ, sửa ngoại lệ |
| Hủy đơn | Có điều kiện | Nghiệp vụ | Có, thiếu hủy đơn đã trả tiền | Thêm hủy kèm hoàn tiền thủ công |
| Giao thất bại | Thử lại nhiều lần rồi hủy | Nghiệp vụ | Một bước `RETURNED` | Thêm bước nhận hàng hoàn |
| Đổi trả sau giao | Có (30 ngày) | Không thấy yêu cầu | Không có | Ngoài phạm vi, ghi rõ chính sách |

---

## 4. Phạm vi nghiệp vụ đề xuất

**Mục tiêu kinh doanh**
- Khách tìm, mua và theo dõi đơn sách trực tuyến.
- Nhà sách không bán quá tồn, không thất thoát kho, tiền thu khớp với đơn.
- Quản trị viên xử lý được mọi đơn đến trạng thái kết thúc, kể cả khi lỗi.

**Mục tiêu học thuật:** thể hiện phân rã theo miền, database-per-service, Saga có bù trừ, idempotency, tích hợp ngoài, giám sát.

**Stakeholder**

| Stakeholder | Quan tâm |
|---|---|
| Khách vãng lai, Khách hàng | Giá đúng, còn hàng, theo dõi được đơn, tiền không mất |
| Quản trị viên (chủ nhà sách) | Kho đúng, đơn không kẹt, đối soát được |
| VNPay (hệ thống ngoài) | Callback đúng hợp đồng |
| Giảng viên | Nghiệp vụ, sơ đồ, kiến trúc nhất quán |
| Nhóm phát triển | Phạm vi làm được |

**System boundary:** bên trong là web UI, gateway, 5 service, 5 database, giám sát. Bên ngoài là VNPay, ngrok (hạ tầng truy cập) và đơn vị vận chuyển (mô phỏng bởi Shipping Service, Admin nhập trạng thái).

| Trong phạm vi | Ngoài phạm vi |
|---|---|
| Danh mục, tồn kho một kho | Nhiều kho, nhà cung cấp, phiếu nhập kế toán |
| Giỏ, đặt hàng, hủy đơn | Marketplace, nhiều người bán |
| COD, VNPay Sandbox, hoàn tiền **thủ công có ghi nhận** | Hoàn tiền tự động qua API production |
| Vận chuyển mô phỏng, hàng hoàn về kho | Tích hợp hãng vận chuyển thật |
| Admin, Customer, Guest | Vai trò thủ kho, kế toán, shipper |
| Chính sách đổi trả được công bố bằng văn bản | Quy trình đổi trả sau khi đã giao |
| — | Khuyến mãi/voucher, đánh giá, gợi ý, ebook |

**Giả định:** một tiền tệ VND, số nguyên; một gói hàng cho mỗi đơn; sách là hàng mới, không theo số seri từng cuốn; Admin nhập đúng trạng thái vận chuyển.

**Ràng buộc:** đồ án đại học; Docker Compose một máy; không Kafka/Kubernetes; VNPay chỉ sandbox; IPN cần URL công khai.

**Quyết định cần chủ dự án phê duyệt:** xem mục 13.

---

## 5. Kiểm kê chức năng hiện tại

| Nhóm | Chức năng | Trạng thái | Căn cứ |
|---|---|---|---|
| Hỗ trợ | Đăng ký, đăng nhập, hồ sơ, sổ địa chỉ | Verified | TC-02, TC-03 |
| Hỗ trợ | Đăng xuất | Implemented (chỉ phía client, token vẫn hiệu lực) | `auth/routers/auth.py` |
| Hỗ trợ | Khóa tài khoản | Missing (có cột `is_active`, không có API đổi) | |
| Catalog | Liệt kê, tìm, lọc, xem chi tiết | Verified | TC-04 |
| Catalog | Thêm/sửa/ngừng bán sách | Implemented; thêm đã Verified | TC-05 |
| Catalog | Thêm thể loại, NXB | Implemented | `catalog.py` |
| Catalog | **Sửa/xóa thể loại, NXB** | **Missing**, trong khi `ANALYSIS.md` UC-05 mô tả "chỉnh sửa" | không có route `PUT/DELETE` |
| Inventory | Điều chỉnh tồn, log | Verified (điều chỉnh) | TC-05 |
| Inventory | Giữ/trả kho theo đơn, chống bán lố | Verified | TC-14, TC-11 |
| Cart | Thêm/sửa/xóa/xem | Implemented, Verified một phần | TC-06 |
| Order | Đặt hàng COD | Verified | TC-06 |
| Order | Đặt hàng VNPay | Verified với callback mô phỏng | TC-08, TC-09 |
| Order | Idempotency tuần tự | Verified | TC-13 |
| Order | Idempotency đồng thời, khóa hết hạn | **Lỗi** | REPRO-03, 04, 11 |
| Order | Hủy đơn | Verified cho COD | TC-11 |
| Order | Admin đổi trạng thái | Implemented | `admin_orders.py` |
| Payment | URL VNPay, chữ ký, số tiền | Sandbox; chữ ký Verified, cổng thật Not Verified | TC-07 |
| Payment | Thu COD, đối soát | Partially Implemented (sai quy tắc) | REPRO-05 |
| Payment | Hoàn tiền | Missing | REPRO-06, 07 |
| Shipping | Tính phí 3 vùng, freeship ≥300.000đ | Implemented (Verified một vùng) | TC-06 |
| Shipping | Vận đơn, 5 bước, timeline | Simulated, Verified nhánh giao thành công | TC-06 |
| Shipping | Giao thất bại/hoàn hàng | Partially Implemented | REPRO-07 |
| Hạ tầng | Gateway, Docker Compose, Prometheus, Grafana | Verified (Phase 00.1A) | 10/10 healthy, 6/6 UP |
| Hạ tầng | Truy cập Internet qua ngrok | Not Verified | |

*"Verified" dựa trên 14 test E2E đạt ở Phase 00.1A (không chạy lại trong Phase 01) hoặc tái hiện trong Phase 01.*

---

## 6. Phân tích khoảng trống nghiệp vụ

### 6.0. Điểm mạnh cần giữ

- Giá bán và phí ship lấy ở server; client không gửi giá.
- `reserve` khóa dòng theo thứ tự ID, chống bán lố và giảm deadlock.
- Snapshot tên, ISBN, ảnh, đơn giá và địa chỉ trong đơn.
- Kiểm tra sở hữu đơn, thanh toán, địa chỉ, vận đơn theo `order_id`.
- `/internal/*` có token và bị gateway chặn.
- 5 database, 5 role, truy cập chéo bị từ chối.
- Kiểm tra chữ ký và số tiền VNPay; thiếu cấu hình thì từ chối an toàn.
- Vận đơn chỉ chuyển trạng thái theo bảng cho phép.
- Xóa mềm sách.

### 6.A. Book Catalog

| Câu hỏi | Hiện trạng | Đánh giá |
|---|---|---|
| Một `Book` là gì? | Một ấn bản bán được (SKU), có ISBN riêng, giá và tồn riêng | Hợp lý. Cần phát biểu rõ trong tài liệu |
| Định danh | UUID; ISBN `UNIQUE` 10–20 ký tự, không kiểm tra checksum | **Lỗi dữ liệu:** 51/60 ISBN mẫu sai checksum ISBN-13, trong khi tài liệu gọi là dữ liệu thực tế (P1) |
| Sách không có ISBN | Không đăng được | Chấp nhận, ghi thành giả định |
| Tác giả | Một chuỗi; 60 sách mẫu không có chuỗi đa tác giả | **Không cần** bảng `Authors` trong phạm vi này |
| Thể loại, NXB | Mỗi sách đúng một | Hợp lý, ghi thành giả định |
| Tái bản, bìa | Chỉ có `publish_year`; không có hình thức bìa | Mỗi tái bản/loại bìa là một bản ghi khác ISBN. Thêm `cover_type` là COULD. Ràng buộc `slug` duy nhất theo tên **chặn hai ấn bản cùng tên** (P1) |
| Giá, trạng thái | `original_price`, `sale_price`, `is_active`, `is_featured` | Hợp lý |
| Tìm/lọc | Từ khóa, thể loại, NXB, giá, sắp xếp, phân trang | Đủ. `include_inactive` công khai cho mọi người (P2) |
| Ngừng bán, xóa | `DELETE` chỉ đặt `is_active=false` | Đúng. Nhưng gây lỗi giỏ hàng (6.C) |
| Ảnh hưởng đơn cũ | Đơn dùng snapshot | Đúng |

### 6.B. Inventory

| Mã | Phát hiện | Loại | Ưu tiên |
|---|---|---|---|
| INV-1 | Chỉ có một con số `stock_quantity` = số **có thể bán**; trừ ngay khi đặt. Không có "tồn thực tế" và "đang giữ" | Quyết định cần giải thích | P1 |
| INV-2 | Đơn VNPay chưa trả giữ kho **vô thời hạn**; không có bộ hẹn giờ nào (REPRO-12) | Lỗi xác nhận | P0 |
| INV-3 | `reserve` không idempotent: gọi lại cùng `order_code` trừ lần nữa (10 → 8 → 6) | Lỗi xác nhận (API nội bộ) | **P0** (nâng ở 01.1) |
| INV-4 | `release` không kiểm tra đã từng `reserve` và tin số lượng bên gọi: mã không tồn tại làm 6 → 11; mã đã giữ 4 cuốn trả được 50 (11 → 61) | Lỗi xác nhận (API nội bộ) | **P0** (nâng ở 01.1) |
| INV-5 | Hoàn kho trùng cho cùng `order_code` đã được chặn bằng log `RELEASE` | Điểm mạnh | — |
| INV-6 | Admin `PUT /books/{id}` ghi đè tồn kho không khóa dòng, có thể mất cập nhật khi đang có đơn | Rủi ro tiềm ẩn | P1 |
| INV-7 | Không phân biệt nhập hàng với điều chỉnh; log không lưu người thao tác; lý do nhét vào `reference_code` | Thiếu quy tắc | P2 |
| INV-8 | Hàng hoàn được cộng kho ngay khi Admin bấm `RETURNED`, chưa nhận và kiểm hàng | Thiếu quy tắc | P0 |

Hai khách mua cuốn cuối: **xử lý đúng** (TC-14: 1 thành công, 5 nhận `409`).

### 6.C. Shopping Cart

| Mã | Phát hiện | Loại | Ưu tiên |
|---|---|---|---|
| CART-1 | Sách ngừng bán bị **ẩn khỏi giỏ** nhưng vẫn được đưa vào checkout → `409 BOOK_INACTIVE`; khách không thấy để xóa (REPRO-02) | Lỗi xác nhận | P0 |
| CART-2 | Giá đổi sau khi xem giỏ được áp dụng âm thầm: thấy 100.000đ, đơn ghi 180.000đ (REPRO-01) | Lỗi xác nhận / thiếu quy tắc | P0 |
| CART-3 | Giỏ bị xóa ngay khi tạo đơn VNPay, kể cả khi chưa trả (REPRO-12); thanh toán thất bại thì khách phải chọn lại | Thiếu quy tắc | P1 |
| CART-4 | Checkout xóa toàn bộ giỏ, kể cả dòng thêm trong lúc đang xử lý | Rủi ro tiềm ẩn | P2 |
| CART-5 | Sở hữu giỏ lấy từ JWT, thêm/sửa kiểm tra tồn | Điểm mạnh | — |

Đặt hàng thất bại thì giỏ được giữ nguyên (đúng).

### 6.D. Order Management

| Mã | Phát hiện | Loại | Ưu tiên |
|---|---|---|---|
| ORD-1 | Hai request đồng thời, khác `Idempotency-Key`, cùng một giỏ → **2 đơn, trừ kho gấp đôi** (REPRO-03: 6/6 lần) | Lỗi xác nhận | P0 |
| ORD-2 | Hai request đồng thời cùng một key đã `FAILED` → 2 đơn (REPRO-04: 4/6 lần) | Lỗi xác nhận | P0 |
| ORD-3 | `order-service` chết sau khi giữ kho → kho mất (10 → 7), không có đơn, gửi lại cùng key luôn `409 ORDER_IN_PROGRESS` (REPRO-11) | Lỗi xác nhận | P0 |
| ORD-4 | `idempotency_keys.expires_at` được ghi nhưng không nơi nào đọc | Lỗi xác nhận | P1 |
| ORD-5 | `reserve` timeout sau khi Catalog đã commit thì không bù trừ, vì cờ `inventory_reserved` chỉ bật khi có phản hồi (`orders.py:180-181`) | Rủi ro tiềm ẩn | P0 |
| ORD-6 | Lỗi khi hoàn kho/hủy thanh toán/hủy vận đơn bị nuốt (`orders.py:75-92`), không lưu, không thử lại | Rủi ro tiềm ẩn | P0 |
| ORD-7 | Đơn đã `PROCESSING` thì **không ai hủy được**, kể cả Admin khi phát hiện hỏng/thiếu sách | Thiếu quy tắc | P1 |
| ORD-8 | Chuyển `CONFIRMED` của Admin là nhánh không bao giờ xảy ra (cần `PENDING_PAYMENT` và đã `PAID`) | Lỗi thiết kế nhỏ | P2 |
| ORD-9 | Không có lịch sử chuyển trạng thái đơn (ai, khi nào) | Thiếu quy tắc | P1 |
| ORD-10 | Đơn chi tiết không trả `payment_url`, nên nút "Thanh toán VNPay" ở danh sách đơn không bao giờ hiện (`orders.js:263`); trang chi tiết lấy từ Payment nên có | Lỗi xác nhận | P2 |
| ORD-11 | Đóng gói là một nút đổi trạng thái; không ràng buộc với bàn giao vận chuyển | Chấp nhận được, ghi rõ | P2 |

Điều kiện đặt hàng, địa chỉ, snapshot và công thức `total = subtotal + shipping_fee` là hợp lý.

**Vòng đời đơn hiện tại**

```
PENDING_PAYMENT → CONFIRMED → PROCESSING → SHIPPING → DELIVERED
       └──────────────┴──────────→ CANCELLED ←── SHIPPING (RETURNED)
```

`CANCELLED` đang gộp ba tình huống khác nhau: hủy trước giao, thanh toán thất bại, giao thất bại.

### 6.E. Payment

| Mã | Phát hiện | Loại | Ưu tiên |
|---|---|---|---|
| PAY-1 | `.env.example` dùng domain `sandbox.vnpaytest.vn`; `.env` sinh ra dùng giá trị này (REPRO-12); tài liệu VNPay và Compose mặc định dùng `sandbox.vnpayment.vn` | Lỗi xác nhận | P0 |
| PAY-2 | Khách hủy đơn rồi VNPay báo thành công: trả `RspCode 02`, payment vẫn `CANCELLED`, **tiền đã thu không được ghi nhận** (REPRO-06) | Lỗi xác nhận | P0 |
| PAY-3 | Đơn VNPay đã trả, giao hoàn → đơn `CANCELLED`, payment `PAID`, không có trạng thái chờ hoàn tiền (REPRO-07) | Lỗi xác nhận | P0 |
| PAY-4 | Admin xác nhận thu COD **trước khi giao**, khách vẫn hủy được → `CANCELLED/PAID` (REPRO-05) | Lỗi xác nhận | P0 |
| PAY-5 | Giao thành công tự chuyển COD sang `PAID`, nên nút "Xác nhận thu COD" chỉ dùng được khi **chưa giao**: ý nghĩa đối soát bị đảo ngược | Lỗi nghiệp vụ | P0 |
| PAY-6 | Return URL thay đổi trạng thái thanh toán và đơn (`payments.py:19-94`), trái hướng dẫn VNPay | Lỗi xác nhận | P1 |
| PAY-7 | Nếu payment đóng cục bộ lỗi sau khi hủy đơn, IPN thành công sẽ nhận `99` lặp lại và không bao giờ được ghi nhận | Rủi ro tiềm ẩn | P0 |
| PAY-8 | Không tạo được lần thanh toán mới sau khi thất bại; URL hết hạn sau 15 phút nhưng đơn vẫn chờ | Thiếu quy tắc | P1 |
| PAY-9 | Không có chính sách và bản ghi hoàn tiền | Thiếu quy tắc | P0 |
| PAY-10 | Callback trùng trả `02`, không xử lý lần hai; số tiền được đối chiếu | Điểm mạnh | — |

**Phân biệt trạng thái:** đơn mô tả tiến trình giao hàng, thanh toán mô tả dòng tiền. Hai trạng thái đã tách, nhưng `orders.payment_status` là bản sao và có thể lệch `payments.status`.

**Quy tắc hoàn tiền đề xuất:** không gọi API hoàn tiền. Khi đơn đã trả bị hủy hoặc hoàn hàng, payment chuyển `REFUND_PENDING`; Admin hoàn ngoài hệ thống rồi ghi nhận `REFUNDED` kèm ghi chú. Giao diện và tài liệu ghi rõ "hoàn tiền thủ công, mô phỏng".

### 6.F. Shipping

| Mã | Phát hiện | Loại | Ưu tiên |
|---|---|---|---|
| SHP-1 | Shipping ngừng khi IPN về: đơn `CONFIRMED/PAID`, **không có vận đơn** sau khi service hồi phục; IPN lặp trả `02`; Admin chỉ đổi được sang `PROCESSING` (REPRO-08) | Lỗi xác nhận | P0 |
| SHP-2 | Tra cứu theo mã vận đơn không đăng nhập trả tên, SĐT, địa chỉ đầy đủ, `user_id`, `order_id` (REPRO-10) | Lỗi xác nhận | P0 |
| SHP-3 | Giao thất bại là một bước kết thúc: không thử giao lại, không phân biệt khách từ chối, không có bước nhận hàng về kho | Thiếu quy tắc | P1 |
| SHP-4 | Phí tính theo số cuốn, không dùng `weight_grams`; freeship theo `subtotal` | Chấp nhận, giải thích được | P2 |
| SHP-5 | Tỉnh là chuỗi tự do; gõ sai rơi vào vùng xa, phí cao | Rủi ro tiềm ẩn | P1 |
| SHP-6 | Địa chỉ 3 cấp và bảng vùng theo tỉnh cũ (mục 3.4) | Lỗi so với thực tế | P1 |
| SHP-7 | Giao COD thành công phụ thuộc đồng bộ chuỗi `shipping → order → payment`; Payment ngừng thì Admin không ghi được đã giao | Rủi ro tiềm ẩn | P1 |
| SHP-8 | Order được cập nhật trước khi vận đơn commit; commit lỗi thì lệch | Rủi ro tiềm ẩn | P2 |

Vận chuyển là **mô phỏng**: `carrier_name` cố định, Admin nhập trạng thái. Phải nói rõ khi bảo vệ.

### 6.G. Người dùng và quản trị

| Mã | Phát hiện | Loại | Ưu tiên |
|---|---|---|---|
| ADM-1 | RBAC ở backend cho mọi route quản trị (TC-02); chặn IDOR (TC-12) | Điểm mạnh | — |
| ADM-2 | Service ngoài Auth tin `role` trong token, không biết tài khoản bị khóa; token không thu hồi được | Rủi ro tiềm ẩn | P2 |
| ADM-3 | Đăng nhập không giới hạn số lần thử | Rủi ro tiềm ẩn | P1 |
| ADM-4 | Mật khẩu đăng ký tối thiểu 6 ký tự | Thiếu quy tắc | P2 |
| ADM-5 | Không cần thêm vai trò thủ kho, kế toán, shipper | Quyết định phạm vi | — |

| Quyền | Guest | Customer | Admin |
|---|---|---|---|
| Xem, tìm sách; tính phí ship | ✓ | ✓ | ✓ |
| Giỏ, đặt, hủy đơn của mình | — | ✓ | ✓ |
| Xem đơn/thanh toán/vận đơn | — | của mình | tất cả |
| Quản lý sách, kho, đơn, vận đơn, giao dịch | — | — | ✓ |
| Tra vận đơn theo mã | ✓ (đang lộ PII) | ✓ | ✓ |

---

## 7. Ma trận ngoại lệ nghiệp vụ

Trường mỗi tình huống: Domain · Trigger · Preconditions · Expected · Data · Service · Hiện có · Gap · Giải pháp · Priority · Acceptance test.

### EX-01 — Đặt hàng khi không đủ tồn
- **Domain:** Inventory · **Trigger:** số lượng trong giỏ > tồn lúc checkout · **Preconditions:** giỏ hợp lệ trước đó
- **Expected:** từ chối cả đơn, không trừ kho cuốn nào, giữ giỏ, chỉ rõ cuốn thiếu
- **Data:** `books`, `cart_items` · **Service:** Catalog, Order
- **Hiện có:** `409 INSUFFICIENT_STOCK`, rollback · **Gap:** không đáng kể (chưa có test đơn nhiều dòng)
- **Giải pháp:** giữ nguyên, thêm test · **Priority:** P2
- **Acceptance:** đơn 2 sách, 1 thiếu → `409`, tồn cả hai không đổi

### EX-02 — Hai khách tranh cuốn cuối
- **Domain:** Inventory · **Trigger:** checkout đồng thời · **Preconditions:** tồn = 1
- **Expected:** đúng một đơn thành công, tồn = 0 · **Data:** `books`, `inventory_logs` · **Service:** Catalog
- **Hiện có:** `FOR UPDATE` · **Gap:** không (Verified, TC-14)
- **Giải pháp:** giữ · **Priority:** — · **Acceptance:** TC-14

### EX-03 — Giá thay đổi khi đang checkout
- **Domain:** Cart/Order · **Trigger:** Admin đổi giá sau khi khách xem tổng tiền · **Preconditions:** khách ở trang thanh toán
- **Expected:** hệ thống báo giá mới và yêu cầu khách xác nhận lại
- **Data:** `orders`, `order_items` · **Service:** Order, Catalog
- **Hiện có:** dùng giá mới, không báo · **Gap:** lỗi xác nhận (REPRO-01)
- **Giải pháp:** client gửi `expected_total`; server so với tổng tính lại, khác thì `409 PRICE_CHANGED`, hoàn kho
- **Priority:** P0 · **Acceptance:** đổi giá giữa hai bước → `409`, không tạo đơn

### EX-04 — Đặt hàng trùng (bấm đúp, hai tab)
- **Domain:** Order · **Trigger:** hai request đồng thời · **Preconditions:** cùng giỏ
- **Expected:** đúng một đơn
- **Data:** `orders`, `idempotency_keys`, `books` · **Service:** Order
- **Hiện có:** replay tuần tự đúng (TC-13) · **Gap:** khác key tạo 2 đơn (REPRO-03)
- **Giải pháp:** khóa dòng `carts` (`SELECT … FOR UPDATE`) trong suốt việc tạo đơn, hoặc ràng buộc một checkout đang chạy cho mỗi user
- **Priority:** P0 · **Acceptance:** 2 request song song, 2 key → 1 `201`, 1 `409`

### EX-05 — Gửi lại sau khi thất bại
- **Domain:** Order · **Trigger:** nhiều request cùng key đã `FAILED` · **Preconditions:** lần đầu thất bại
- **Expected:** chỉ một request được xử lý lại
- **Data:** `idempotency_keys` · **Service:** Order
- **Hiện có:** đọc rồi ghi, không khóa · **Gap:** 2 đơn (REPRO-04)
- **Giải pháp:** chuyển `FAILED → IN_PROGRESS` bằng `UPDATE … WHERE status='FAILED'`, chỉ tiếp tục khi cập nhật được 1 dòng
- **Priority:** P0 · **Acceptance:** lặp 20 lần, không lần nào ra 2 đơn

### EX-06 — Thanh toán thất bại
- **Domain:** Payment · **Trigger:** `vnp_ResponseCode` ≠ `00` · **Preconditions:** đơn `PENDING_PAYMENT`
- **Expected:** payment `FAILED`, đơn đóng hoặc cho thử lại trong thời hạn, hoàn kho đúng một lần
- **Data:** `payments`, `orders`, `books` · **Service:** Payment, Order, Catalog
- **Hiện có:** hủy đơn và hoàn kho (TC-10) · **Gap:** không cho thử lại; giỏ đã xóa
- **Giải pháp:** quyết định D-09 · **Priority:** P1 · **Acceptance:** TC-10 + hành vi giỏ theo quyết định

### EX-07 — Callback trùng
- **Domain:** Payment · **Trigger:** IPN/Return lặp · **Preconditions:** payment đã chốt
- **Expected:** không đổi dữ liệu, trả mã đã xử lý
- **Data:** `payment_logs` · **Service:** Payment
- **Hiện có:** trả `02`, có khóa dòng · **Gap:** không (TC-08)
- **Giải pháp:** giữ · **Priority:** — · **Acceptance:** TC-08

### EX-08 — Hủy khi đang thanh toán, callback thành công đến muộn
- **Domain:** Payment/Order · **Trigger:** khách hủy rồi hoàn tất trên trang VNPay · **Preconditions:** đơn `PENDING_PAYMENT`
- **Expected:** ghi nhận đã thu tiền và đưa vào hàng chờ hoàn; không giao hàng
- **Data:** `payments`, `payment_logs`, `orders` · **Service:** Payment, Order
- **Hiện có:** trả `02`, payment `CANCELLED` · **Gap:** mất dấu tiền (REPRO-06)
- **Giải pháp:** callback hợp lệ báo thành công cho payment đã đóng → `REFUND_PENDING`, hiện trong trang quản trị
- **Priority:** P0 · **Acceptance:** hủy rồi gửi IPN `00` → `REFUND_PENDING`

### EX-09 — Bỏ dở thanh toán
- **Domain:** Order/Inventory · **Trigger:** khách đóng trang VNPay · **Preconditions:** đơn chờ thanh toán
- **Expected:** quá hạn thì tự hủy và trả kho
- **Data:** `orders`, `books`, `payments` · **Service:** Order
- **Hiện có:** không có · **Gap:** giữ kho vĩnh viễn (REPRO-12)
- **Giải pháp:** `orders.payment_expires_at` + tác vụ nền định kỳ trong Order Service
- **Priority:** P0 · **Acceptance:** đặt thời hạn ngắn khi test → đơn tự `CANCELLED`, kho phục hồi

### EX-10 — Hủy đơn đã thanh toán
- **Domain:** Order/Payment · **Trigger:** khách yêu cầu hủy · **Preconditions:** VNPay `PAID`, chưa bàn giao
- **Expected:** theo chính sách: cho hủy và ghi nhận hoàn tiền, hoặc từ chối kèm hướng dẫn liên hệ
- **Data:** `orders`, `payments` · **Service:** Order, Payment
- **Hiện có:** `409` cho cả khách và Admin · **Gap:** không ai hủy được dù chưa giao
- **Giải pháp:** Admin hủy được, payment → `REFUND_PENDING` · **Priority:** P0
- **Acceptance:** Admin hủy đơn `PAID` → kho trả, `REFUND_PENDING`, sau đó `REFUNDED`

### EX-11 — Giao thất bại, khách từ chối nhận
- **Domain:** Shipping · **Trigger:** không giao được · **Preconditions:** `OUT_FOR_DELIVERY`
- **Expected:** giao lại hoặc chuyển hoàn; chỉ cộng kho khi hàng về và còn bán được; xử lý tiền
- **Data:** `shipments`, `tracking_events`, `orders`, `books`, `payments` · **Service:** Shipping, Order
- **Hiện có:** `RETURNED` → hủy đơn, cộng kho ngay · **Gap:** REPRO-07; không kiểm hàng
- **Giải pháp:** `OUT_FOR_DELIVERY → DELIVERY_FAILED → (giao lại | RETURNING → RETURNED)`; cộng kho ở bước Admin xác nhận nhận hàng; VNPay → `REFUND_PENDING`
- **Priority:** P0 · **Acceptance:** kho chỉ tăng sau bước xác nhận nhận hàng

### EX-12 — Hoàn kho trùng hoặc sai
- **Domain:** Inventory · **Trigger:** gọi `release` lặp, sai mã, sai số lượng · **Preconditions:** token nội bộ
- **Expected:** chỉ trả đúng số đã giữ, đúng một lần
- **Data:** `books`, `inventory_logs` · **Service:** Catalog
- **Hiện có:** chặn lặp theo mã · **Gap:** mã lạ và số lượng thừa được chấp nhận (REPRO-09)
- **Giải pháp (cập nhật 01.1):** bản ghi giữ kho theo đơn, có trạng thái; `release` lấy số lượng từ bản ghi đó (quy tắc BR-INV ở mục 13.2)
- **Priority:** **P0** (nâng ở 01.1) · **Acceptance:** kịch bản REPRO-09 cho kết quả `[10, 8, 8, 8, 10]`

### EX-13 — Service lỗi/timeout trong lúc checkout
- **Domain:** Distributed · **Trigger:** Catalog/Shipping/Payment chậm hoặc ngừng · **Preconditions:** đang tạo đơn
- **Expected:** không mất kho, không có thanh toán mồ côi, khách biết trạng thái
- **Data:** tất cả · **Service:** Order
- **Hiện có:** bù trừ trong `except` · **Gap:** ORD-5, ORD-6; `create_payment` timeout có thể để lại payment mồ côi (chưa tái hiện)
- **Giải pháp:** lưu đơn `PENDING` **trước** khi gọi service khác; bù trừ theo trạng thái đã lưu; `release` an toàn khi gọi dù chưa chắc đã giữ
- **Priority:** P0 · **Acceptance:** tạm dừng từng service → không lệch kho sau khi hồi phục

### EX-14 — Đã thu tiền nhưng không tạo được vận đơn
- **Domain:** Shipping/Order · **Trigger:** Shipping ngừng khi IPN về · **Preconditions:** payment thành công
- **Expected:** đơn được đánh dấu chờ tạo vận đơn, tự thử lại hoặc Admin tạo lại
- **Data:** `orders`, `shipments` · **Service:** Order, Shipping
- **Hiện có:** `except: pass` (`order/routers/internal.py:73-75`) · **Gap:** REPRO-08
- **Giải pháp:** tác vụ nền tìm đơn `CONFIRMED` không có vận đơn + nút "Tạo vận đơn" (API tạo vận đơn đã idempotent theo `order_id`)
- **Priority:** P0 · **Acceptance:** sau khi bật lại Shipping, vận đơn xuất hiện

### EX-15 — Order Service chết giữa Saga
- **Domain:** Distributed · **Trigger:** container dừng sau `reserve` · **Preconditions:** đang tạo đơn
- **Expected:** khi khởi động lại phát hiện và bù trừ; khách đặt lại được
- **Data:** `idempotency_keys`, `books` · **Service:** Order
- **Hiện có:** không · **Gap:** REPRO-11
- **Giải pháp:** như EX-13, cộng bộ quét khóa `IN_PROGRESS` quá hạn
- **Priority:** P0 · **Acceptance:** giết service rồi bật lại → kho phục hồi, key dùng lại được

### EX-16 — Payment ngừng khi chốt giao COD
- **Domain:** Shipping/Payment · **Trigger:** Admin bấm `DELIVERED` · **Preconditions:** Payment không phản hồi
- **Expected:** ghi nhận đã giao; việc chốt tiền làm sau
- **Data:** `shipments`, `orders`, `payments` · **Service:** cả ba
- **Hiện có:** lỗi lan ngược, không ghi được (suy ra từ code) · **Gap:** rủi ro tiềm ẩn
- **Giải pháp:** tách thu tiền COD thành bước đối soát riêng · **Priority:** P1
- **Acceptance:** dừng Payment vẫn cập nhật được `DELIVERED`

### EX-17 — Sách ngừng bán khi còn trong giỏ
- **Domain:** Cart · **Trigger:** Admin ngừng bán · **Preconditions:** sách trong giỏ
- **Expected:** vẫn hiện, đánh dấu "ngừng bán", cho xóa, không tính tiền
- **Data:** `cart_items` · **Service:** Order
- **Hiện có:** ẩn dòng · **Gap:** REPRO-02
- **Giải pháp:** trả dòng kèm cờ `unavailable` · **Priority:** P0
- **Acceptance:** khách thấy và xóa được, sau đó checkout thành công

### EX-18 — Thu COD sai thời điểm rồi hủy
- **Domain:** Payment · **Trigger:** Admin xác nhận thu trước khi giao · **Preconditions:** đơn COD `CONFIRMED`
- **Expected:** không cho xác nhận trước khi `DELIVERED`
- **Data:** `payments`, `orders` · **Service:** Payment, Order
- **Hiện có:** cho phép · **Gap:** REPRO-05
- **Giải pháp:** Order từ chối khi đơn chưa `DELIVERED`; quyết định D-06 · **Priority:** P0
- **Acceptance:** xác nhận sớm → `409`

### EX-19 — Admin sửa tồn kho khi đang có đơn
- **Domain:** Inventory · **Trigger:** `PUT /books` đặt tồn tuyệt đối trong lúc `reserve` · **Preconditions:** đồng thời
- **Expected:** không mất cập nhật · **Data:** `books` · **Service:** Catalog
- **Hiện có:** không khóa dòng · **Gap:** rủi ro tiềm ẩn
- **Giải pháp:** bỏ `stock_quantity` khỏi `PUT`, chỉ dùng `PATCH …/inventory` (đã khóa) · **Priority:** P1
- **Acceptance:** `PUT` không còn đổi được tồn

### EX-20 — VNPay chưa cấu hình
- **Domain:** Payment · **Trigger:** khách chọn VNPay · **Preconditions:** khóa VNPay trống hoặc là giá trị giữ chỗ
- **Expected:** từ chối VNPay, không mất kho, giữ giỏ, COD vẫn chạy
- **Data:** `orders`, `books`, `payments` (không đổi sau khi từ chối) · **Service:** Payment, Order
- **Hiện có:** `409 VNPAY_NOT_CONFIGURED` · **Gap:** giao diện vẫn hiện lựa chọn VNPay
- **Giải pháp:** ẩn/vô hiệu lựa chọn · **Priority:** P2
- **Acceptance:** Verified ở Phase 00.1A

---

## 8. Rà soát sơ bộ Use Case

### 8.1. Hai nguồn khác nhau

| Nguồn | Nội dung |
|---|---|
| `01_usecase_diagrams.drawio`, trang 1 | **14** use case; có "UC-14: Thu thập Metrics" và actor Prometheus & Grafana; đăng ký + đăng nhập gộp |
| `01. Use Case Tong Quan.drawio.png` | **15** use case, khớp `ANALYSIS.md` |

PNG có **nhúng nguồn Draw.io** (mở trực tiếp PNG bằng draw.io là sửa được). File `.drawio` trong repo là bản cũ. Tương tự với sơ đồ kiến trúc; file `02_microservices_architecture.drawio` mà `ANALYSIS.md` nhắc không tồn tại, nội dung của nó nằm trong PNG.

### 8.2. Vấn đề UML và nghiệp vụ (theo bản PNG)

| # | Vấn đề | Mức |
|---|---|---|
| U-1 | Khung bên trong chia theo **service**: trộn kiến trúc vào mô hình yêu cầu | P1 |
| U-2 | UC-14 "Tính phí vận chuyển" là bước nội bộ, không phải mục tiêu của actor; bản `.drawio` còn nối khách trực tiếp | P1 |
| U-3 | UC-11 không có association với Khách hàng trên sơ đồ, trong khi đặc tả ghi Khách hàng tham gia | P1 |
| U-4 | `«extend»` UC-11 → UC-07 không khai báo extension point/điều kiện; không có use case "thanh toán lại" | P2 |
| U-5 | Customer kế thừa Guest nên thừa hưởng cả "Đăng ký tài khoản" | P2 |
| U-6 | "Đăng nhập & Đăng xuất" gộp hai mục tiêu | P2 |
| U-7 | UC-15 "Tạo & cập nhật vận đơn": Admin không tạo vận đơn, hệ thống tự tạo | P1 |
| U-8 | UC-12 gộp "thu COD" và "đối soát", mâu thuẫn với việc tự chốt khi giao | P0 |
| U-9 | UC-09 đưa hành vi hệ thống ("hoàn kho tự động") vào tên | P2 |
| U-10 | Thiếu: xử lý giao thất bại/hàng hoàn, xử lý hoàn tiền, thanh toán lại, hủy đơn quá hạn (actor Thời gian) | P0 |
| U-11 | Tra vận đơn theo mã mở cho cả khách vãng lai nhưng sơ đồ chỉ cho Khách hàng | P2 |
| U-12 | Đặc tả thiếu postcondition khi thất bại; luồng ngoại lệ chủ yếu là mã HTTP, chưa phải hành vi nghiệp vụ | P1 |

### 8.3. Danh sách use case mục tiêu (đề xuất, chưa vẽ) — [LỊCH SỬ] thay bằng `USE_CASE_SPECIFICATION.md`

| Mã mới | Tên | Actor chính | Ghi chú |
|---|---|---|---|
| UC01 | Đăng ký tài khoản | Khách vãng lai | |
| UC02 | Đăng nhập | Khách vãng lai, Admin | Đăng xuất mô tả trong đặc tả |
| UC03 | Tìm kiếm và xem sách | Khách vãng lai, Khách hàng | |
| UC04 | Quản lý hồ sơ và địa chỉ | Khách hàng | |
| UC05 | Quản lý giỏ hàng | Khách hàng | |
| UC06 | Đặt hàng | Khách hàng | Phí ship là một bước |
| UC07 | Thanh toán đơn qua VNPay | Khách hàng; VNPay (phụ) | Gồm thanh toán lại; `«extend»` UC06 có điều kiện |
| UC08 | Theo dõi đơn hàng và giao hàng | Khách hàng | Gộp lịch sử đơn và tracking |
| UC09 | Hủy đơn hàng | Khách hàng | |
| UC10 | Quản lý danh mục sách | Admin | Sách, thể loại, NXB |
| UC11 | Nhập và điều chỉnh tồn kho | Admin | |
| UC12 | Xử lý và đóng gói đơn | Admin | Gồm Admin hủy đơn |
| UC13 | Cập nhật tiến trình giao hàng | Admin | Đơn vị vận chuyển mô phỏng |
| UC14 | Xử lý giao thất bại và hàng hoàn | Admin | Mới |
| UC15 | Xử lý hoàn tiền | Admin | Mới, thủ công |
| UC16 | Đối soát giao dịch và tiền COD | Admin | |
| UC17 | Hủy đơn quá hạn thanh toán | Thời gian | Mới |
| UC18 | Xác minh email | Khách hàng | Mới (01.1), nếu duyệt D-16/D-17 |
| UC19 | Đặt lại mật khẩu | Khách vãng lai | Mới (01.1), nếu duyệt D-16/D-17; đề mẫu xếp là chức năng hỗ trợ |

Giám sát, kiểm thử, tính phí, tạo vận đơn, hoàn kho **không** là use case.

---

## 9. Rà soát sơ bộ ERD

### 9.1. Độ khớp

Nguồn `erd.drawio` và PNG **trùng nội dung**. So với model:

| # | Sai lệch / vấn đề | Mức |
|---|---|---|
| E-1 | `books.publish_year`, `pages`, `cover_url` là `NOT NULL` trong model nhưng ERD không ghi `[NN]` | P2 |
| E-2 | ERD ghi loại sự kiện `RETURN / IPN`; model là `RETURN_CALLBACK`, `IPN_CALLBACK`, và còn `CANCEL`, `SIGNATURE_INVALID` | P2 |
| E-3 | "Tối đa một địa chỉ mặc định" chỉ do code, database không ép | P1 |
| E-4 | Ký hiệu quan hệ là nhãn chữ "1 : 0..N", không dùng crow's foot hay multiplicity ở hai đầu | P1 |
| E-5 | Quan hệ logic `user_id` của `shipments`, `payments`, `idempotency_keys` và `idempotency_keys.order_id` chỉ ghi chú, không vẽ | P2 |
| E-6 | Không phân biệt thực thể nghiệp vụ với bảng kỹ thuật (`idempotency_keys`, `payment_logs`) | P2 |
| E-7 | Ký hiệu "1 : 1..N" (đơn–dòng đơn, vận đơn–sự kiện, payment–log) không được database bảo đảm | P2 |

### 9.2. Đánh giá 15 bảng

| Bảng | Ý nghĩa | Cần? | Ghi chú về khóa, ràng buộc |
|---|---|---|---|
| `users` | Tài khoản | Có | `email` UQ; `CHECK role`; `phone` NULL được |
| `addresses` | Sổ địa chỉ | Có | Thiếu unique một phần cho `is_default`; `district` theo mô hình cũ |
| `categories`, `publishers` | Danh mục | Có | `name`, `slug` UQ |
| `books` | Ấn bản bán được | Có | Có CHECK giá và tồn; `slug` UQ gây chặn trùng tên |
| `inventory_logs` | Sổ biến động kho | Có | Thiếu UQ cho `RESERVE/RELEASE`, thiếu người thao tác; không CHECK `after = before + change` |
| `carts` | Giỏ của một user | Chấp nhận | `user_id` UQ; có thể gộp vào `cart_items`, giữ cho rõ |
| `cart_items` | Dòng giỏ | Có | UQ `(cart_id, book_id)`, CHECK > 0 |
| `orders` | Đơn hàng | Có | Thiếu `CHECK total = subtotal + shipping_fee`, CHECK tiền ≥ 0, hạn thanh toán |
| `order_items` | Dòng đơn + snapshot | Có | Thiếu CHECK `line_total = unit_price * quantity` |
| `idempotency_keys` | Kỹ thuật | Có | `expires_at` không dùng |
| `shipments` | Vận đơn | Có | `order_id` UQ (1 đơn tối đa 1 vận đơn); nhiều lần giao ghi bằng sự kiện |
| `tracking_events` | Hành trình | Có | `status` không có CHECK |
| `payments` | Giao dịch | Có | 1 đơn – nhiều payment về mô hình, nghiệp vụ hiện chỉ tạo 1 |
| `payment_logs` | Nhật ký cổng | Có | `payment_id` NN nên callback không khớp giao dịch không được lưu |

**Chuẩn hóa:** trong từng database đạt gần 3NF. Dư thừa có chủ đích: snapshot đơn, `order_code`/`user_id` ở Shipping và Payment, `orders.payment_status`. `orders.inventory_released` là cờ Saga.

**Sở hữu dữ liệu:** mỗi bảng thuộc một service; tham chiếu chéo bằng UUID, không có FK. Đúng. Cần nói rõ hệ quả: toàn vẹn tham chiếu do ứng dụng bảo đảm; sách chỉ xóa mềm nên `book_id` không bị treo.

### 9.3. Thay đổi đề xuất (ưu tiên phương án đơn giản) — [LỊCH SỬ] thay bằng `BUSINESS_RULES.md` mục 12

| Đề xuất | Nghiệp vụ | Nếu không có | Phương án đơn giản nhất | Ảnh hưởng |
|---|---|---|---|---|
*Bảng dưới đã cập nhật ở Phase 01.1. Hai đề xuất cũ bị thay: "chỉ thêm unique index cho `inventory_logs`" và "không thêm bảng refund". Lý do: Architect yêu cầu giữ kho phải phục hồi được, và hoàn tiền phải ghi số tiền, lý do, người xử lý, thời gian.*

| Đề xuất | Nghiệp vụ | Nếu không có | Vì sao không đơn giản hơn | Ảnh hưởng |
|---|---|---|---|---|
| **Mới** `catalog_db.stock_reservations` (một dòng cho mỗi sách của một đơn, UQ `(reference_code, book_id)`, `quantity`, `unit_price`, `status`) | BR-INV-01…07 | Không biết đơn đã giữ gì; giữ/trả trùng; không trả lời lại được `reserve` | Unique index trên log chặn được trùng nhưng không cho biết trạng thái hiện tại (đã trả, đã xuất kho) | Catalog, ERD |
| **Mới** `payment_db.refunds` (0..1 cho mỗi payment) | BR-REF-01…05 | Tiền đã thu mất dấu, không truy vết người hoàn | Vài cột trên `payments` cũng được, nhưng một thực thể riêng tách rõ yêu cầu hoàn với giao dịch thu | Payment, admin UI, ERD |
| `payments` thành **các lần thử** của một đơn; UQ một phần `(order_id) WHERE status='PENDING'` | BR-PAY-01…07 | Thu tiền trùng, không thanh toán lại được | Quan hệ 1–N đã có, chỉ cần quy tắc và index | Payment, ERD |
| Trạng thái COD `COLLECTED`, `SETTLED` + `settled_at`, `settled_by`, `settlement_ref` | BR-COD-01…04 | Trộn "khách đã trả" với "nhà sách đã nhận tiền" | Cột trên `payments`, không thêm bảng | Payment |
| `orders.payment_expires_at`, `orders.customer_email` (snapshot từ JWT) | BR-PAY, Email | Giữ kho vĩnh viễn; không biết gửi email cho ai | Hai cột | Order |
| `orders` thêm trạng thái `CREATING`, `DELIVERY_FAILED`, `RETURNED` | EX-11, 13, 15 | Không phục hồi được Saga; mọi thứ gộp `CANCELLED` | Mở rộng CHECK | Order, sơ đồ trạng thái |
| `order_db.outbox_events` | Gửi lệnh bù trừ và email bền vững | Lệnh bị nuốt khi service khác ngừng | Ghi cùng transaction với đơn; một worker đọc | Order |
| Bảng `order_status_history` | Truy vết, khiếu nại | Không biết ai hủy, khi nào | Có thể bỏ nếu thiếu thời gian (SHOULD) | Order |
| `users.email_verified_at` + bảng `auth_tokens` (mục đích, hash, hạn, đã dùng) | Xác minh email, quên mật khẩu | Không làm được hai chức năng này | Một bảng chung cho hai loại token | Auth |
| **Mới** `notification_db.notifications` | Email (mục 13.3) | Không chống gửi trùng, không thử lại | Chỉ cần nếu chọn Notification Service | Notification |
| UQ một phần `addresses(user_id) WHERE is_default` | Sổ địa chỉ | Hai địa chỉ mặc định khi đồng thời | Index | Auth |
| CHECK tiền cho `orders`, `order_items`, `refunds` | Toàn vẹn | Dữ liệu sai không bị chặn | CHECK | Order, Payment |

Không đề xuất `Authors`, `Editions`, `Warehouses`, `Suppliers`. *(Phase 02: Architect bổ sung voucher và đánh giá vào phạm vi; xem mục 13.5.)*

> Hệ thống dùng `create_all`, không có migration. Đổi cột/CHECK trên volume đã có dữ liệu sẽ không tự áp dụng; xem D-12.

---

## 10. Rà soát sơ bộ Microservices

### 10.1. Ranh giới service

| Service | Cohesion | Nhận xét |
|---|---|---|
| Auth & User | Cao | Miền phụ trợ chuẩn |
| Catalog & Inventory | Khá | Gộp hợp lý: một kho, tồn là thuộc tính của ấn bản. Nếu tách sẽ thêm gọi mạng mà không thêm giá trị |
| Cart & Order | Khá | Giỏ là tiền đề của đơn, chung giao dịch. Vừa là orchestrator |
| Payment | Cao | Cô lập tích hợp VNPay và vòng đời tiền |
| Shipping | Cao | Vòng đời riêng, thay được bằng hãng thật |

**Kết luận:** 5 service tách theo năng lực nghiệp vụ, không phải tách cho đủ số. Không gộp service nào. Service duy nhất được cân nhắc thêm là Notification, vì có trách nhiệm và hệ thống ngoài riêng (mục 13.3).

### 10.2. Giao tiếp và phụ thuộc

| Gọi | Mục đích | Nhận xét |
|---|---|---|
| Order → Catalog | batch, reserve, release | `reserve` thiếu idempotency |
| Order → Shipping | tính phí, tạo/hủy vận đơn, tra mã | Gọi API công khai cho tính phí |
| Order → Payment | tạo, hủy, thu COD | |
| Payment → Order | kết quả thanh toán | **Phụ thuộc vòng** Order ↔ Payment |
| Shipping → Order | kết quả giao | **Phụ thuộc vòng** Order ↔ Shipping |

Phụ thuộc vòng chấp nhận được dưới dạng callback, nhưng toàn bộ là HTTP đồng bộ nên có chuỗi `shipping → order → payment`.

| Chủ đề | Đánh giá |
|---|---|
| Saga | Có orchestration và bù trừ, **chưa bền vững**: trạng thái Saga chỉ trong bộ nhớ, bù trừ lỗi bị bỏ qua |
| Idempotency | Đúng khi tuần tự; sai khi đồng thời và khi chết giữa chừng |
| Nhất quán | Không có thử lại hay đối soát; không thể gọi là eventual consistency khi không có cơ chế đưa về nhất quán |
| API contract | Có OpenAPI; mã lỗi thống nhất; API nội bộ thiếu ràng buộc nghiệp vụ |
| Database ownership | Đạt, đã kiểm chứng. Một PostgreSQL instance là phương án thay thế hợp lý, nhưng là điểm lỗi chung |
| Gateway | Định tuyến, chặn `/internal`. CORS `*`, không rate limit, Swagger công khai |
| Bảo mật | JWT HS256 và internal token dùng chung 5 service: một service bị lộ thì giả được token admin. Chấp nhận cho đồ án, phải nói được |
| Tích hợp ngoài | VNPay: server không gọi ra VNPay, chỉ tạo URL và nhận callback |
| Giám sát | Request rate, p95, lỗi, up/down. Không có chỉ số nghiệp vụ (đơn kẹt, bù trừ lỗi) |
| Triển khai | 10 container, healthcheck. Một máy, một bản mỗi service |

**Giải pháp đủ dùng, không thêm công nghệ:** lưu đơn trước khi gọi ra ngoài; một tác vụ nền định kỳ trong Order Service xử lý đơn quá hạn, đơn thiếu vận đơn, bù trừ còn treo. Không cần Kafka, Kubernetes.

### 10.3. Sơ đồ kiến trúc hiện tại

| # | Vấn đề | Mức |
|---|---|---|
| A-1 | Mũi tên VNPay ↔ Payment Service **đi thẳng, bỏ qua Gateway**; thực tế IPN đi qua Gateway, và server không gọi ra VNPay | P0 |
| A-2 | `catalog_db` thiếu `inventory_logs` | P1 |
| A-3 | Thiếu `nginx-exporter`; mũi tên scrape vào thẳng Gateway | P1 |
| A-4 | Thiếu ngrok; Prometheus và Grafana gộp một khối | P2 |
| A-5 | Thiếu PostgreSQL như một instance và ranh giới cổng công khai/nội bộ | P2 |
| A-6 | `.drawio` và PNG khác nhau (mục 8.1) | P1 |

---

## 11. MUST / SHOULD / COULD / OUT OF SCOPE — [LỊCH SỬ] thay bằng `BUSINESS_RULES.md` mục 15.1

*Cập nhật Phase 01.1: giữ/hoàn kho lên MUST; thêm nhóm email; Return URL chỉ đọc lên MUST theo quyết định D-14.*

| Hạng mục | Mức | Lý do |
|---|---|---|
| Sửa domain VNPay (PAY-1) | MUST | Chặn demo tích hợp ngoài |
| **Giữ kho idempotent, trả kho đúng số đã giữ, phục hồi khi service chết** (BR-INV) | **MUST** (nâng từ SHOULD) | Quyết định Architect; sai kho là sai nghiệp vụ cốt lõi |
| Bỏ ghi đè tồn kho qua `PUT /books` | **MUST** (nâng từ SHOULD) | Cùng nhóm chống sai kho |
| Hoàn tiền thủ công có số tiền, lý do, người xử lý, thời gian | MUST | Không được để tiền đã thu mất dấu |
| Tách "COD đã thu" và "COD đã đối soát" | MUST | Đang tạo dữ liệu sai |
| Nhiều lần thử thanh toán, chống thu trùng, callback muộn | MUST | D-03, D-09 |
| Chống đơn trùng đồng thời | MUST | Đúng đắn cơ bản |
| Lưu đơn trước Saga + phục hồi (kho, vận đơn) | MUST | Trọng tâm môn SOA |
| Hết hạn thanh toán | MUST | Thất thoát kho |
| Sửa giỏ với sách ngừng bán; xác nhận khi giá hoặc phí ship đổi | MUST | Khách bị kẹt hoặc trả sai giá |
| Quyền hủy rõ ràng cho Customer/Admin, an toàn khi đồng thời | MUST | D-04 |
| Return URL không đổi trạng thái; IPN là nguồn sự thật | MUST (nâng từ SHOULD) | D-14 đã được Architect chốt |
| Che PII khi tra mã vận đơn | MUST | Lộ dữ liệu cá nhân |
| Quy trình hàng hoàn có xác nhận nhận hàng | MUST | Kho sai thực tế |
| Migration có kiểm soát, không xóa volume | MUST | D-12 |
| Sơ đồ Use Case, ERD, Architecture khớp code | MUST | Rubric tiêu chí 1, 2; điều kiện trần 8.0 |
| Software Architecture Document, slide, README | MUST | Deliverable trong đề mẫu |
| Kiểm chứng ngrok + VNPay Sandbox thật | MUST | Rubric tiêu chí 6; điều kiện trần 8.5; mốc 8.0 |
| Test API cho các ngoại lệ chính | MUST | Rubric tiêu chí 8; mốc 9.0 |
| Gmail SMTP: email xác nhận đặt hàng, thanh toán, hủy đơn | SHOULD | Hỗ trợ; nâng MUST nếu Architect xác nhận giảng viên bắt buộc (D-16) |
| Gmail SMTP: xác minh email khi đăng ký | SHOULD | Hỗ trợ; cần để email đơn hàng tới đúng người |
| Gmail SMTP: quên mật khẩu | SHOULD | Đề mẫu liệt kê Password reset là chức năng hỗ trợ |
| Truy vấn VNPay (`querydr`) khi kết quả chưa rõ | SHOULD | D-14; hợp đồng API chưa đọc |
| Lịch sử trạng thái đơn | SHOULD | Truy vết, dễ bảo vệ |
| Giới hạn đăng nhập tại Gateway | SHOULD | Rẻ |
| ISBN hợp lệ trong dữ liệu mẫu | SHOULD | Độ tin cậy |
| Địa chỉ 2 cấp | SHOULD | Đúng thực tế 2026 |
| Sửa/xóa thể loại, NXB | SHOULD | Tài liệu đã hứa |
| Chỉ số nghiệp vụ trên Grafana | SHOULD | Mốc 9.0: "dashboard giám sát có ý nghĩa" |
| Email vận chuyển (đang giao, đã giao, giao thất bại) | COULD | Có giá trị nhưng tốn hạn mức gửi |
| `cover_type`, "Mua lại đơn" | COULD | Tiện ích |
| Khóa tài khoản | COULD | Ít ảnh hưởng demo |
| RS256, secret riêng từng service | COULD | Giải thích được là đủ |
| Đổi trả sau giao, hoàn tiền tự động qua API | OUT | Ngoài phạm vi nguyên mẫu (D-11) |
| SMS, push notification, email marketing | OUT | Không phục vụ rubric |
| ~~Voucher, đánh giá~~ | **Trong phạm vi từ Phase 02** | Architect duyệt bổ sung (mục 13.5) |
| Wishlist, gợi ý, ebook | OUT | Không phục vụ rubric |
| Marketplace, nhiều kho, vai trò kho/kế toán/shipper | OUT | Quá phạm vi |
| Kafka, Kubernetes, service mesh | OUT | Không cần |
| Nghiệp vụ kiểu thư viện (mượn, trả, phạt) | OUT | Đây là bán sách, không phải thư viện |

---

## 12. Truy vết yêu cầu

### 12.1. Nguồn

| Nguồn | Tình trạng |
|---|---|
| `SAMPLE & RUBRICS/SAMPLE & RUBRICS/Rubric_01.jpg`, `Rubric_02.jpg` | Phiếu chấm cuối kỳ 504070, HK1/2026-2027: 9 tiêu chí, tổng 10 điểm. **Đã đọc** |
| `Rubric_03_04.jpg` | Mức điểm mục tiêu và điều kiện giới hạn điểm; ghi chú "sinh viên không in và nộp kèm trang này". **Đã đọc** |
| `Sample_01` → `Sample_05.jpg` | Đề xuất mẫu *Online Food Ordering System (Sample)*, 5 trang. **Đã đọc** |
| Đề riêng cho đề tài BookStore3P | Không có; đề mẫu là khuôn chung |
| `PROPOSAL.md`, `ANALYSIS.md` | Có |

Thư mục ảnh nằm lồng hai cấp `SAMPLE & RUBRICS/SAMPLE & RUBRICS/` và bị `.gitignore` loại, nên không vào Git.

### 12.1a. Đối chiếu với rubric tóm tắt trong bản bàn giao

| Nội dung | Kết quả |
|---|---|
| Tên và điểm 9 tiêu chí | **Khớp** (1.5 · 1.5 · 1.5 · 1.0 · 1.0 · 1.0 · 1.0 · 0.5 · 1.0) |
| 7 điều kiện giới hạn điểm | **Khớp** (4.0 · 6.5 · 7.0 · 7.5 · 8.0 · 8.0 · 8.5) |
| Yêu cầu kỹ thuật | Khớp. Lưu ý: Prometheus/Grafana và ngrok đến từ phiếu chấm; xác thực/phân quyền đến từ tiêu chí 5; danh sách kỹ thuật của đề mẫu không có hai mục này |
| Deliverables | **Khớp** 7 mục |
| Chi tiết bản tóm tắt bỏ sót | (1) Truy cập Internet nằm **trong tiêu chí 6 "Đóng gói và triển khai"**, không chỉ là điều kiện trần. (2) Tiêu chí 4 ghi tích hợp ngoài "(nếu có)", còn đề mẫu ghi "should integrate at least one". (3) Bảng mức điểm mục tiêu (dưới). (4) Đề mẫu khuyến khích dùng công nghệ đã giới thiệu ở các buổi seminar. (5) Đề mẫu gợi ý Notification Service (optional) và Email API là tích hợp ngoài |

### 12.1b. Mức điểm mục tiêu (trích ý)

| Mức | Điều kiện then chốt so với mức dưới |
|---|---|
| 7.0–7.9 | Đủ nghiệp vụ chính; kiến trúc hợp lý; có xác thực, xử lý lỗi cơ bản; Docker Compose |
| 8.0–8.9 | Phân tích thiết kế đầy đủ; mã tốt; ổn định; **truy cập được từ Internet**; Prometheus + Grafana |
| 9.0–9.5 | Trách nhiệm service và dữ liệu rõ; **có kiểm thử API/chức năng**; tài liệu triển khai đầy đủ; **dashboard có ý nghĩa**; giải thích tốt quyết định thiết kế |
| 10 | Kiến trúc, triển khai, bảo mật, kiểm thử, giám sát nhất quán; **có giải pháp nâng cao phù hợp**; bảo vệ xuất sắc |

Hệ quả: dù mọi thứ khác tốt, chưa kiểm chứng ngrok thì không đạt mốc 8.0 và bị trần 8.5.

### 12.2. Ma trận

`BRxx` theo `ANALYSIS.md`; `UC-xx` theo bản PNG; `TC-xx` theo `TESTING.md`.

| Req | BR | UC | Entity | Service | API | Test | Rubric | Trạng thái |
|---|---|---|---|---|---|---|---|---|
| R01 Đăng ký, đăng nhập | BR01 | 01, 02 | users | Auth | `/auth/*` | TC-02 | 5 | Verified |
| R02 Hồ sơ, địa chỉ | BR02 | 03 | addresses | Auth | `/users/me*` | TC-03 | 3, 5 | Verified |
| R03 Tìm/xem sách | — | 04 | books, categories, publishers | Catalog | `GET /books` | TC-04 | 3 | Verified |
| R04 Quản lý danh mục | — | 05 | như trên | Catalog | `POST/PUT/DELETE /books` | TC-05 | 3 | Partially Implemented |
| R05 Tồn kho, chống bán lố | BR04 | 05, 07 | books, inventory_logs | Catalog | `reserve`, `release` | TC-05, 14 | 3, 4 | Verified (luồng thuận) |
| R06 Giỏ hàng | BR03 | 06 | carts, cart_items | Order | `/cart*` | TC-06 | 3 | Partially Implemented |
| R07 Đặt hàng, snapshot | BR03, 06, 09 | 07 | orders, order_items | Order | `POST /orders` | TC-06 | 3 | Verified |
| R08 Chống đặt trùng | BR05 | 07 | idempotency_keys | Order | header | TC-13 | 4, 5 | Partially Implemented |
| R09 Saga, bù trừ | BR11 | 07, 09 | orders | Order | internal | TC-10, 11 | 2, 4 | Partially Implemented |
| R10 Hủy đơn | BR12 | 09 | orders | Order | `/orders/{id}/cancel` | TC-11, 12 | 3 | Partially Implemented |
| R11 VNPay | BR08, 10 | 11 | payments, payment_logs | Payment | `/payments/vnpay/*` | TC-07–10 | 4 | Sandbox; cổng thật Not Verified |
| R12 COD, đối soát | BR09 | 12 | payments | Payment | `confirm-cod` | TC-06 | 3 | Partially Implemented |
| R13 Hoàn tiền | — | — | — | — | — | — | 3 | Missing |
| R14 Phí ship | BR07 | 14 | — | Shipping | `/shipping/calculate` | TC-06 | 3 | Implemented |
| R15 Vận đơn, tracking | BR13 | 13, 15 | shipments, tracking_events | Shipping | `/shipments*` | TC-06 | 3 | Simulated |
| R16 Giao thất bại | BR13 | 15 | shipments, orders | Shipping, Order | `RETURNED` | — | 3 | Partially Implemented |
| R17 RBAC, IDOR | BR02 | mọi | — | mọi | — | TC-02, 12 | 5 | Verified |
| R18 Database-per-Service | — | — | 15 bảng | 5 | — | kiểm Phase 00.1A | 2, 5 | Verified |
| R19 Gateway, OpenAPI | BR14 | — | — | Gateway | `/docs/*` | TC-01 | 2, 4 | Verified (Swagger UI Not Verified) |
| R20 Docker Compose | — | — | — | — | — | Phase 00.1A | 6 | Verified |
| R21 Prometheus, Grafana | BR15 | — | — | mọi | `/metrics` | Phase 00.1A | 7 | Verified (nội dung dashboard Not Verified) |
| R22 Truy cập Internet | BR15 | — | — | Gateway | ngrok | — | điều kiện trần | Not Verified |
| R23 Validation, xử lý lỗi | — | — | — | mọi | — | một phần | 5, 8 | Implemented |
| R24 Kiểm thử | — | — | — | — | — | 14 test | 8 | Partially (thiếu ca ngoại lệ) |

Các BR chưa được test đầy đủ: BR07 (mới test một vùng phí), BR14 (chưa test khi service phụ thuộc ngừng), BR15 (chưa test ngrok).

### 12.3. Theo tiêu chí chấm (không ước lượng điểm)

| Tiêu chí (nguyên văn rút gọn) | Tài sản hiện có | Khoảng trống chính | Phase xử lý |
|---|---|---|---|
| 1. Phân tích và thiết kế (1.5): Use Case phù hợp; ERD, bảng, quan hệ nhất quán với nghiệp vụ và kiến trúc | Đặc tả, 3 sơ đồ | UML; khớp nguồn; ngoại lệ; ERD thiếu thực thể giữ kho, hoàn tiền | 02, 03, 04 |
| 2. Kiến trúc Microservices (1.5): chia service, trách nhiệm, kiến trúc tổng thể, cách giao tiếp | 5 service, DB riêng | Phục hồi Saga; sơ đồ sai đường VNPay; quyết định Notification | 05 |
| 3. Chức năng và nghiệp vụ (1.5): đủ chức năng, xử lý chính xác, service phối hợp đúng | 4 nhóm chạy luồng thuận | Hoàn tiền, hàng hoàn, COD, giữ kho | 02 → 06 |
| 4. Giao tiếp và tích hợp (1.0): REST, giao tiếp service, tích hợp ngoài (nếu có), xử lý lỗi | REST, adapter VNPay | Chưa chạy cổng thật; lỗi bị nuốt; email | 05, 06 |
| 5. Dữ liệu và bảo mật (1.0): dữ liệu theo Microservices; xác thực, phân quyền, bảo vệ API | JWT, RBAC, hardening | PII tra vận đơn; idempotency; ràng buộc; bí mật SMTP | 04, 06 |
| 6. Đóng gói và triển khai (1.0): Docker Compose; chạy ổn định; **truy cập từ Internet qua ngrok** | Compose 10/10 healthy | ngrok chưa kiểm; script một chạm chưa kiểm; migration | 06, 07 |
| 7. Giám sát (1.0): Prometheus thu metrics; Grafana Dashboard | 6/6 target, 8 panel | Chỉ số nghiệp vụ ("có ý nghĩa"); chưa xem dashboard thật | 06 |
| 8. Kiểm thử và chất lượng mã (0.5): kiểm thử API/chức năng; xử lý lỗi; mã rõ ràng | 14 E2E | Ca đồng thời, lỗi service, hết hạn | 06 |
| 9. Báo cáo, Demo, Hỏi đáp (1.0) | Kịch bản demo, Q&A | SAD, slide; sửa Q&A nói quá | 07, 08 |

**Deliverables theo đề mẫu**

| Deliverable | Hiện có |
|---|---|
| Project proposal | `PROPOSAL.md`, cấu trúc khớp đề mẫu |
| Software Architecture Document | **Chưa có** tài liệu riêng; nội dung rải ở `DESIGN_DECISIONS.md`, `ANALYSIS.md` |
| Source code, Docker Compose | Có |
| API documentation | Swagger qua Gateway + `REST_API_Design.md` |
| Demonstration video (optional) | Chưa có |
| Final presentation | **Chưa có** |

**Yêu cầu kỹ thuật của đề mẫu**

| Yêu cầu | Trạng thái |
|---|---|
| FastAPI REST | Đạt |
| Microservice architecture | Đạt |
| OpenAPI (Swagger) | Đạt (UI chưa kiểm trên trình duyệt) |
| Database riêng cho từng service (hoặc phương án thay thế có lý do) | Đạt: 5 database, 5 role trên một PostgreSQL; cần nêu lý do dùng chung instance |
| Docker Compose | Đạt |
| GitHub repository có README | Đạt (repo Private; cần cấp quyền cho giảng viên nếu nộp link) |
| Xử lý lỗi và validation | Đạt một phần (lỗi bị nuốt ở bù trừ) |
| Ít nhất một tích hợp ngoài | VNPay: Sandbox, chưa kiểm chứng cổng thật; Gmail SMTP nếu duyệt |

Các điều kiện trần còn rủi ro: **8.5** (ngrok chưa kiểm chứng). **7.0** phụ thuộc giảng viên có coi hoàn tiền và hàng hoàn là nghiệp vụ chính đã xác định hay không; nếu tài liệu đã cam kết thì phải làm.

---

## 13. Quyết định nghiệp vụ (bản Phase 01.1) — [LỊCH SỬ đến 13.4; quyết định hiện hành ở 13.5–13.7]

### 13.1. Trạng thái quyết định

Nhãn: **Duyệt** (Architect chấp thuận nguyên văn) · **Duyệt + điều chỉnh** (đã viết lại theo yêu cầu, chi tiết ở 13.2) · **Chờ duyệt** (mới hoặc còn lựa chọn).

| Mã | Câu hỏi | Quyết định | Trạng thái |
|---|---|---|---|
| D-01 | Mô hình kinh doanh | B2C, một nhà sách, một kho, sách vật lý | Duyệt |
| D-02 | Giữ kho | Giữ kho khi tạo đơn, có bản ghi giữ kho theo đơn; giữ/trả idempotent; phục hồi được khi service chết (BR-INV) | Duyệt + điều chỉnh |
| D-03 | Hết hạn thanh toán | Đơn có hạn thanh toán; quá hạn tự hủy và trả kho; callback thành công đến muộn được ghi nhận và chuyển hoàn tiền (BR-PAY-05) | Duyệt + điều chỉnh; **độ dài hạn ở D-19** |
| D-04 | Quyền hủy | Bảng quyền ở BR-CAN, gồm đơn đã thanh toán và thao tác đồng thời | Duyệt + điều chỉnh; **một điểm chờ duyệt** |
| D-05 | Hoàn tiền | Thủ công, mô phỏng; ghi số tiền, lý do, người yêu cầu/xử lý, thời gian (BR-REF) | Duyệt + điều chỉnh |
| D-06 | COD | Tách "khách đã trả cho đơn vị vận chuyển" và "nhà sách đã nhận tiền đối soát" (BR-COD) | Duyệt + điều chỉnh |
| D-07 | Hàng hoàn | Cộng kho khi Admin xác nhận đã nhận và còn bán được | Duyệt |
| D-08 | Giá/phí đổi khi checkout | Xác nhận lại khi giá **từng dòng** hoặc **phí vận chuyển** khác giá khách đã thấy (BR-PRC) | Duyệt + điều chỉnh |
| D-09 | Nhiều lần thanh toán | Mỗi lần thử là một giao dịch có mã riêng; tối đa một lần đang chờ; lần thành công đầu tiên được tính, lần sau chuyển hoàn tiền; giữ kho theo hạn của đơn (BR-PAY) | Duyệt + điều chỉnh |
| D-10 | Địa chỉ | 2 cấp tỉnh – xã | Duyệt |
| D-11 | Đổi trả sau giao | Không triển khai trong nguyên mẫu. Tài liệu ghi: nhà sách thực tế xử lý đổi trả theo chính sách riêng qua chăm sóc khách hàng, ngoài phạm vi hệ thống. **Không** ghi rằng nhà sách từ chối đổi trả | Duyệt + điều chỉnh |
| D-12 | Đổi schema | Migration có phiên bản, không xóa volume (BR-MIG) | Duyệt + điều chỉnh; **công cụ chờ duyệt (D-20)** |
| D-13 | Vai trò | Guest, Customer, Admin | Duyệt |
| D-14 | Return URL | Không đổi trạng thái; IPN là nguồn sự thật; truy vấn VNPay khi chưa rõ (BR-RET) | Duyệt + điều chỉnh |
| D-15 | Phân nhóm cốt lõi | Giữ 4 nhóm | Duyệt |
| D-16 | Email thật | Gmail SMTP qua Notification Service riêng (mục 13.3) | **Chờ duyệt** |
| D-17 | Phạm vi email | Xác minh email, quên mật khẩu, đặt hàng, thanh toán, hủy đơn, hoàn tiền; vận chuyển là tùy chọn | **Chờ duyệt** |
| D-18 | Xác minh email trước khi đặt hàng | Bắt buộc với tài khoản mới; tài khoản mẫu đã xác minh sẵn | **Chờ duyệt** |
| D-19 | Độ dài hạn thanh toán | Đơn: 30 phút. Mỗi lần thử: 15 phút, không vượt hạn đơn. Ân hạn cho callback: 5 phút | **Chờ duyệt** |
| D-20 | Công cụ migration | Alembic, mỗi service một lịch sử riêng trong database của mình | **Chờ duyệt** |

### 13.2. Quy tắc chi tiết cho các quyết định đã điều chỉnh

Các quy tắc dưới đây là đầu vào cho Phase 02 (Business Rules). Mã quy tắc mới dùng tiền tố `BR-` theo nhóm.

#### D-02 · Giữ kho (BR-INV) — MUST

| Mã | Quy tắc |
|---|---|
| BR-INV-01 | `stock_quantity` là **số còn bán được**. Mỗi lần giữ kho tạo bản ghi giữ kho (`stock_reservations`) cho từng sách của một mã đơn, gồm số lượng và đơn giá tại thời điểm giữ |
| BR-INV-02 | **Giữ idempotent:** gọi giữ lại với cùng mã đơn trả về đúng kết quả lần đầu (cả đơn giá), không trừ thêm. Cùng mã đơn nhưng khác danh sách sách/số lượng → `409` |
| BR-INV-03 | Trạng thái bản ghi giữ: `HELD` → `RELEASED` (trả kho) hoặc `HELD` → `CONSUMED` (hàng đã bàn giao vận chuyển). Chuyển trạng thái có điều kiện (chỉ từ `HELD`), một lần thắng |
| BR-INV-04 | **Trả kho** chỉ cộng đúng số lượng của các bản ghi `HELD` của mã đơn đó. Mã chưa từng giữ → không làm gì. Gọi lặp → không làm gì. Bên gọi **không** gửi số lượng |
| BR-INV-05 | Sau khi `CONSUMED`, không còn "trả kho". Hàng hoàn về chỉ được **nhập lại** bằng thao tác nhận hàng hoàn của Admin (D-07), mỗi mã đơn một lần, ghi log `RETURN_RESTOCK` |
| BR-INV-06 | **Phục hồi:** Order Service lưu đơn ở trạng thái `CREATING` *trước* khi gọi giữ kho. Worker định kỳ tìm đơn `CREATING` quá 2 phút, gọi trả kho theo mã đơn (an toàn nhờ BR-INV-04), đóng đơn và đánh dấu khóa idempotency `FAILED` để khách đặt lại |
| BR-INV-07 | Timeout khi gọi giữ kho được coi là "có thể đã giữ": luôn bù trừ bằng trả kho theo mã đơn |
| BR-INV-08 | Admin chỉ đổi tồn kho qua thao tác điều chỉnh (khóa dòng, bắt buộc lý do, ghi người thao tác). Bỏ trường tồn kho khỏi API sửa thông tin sách |

Phương án bị loại: chỉ thêm unique index vào `inventory_logs`. Cách này chặn được trùng nhưng không biết bản ghi đang giữ, đã trả hay đã xuất kho, nên không làm được BR-INV-04 và BR-INV-05.

#### D-03, D-09 · Thanh toán, nhiều lần thử, hết hạn (BR-PAY) — MUST

| Mã | Quy tắc |
|---|---|
| BR-PAY-01 | Đơn VNPay có `payment_expires_at` (D-19). Kho được giữ đến hạn này; thanh toán lại **không** gia hạn |
| BR-PAY-02 | Mỗi lần thử là một bản ghi `payments` riêng với `txn_ref` duy nhất (đáp ứng `vnp_TxnRef` không trùng trong ngày). `vnp_ExpireDate` = min(lúc tạo + 15 phút, hạn của đơn) |
| BR-PAY-03 | Mỗi đơn có tối đa **một** lần thử `PENDING` tại một thời điểm (unique index một phần). Chỉ tạo lần thử mới khi đơn còn `PENDING_PAYMENT`, còn hạn, và lần trước đã `FAILED`/`EXPIRED` |
| BR-PAY-04 | Thanh toán thất bại **không hủy đơn ngay**; đơn chờ đến hạn để khách thử lại hoặc tự hủy. *(Đổi hành vi so với TC-10.)* |
| BR-PAY-05 | **Callback thành công đến muộn** (đơn đã hủy, đã hết hạn, hoặc đã có lần thử khác thành công): vẫn ghi nhận tiền đã thu (`PAID`), không mở lại đơn, không giao hàng, tự tạo yêu cầu hoàn tiền (BR-REF), trả VNPay `RspCode 00` để dừng gọi lại |
| BR-PAY-06 | **Chống thu trùng:** lần thử thành công đầu tiên được gắn vào đơn; mọi lần thử thành công khác của cùng đơn → hoàn tiền như BR-PAY-05 |
| BR-PAY-07 | Worker hết hạn chạy sau hạn đơn + 5 phút ân hạn. Nếu bật truy vấn VNPay (BR-RET-03) thì hỏi trạng thái các lần thử `PENDING` trước khi hủy; có kết quả thành công thì xác nhận đơn thay vì hủy |
| BR-PAY-08 | Trạng thái lần thử: `PENDING` → `PAID` / `FAILED` / `EXPIRED` / `CANCELLED`; `PAID` → `REFUND_PENDING` → `REFUNDED` |

#### D-04 · Quyền hủy đơn (BR-CAN) — MUST

| Trạng thái đơn | Customer tự hủy | Admin hủy | Kết quả tiền |
|---|---|---|---|
| `CREATING` | Không (hệ thống tự xử lý) | Không | — |
| `PENDING_PAYMENT` | Có | Có, bắt buộc lý do | Lần thử `PENDING` → `CANCELLED`; nếu sau đó VNPay báo thành công → BR-PAY-05 |
| `CONFIRMED`, COD | Có | Có, bắt buộc lý do | COD → `CANCELLED` |
| `CONFIRMED`, VNPay đã trả | **Chờ duyệt:** đề xuất Có | Có, bắt buộc lý do | Tạo yêu cầu hoàn toàn bộ số tiền |
| `PROCESSING` (đang đóng gói, chưa bàn giao) | Không | Có, bắt buộc lý do | Như trên theo phương thức |
| `SHIPPING` trở đi | Không | Không; dùng quy trình giao thất bại/hàng hoàn | Theo quy tắc hàng hoàn |
| `DELIVERED`, `CANCELLED` | Không | Không | — |

- **BR-CAN-01:** mọi thay đổi trạng thái đơn (hủy, xác nhận thanh toán, đóng gói, đồng bộ vận chuyển, hết hạn) khóa dòng đơn và kiểm tra trạng thái nguồn trong cùng transaction. Thao tác đến sau thấy trạng thái mới và nhận `409`; riêng callback tiền thì đi theo BR-PAY-05.
- **BR-CAN-02:** đồng bộ `PICKED_UP` từ Shipping cũng đi qua khóa dòng đơn, nên hủy và bàn giao không thể cùng thắng: hoặc đơn đã hủy và bàn giao bị từ chối, hoặc đơn đã sang trạng thái không hủy được.
- **BR-CAN-03:** trả kho, hủy vận đơn, hủy/hoàn tiền sau khi hủy được ghi vào outbox cùng transaction; worker thực hiện lại đến khi xong. Không còn nuốt lỗi.
- Căn cứ thực tế: FAHASA hỗ trợ hủy và hoàn tiền khi giao chậm (mục 3.2). Cho Customer tự hủy đơn đã trả trước khi đóng gói là hợp lý nhưng tạo thêm việc hoàn tiền thủ công, nên cần Architect chốt.

#### D-05 · Hoàn tiền thủ công (BR-REF) — MUST

| Mã | Quy tắc |
|---|---|
| BR-REF-01 | Mỗi lần thử thanh toán `PAID` có tối đa **một** yêu cầu hoàn (`refunds`, quan hệ 0..1) |
| BR-REF-02 | Tạo tự động khi: hủy đơn đã trả; callback thành công đến muộn; thu trùng; hàng hoàn của đơn đã trả trước. Ghi `reason_code`, `reason_note`, `requested_by` (user, admin hoặc `system`), `requested_at`, `amount` đề xuất |
| BR-REF-03 | Admin hoàn tất: nhập `amount` thực hoàn (0 < amount ≤ số đã thu), `processed_by`, `processed_at`, `external_reference` (mã giao dịch ngân hàng hoặc ghi chú). Payment → `REFUNDED`. Không sửa được sau khi hoàn tất |
| BR-REF-04 | Số tiền mặc định: toàn bộ. Khách từ chối nhận hàng có thể trừ phí vận chuyển (giống FAHASA). **Chờ duyệt** |
| BR-REF-05 | Giao diện và tài liệu ghi "hoàn tiền thủ công – mô phỏng, không gọi API hoàn tiền VNPay" |

#### D-06 · COD (BR-COD) — MUST

| Mã | Quy tắc |
|---|---|
| BR-COD-01 | Lần thanh toán COD: `COD_PENDING` → `COLLECTED` khi vận đơn `DELIVERED` (khách đã trả cho đơn vị vận chuyển) → `SETTLED` khi Admin đối soát (nhà sách đã nhận tiền) |
| BR-COD-02 | `orders.payment_status` = `PAID` từ lúc `COLLECTED`: với khách, đơn đã được thanh toán |
| BR-COD-03 | Admin chỉ đối soát được lần thanh toán `COLLECTED`; ghi `settled_at`, `settled_by`, `settlement_ref`. Bỏ thao tác "xác nhận thu COD" trước khi giao |
| BR-COD-04 | Giao thất bại/hàng hoàn: `COD_PENDING` → `CANCELLED`, không có tiền cần hoàn |
| BR-COD-05 | Ghi nhận giao thành công không phụ thuộc Payment còn sống: Order ghi outbox, Payment được cập nhật sau (EX-16) |

#### D-08 · Xác nhận lại giá và phí (BR-PRC) — MUST

| Mã | Quy tắc |
|---|---|
| BR-PRC-01 | Yêu cầu đặt hàng kèm những gì khách đã thấy: danh sách `{book_id, quantity, unit_price}` và `shipping_fee`. Server **không** dùng các giá trị này để tính tiền, chỉ để so sánh |
| BR-PRC-02 | Sau khi giữ kho và tính phí, nếu bất kỳ đơn giá, số lượng, dòng sách nào khác, hoặc phí vận chuyển khác → trả kho, `409 CHECKOUT_CHANGED` kèm giá trị mới từng dòng và phí mới; không tạo đơn |
| BR-PRC-03 | Khách đồng ý giá mới thì gửi lại với giá trị mới và **khóa idempotency mới** (nội dung đã khác) |
| BR-PRC-04 | Giá giảm cũng phải xác nhận để tổng tiền khách thấy luôn đúng. **Chờ duyệt:** có thể cho qua khi giá giảm |

#### D-12 · Migration (BR-MIG) — MUST

| Mã | Quy tắc |
|---|---|
| BR-MIG-01 | Không xóa volume, không `docker compose down -v` |
| BR-MIG-02 | Mỗi service có lịch sử migration riêng trong database của mình (đề xuất Alembic, D-20). Bản migration đầu tiên mô tả đúng schema hiện tại |
| BR-MIG-03 | Database đang chạy bản cũ: sao lưu bằng `pg_dump` từng database, đánh dấu ở bản đầu (`stamp`), rồi nâng cấp. Database mới: nâng cấp từ đầu |
| BR-MIG-04 | Migration chuyển dữ liệu cũ theo quy tắc rõ, ví dụ COD `PAID` cũ của đơn đã giao → `COLLECTED`; đơn `CANCELLED` có payment `PAID` → tạo yêu cầu hoàn `system` |
| BR-MIG-05 | Container nâng cấp schema trước khi nhận request; seed vẫn idempotent |
| BR-MIG-06 | Thử migration trên bản sao dữ liệu (volume tạm) trước khi áp vào volume thật |

Phương án khác: script SQL đánh số tay. Đơn giản hơn nhưng phải tự theo dõi đã chạy script nào; Alembic đi cùng SQLAlchemy đang dùng và dễ giải thích.

#### D-14 · Return URL, IPN, truy vấn (BR-RET) — MUST (trừ BR-RET-03)

| Mã | Quy tắc |
|---|---|
| BR-RET-01 | Return URL chỉ kiểm chữ ký và **đọc** trạng thái hiện có để hiển thị. Không đổi payment, đơn hay kho |
| BR-RET-02 | IPN là nguồn sự thật: kiểm chữ ký, mã giao dịch, số tiền, rồi cập nhật trong một transaction có khóa. Trả `00`/`02` để VNPay dừng gọi; chỉ trả mã khác khi muốn VNPay gọi lại |
| BR-RET-03 | *(SHOULD)* Khi chưa rõ kết quả (trang kết quả còn `PENDING`, lần thử sắp hết hạn, Admin đối soát), Payment Service gọi API truy vấn giao dịch của VNPay từ server. **Hợp đồng API chưa đọc** (trang `querydr&refund` của VNPay) |
| BR-RET-04 | Không có IPN và truy vấn không được: lần thử giữ `PENDING` đến hạn, rồi theo BR-PAY-07. Kết quả đến sau → BR-PAY-05 |
| BR-RET-05 | Trang kết quả hiển thị "đang xác nhận" và hỏi lại trạng thái định kỳ khi chưa có kết quả |
| BR-RET-06 | Hệ quả: demo VNPay thật **bắt buộc** có ngrok để nhận IPN. TC-09, TC-12 phải chuyển sang dùng IPN |

### 13.3. Đề xuất tích hợp email qua Gmail SMTP

#### Căn cứ

- Đề mẫu: *Email notification* là chức năng hỗ trợ; *Email API* là ví dụ tích hợp ngoài; *Notification Service (optional)* có trong danh sách service gợi ý.
- Bài giữa kỳ của nhóm (`SOA-Midterm-Project`) gửi OTP và biên nhận qua SMTP **ngay trong Payment Service**, mặc định Mailpit local, có worker gửi lại, Message-ID cố định cho biên nhận. Theo Architect, giảng viên đã yêu cầu email phải đến hộp thư thật.
- Gmail SMTP (theo nguồn bên thứ ba, chưa đọc trang Google): `smtp.gmail.com`, cổng 587 STARTTLS hoặc 465 SSL; cần **App Password** (tài khoản bật xác minh 2 bước) vì Google đã bỏ đăng nhập bằng mật khẩu thường; App Password bị thu hồi khi đổi mật khẩu tài khoản; hạn mức tài khoản cá nhân thường được nêu khoảng 500 người nhận/ngày, **chưa xác nhận trên trang Google**.

#### Sự kiện email

| Sự kiện | Nguồn phát | Thời điểm | Mức |
|---|---|---|---|
| Xác minh email | Auth | Sau đăng ký; khi khách bấm gửi lại | SHOULD |
| Đặt lại mật khẩu | Auth | Khi khách yêu cầu | SHOULD |
| Đã nhận đơn | Order | Đơn COD được xác nhận, hoặc đơn VNPay được tạo (kèm hạn thanh toán) | SHOULD |
| Thanh toán thành công | Order (khi nhận kết quả từ Payment) | Đơn chuyển sang đã thanh toán | SHOULD |
| Đơn đã hủy / hết hạn thanh toán | Order | Đơn `CANCELLED` | SHOULD |
| Yêu cầu hoàn tiền / đã hoàn tiền | Order (nhận từ Payment) | `REFUND_PENDING`, `REFUNDED` | SHOULD |
| Đang giao / đã giao / giao thất bại | Order (nhận từ Shipping) | Đồng bộ vận chuyển | COULD |

Order Service phát email đơn hàng vì nó sở hữu vòng đời đơn; Payment và Shipping không gửi email trực tiếp. Địa chỉ nhận lấy từ `orders.customer_email` (chụp từ JWT lúc đặt), không gọi sang Auth.

#### So sánh phương án

| Tiêu chí | A. Gửi SMTP trong Auth và Order | B. Notification Service riêng (đề xuất) | C. Notification không lưu trạng thái |
|---|---|---|---|
| Trách nhiệm | Auth/Order kiêm gửi thư | Một service lo mẫu thư, gửi, thử lại, nhật ký | Chỉ chuyển tiếp |
| Bí mật SMTP | Nằm ở 2 container | **Chỉ 1 container** | 1 container |
| Chống gửi trùng | Mỗi service tự làm | UQ `event_key` một chỗ | Không có |
| Thử lại khi Gmail lỗi | Mỗi service tự làm | Worker một chỗ | Không có |
| Ảnh hưởng nghiệp vụ khi email lỗi | Dễ lẫn vào transaction đơn | Tách hẳn | Mất email |
| Chi phí | Không thêm container | +1 service, +1 database/role, +1 target Prometheus, sửa 2 sơ đồ | +1 service |
| Bảo vệ trước giảng viên | "Vì sao Order gửi email?" | Khớp gợi ý của đề mẫu | Yếu |

**Đề xuất: B.** Lý do: trách nhiệm và dữ liệu riêng (hàng đợi thư, trạng thái gửi), bí mật chỉ ở một nơi, lỗi email không chạm vào đơn. Không phải để tăng số service. Notification là **service hỗ trợ**, không tính vào 4 nghiệp vụ cốt lõi. Nếu Architect thấy chi phí sơ đồ/triển khai quá lớn so với thời gian, A là phương án dự phòng chấp nhận được.

#### Thiết kế đề xuất cho B

- **API nội bộ:** `POST /internal/notifications` nhận `event_key`, `template`, `recipient`, dữ liệu cho mẫu thư; bảo vệ bằng token nội bộ. Gateway vẫn chặn `/internal/*`.
- **Dữ liệu** (`notification_db.notifications`): `event_key` UNIQUE (ví dụ `ORDER_CONFIRMED:<order_id>`), người nhận, mẫu, trạng thái `PENDING` → `SENT` / `FAILED` / `SKIPPED`, số lần thử, lần thử kế tiếp, lỗi cuối, `message_id`, thời điểm gửi.
- **Chống trùng:** gửi lại cùng `event_key` chỉ trả về bản ghi cũ. Mỗi thư có `Message-ID` cố định theo sự kiện.
- **Thử lại:** worker gửi các bản ghi đến hạn; lỗi tạm thời thì lùi dần (ví dụ 1, 5, 15, 30 phút), tối đa 6 lần rồi `FAILED`. Lỗi địa chỉ không hợp lệ thì `FAILED` ngay.
- **Không ảnh hưởng nghiệp vụ:** Order ghi sự kiện email vào `outbox_events` **cùng transaction** với thay đổi trạng thái đơn; worker của Order chuyển sang Notification và thử lại nếu Notification ngừng. Auth gọi Notification sau khi đã lưu token; lỗi thì khách bấm gửi lại. Email lỗi không bao giờ làm rollback đơn, thanh toán hay kho.
- **Giới hạn đã biết:** SMTP không bảo đảm gửi đúng một lần. Nếu service chết sau khi Gmail nhận thư nhưng trước khi ghi `SENT`, thư có thể gửi lại một lần. Ghi rõ trong tài liệu, giống bài giữa kỳ.

#### Xác minh email và quên mật khẩu (Auth)

- Token ngẫu nhiên ≥ 32 byte, **chỉ lưu hash** trong `auth_tokens` cùng mục đích, hạn và thời điểm dùng. Xác minh: hạn 24 giờ; đặt lại mật khẩu: hạn 30 phút; dùng một lần; token mới vô hiệu token cũ cùng mục đích.
- Liên kết trong thư dẫn tới trang web (dùng `PUBLIC_BASE_URL`); việc xác minh/đặt lại chỉ xảy ra khi người dùng bấm nút trên trang (POST), tránh bị trình quét liên kết kích hoạt.
- "Quên mật khẩu" luôn trả cùng một thông báo dù email có tồn tại hay không; giới hạn số yêu cầu theo email và IP.
- Sau khi đặt lại mật khẩu, JWT cũ vẫn dùng được ở các service khác đến khi hết hạn (hiện 120 phút) vì các service không hỏi Auth. Đề xuất giảm hạn JWT hoặc chấp nhận và ghi rõ. **Chờ duyệt.**
- D-18: tài khoản mới phải xác minh email mới được đặt hàng, để thư đơn hàng tới đúng người. Tài khoản mẫu được đánh dấu đã xác minh.

#### Bảo mật thông tin SMTP

- Dùng **một tài khoản Gmail riêng cho đồ án**, bật xác minh 2 bước, tạo App Password. Không dùng tài khoản cá nhân của thành viên.
- `SMTP_USERNAME`, `SMTP_PASSWORD` chỉ nằm trong `.env` (không commit) và chỉ truyền vào container Notification. Script sinh `.env` để trống hai biến này.
- Không ghi mật khẩu, token hay liên kết đặt lại vào log. Thiếu cấu hình SMTP thì Notification chạy chế độ tắt, đánh dấu thư `SKIPPED`; nghiệp vụ không bị ảnh hưởng.
- Thư chứa mã đơn, tên người nhận, tổng tiền; không chứa địa chỉ đầy đủ hay số điện thoại.
- Kiểm thử tự động **không gửi tới Gmail**: môi trường test trỏ SMTP về Mailpit và đọc thư qua API của Mailpit. Gửi Gmail thật chỉ ở lần kiểm chứng thủ công và demo, tới hộp thư do nhóm kiểm soát.

#### Ảnh hưởng thiết kế

| Hạng mục | Thay đổi |
|---|---|
| Use Case | Thêm "Xác minh email", "Đặt lại mật khẩu" (hỗ trợ). Gửi email **không** là use case; Gmail là actor hệ thống ngoài |
| ERD | `notification_db.notifications`; `auth_db.auth_tokens`, `users.email_verified_at`; `order_db.outbox_events`, `orders.customer_email` |
| Kiến trúc | +1 service, +1 database/role, Gmail là hệ thống ngoài thứ hai, Prometheus 7 target, thêm chỉ số gửi thành công/thất bại |
| Triển khai | 11 container; thêm biến SMTP vào `.env.example` |

### 13.4. Vấn đề cần Architect phê duyệt

| # | Câu hỏi | Đề xuất của tài liệu |
|---|---|---|
| 1 | D-16: thêm Notification Service (6 service) hay gửi trong Auth/Order? | Notification Service |
| 2 | D-17: email nào bắt buộc? Có nâng email lên MUST vì yêu cầu của giảng viên không? | 6 sự kiện ở mức SHOULD; vận chuyển COULD |
| 3 | D-18: bắt buộc xác minh email trước khi đặt hàng? | Có |
| 4 | D-19: hạn thanh toán đơn 30 phút, mỗi lần thử 15 phút, ân hạn 5 phút? | Có |
| 5 | D-20: dùng Alembic? | Có |
| 6 | D-04: Customer tự hủy đơn VNPay đã trả khi chưa đóng gói? | Có, kèm hoàn tiền thủ công |
| 7 | BR-REF-04: khách từ chối nhận hàng thì hoàn trừ phí vận chuyển? | Hoàn toàn bộ, để đơn giản |
| 8 | BR-PRC-04: giá giảm có cần xác nhận lại? | Có |
| 9 | Hạn JWT sau khi đặt lại mật khẩu: giảm hạn hay chấp nhận? | Giảm xuống 30 phút |
| 10 | Tài khoản Gmail cho đồ án: ai tạo, hộp thư nào nhận khi demo? | Tài khoản riêng của nhóm |
| 11 | Đề mẫu khuyến khích "công nghệ đã giới thiệu ở seminar": đó là những công nghệ nào? | Cần chủ dự án cung cấp |
| 12 | Repo GitHub đang Private: có cần cấp quyền cho giảng viên khi nộp? | Cần chủ dự án xác nhận |

### 13.5. Quyết định của Architect ở Phase 02

Architect chấp thuận định hướng Phase 01.1 và bổ sung phạm vi. Đối chiếu đủ 12 mục ở 13.4:

| # | Mục | Kết quả |
|---|---|---|
| 1 | Notification Service | Duyệt |
| 2 | Email bắt buộc | Duyệt 7 nhóm, gồm thư bàn giao vận chuyển; Gmail thật nằm trong phạm vi |
| 3 | Xác minh email trước checkout | Duyệt; không OTP mỗi lần mua |
| 4 | Hạn 30/15/5 phút | Duyệt; không mở lần thử mới khi kết quả lần trước chưa rõ |
| 5 | Alembic | Duyệt cho từng database có thay đổi |
| 6 | Khách tự hủy đơn VNPay đã trả | Duyệt trước `PROCESSING`; sau đó Admin hủy trước bàn giao, có lý do |
| 7 | Hoàn trừ phí ship | Không; hoàn toàn bộ |
| 8 | Giá giảm có xác nhận lại | "Mọi thay đổi" phải xác nhận lại → diễn giải gồm cả giảm (O-03 trong `BUSINESS_RULES.md`) |
| 9 | Hạn JWT | Access token 15 phút; cơ chế vô hiệu phiên do `BUSINESS_RULES.md` đề xuất (O-02) |
| 10 | Tài khoản Gmail | Gmail riêng BookStore3P; chưa rõ ai tạo, hộp thư demo (O-04) |
| 11 | Công nghệ seminar | UNKNOWN |
| 12 | Quyền repo | Giữ Private; cấp khi chủ dự án đồng ý |

**Phạm vi được duyệt thêm:** 6 microservice (thêm Notification); voucher (thuộc Cart & Order); đánh giá sách của người đã nhận hàng (thuộc Catalog, xác minh qua Order); VNPay Sandbox thật, Gmail SMTP thật, ngrok; Mailpit chỉ trong test tự động.

**Phát hiện mới từ nguồn chính thức (Phase 02):**
- VNPay FAQ: số tiền tối thiểu 5.000 VND, chỉ VND; hỗ trợ API `querydr` và `refund`.
- VNPay QueryDR: `vnp_ResponseCode` `00` chỉ là kết quả gọi API; trạng thái thanh toán nằm ở `vnp_TransactionStatus` (`00` thành công, `01` chưa hoàn tất, `02` lỗi, `04` giao dịch đảo, `07` nghi gian lận…); `91` không tìm thấy; `94` yêu cầu trùng; `vnp_RequestId` không trùng trong ngày.
- Google: App Password chỉ dùng khi bật xác minh 2 bước, bị thu hồi khi đổi mật khẩu, không dùng được với tài khoản tổ chức/Advanced Protection; Google khuyến nghị hạn chế dùng.

### 13.6. Quyết định cuối của Architect ở Phase 02

| Mã | Quyết định |
|---|---|
| O-01 | Hết hạn đơn: hủy, trả kho và voucher; tiếp tục đối soát giao dịch chưa rõ; tiền thu sau khi hủy → hoàn đúng một lần; không khôi phục đơn, không giữ kho lại. Mốc: hạn đơn 30 phút, mỗi lần thử ≤ 15 phút, ân hạn 5 phút; giữ kho không kéo dài vô hạn |
| O-02 | Access token 15 phút, refresh token 7 ngày, xoay vòng và thu hồi; access token cũ còn hiệu lực tối đa 15 phút sau đặt lại mật khẩu |
| O-03 | Cả tăng và giảm giá đều yêu cầu khách xác nhận lại |
| O-04 | Chủ dự án chuẩn bị Gmail riêng ở giai đoạn tích hợp; người nhận là email thật đã xác minh của khách |
| O-05 | Công nghệ seminar: UNKNOWN |
| O-06 | Đối chiếu chữ ký `querydr` với tài liệu chính thức trước khi thiết kế API chi tiết và triển khai |
| O-07 | Không trả lượt voucher khi hoàn hàng sau bàn giao; hủy trước bàn giao trả lượt đúng một lần |
| O-08 | Ngưỡng miễn phí vận chuyển tính trên tiền hàng sau giảm |
| O-10 | MUST: lịch sử trạng thái đơn, hàng đợi việc Admin, nhiều ấn bản cùng tên, voucher, đánh giá, Gmail và VNPay Sandbox thật khi nghiệm thu. SHOULD: sách mới/nổi bật/bán chạy, tìm kiếm mở rộng và không dấu, nhiều tác giả, dashboard, cảnh báo tồn thấp, responsive. COULD: mua lại đơn. Thực thể Tác giả quyết định ở Phase 04 |

**Điều chỉnh nghiệp vụ bổ sung:** bán chạy chỉ tính đơn đã giao thành công; dashboard tách doanh thu, tiền đã thu, tiền đã đối soát, hoàn tiền và không đọc database service khác; không có đơn âm/0 đồng ngoài chủ đích; tổng dưới ngưỡng VNPay phải có phương thức hoặc thông báo phù hợp; `HELD` → `CONSUMED` không trừ tồn lần hai; tách trả giữ kho và nhập lại hàng hoàn; bảo đảm quyền đánh giá và chống đánh giá trùng; hoàn tiền chỉ mô phỏng.

**Kết quả đối chiếu O-06 (Phase 02):** trang [Chuyển đổi phiên bản và thuật toán mã hóa](https://sandbox.vnpayment.vn/apis/docs/chuyen-doi-thuat-toan/changeTypeHash.html) chỉ định HMAC-SHA512 cho phiên bản 2.1.0; trang QueryDR chỉ ghi `hashWithSecureType` với chuỗi dữ liệu nối bằng dấu `|`. Còn phải kiểm bằng một lần gọi sandbox thật.

Toàn bộ quy tắc đã được cập nhật trong [`BUSINESS_RULES.md`](BUSINESS_RULES.md).

### 13.7. Architect Review — đóng Phase 02 (CONDITIONAL PASS)

| Mục | Kết quả trong `BUSINESS_RULES.md` |
|---|---|
| A1 Thanh toán và hoàn tiền | Lần thử được tính và khoản dư; hoàn khoản dư không đổi trạng thái thanh toán của đơn; tin `PAID` lặp không tạo hoàn tiền; bằng chứng thành công muộn cho lần thử `FAILED`/`EXPIRED` được ghi nhận (`LATE_SUCCESS`); không mở lại đơn (BR-PAY-08…13, BR-REF-05/06, bảng 6.2) |
| A2 Nhất quán tồn kho | Phiếu giữ kho có dấu đã hủy; lệnh giữ đến muộn bị từ chối; mỗi lần chạy Saga một mã đơn mới; worker và Saga cạnh tranh bằng cập nhật có điều kiện; outbox gửi theo thứ tự từng đơn, bên nhận xử lý lệnh hủy đến trước (BR-INV-07/08/17, BR-CHK-10, BR-OBX) |
| A3 Phục hồi | 3/36 phút là mục tiêu khi hệ thống bình thường; phục hồi dựa trên trạng thái đã lưu (REC-16); bất biến phân loại "luôn đúng" / "sau phục hồi" / "mục tiêu" |
| A4 Auth và thông báo | Outbox cho Auth; thư chứa token không gửi khi hết hạn hoặc bị thay thế; không log token; thống nhất thu hồi phiên khi đổi/đặt lại mật khẩu (BR-NTF-05/06/15, BR-AUTH-04/10) |
| A5 Nhất quán khác | Dashboard 7 chỉ số tiền; hoàn tiền ghi nhãn mô phỏng; địa chỉ mặc định; chống né kiểm duyệt đánh giá; tra vận đơn không có tên; tìm cơ bản MUST, mở rộng SHOULD; truy vết đầy đủ FR/NFR/BR/UC/AC; đánh dấu mục lịch sử trong tài liệu này |
| A6 Quyết định | O-09 duyệt; O-11 ưu tiên Tác giả + Sách–Tác giả (chốt ở Phase 04); O-12 duyệt; O-13 giữ gọi đồng bộ; O-06 kiểm chứng ở thiết kế tích hợp, ghi NOT VERIFIED nếu chưa có credentials; O-05 UNKNOWN |

---

## 14. Câu hỏi vấn đáp mức giảng viên — [LỊCH SỬ] bổ sung bởi `BUSINESS_RULES.md` mục 16 và `USE_CASE_SPECIFICATION.md`

Mỗi câu: **Trả lời** (đúng với hiện trạng) · **Bằng chứng** · **Yếu** · **Xử lý**. Không trả lời bằng chức năng chưa có.

### Đề tài và phạm vi

**Q1. Vì sao bài toán này cần SOA?**
Trả lời: có các năng lực vòng đời khác nhau (kho, đơn, tiền, giao hàng) và một hệ thống ngoài. · BC: 5 service, Compose. · Yếu: quy mô nhỏ, monolith cũng làm được. · Xử lý: nói thẳng đây là lựa chọn học thuật và nêu chi phí của nó.

**Q2. Khách hàng của hệ thống là ai, bán gì?**
Trả lời: B2C, một nhà sách bán sách vật lý từ một kho. · BC: `PROPOSAL.md`. · Yếu: chưa viết thành giả định/ràng buộc. · Xử lý: bổ sung mục 4 vào tài liệu.

**Q3. Bốn nghiệp vụ cốt lõi là gì, vì sao Auth không tính?**
Trả lời: Catalog & Inventory, Cart & Order, Payment, Shipping; Auth là miền phụ trợ. · BC: `ANALYSIS.md` mục 1; đề mẫu xếp xác thực, tìm kiếm, hồ sơ, email vào chức năng hỗ trợ. · Yếu: gợi ý E-commerce của đề mẫu tách giỏ hàng thành nghiệp vụ riêng. · Xử lý: giải thích giỏ là tiền đề của đơn, còn giao hàng có vòng đời riêng (mục 2).

**Q4. Vì sao không có đổi trả, voucher, đánh giá?**
Trả lời: ngoài phạm vi, ưu tiên làm đúng luồng tiền và kho. · BC: mục 11. · Yếu: chính sách đổi trả chưa công bố. · Xử lý: D-11.

### Nghiệp vụ, tồn kho, giá

**Q5. Một bản ghi Book đại diện cho cái gì?**
Trả lời: một ấn bản bán được, ISBN, giá và tồn riêng. · BC: `catalog/models.py`. · Yếu: `slug` theo tên chặn ấn bản trùng tên. · Xử lý: slug kèm hậu tố.

**Q6. Sách nhiều tác giả thì sao?**
Trả lời: lưu một chuỗi; chưa có nhu cầu tra cứu theo từng tác giả. · BC: model. · Yếu: không lọc chính xác theo tác giả. · Xử lý: nêu là giới hạn.

**Q7. ISBN được kiểm tra thế nào?**
Trả lời: chỉ kiểm độ dài và duy nhất. · BC: `BookCreateBody`. · Yếu: **51/60 ISBN mẫu sai checksum**. · Xử lý: sửa dữ liệu hoặc ghi rõ là mã giả lập.

**Q8. Khi nào trừ kho? Vì sao không đợi thanh toán?**
Trả lời: trừ khi tạo đơn để không bán hai lần cùng một cuốn. · BC: `reserve`. · Yếu: đơn không trả giữ kho mãi. · Xử lý: D-02, D-03.

**Q9. Hai người mua cuốn cuối cùng?**
Trả lời: khóa dòng `FOR UPDATE`, một người thành công. · BC: TC-14. · Yếu: không. · Xử lý: sẵn sàng demo.

**Q10. Admin sửa tồn kho lúc đang có đơn?**
Trả lời: `PATCH inventory` có khóa; `PUT` sách thì không. · BC: `catalog.py:286, 314`. · Yếu: có thể mất cập nhật. · Xử lý: bỏ tồn khỏi `PUT`.

**Q11. Hàng hoàn về có cộng kho ngay không?**
Trả lời: hiện cộng ngay khi chọn `RETURNED`. · BC: `order/routers/internal.py:136`. · Yếu: hàng chưa về, có thể hỏng. · Xử lý: D-07.

**Q12. Giá đổi sau khi khách bỏ vào giỏ?**
Trả lời: giỏ luôn hiển thị giá hiện hành; đơn dùng giá lúc đặt. · BC: `cart.py`, `reserve`. · Yếu: đổi giữa lúc xem và bấm đặt thì **không báo** (REPRO-01). · Xử lý: D-08.

**Q13. Sửa giá sách có làm sai đơn cũ không?**
Trả lời: không, đơn lưu snapshot. · BC: `order_items`. · Yếu: không. · Xử lý: demo.

**Q14. Sách ngừng bán đang nằm trong giỏ?**
Trả lời: hiện bị ẩn, checkout bị từ chối. · BC: REPRO-02. · Yếu: khách bị kẹt. · Xử lý: sửa trước khi bảo vệ.

### Trạng thái, thanh toán, giao hàng

**Q15. Phân biệt trạng thái đơn và thanh toán?**
Trả lời: đơn theo tiến trình giao, thanh toán theo dòng tiền. · BC: `status`, `payment_status`. · Yếu: thiếu trạng thái hoàn tiền; có tổ hợp `CANCELLED/PAID`. · Xử lý: D-05.

**Q16. Khi nào được hủy đơn?**
Trả lời: `PENDING_PAYMENT`, hoặc `CONFIRMED` COD. · BC: BR12, TC-12. · Yếu: đơn `PROCESSING` không ai hủy được. · Xử lý: D-04.

**Q17. Đã trả VNPay mà giao không được thì tiền đi đâu?**
Trả lời: hiện **không được xử lý**. · BC: REPRO-07. · Yếu: lỗi nghiêm trọng. · Xử lý: D-05 trước khi bảo vệ.

**Q18. Khách hủy rồi mới trả tiền xong?**
Trả lời: hiện trả `02` và không ghi nhận. · BC: REPRO-06. · Yếu: mất dấu tiền. · Xử lý: EX-08.

**Q19. Return URL khác IPN ra sao?**
Trả lời: Return qua trình duyệt, IPN từ server VNPay. · BC: `payments.py`. · Yếu: Return đang đổi trạng thái, trái khuyến nghị. · Xử lý: D-14.

**Q20. IPN gọi hai lần?**
Trả lời: lần hai trả `02`, không đổi dữ liệu. · BC: TC-08. · Yếu: không. · Xử lý: demo.

**Q21. COD được coi là đã thu khi nào?**
Trả lời: khi giao thành công. · BC: BR13. · Yếu: Admin còn xác nhận được **trước** khi giao (REPRO-05). · Xử lý: D-06.

**Q22. Shipping chết đúng lúc thanh toán thành công?**
Trả lời: đơn `CONFIRMED` nhưng thiếu vận đơn, hiện không tự phục hồi. · BC: REPRO-08. · Yếu: câu hỏi rất dễ bị hỏi. · Xử lý: EX-14.

**Q23. Phí vận chuyển tính ra sao?**
Trả lời: 3 vùng theo tỉnh, phụ phí từ cuốn thứ 4, miễn phí từ 300.000đ. · BC: `pricing.py`. · Yếu: không dùng trọng lượng; tỉnh gõ tự do. · Xử lý: giải thích đơn giản hóa; chọn tỉnh từ danh sách.

**Q24. Vận chuyển này có thật không?**
Trả lời: mô phỏng, Admin đóng vai đơn vị vận chuyển. · BC: `carrier_name` cố định. · Yếu: không. · Xử lý: nói rõ ngay khi demo.

### Use Case và ERD

**Q25. Vì sao "Tính phí vận chuyển" là use case?**
Trả lời: khó bảo vệ, nó là bước của "Đặt hàng". · BC: sơ đồ PNG. · Yếu: sai khái niệm use case. · Xử lý: bỏ (U-2).

**Q26. Vì sao VNPay `«extend»` Đặt hàng?**
Trả lời: chỉ xảy ra khi chọn VNPay; COD vẫn hoàn tất use case gốc. · BC: `ANALYSIS.md`. · Yếu: thiếu extension point, thiếu association với khách. · Xử lý: U-3, U-4.

**Q27. Vì sao không có FK giữa `orders` và `books`?**
Trả lời: khác database; tham chiếu logic bằng UUID, kiểm qua API. · BC: models. · Yếu: toàn vẹn do ứng dụng. · Xử lý: nêu sách chỉ xóa mềm.

**Q28. Vì sao đơn và payment là 1–N?**
Trả lời: để cho phép nhiều lần thử thanh toán. · BC: không có UQ `order_id`. · Yếu: nghiệp vụ **chưa tạo được** lần thử thứ hai. · Xử lý: hoặc làm thanh toán lại, hoặc đổi thành 1–0..1.

**Q29. Một đơn có thể có hai vận đơn không?**
Trả lời: không, `order_id` UQ; giao lại ghi bằng sự kiện. · BC: `shipment` model. · Yếu: chưa có sự kiện giao lại. · Xử lý: EX-11.

**Q30. Snapshot có vi phạm chuẩn hóa không?**
Trả lời: dư thừa có chủ đích để giữ sự thật tại thời điểm mua. · BC: `order_items`. · Yếu: không. · Xử lý: —.

### Microservices và giao dịch phân tán

**Q31. Vì sao không tách Inventory khỏi Catalog?**
Trả lời: một kho, tồn gắn với ấn bản; tách làm tăng gọi mạng và Saga. · BC: mục 10.1. · Yếu: không. · Xử lý: nêu điều kiện sẽ tách (nhiều kho).

**Q32. Vì sao không dùng 2PC?**
Trả lời: database độc lập, dùng Saga orchestration và bù trừ. · BC: `orders.py`. · Yếu: bù trừ không bền vững. · Xử lý: EX-13.

**Q33. Service chết giữa Saga?**
Trả lời: hiện **mất tồn kho và kẹt key**. · BC: REPRO-11. · Yếu: tài liệu Q&A hiện nói ngược lại. · Xử lý: sửa code rồi mới trả lời.

**Q34. Bấm đặt hàng hai lần?**
Trả lời: cùng key thì an toàn khi tuần tự; đồng thời khác key hoặc key đã lỗi vẫn ra hai đơn. · BC: TC-13, REPRO-03, 04. · Yếu: như trên. · Xử lý: EX-04, 05.

**Q35. Làm sao chắc không hoàn kho hai lần?**
Trả lời: log `RELEASE` theo mã đơn và cờ `inventory_released`. · BC: `catalog/internal.py:140`. · Yếu: API nhận số lượng tùy ý (REPRO-09). · Xử lý: EX-12.

**Q36. Nếu một service bị lộ secret?**
Trả lời: HS256 dùng chung nên giả được token mọi vai trò. · BC: `config.py`. · Yếu: giới hạn thiết kế. · Xử lý: nêu RS256 là hướng nâng cấp.

**Q37. Người ngoài biết mã vận đơn thì thấy gì?**
Trả lời: hiện thấy tên, SĐT, địa chỉ. · BC: REPRO-10. · Yếu: lộ PII. · Xử lý: sửa trước khi mở Internet.

**Q38. Grafana giúp phát hiện sự cố nghiệp vụ nào?**
Trả lời: chỉ chỉ số kỹ thuật. · BC: dashboard JSON. · Yếu: không thấy đơn kẹt. · Xử lý: thêm bộ đếm bù trừ lỗi.

### Câu trả lời soạn sẵn cần sửa

File `docs/01_Giai_Thich_Toan_Bo_Du_An_BookStore3P.docx`, phần Q&A: câu 4 (bấm đúp không tạo hai đơn), câu 5 (bù trừ khi lỗi/timeout), câu 6 (không cộng trùng tồn) **khẳng định mạnh hơn thực tế** (REPRO-03, 04, 09, 11). Không dùng nguyên văn trước khi sửa code.

---

## 15. Rủi ro và nội dung chưa kiểm chứng

**Chưa kiểm chứng**
- VNPay Sandbox thật, ngrok, IPN từ Internet.
- Hợp đồng API truy vấn/hoàn tiền của VNPay (trang `querydr&refund` chưa đọc).
- Gmail SMTP: thông số và hạn mức lấy từ nguồn bên thứ ba, chưa đọc trang Google; chưa gửi thử.
- `start-windows.bat`, `start-mac.command`, macOS.
- Giao diện trên trình duyệt (chỉ đọc code frontend), Swagger UI, nội dung panel Grafana.
- Trang FAHASA (bị chặn).
- Rủi ro chỉ suy từ code: ORD-5, ORD-6, INV-6, PAY-7, SHP-7, SHP-8, EX-16.
- 14 test E2E không chạy lại trong Phase 01 và 01.1.

**Rủi ro dự án**

| Rủi ro | Giảm thiểu |
|---|---|
| Giảng viên hỏi ngoại lệ và hệ thống sai | Làm nhóm MUST trước |
| Chưa kiểm chứng ngrok → trần 8.5, không đạt mốc 8.0 | Kiểm chứng ngay sau khi sửa domain VNPay, trước Phase 06 nếu được phép |
| Phạm vi email làm chậm phần cốt lõi | Email ở mức SHOULD; làm sau nhóm MUST |
| Gmail chặn hoặc hết hạn mức khi demo | Tài khoản riêng; test dùng Mailpit; chuẩn bị ảnh hộp thư làm bằng chứng dự phòng |
| Đổi hành vi (TC-09, TC-10, TC-12) làm hỏng test cũ | Viết lại test theo quy tắc mới trước khi sửa code |
| Đổi schema không áp dụng lên volume cũ | BR-MIG |
| Vẽ sơ đồ trước khi chốt quy tắc rồi phải vẽ lại | Theo đúng thứ tự Phase của Architect |
| Phạm vi phình | Giữ danh sách OUT |

**Dấu vết môi trường sau kiểm định Phase 01:** stack tạm đã gỡ, không tạo volume dữ liệu. Docker giữ lại image `bs3p-audit-*` và có thêm volume hạ tầng build `buildx_buildkit_default_state`. Phase 01.1 không chạy Docker.

---

## 16. Lộ trình đề xuất (theo thứ tự chính thức của Architect) — [LỊCH SỬ] gói công việc tham khảo cho Phase 06

Không sửa code trước **Design Review Gate**.

| Phase | Đầu ra | Đầu vào từ tài liệu này |
|---|---|---|
| 02 Business Rules | Bộ quy tắc nghiệp vụ chính thức; sơ đồ trạng thái đơn, lần thanh toán, giữ kho, vận đơn, hoàn tiền, thư; tiêu chí chấp nhận cho từng EX | Mục 6, 7, 13 |
| 03 Use Case | Sơ đồ và đặc tả UC01–UC19, có luồng ngoại lệ nghiệp vụ | Mục 8 |
| 04 ERD | ERD 5 hoặc 6 database, crow's foot, ràng buộc, kế hoạch migration | Mục 9, BR-MIG |
| 05 Microservices Architecture | Sơ đồ kiến trúc, hợp đồng API nội bộ, outbox/worker, sequence cho checkout, IPN, hủy, hàng hoàn, email | Mục 10, 13.3 |
| Design Review Gate | Architect nghiệm thu 02–05 | — |
| 06 Source Code | Các gói WP dưới đây | — |
| 07–08 | SAD, slide, kiểm chứng ngrok/VNPay/Gmail, demo, bảo vệ | Mục 12, 14 |

**Gói công việc cho Phase 06** (chỉ để lập kế hoạch)

| Gói | Nội dung | Nghiệm thu |
|---|---|---|
| WP1 Cấu hình, riêng tư | PAY-1, SHP-2 | URL đúng domain; tra mã không lộ PII |
| WP2 Giữ kho (MUST) | BR-INV, EX-12, EX-19 | REPRO-09 cho `[10, 8, 8, 8, 10]`; không còn ghi đè tồn qua `PUT` |
| WP3 Chống trùng, phục hồi Saga | EX-04, 05, 13, 15; BR-CAN-03 | REPRO-03, 04, 11 không còn tái hiện |
| WP4 Tiền | BR-PAY, BR-REF, BR-COD, BR-RET | Không còn đơn hủy có tiền đã thu mà thiếu yêu cầu hoàn |
| WP5 Tác vụ nền | EX-09, 14 | Đơn quá hạn tự hủy; vận đơn tự bù |
| WP6 Giỏ, giá, hủy | BR-PRC, BR-CAN, EX-17 | REPRO-01, 02 không còn; hủy đồng thời chỉ một kết quả |
| WP7 Hàng hoàn | EX-11 | Kho chỉ tăng khi xác nhận nhận hàng |
| WP8 Migration | BR-MIG | Nâng cấp được bản sao volume cũ mà không mất dữ liệu |
| WP9 Email (nếu duyệt) | Mục 13.3 | Thư tới hộp thư thật; tắt Notification không làm hỏng đặt hàng |
| WP10 Test, dữ liệu | Test cho từng EX; ISBN; địa chỉ | Bộ test mới đạt trên volume mới |

---

## 17. Files Changed

| Tệp | Thay đổi |
|---|---|
| `docs/BUSINESS_DOMAIN_AUDIT.md` | Tạo ở Phase 01; cập nhật ở Phase 01.1; chưa commit |

Không tệp nào khác thay đổi. Ảnh đề và rubric nằm trong `SAMPLE & RUBRICS/`, bị `.gitignore` loại.

---

## 18. Final Verdict

**Phase 01.1: PARTIAL — chờ Architect phê duyệt 12 mục ở 13.4.**

- Đã đối chiếu đủ 8 ảnh đề mẫu và phiếu chấm; rubric tóm tắt trong bản bàn giao khớp về điểm và điều kiện trần.
- **Đề tài:** hợp lý, giữ nguyên; bốn nghiệp vụ cốt lõi khớp yêu cầu "ít nhất bốn".
- **Thiết kế nghiệp vụ:** các quyết định đã được viết lại thành quy tắc kiểm được (mục 13.2), nhưng chưa là thiết kế chính thức cho đến khi Phase 02 nghiệm thu.
- **Hệ thống:** chưa sẵn sàng bảo vệ do các lỗi P0 về tiền, kho và phục hồi (không đổi so với Phase 01).

| Giữ | Sửa | Bổ sung | Loại bỏ |
|---|---|---|---|
| 4 nhóm cốt lõi, 5 service nghiệp vụ, DB-per-service | Idempotency, Saga, giỏ, giá, Return URL | Bản ghi giữ kho, nhiều lần thanh toán, hoàn tiền thủ công, đối soát COD, hết hạn, migration | "Tính phí", "metrics" khỏi use case |
| Giá phía server, snapshot, khóa kho | Thu/đối soát COD, hàng hoàn, quyền hủy | Notification Service + Gmail (nếu duyệt) | Ghi đè tồn kho qua `PUT`; xác nhận thu COD trước khi giao |
| RBAC, chặn `/internal` | PII, domain VNPay, 3 sơ đồ, Q&A | SAD, slide, kiểm chứng ngrok | Nhánh Admin `CONFIRMED` không dùng |

Dừng tại đây, chờ Software Architect kiểm duyệt. Không tự chuyển Phase.
