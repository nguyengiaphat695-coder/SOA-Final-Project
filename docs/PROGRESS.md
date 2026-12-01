# BookStore3P — Tiến độ dự án

> Cập nhật lần cuối: 01/12/2026. Nguồn quyết định: [`DESIGN_REVIEW_GATE.md`](DESIGN_REVIEW_GATE.md) (mục 0). Kế hoạch: [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md).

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
| 06 | Triển khai theo giai đoạn P6-00 … P6-10 | P6-00: **CONDITIONAL PASS** (AC-MIG-01 chưa đạt). P6-01: **PASS**. P6-02: **CONDITIONAL PASS** (`b6fc42f`). P6-03: **PASS** ở dev/demo (`1766d8b`), legacy **PARTIAL**. P6-04: **CONDITIONAL PASS — DEVELOPMENT PHASE CLOSED** (Architect) | 01/12/2026 |

## 2. Baseline thiết kế đã đóng băng

6 microservice · 6 logical database · 34 bảng nghiệp vụ mục tiêu · 31 Use Case · 202 Business Rules · 61 FR · 18 NFR · 104 Acceptance Criteria · 105 endpoint (106 sau khi Architect chấp thuận `GET /api/v1/admin/authors` ở P6-03) · 19 luồng giao tiếp.

Phạm vi sản phẩm đóng băng: không bổ sung chức năng kinh doanh hoặc microservice mới. Thay đổi thiết kế phát sinh khi triển khai phải sửa tài liệu thiết kế trước và được duyệt (N-04).

## 3. Chưa kiểm chứng (NOT VERIFIED)

VNPay Sandbox (V-01 … V-10, chữ ký QueryDR O-06, tính duy nhất `vnp_TransactionNo`), Gmail SMTP (G-01 … G-03), ngrok, migration chuyển dữ liệu và siết ràng buộc (AC-MIG-01). Đã kiểm chứng ở P6-00: DDL mục tiêu trên PostgreSQL 16.16, bước mở rộng trên bản sao dữ liệu cũ. P6-02: Backfill + Contract của `auth_db` trên bản sao legacy. P6-03: contract `catalog_db` trên bản sao legacy dừng có kiểm soát (PARTIAL, chờ bảng đối chiếu ISBN và dữ liệu đơn ở P6-04). Gửi thư mới kiểm với Mailpit, chưa với Gmail. Giảng viên **chưa** xác nhận phạm vi. Công nghệ seminar (O-05): UNKNOWN.

## 4. Phase 06

