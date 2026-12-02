# BookStore3P — Tiến độ dự án

> Cập nhật lần cuối 03/12/2026 khi chủ dự án duyệt đóng Phase 07. [Quyết định thiết kế](DESIGN_REVIEW_GATE.md) · [Kế hoạch](IMPLEMENTATION_PLAN.md)

## 1. Trạng thái các phase

| Phase | Nội dung | Kết luận của Software Architect | Ngày |
|---|---|---|---|
| 00 | Chuẩn bị dự án, an toàn baseline (commit `dc88e72`) | **PASS** | 01/12/2026 |
| 01 | Khảo sát miền nghiệp vụ (`BUSINESS_DOMAIN_AUDIT.md`) | **PASS** | 01/12/2026 |
| 02 | Quy tắc nghiệp vụ (`BUSINESS_RULES.md`) | **PASS** | 01/12/2026 |
| 03 | Use Case (`USE_CASE_SPECIFICATION.md`, sơ đồ UC) | **PASS ở mức thiết kế** | 01/12/2026 |
| 04 | ERD (`ERD_SPECIFICATION.md`, sơ đồ ERD) | **PASS ở mức thiết kế** | 01/12/2026 |
| 05 | Kiến trúc Microservices, API (`MICROSERVICES_ARCHITECTURE.md`, `API_SPECIFICATION.md`) | **PASS ở mức thiết kế** | 01/12/2026 |
| Gate | Design Review Gate (`DESIGN_REVIEW_GATE.md`) | **PASS để bắt đầu P6-00** | 01/12/2026 |
| 06 | Triển khai theo giai đoạn P6-00 … P6-10 | **CONDITIONAL PASS — DEVELOPMENT/DEMO CLOSED** theo quyết định nghiệm thu P6-10 của Architect. Lịch sử từng giai đoạn ở mục 4. | 03/12/2026 |
| 07 | Triển khai demo chính thức | **CONDITIONAL PASS — READY FOR ACADEMIC DEMONSTRATION**. Chủ dự án đã duyệt đóng Phase 07. Hai đơn VNPay Sandbox đã đối chiếu IPN/Payment/Order/Shipping/Outbox/Notification. Hoàn mô phỏng 81.000 đ, Operator xác nhận nhận Gmail và truy cập bằng điện thoại. Gmail ngoài allowlist cũ và toàn phạm vi AC-NTF-08 còn mở. [Báo cáo triển khai](PHASE_07_DEPLOYMENT_REPORT.md) | 03/12/2026 |

## 2. Baseline thiết kế đã đóng băng

6 microservice · 6 logical database · 34 bảng nghiệp vụ mục tiêu · 31 Use Case · 202 Business Rules · 61 FR · 18 NFR · 104 Acceptance Criteria · 105 endpoint (106 sau khi Architect chấp thuận `GET /api/v1/admin/authors` ở P6-03) · 19 luồng giao tiếp.

Phạm vi sản phẩm đóng băng: không bổ sung chức năng kinh doanh hoặc microservice mới. Thay đổi thiết kế phát sinh khi triển khai phải sửa tài liệu thiết kế trước và được duyệt (N-04).

Mục tiêu hiện hành sau D-49…D-60 là **35 bảng nghiệp vụ**, hai bảng lưu trữ Payment chỉ đọc và **111 AC**. Số liệu trên ghi lại baseline.

