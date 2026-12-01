# BookStore3P — Báo cáo kiểm chứng P6-00: An toàn database và migration

> **Ngày:** 01/12/2026. **HEAD:** `0716afa` (commit đóng băng thiết kế). Mã P6-00 **chưa commit**, chờ Software Architect nghiệm thu.
> **Phạm vi:** chỉ P6-00 của [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md). Không chạy migration lên volume gốc, không xóa database/volume,
> không dùng credentials thật, không đổi nghiệp vụ đã đóng băng. Runbook: [`infra/db/README.md`](../infra/db/README.md).
> **Bằng chứng gốc** (JSON, log, danh sách khác biệt): `C:\Nam3 HK1\Kien Truc Huong Vu\BookStore3P_backups\P6-00_2026-12-01\evidence\` — ngoài repository, quyền truy cập giới hạn.

## 1. Kết luận

| Hạng mục | Kết quả |
|---|---|
| Backup + khôi phục thật | **Đạt** |
| Alembic baseline (B): khớp schema `create_all`, stamp, upgrade/downgrade | **Đạt** |
| DDL mục tiêu trên database trống (A) | **Đạt** — 94/94 test PostgreSQL 16.16 |
| Migration có dữ liệu (C) | **Đạt bước mở rộng** `0002_expand` trên bản sao; **dừng có chủ đích** trước bước chuyển dữ liệu và siết ràng buộc (mục 7) |
| Provisioning `notification_db` không phụ thuộc xóa volume | **Đạt** |
| Audit dữ liệu legacy | **Xong** — 68 mục cần kiểm tra thủ công |
| Số liệu thiết kế 123 CHECK / 27 FK | **Đúng**, khớp từng tên giữa tài liệu, DDL và catalog |
| Hồi quy baseline | **14/14** (trước và sau khi mở rộng schema) |
| **AC-MIG-01** | **CHƯA ĐẠT** (mục 7.4) |
| **Final verdict P6-00** | Đề xuất khi bàn giao: PARTIAL. **Kết luận cuối của Architect (01/12/2026): CONDITIONAL PASS** (mục 13); AC-MIG-01 NOT PASSED |

## 2. Môi trường và hiện trạng

| Mục | Giá trị |
|---|---|
| Công cụ | Docker 29.9.2, Docker Compose 5.6.1, Python 3.13.15, PostgreSQL 16.16 (`postgres:16-alpine`), Alembic 1.14.0, SQLAlchemy 2.0.36, psycopg 3.2.3, pytest 8.3.4 |
| Volume của stack chính | **Không tồn tại** (chưa từng chạy stack với project mặc định trên máy này) |
| Volume có dữ liệu BookStore3P | `bs3p-sectest_postgres_data` — tạo 30/11/2026 khi kiểm bảo mật Phase 00.1A, tắt sạch lúc 12:22:03 UTC. **Chỉ gắn chỉ-đọc** để chép sang `bs3p-p600-legacy-copy`; mọi thao tác chạy trên bản sao |
| Database | `auth_db`, `catalog_db`, `order_db`, `shipping_db`, `payment_db` (+ `postgres`); mỗi database thuộc role riêng (`auth_user` …); superuser `bookstore_admin` |
| Schema baseline | 15 bảng: auth 2, catalog 4, order 5, payment 2, shipping 2 |
| Dữ liệu (344 dòng) | users 33, addresses 2; books 75, categories 5, publishers 5, inventory_logs 42; carts 26, cart_items 10, idempotency_keys 28, orders 16, order_items 16; payments 16, payment_logs 34; shipments 13, tracking_events 23 |

## 3. Hồi quy baseline (môi trường cô lập)

Stack Compose riêng `bs3p-p600-base` (volume riêng, cổng 18080/19090/13000), file env thử nghiệm tự sinh ngoài repository:
mật khẩu ngẫu nhiên, **secret VNPay giả lập** (`TESTONLY…`). `.env` của dự án để trống `VNPAY_HASH_SECRET`, nên nếu dùng nó thì 4 test VNPay sẽ bị skip.

| Lần chạy | Kết quả |
|---|---|
| Baseline, schema do `create_all` tạo | **14 passed, 0 skipped**, 24,9 s |
| Sau khi database của stack được stamp và nâng lên `0002_expand` | **14 passed, 0 skipped**, 16,0 s |

4 test VNPay (TC-07…TC-10) chỉ chứng minh logic chữ ký với secret giả lập — **không** phải tích hợp VNPay thật (NOT VERIFIED).

## 4. Backup và khôi phục thật

| Database | Dòng | Dump (byte) | SHA-256 (16 ký tự đầu) | Số dòng | Băm nội dung | FK validated | Ràng buộc/chỉ mục | Sequence | Mồ côi |
|---|---|---|---|---|---|---|---|---|---|
| auth_db | 35 | 8 541 | `791f6b81868284ec` | khớp | khớp | khớp | khớp | khớp | 0 |
| catalog_db | 127 | 25 279 | `eda5348dd11f503a` | khớp | khớp | khớp | khớp | khớp | 0 |
| order_db | 96 | 22 147 | `a3a89973bdf3c7a5` | khớp | khớp | khớp | khớp | khớp | 0 |
| shipping_db | 36 | 9 244 | `bf71e2e51cfc3e62` | khớp | khớp | khớp | khớp | khớp | 0 |
| payment_db | 50 | 12 566 | `52fd2332fe8d13ac` | khớp | khớp | khớp | khớp | khớp | 0 |

- `pg_dump -Fc` + `pg_dumpall --globals-only` (chứa hash mật khẩu role); `sha256sum -c SHA256SUMS`: 6/6 OK, kiểm lại cả trước khi khôi phục.
- Khôi phục vào PostgreSQL 16 mới (`bs3p-p600-restore`, volume `bs3p-p600-restore-data`) bằng `pg_restore --exit-on-error`: 5/5 exit 0.
- "Băm nội dung" = MD5 của toàn bộ dòng sắp xếp, so từng bảng giữa nguồn và bản khôi phục.
- Hai điểm khiến `manifest.json` ghi `all_ok=false` **không** phải lỗi dữ liệu: (1) `role "bookstore_admin" already exists` khi nạp role — dự kiến;
  (2) văn bản schema dump khác nhau vì PostgreSQL in lại biểu thức CHECK sau dump/restore (`= ANY ((ARRAY[...])::text[])` thành
  `= ANY (ARRAY[(...)::text])`, cùng nghĩa) và dòng `\restrict` ngẫu nhiên. Vì vậy mọi phép so schema dùng catalog (`schema_fingerprint.py`).
- Thư mục backup ngoài repository, quyền NTFS chỉ còn tài khoản người dùng hiện tại và SYSTEM; có `README_BACKUP.md` mô tả độ nhạy cảm.

## 5. Alembic (B)

### 5.1. Lịch sử migration

| Service | Revision | Nội dung |
|---|---|---|
| auth, catalog, order, payment, shipping | `0001_baseline` | Schema baseline `dc88e72` — SQL lấy từ `pg_dump --schema-only` của database do mã baseline tạo |
| auth, catalog, order, payment, shipping | `0002_expand` (head) | Bước mở rộng, chỉ cộng thêm (mục 7.1) |
| notification | `0001_initial` (head) | Schema mục tiêu `notification_db` (trùng `infra/db/target/notification_db.sql`, có test) |

`env.py` không import mã service; URL từ `MIGRATION_DATABASE_URL`; `MIGRATION_EXPECTED_DB` chặn chạy nhầm database (đã test).

### 5.2. Chứng minh `0001_baseline` khớp schema thật

| Service | `create_all` (stack sạch) so với `0001_baseline` | Bản sao legacy so với `0001_baseline` | Phạm vi so |
|---|---|---|---|
| auth | MATCH | MATCH | 2 bảng, 20 cột, 4 ràng buộc, 4 chỉ mục |
| catalog | MATCH | MATCH | 4 bảng, 37 cột, 13 ràng buộc, 15 chỉ mục |
| order | MATCH | MATCH | 5 bảng, 48 cột, 15 ràng buộc, 13 chỉ mục |
| payment | MATCH | MATCH | 2 bảng, 22 cột, 8 ràng buộc, 8 chỉ mục |
| shipping | MATCH | MATCH | 2 bảng, 24 cột, 4 ràng buộc, 7 chỉ mục |

So theo catalog: bảng, cột (thứ tự, kiểu, NOT NULL, mặc định, identity), ràng buộc, chỉ mục, sequence, trigger, hàm, view.

### 5.3. Stamp và các trường hợp phải từ chối

| Kiểm tra | Kết quả |
|---|---|
| `verify_and_stamp.py` trên 5 database của **bản sao legacy** | MATCH → STAMPED `0001_baseline` (exit 0). Volume gốc **không** bị stamp |
| `verify_and_stamp.py` trên 5 database của stack thử nghiệm | MATCH → STAMPED (để kiểm tương thích ở mục 3) |
| Schema lệch (thêm cột `orders.note`, bỏ chỉ mục `ix_orders_user_id`) | **REFUSED**, exit 1, liệt kê đúng 2 khác biệt; **không** tạo `alembic_version` |
| Database tham chiếu không trống | **REFUSED**, exit 3 |
| Database đã stamp | **REFUSED**, exit 3 |

### 5.4. Upgrade/downgrade trên database trống

6/6 lịch sử: `upgrade head` → `downgrade base` (không còn bảng) → `upgrade head` (đủ bảng) — đạt. 5/5 service:
`downgrade 0001_baseline` đưa schema về **đúng** `0001_baseline` (so catalog MATCH).

## 6. DDL mục tiêu trên PostgreSQL 16.16 (A)

`infra/db/target/*.sql` sinh từ mô hình ERD; áp lên 6 database trống; `tests/db/` (cần `TARGET_DB_ADMIN_URL` trỏ PostgreSQL tạm):

| Bộ test | Kết quả |
|---|---|
| `test_target_schema.py` — 34 bảng; cột/kiểu/NULL/mặc định/identity; PK; 27 FK validated; UNIQUE constraint; unique index một phần và biểu thức (`lower(name)`); `NULLS NOT DISTINCT`; 123 CHECK; chỉ mục; trigger; hàm `is_valid_isbn13` | Đạt |
| 42 ca CHECK (trước đây trên SQLite) — đánh giá trên **định nghĩa ràng buộc thật** lấy từ `pg_constraint`, theo ngữ nghĩa CHECK (chỉ từ chối khi FALSE) | 42/42 đúng |
| Lệnh ghi thật bị từ chối đúng tên ràng buộc: ISBN sai checksum, giá bán > giá gốc, tồn âm, tên thể loại trùng không phân biệt hoa thường, sổ kho không cân, sửa/xóa sổ chỉ-thêm, mở lại phiếu giữ kho, tổng đơn sai, thiếu phí khi có tổng (NULL), VNPay < 5.000, thiếu hạn thanh toán, hai lần thử mở, số tiền hoàn ≠ lần thử (FK kép), hoàn tiền đã xong không sửa được, COD thiếu chủ đơn, lease outbox nửa vời, số thứ tự outbox trùng, hành trình trùng (`NULLS NOT DISTINCT`), liên kết token sau khi gửi | Đạt |
| `test_migrations.py` — `0002_expand` chỉ cộng thêm; Notification = DDL mục tiêu; vòng upgrade/downgrade 6 lịch sử; chặn nhầm database | Đạt |
| **Tổng** | **94 passed, 0 skipped** |

Kết quả SQLite trước đây **không** được dùng làm bằng chứng cho PostgreSQL; mọi kết luận ở mục này đến từ PostgreSQL 16.16.

## 7. Migration có dữ liệu (C)

### 7.1. Bước mở rộng `0002_expand`

| Database | Bảng mới | Cột thêm (NULL, không mặc định, không ràng buộc) |
|---|---|---|
| auth_db | account_tokens, refresh_sessions, login_attempts, outbox_events | 3 |
| catalog_db | authors, book_authors, reviews, review_moderations, stock_reservations, stock_reservation_items | 18 |
| order_db | order_status_history, vouchers, voucher_redemptions, order_refund_requests, outbox_events | 18 |
| payment_db | payment_attempts, cod_records, refunds, outbox_events | 8 |
| shipping_db | — | 11 |

Không đổi kiểu, không đổi tên, không thêm NOT NULL/CHECK/UNIQUE/FK/trigger lên bảng cũ, không xóa gì (kiểm tĩnh trong test).

### 7.2. Diễn tập trên bản sao legacy

Thứ tự auth → catalog → payment → shipping → order (ERD 10.5), bằng role của từng service, có `MIGRATION_EXPECTED_DB`:
5/5 `0001_baseline → 0002_expand` exit 0; **dữ liệu trên mọi cột cũ không đổi** (số dòng + băm nội dung theo cột baseline, trước/sau).
Mã baseline vẫn chạy trên schema đã mở rộng: 14/14 (mục 3).

### 7.3. Phần còn lại tới schema mục tiêu (đo bằng catalog)

| Database | Khác biệt còn lại | Bản chất |
|---|---|---|
| auth_db | 40 | Mặc định/NOT NULL của cột thời gian, CHECK email/SĐT, `district → legacy_district`, UNIQUE mặc định một phần |
| catalog_db | 140 | `isbn → isbn13 CHAR(13)` + checksum, tiền `INTEGER → BIGINT`, `author` → `authors`/`book_authors`, `inventory_logs` (khóa `uuid → BIGINT IDENTITY`, `action_type → movement_type`), UNIQUE `lower(name)` |
| order_db | 137 | 4 trạng thái mới, `payment_status` mới, tiền `BIGINT`, cột ảnh chụp đổi tên, CHECK tổng tiền/hạn/lý do hủy, bỏ `inventory_released` |
| payment_db | 52 | `payments` tách thành `payment_attempts` + `cod_records`; `payment_logs` đổi khóa và cột tham chiếu |
| shipping_db | 81 | Trạng thái giao thất bại/chuyển hoàn, `tracking_events` (khóa `BIGINT IDENTITY`, `actor_*`, `public_description`), tiền `BIGINT` |

Danh sách chi tiết: `evidence/gap_<service>.txt`. Toàn bộ thuộc bước **chuyển dữ liệu + siết ràng buộc + thu gọn**, làm cùng mã của giai đoạn tương ứng.

### 7.4. Điểm dừng và trạng thái AC-MIG-01

**Điểm dừng:** sau `0002_expand`. Dữ liệu cũ **chưa đủ điều kiện** chuyển đổi an toàn (mục 8). Diễn tập siết ràng buộc trong một transaction
**có ROLLBACK** trên bản sao: `ALTER TABLE books ADD CONSTRAINT … CHECK (is_valid_isbn13(...)) NOT VALID` thành công, `VALIDATE CONSTRAINT`
**thất bại** vì 64 dòng vi phạm; sau ROLLBACK không còn ràng buộc nào.

**AC-MIG-01** ("Nâng cấp bản sao volume cũ — không mất đơn, thanh toán, sách; dữ liệu được chuyển theo BR-MIG-04"): **CHƯA ĐẠT.**
Đã có: nâng cấp bản sao tới bước mở rộng không mất dòng nào. Chưa có: chuyển dữ liệu theo BR-MIG-04 — cần các quyết định ở mục 10 và các
revision chuyển dữ liệu chưa viết.

## 8. Audit dữ liệu legacy (bản sao, phiên chỉ-đọc)

| Lĩnh vực | Phát hiện | Xử lý đề xuất (theo ERD 10.3–10.4; không tự sửa) |
|---|---|---|
| ISBN | 11/75 hợp lệ; **64 sai checksum** (dữ liệu seed); 0 trùng sau chuẩn hóa | Quyết định D-02: ISBN thật của ấn bản hoặc ISBN minh họa có ghi rõ; bảng đối chiếu, Architect duyệt |
| Ấn bản / tác giả | 0 tên sách trùng; 0 tác giả rỗng; 0 chuỗi nhiều tác giả; 55 chuỗi tác giả khác nhau | Tách thẳng sang `authors`/`book_authors` (mỗi sách 1 tác giả, `position` 1) |
| Giá trị sách | 0 giá gốc = 0, 0 số trang/khối lượng/năm sai, 0 thiếu ảnh | Đủ điều kiện các CHECK tương ứng |
| Thể loại / NXB | 0 trùng tên không phân biệt hoa thường | UNIQUE `lower(name)` áp được |
| Tồn kho | 16 sách sổ kho khớp tồn; **59 sách chưa từng có biến động** | 59 dòng `RECEIPT` "tồn đầu kỳ" `OPENING-BALANCE` (sự thật đã biết từ seed) |
| Sổ kho | 18 RESERVE, 5 RELEASE, **19 ADMIN_ADJUST không có lý do/người thao tác**; 0 RESERVE/RELEASE lặp | Chuyển `ADJUSTMENT` + `CORRECTION`, ghi chú "trước chuyển đổi"; không đổi `available_change` |
| Bằng chứng giữ kho | 11 đơn còn hiệu lực dựng lại được phiếu `HELD`; 2 đơn đã giao → `CONSUMED`; 3 đơn hủy có RELEASE khớp → `RELEASED`; **2 RESERVE không khớp đơn nào (REPRO-11)** | 2 mục thủ công: không tạo phiếu, không tự cộng kho; kiểm kê (UC19) |
| Đơn | 16 đơn; tiền nhất quán 16/16; 16 địa chỉ 3 cấp → `legacy_district`; 3 đơn hủy → `LEGACY_UNKNOWN`; 2 đơn `PENDING_PAYMENT` quá 30 phút | Hạn = `created_at + 30 phút`; UC30 xử lý sau khi bật (có truy vấn VNPay trước khi hủy) |
| Thanh toán | COD 6 chờ / 2 đã thu (vận đơn `DELIVERED` → `COLLECTED`) / 2 hủy; VNPay **1 PAID có IPN chữ ký hợp lệ**, **2 PAID chỉ qua Return URL** (không có IPN) , 3 chưa chốt; 0 sai số tiền; 0 COD xác nhận trước giao | 2 mục thủ công: `UNCERTAIN` → đối soát QueryDR; **không** suy diễn đã thu |
| Tài khoản | 33 người dùng (1 admin); email chữ thường, không trùng; SĐT hợp lệ; trạng thái xác minh email **không có** ở baseline | `email_verified_at = NULL` (phải xác minh), trừ tài khoản demo do seed tạo — ghi rõ |
| Địa chỉ | 2 địa chỉ, cả 2 có quận/huyện; mặc định hợp lệ | `legacy_district`; `uq_addresses_one_default` áp được |
| Vận chuyển | 13 vận đơn khớp đơn; 0 lệch phí; hành trình 23 sự kiện (`system` 15, `admin` 8); 2 `OUT_FOR_DELIVERY`; 0 mô tả chứa SĐT | `actor_*` theo `created_by`; `delivery_attempt_no` theo thứ tự |
| **Tổng mục kiểm thủ công** | **68** = 64 ISBN + 2 REPRO-11 + 2 VNPay thiếu IPN | Danh sách đầy đủ: `evidence/legacy_audit.json` |

## 9. Số liệu thiết kế: 123 CHECK và 27 FK

Đối chiếu **từng tên** (database, bảng, ràng buộc) giữa bốn nguồn: `ERD_SPECIFICATION.md`, mô hình sinh DDL (`expected_schema.json`),
file `infra/db/target/*.sql`, catalog PostgreSQL:

| | ERD | Mô hình | DDL | Catalog | Khớp từng tên |
|---|---|---|---|---|---|
| CHECK | 123 | 123 | 123 | 123 | Có (113 tên khác nhau; 5 CHECK của `outbox_events` lặp ở 3 database) |
| FK vật lý | 27 | 27 | 27 | 27 | Có (26 một cột + 1 kép `fk_refunds_attempt_amount`) |

Số "124 CHECK (114 tên)" trong commit đóng băng là **đếm nhầm**: khóa ngoại kép nằm trong danh sách CHECK của mô hình nên bị cộng vào; câu
"26 khóa ngoại vật lý" bỏ sót khóa ngoại kép. Phần liệt kê chi tiết trong ERD vẫn đúng. Đã sửa các câu tổng hợp trong
`ERD_SPECIFICATION.md` và `DESIGN_REVIEW_GATE.md` (chưa commit). Nghiệp vụ, bảng và ràng buộc không đổi; sơ đồ không ghi các con số này nên không phải sửa.

## 10. Việc cần Architect / chủ dự án quyết định để đóng AC-MIG-01

1. **ISBN (D-02):** duyệt bảng đối chiếu 64 sách — ISBN thật hay minh họa có ghi rõ.
2. **2 RESERVE không khớp đơn (REPRO-11):** kiểm kê và điều chỉnh có lý do, hay giữ nguyên trong sổ và ghi chú.
3. **2 đơn VNPay chỉ có Return URL:** chấp nhận `UNCERTAIN` chờ đối soát (cần credentials sandbox), hay chốt thủ công kèm bằng chứng.
4. **Thời điểm viết revision chuyển dữ liệu:** đề xuất viết cùng mã của từng giai đoạn (P6-02 … P6-06) và diễn tập toàn bộ ở P6-10 —
   hoặc yêu cầu viết ngay trong P6-00. Đề xuất: theo giai đoạn, vì mã baseline chưa dùng được schema mục tiêu.

## 11. Thay đổi trong working tree (chưa commit)

| File | Thay đổi |
|---|---|
| `infra/db/README.md`, `requirements.txt`, `schema_fingerprint.py`, `verify_and_stamp.py` | Runbook và công cụ |
| `infra/db/target/*.sql`, `expected_schema.json`, `check_cases.json` | DDL mục tiêu sinh từ ERD và kỳ vọng kiểm thử |
| `services/{auth,catalog,order,payment,shipping}-service/alembic.ini`, `migrations/` | `0001_baseline`, `0002_expand` |
| `services/notification-service/alembic.ini`, `migrations/` | `0001_initial` (chỉ migration; service chưa có mã) |
| `tests/db/` | 94 test PostgreSQL |
| `infra/postgres/init-databases.sh` | Idempotent; thêm `notification_db` khi có mật khẩu |
| `docker-compose.yml`, `.env.example`, `infra/scripts/generate-env.{sh,ps1}` | Biến `NOTIFICATION_DB_*` (mật khẩu tùy chọn để `.env` cũ vẫn chạy) |
| `docs/PROGRESS.md`, `docs/P6_00_VERIFICATION_REPORT.md`, `docs/ERD_SPECIFICATION.md`, `docs/DESIGN_REVIEW_GATE.md` | Tiến độ, báo cáo này, sửa số liệu |

Không có thay đổi mã nghiệp vụ (`services/*/app/`), không có thay đổi `.env`.

## 12. Container và volume thử nghiệm còn tồn tại

Không xóa gì (theo yêu cầu). Chủ dự án quyết định dọn sau khi nghiệm thu.

| Loại | Tên | Ghi chú |
|---|---|---|
| Volume | `bs3p-p600-legacy-copy` | Bản sao dữ liệu legacy — đã stamp, đã `0002_expand`, có thêm `notification_db`, mật khẩu role đã đổi (chỉ bản sao) |
| Volume | `bs3p-p600-restore-data` | Bản khôi phục từ backup |
| Volume | `bs3p-p600-scratch-data` | PostgreSQL tạm cho test (database `tgt_*`, `mig_*`, `ref_*`, `rt_*`, `ev_*`) |
| Volume | `bs3p-p600-base_postgres_data`, `_grafana_data`, `_prometheus_data` | Stack thử nghiệm (đã ở `0002_expand`) |
| Container | `bs3p-p600-legacy`, `bs3p-p600-restore`, `bs3p-p600-scratch`, `bookstore-*` (project `bs3p-p600-base`) | Đã dừng sau khi kiểm |
| Không đụng tới | `bs3p-sectest_*` (gốc), volume của các dự án khác | — |

## 13. Quyết định của Software Architect (01/12/2026)

**Verdict: CONDITIONAL PASS** cho nền tảng database và khả năng tiếp tục phát triển. **AC-MIG-01 vẫn NOT PASSED**; không tuyên bố migration đầy đủ đã thành công.

- Chấp thuận: commit đóng băng `0716afa`; 34 bảng mục tiêu, 123 CHECK, 27 FK; phương án backup/restore, Alembic baseline, provisioning, `0002_expand`.
- Giữ nguyên volume gốc và toàn bộ bằng chứng legacy.
- Quyết định cho mục 10 (ISBN, giữ kho mồ côi, VNPay chỉ có Return URL, điều chỉnh tồn thiếu lý do, tồn đầu kỳ) và chiến lược Expand → Backfill → Contract theo giai đoạn: ghi tại `IMPLEMENTATION_PLAN.md`, mục P6-00.
- Được phép tạo database/volume phát triển mới, riêng biệt; không xóa hoặc ghi đè volume legacy.

## 14. NOT VERIFIED

VNPay Sandbox (V-01…V-10, chữ ký QueryDR O-06), Gmail SMTP (G-01…G-03), ngrok, migration chuyển dữ liệu và siết ràng buộc (AC-MIG-01),
migration trên volume dữ liệu thật đang dùng (không có volume như vậy trên máy này). Giảng viên chưa xác nhận phạm vi.