| Giai đoạn | Trạng thái | Ghi chú |
|---|---|---|
| P6-00 An toàn database và migration | **CONDITIONAL PASS** (Architect, 01/12/2026); **AC-MIG-01 NOT PASSED** | Đạt: backup + khôi phục thật; `0001_baseline` khớp schema `create_all` và bản sao legacy, stamp bản sao (từ chối đúng 3 trường hợp sai); `0002_expand` diễn tập trên bản sao không đổi dữ liệu cũ; hồi quy baseline 14/14 trước và sau mở rộng; `tests/db` 94/94 trên PostgreSQL 16.16; `notification_db` thêm được vào volume đang có; audit legacy (68 mục kiểm thủ công); 123 CHECK / 27 FK khớp từng tên. **AC-MIG-01: chưa đạt** — dừng trước bước chuyển dữ liệu; quyết định về dữ liệu legacy và chiến lược Expand → Backfill → Contract theo giai đoạn đã ghi ở `IMPLEMENTATION_PLAN.md` (P6-00, N-09). Chi tiết: [`P6_00_VERIFICATION_REPORT.md`](P6_00_VERIFICATION_REPORT.md) |
| P6-01 Nền tảng dùng chung | **PASS** (Architect, 01/12/2026) ở phạm vi thư viện và nền tảng dùng chung | `shared/bookstore_shared`: lỗi thống nhất, `X-Request-ID`, client nội bộ theo hợp đồng S1–S9, xác thực nội bộ (thời gian hằng + danh sách bên gọi), JWT/chủ sở hữu, outbox lease. Test: 17 outbox (1 000 sự kiện / 50 đối tượng / 2 tiến trình, chết/treo worker, bản trùng đến muộn) + 14 quy ước + 9 Gateway + 14 baseline + 94 database = 148 khi bàn giao; 153 khi đóng (thêm kiểm đa đích, `SKIPPED`, bản trùng đến muộn, hạn chót tổng, Gateway xóa header lúc chạy). AC-OBX-02/03 đạt **ở mức thư viện**. Mức kiểm chứng trên Order thật được ghi ở báo cáo P6-04. Chi tiết: [`P6_01_VERIFICATION_REPORT.md`](P6_01_VERIFICATION_REPORT.md) |
| P6-02 Auth & User, Notification | **CONDITIONAL PASS** (Architect, 01/12/2026); đóng với kiểm bổ sung: access token chỉ trong bộ nhớ (AD-11), sửa race đăng nhập mật khẩu cũ ∥ đặt lại, UC04 không áp dụng Admin, seed không xác minh/nâng quyền email trùng; hồi quy **231 passed** | `auth_db` `0003_contract` (Backfill + Contract) trên DB mới và bản sao legacy: dữ liệu giữ nguyên (hash trước/sau trùng), 0 tài khoản legacy tự xác minh, chỉ khác ERD ở cột `addresses.district` deprecated. Auth UC01–UC04, UC06 (+UC05 SHOULD): token chỉ lưu hash, link fragment + POST, refresh xoay vòng/thu hồi, khóa `users` → `refresh_sessions`. S9 checkout-profile. Notification Service mới (port 8006, `notification_db`): idempotent theo `event_key`, tombstone, worker SMTP có rào chắn, thử lại 1/5/15/30/60 phút × 6. Test: 63 mới; hồi quy tích lũy **216 passed, 0 skip**. **NOT VERIFIED:** Gmail thật (AC-NTF-03), ngrok. **AC-CHK-05 PASS tại P6-04.** Chi tiết: [`P6_02_VERIFICATION_REPORT.md`](P6_02_VERIFICATION_REPORT.md) |
| P6-03 Catalog & Inventory | **PASS** trong phạm vi development/demo (Architect, 01/12/2026); catalog legacy migration **PARTIAL**; đóng với khóa ISBN mở rộng và đồng bộ `GET /api/v1/admin/authors`; hồi quy 268 test | `catalog_db` `0003_contract`: DB mới khớp ERD trừ 2 cột deprecated; bản sao legacy **dừng đúng điều kiện** (64 ISBN sai, 42 biến động cũ chưa đối chiếu), dữ liệu giữ nguyên → **PARTIAL**. Seed demo 26 ấn bản ISBN có nguồn (Open Library); bảng đối chiếu ISBN legacy chờ duyệt. UC07/17/18/19, S1/S2/A2, API chuyển tiếp cho Order baseline. REPRO-09 `[10, 8, 8, 8, 10]`; 20 lệnh giữ ∥ tồn 5 → đúng 5. Hồi quy **267 passed, 0 skip**. AC-MIG-01 vẫn NOT PASSED. Chi tiết: [`P6_03_VERIFICATION_REPORT.md`](P6_03_VERIFICATION_REPORT.md) |
| P6-04 Cart, Voucher, Order Saga | **CONDITIONAL PASS — DEVELOPMENT PHASE CLOSED** (Architect, 01/12/2026) | D-47, D-48, G-05, AC-OBX-02/03 với consumer hoạt động và AC-CHK-05 **PASS** trong phạm vi kiểm chứng. Hồi quy **337 PASS, 1 FAIL, 0 SKIP, 6 XFAIL**. Kiểm tập trung **42/42**, Cart **7/7** sau sửa đồng bộ test, lặp ca đồng thời **3/3**, Gateway **10/10**, Outbox **24/24**. Giữ log 329 PASS trước review. [Báo cáo P6-04](P6_04_VERIFICATION_REPORT.md) |
| P6-05 … P6-10 | Chưa bắt đầu | Mỗi giai đoạn chỉ bắt đầu sau khi giai đoạn trước được nghiệm thu |

| Điều kiện còn mở | Theo dõi và kiểm lại |
|---|---|
| P6-00: AC-MIG-01 **NOT PASSED** | Nghiệm thu tổng thể trên bản sao legacy ở P6-10. |
| P6-02: Gmail thật và ngrok **NOT VERIFIED** | Mailpit đã kiểm. AC-CHK-05 đã đạt ở P6-04 và rời danh sách điều kiện P6-02. |
| P6-03: migration legacy **PARTIAL** | Đối chiếu ISBN, dữ liệu đơn và biến động tồn trước khi nâng cấp bản sao. |
| P6-04: Payment/Shipping và các AC phụ thuộc | Kiểm consumer thật và FIFO toàn aggregate khi đủ consumer ở P6-05/06. Xử lý sáu `XFAIL(strict)` theo kế hoạch. |
| P6-10: nghiệm thu tích hợp | Tắt ngoại lệ D-47, bật toàn bộ consumer và kiểm FIFO toàn aggregate. |