P6-10 xác minh **108 endpoint thiết kế**, **107 API triển khai**, UC16 **NOT IMPLEMENTED — COULD** và **3 alias Shipping ngoài danh mục chính**. Catalog có 34 endpoint, gồm hai API đọc bổ sung phục vụ UC15 và UC20. [Danh mục API](API_SPECIFICATION.md#22-catalog--inventory-service-catalog-service-34-endpoint)

## 3. Chưa kiểm chứng (NOT VERIFIED)

V00–V03 và Gmail SMTP xác thực/xác nhận thanh toán qua HTTPS có bằng chứng thật từ P6-05. Phase 07 có thêm hai đơn thực tế trên bản demo cuối và xác nhận Operator về truy cập bằng điện thoại. QueryDR V05/V06/V11 **BLOCKED**. V04/V07/V08/V09 và E-28 toàn phạm vi provider còn **NOT VERIFIED**. AC-NTF-08 **PARTIAL**, chưa có xác minh Gmail ngoài allowlist cũ và đầy đủ luồng đặt lại mật khẩu qua tunnel. **AC-MIG-01 NOT PASSED**. P6-10 đã xuất lại và kiểm bố cục 24 PNG và 3 PDF sơ đồ. [Ma trận nghiệm thu P6-05](P6_05_FINAL_ACCEPTANCE_REPORT.md) · [Kiểm chứng tích hợp P6-10](P6_10_VERIFICATION_REPORT.md) · [Phase 07](PHASE_07_DEPLOYMENT_REPORT.md)

## 4. Phase 06

| Giai đoạn | Trạng thái | Ghi chú |
|---|---|---|
| P6-00 An toàn database và migration | **CONDITIONAL PASS** (Architect, 01/12/2026); **AC-MIG-01 NOT PASSED** | Đạt: backup + khôi phục thật; `0001_baseline` khớp schema `create_all` và bản sao legacy, stamp bản sao (từ chối đúng 3 trường hợp sai); `0002_expand` diễn tập trên bản sao không đổi dữ liệu cũ; hồi quy baseline 14/14 trước và sau mở rộng; `tests/db` 94/94 trên PostgreSQL 16.16; `notification_db` thêm được vào volume đang có; audit legacy (68 mục kiểm thủ công); 123 CHECK / 27 FK khớp từng tên. **AC-MIG-01: chưa đạt** — dừng trước bước chuyển dữ liệu; quyết định về dữ liệu legacy và chiến lược Expand → Backfill → Contract theo giai đoạn đã ghi ở `IMPLEMENTATION_PLAN.md` (P6-00, N-09). Chi tiết: [`P6_00_VERIFICATION_REPORT.md`](P6_00_VERIFICATION_REPORT.md) |
| P6-01 Nền tảng dùng chung | **PASS** (Architect, 01/12/2026) ở phạm vi thư viện và nền tảng dùng chung | `shared/bookstore_shared`: lỗi thống nhất, `X-Request-ID`, client nội bộ theo hợp đồng S1–S9, xác thực nội bộ (thời gian hằng + danh sách bên gọi), JWT/chủ sở hữu, outbox lease. Test: 17 outbox (1 000 sự kiện / 50 đối tượng / 2 tiến trình, chết/treo worker, bản trùng đến muộn) + 14 quy ước + 9 Gateway + 14 baseline + 94 database = 148 khi bàn giao; 153 khi đóng (thêm kiểm đa đích, `SKIPPED`, bản trùng đến muộn, hạn chót tổng, Gateway xóa header lúc chạy). AC-OBX-02/03 đạt **ở mức thư viện**. Mức kiểm chứng trên Order thật được ghi ở báo cáo P6-04. Chi tiết: [`P6_01_VERIFICATION_REPORT.md`](P6_01_VERIFICATION_REPORT.md) |
| P6-02 Auth & User, Notification | **CONDITIONAL PASS** (Architect, 01/12/2026); đóng với kiểm bổ sung: access token chỉ trong bộ nhớ (AD-11), sửa race đăng nhập mật khẩu cũ ∥ đặt lại, UC04 không áp dụng Admin, seed không xác minh/nâng quyền email trùng; hồi quy **231 passed** | `auth_db` `0003_contract` (Backfill + Contract) trên DB mới và bản sao legacy: dữ liệu giữ nguyên (hash trước/sau trùng), 0 tài khoản legacy tự xác minh, chỉ khác ERD ở cột `addresses.district` deprecated. Auth UC01–UC04, UC06 (+UC05 SHOULD): token chỉ lưu hash, link fragment + POST, refresh xoay vòng/thu hồi, khóa `users` → `refresh_sessions`. S9 checkout-profile. Notification Service mới (port 8006, `notification_db`): idempotent theo `event_key`, tombstone, worker SMTP có rào chắn, thử lại 1/5/15/30/60 phút × 6. Test: 63 mới; hồi quy tích lũy **216 passed, 0 skip**. Gmail thật (AC-NTF-03, G-01 … G-05): **PASS trong phạm vi localhost** theo kiểm thử của human operator 01/12/2026 (mục 5). **NOT VERIFIED:** ngrok, URL công khai, thiết bị khác, AC-NTF-08. **AC-CHK-05 PASS tại P6-04.** Chi tiết: [`P6_02_VERIFICATION_REPORT.md`](P6_02_VERIFICATION_REPORT.md) |
| P6-03 Catalog & Inventory | **PASS** trong phạm vi development/demo (Architect, 01/12/2026); catalog legacy migration **PARTIAL**; đóng với khóa ISBN mở rộng và đồng bộ `GET /api/v1/admin/authors`; hồi quy 268 test | `catalog_db` `0003_contract`: DB mới khớp ERD trừ 2 cột deprecated; bản sao legacy **dừng đúng điều kiện** (64 ISBN sai, 42 biến động cũ chưa đối chiếu), dữ liệu giữ nguyên → **PARTIAL**. Seed demo 26 ấn bản ISBN có nguồn (Open Library); bảng đối chiếu ISBN legacy chờ duyệt. UC07/17/18/19, S1/S2/A2, API chuyển tiếp cho Order baseline. REPRO-09 `[10, 8, 8, 8, 10]`; 20 lệnh giữ ∥ tồn 5 → đúng 5. Hồi quy **267 passed, 0 skip**. AC-MIG-01 vẫn NOT PASSED. Chi tiết: [`P6_03_VERIFICATION_REPORT.md`](P6_03_VERIFICATION_REPORT.md) |
| P6-04 Cart, Voucher, Order Saga | **CONDITIONAL PASS — DEVELOPMENT PHASE CLOSED** (Architect, 01/12/2026) | D-47, D-48, G-05, AC-OBX-02/03 với consumer hoạt động và AC-CHK-05 **PASS** trong phạm vi kiểm chứng. Hồi quy **337 PASS, 1 FAIL, 0 SKIP, 6 XFAIL**. Kiểm tập trung **42/42**, Cart **7/7** sau sửa đồng bộ test, lặp ca đồng thời **3/3**, Gateway **10/10**, Outbox **24/24**. Giữ log 329 PASS trước review. [Báo cáo P6-04](P6_04_VERIFICATION_REPORT.md) |
| P6-05 Payment và VNPay | **CONDITIONAL PASS — DEVELOPMENT/DEMO CLOSED** (Architect, 02/12/2026) | Hai giao dịch Sandbox PAY/IPN/Return thành công, V03 hủy đạt, Gmail qua HTTPS đạt. Full regression 459 collected, 450 PASS, 7 FAIL, 2 strict XFAIL thuộc Shipping, exit 1. Targeted rerun 7/7 PASS, exit 0. QueryDR thực tế BLOCKED, `VNPAY_QUERYDR_TRUSTED=false`. [Báo cáo nghiệm thu](P6_05_FINAL_ACCEPTANCE_REPORT.md) |
| P6-06 Shipping, COD và Refund | **CONDITIONAL PASS — DEVELOPMENT/DEMO CLOSED** (Architect, 02/12/2026) | UC08, UC22, UC23, UC25, UC26. Hồi quy tập trung 58 PASS, 1 FAIL do sắp xếp log tồn theo UUID, exit 1. Rerun 13/13 PASS, exit 0, gồm hai ca Shipping trước đây strict XFAIL. Schema 5/5, Chrome 3/3. Shipping `0003_contract` chặn upgrade trên bản sao có lịch sử. [Báo cáo P6-06](P6_06_VERIFICATION_REPORT.md) |
| P6-07 Review & Rating | **PASS — DEVELOPMENT/DEMO CLOSED** (Architect, 02/12/2026) | UC15, UC20 và AC-REV-01…07. Lần đầu 24 PASS, 1 FAIL do Chrome và pytest chọn chung sách QA. Rerun tập trung 25/25 PASS, Chrome với sách riêng 3/3 PASS. BR-REV-12 giới hạn ghi theo khách còn mở ở mức SHOULD. [Báo cáo P6-07](P6_07_VERIFICATION_REPORT.md) |
| P6-08 Frontend, Admin và dữ liệu sách | **PASS — DEVELOPMENT/DEMO CLOSED** (Architect, 02/12/2026), gồm P6-08.1 và P6-08.2 | P6-08 hồi quy tập trung **34/34 PASS**. Chrome QA đạt luồng chính, AC-ADM-01 và AC-UX-01. P6-08.1 seed/restart **2/2 PASS**, Chrome **21/21** liên kết bìa. P6-08.2 seed/restart **2/2 PASS** trên stack sạch, Chrome **41/41** bìa. Bộ demo có 41 ấn bản, 15 ấn bản tiếng Việt và 7 thể loại. Bìa phụ thuộc CDN Open Library và có fallback. UC16 **NOT IMPLEMENTED — COULD**. [Báo cáo P6-08](P6_08_VERIFICATION_REPORT.md) |
| P6-09 Monitoring và Dashboard Admin | **PASS — DEVELOPMENT/DEMO CLOSED** (Architect, 02/12/2026) | AC-OBS-01, AC-RPT-01 và AC-RPT-02 đạt trong QA. Unit ngày **3 PASS**. Trước khi Docker phục hồi **1 FAIL, 3 ERROR**. Lượt tích hợp **2 PASS, 2 ERROR** do timeout đăng nhập. Chạy lại đúng hai ca Admin **2 PASS, exit 0**, dùng timeout client QA 35 giây. Timeout runtime giữ nguyên. Architect đã duyệt cả 5 ảnh bằng chứng. [Báo cáo kiểm chứng](P6_09_VERIFICATION_REPORT.md) |
| P6-10 | **CONDITIONAL PASS — DEVELOPMENT/DEMO CLOSED** (Architect, 03/12/2026) | Baseline `6d57c3a46a192aa269996b9670ee2f71e38b45d4`. Full đầu 488 collected, 434 PASS, 52 FAIL, 2 ERROR, exit 1. Rerun đầu 8/8 PASS, exit 0. Full chốt trên volume mới 488 collected, 486 PASS, 2 FAIL, exit 1. Rerun Dashboard và hủy COD 5/5 PASS, exit 0. Ca hủy COD đóng sau khi đồng bộ assertion với D-47. Timeout Catalog summary khi service dừng vẫn mở, nguyên nhân gốc chưa xác định. Cả 12 REPRO đạt, Chrome smoke đạt và backup/restore năm bản sao đạt. QueryDR thật **BLOCKED**, `VNPAY_QUERYDR_TRUSTED=false`, **AC-MIG-01 NOT PASSED**. [Báo cáo kiểm chứng](P6_10_VERIFICATION_REPORT.md) |

| Điều kiện còn mở | Theo dõi và kiểm lại |
|---|---|
| P6-00: AC-MIG-01 **NOT PASSED** | Nghiệm thu tổng thể trên bản sao legacy ở P6-10. |
| P6-02: Gmail và HTTPS | Mẫu localhost lịch sử ở mục 5. P6-05 xác minh thêm link xác thực qua ngrok và email xác nhận thanh toán thật. Kiểm thiết bị và tình huống còn lại ở P6-10. |
| P6-03: migration legacy **PARTIAL** | Đối chiếu ISBN, dữ liệu đơn và biến động tồn trước khi nâng cấp bản sao. |
| P6-04: Payment/Shipping và các AC phụ thuộc | Kiểm consumer Payment và Shipping theo P6-05/06. P6-10 nghiệm thu FIFO toàn aggregate trên môi trường tích hợp. |
| P6-10 nghiệm thu tích hợp | Đã tắt ngoại lệ D-47, bật đủ bốn consumer và kiểm FIFO theo toàn aggregate. Theo dõi timeout Catalog summary khi service dừng. |
| Điều kiện chuyển sang Phase 07 | Đã đối chiếu Swagger/OpenAPI qua tunnel, hai đơn VNPay Sandbox, Gmail của luồng hoàn mô phỏng và truy cập điện thoại ở Phase 07. Gmail ngoài allowlist cũ và AC-NTF-08 đầy đủ còn mở. |
| P6-10: thời điểm tính bán chạy | BR-SRC-06 và BR-INV-16 thống nhất tại thời điểm `DELIVERED`, Catalog xét reservation `CONSUMED` và cửa sổ 30 ngày. Ca kiểm cửa sổ và thứ hạng đã PASS. |
| P6-05: QueryDR và legacy | O-06 và AC-RCN-05 còn mở. Xác nhận endpoint, quyền merchant, IP máy chủ và phản hồi có chữ ký, đủ binding trước khi xét bật trust. AC-MIG-01 NOT PASSED, gồm hai COD PAID thiếu bằng chứng Shipping. Giữ việc đối soát trên bản sao đã duyệt. |

### Tích hợp VNPay với merchant mới

Ngày 02/12/2026, merchant mới chạy PAY được cấp riêng, có hai IPN thành công và một IPN hủy. Cấu hình QueryDR giữ endpoint đã công bố và trust tắt. Đã sửa cách lấy IP máy chủ. Chưa xác minh nguyên nhân provider trả unsigned 99. [Chi tiết nghiệm thu và điều kiện chuyển tiếp](P6_05_FINAL_ACCEPTANCE_REPORT.md)

## 5. Gmail SMTP thật (human operator, 01/12/2026)

Stack `bs3p-demo`, database demo riêng, Gmail App Password chỉ nằm trong `.env.demo` (bị Git ignore). Thư chỉ gửi tới hộp thư nhóm trong allowlist.

| Mã | Kết quả | Human operator xác nhận | Bằng chứng lưu trong `evidence/gmail-smtp/` |
|---|---|---|---|
| G-01 | **PASS** | Nhận thư xác minh thật | `notification-final.txt`: `EMAIL_VERIFICATION` `SENT`, `attempt_count=1` |
| G-03 | **PASS** | Mở liên kết trên chính laptop demo, xác minh và đăng nhập được | Không có (chỉ xác nhận của human operator) |
| G-04a (AC-NTF-03) | **PASS** ở localhost | Nhận thư "Đặt hàng thành công" của đơn COD `BS20261201-4UUEMK` (106.000 VND) | `ORDER_PLACED` `SENT`, `attempt_count=1`. File **không** chứa mã đơn hay người nhận |
| G-04b | **PASS** | Nhận thư "Đơn hàng đã hủy" của cùng đơn | `ORDER_CANCELLED` `SENT`, `attempt_count=1` |
| G-05 | **PASS** | Bộ lọc runtime từ chối cả hai địa chỉ seed. Không gửi thư thật tới seed | Không có output lệnh G-05 |
| G-02 / G-02b | **PASS** với sai khác kịch bản | Cố ý cấu hình sai `SMTP_PASSWORD`, dùng **quên mật khẩu** thay cho đăng ký tài khoản thứ hai để giữ allowlist. Quan sát thư `PASSWORD_RESET` ở `PENDING`, `attempt_count=1`, `last_error` = `SMTPServerDisconnected`. Sau khi khôi phục mật khẩu và recreate riêng Notification, **cùng thư đó** thành `SENT`. Nhận thư thật. **Không** quan sát được `SMTP 535` như hướng dẫn dự kiến | Chỉ trạng thái cuối: `PASSWORD_RESET` `SENT`, `attempt_count=2`, `last_error` rỗng. Trạng thái trung gian **không** được lưu |
| G-02: log không chứa mật khẩu, địa chỉ, liên kết | **NOT VERIFIED** | — | Chưa có bằng chứng |

Hai file trong `evidence/gmail-smtp/` giữ **cục bộ, chưa commit** (Architect chấp thuận 01/12/2026):

- `notification-final.txt`: kết quả `SELECT created_at, type, status, attempt_count, last_error` sau cùng, 4 dòng. Không có địa chỉ, token hay liên kết.
- `docker-status.txt`: trạng thái 11 container của `bs3p-demo`, Notification được tạo lại sau các service khác.

Ảnh hộp thư, trạng thái trung gian của G-02, kết quả lệnh G-05 và dòng log `smtp_configured` chỉ có xác nhận của human operator, không có trong repository hay hai file trên.

Stack demo đã `down` không kèm `-v`. Volume `bs3p-demo_postgres_data` và `bs3p-p604-closure-final-postgres` được giữ. Truy cập công khai/ngrok, xác minh trên thiết bị khác và AC-NTF-08 thuộc P6-10.
