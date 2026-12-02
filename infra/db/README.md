# Database runbook — backup, restore, migration (P6-00)

Áp dụng cho PostgreSQL 16 của BookStore3P: một instance, mỗi service một database và một role
(`auth_db`, `catalog_db`, `order_db`, `payment_db`, `shipping_db`, `notification_db`).
Quy tắc nền: **không bao giờ** `docker compose down -v`, không xóa volume, không chạy migration lên volume đang dùng
khi chưa diễn tập trên bản sao và chưa có bản sao lưu đã kiểm khôi phục (BR-MIG-01, ERD_SPECIFICATION mục 10).

## 1. Thành phần

| Thành phần | Vai trò |
|---|---|
| `services/<service>/alembic.ini`, `services/<service>/migrations/` | Lịch sử migration **riêng** của từng service (database-per-service). Revision là SQL thuần, không import mã service |
| `0001_baseline` (5 service hiện có) | Schema baseline `dc88e72` đúng như `create_all` tạo — chỉ dùng để **stamp** database cũ hoặc dựng database mới |
| `0002_expand` (5 service hiện có) | Bước mở rộng: tạo bảng mục tiêu chưa có, thêm cột còn thiếu ở dạng NULL, không ràng buộc. Tương thích mã baseline |
| `0001_initial` (notification-service) | Schema mục tiêu của `notification_db` (database mới, không có dữ liệu cũ) |
| `infra/db/target/*.sql` | DDL mục tiêu 34 bảng sinh từ mô hình ERD; dùng để kiểm chứng trên database trống, **không** chạy lên dữ liệu cũ |
| `infra/db/schema_fingerprint.py` | So hai schema qua catalog (bảng, cột, ràng buộc, chỉ mục, sequence, trigger, hàm) |
| `infra/db/verify_and_stamp.py` | Chỉ stamp `0001_baseline` khi schema đã được chứng minh khớp |
| `infra/postgres/init-databases.sh` | Tạo database/role, idempotent; chạy lại được trên volume đang có để thêm `notification_db` |
| `tests/db/` | Kiểm DDL mục tiêu và lịch sử Alembic trên PostgreSQL 16 thật |

Cài công cụ (máy vận hành, không vào image service ở P6-00):

```powershell
py -m pip install -r infra/db/requirements.txt -r tests/requirements.txt
```

Kết nối migration: `MIGRATION_DATABASE_URL=postgresql+psycopg://<role>:<mật khẩu>@<host>:<port>/<db>` (URL asyncpg của service cũng
được chấp nhận). Luôn đặt thêm `MIGRATION_EXPECTED_DB=<db>` để Alembic từ chối nếu kết nối nhầm database của service khác.
Chạy migration bằng **role của chính service** để bảng thuộc đúng chủ sở hữu.

## 2. Sao lưu

1. **Dừng ghi** (chế độ bảo trì ở Gateway hoặc dừng các service; giữ container `postgres` chạy).
2. Mỗi database một file custom format, kèm role:
   ```bash
   for db in auth_db catalog_db order_db payment_db shipping_db notification_db; do
     docker compose exec -T postgres pg_dump -U "$POSTGRES_USER" -Fc -Z 6 -d "$db" > "$BACKUP_DIR/$db.dump"
   done
   docker compose exec -T postgres pg_dumpall -U "$POSTGRES_USER" --globals-only > "$BACKUP_DIR/globals.sql"
   (cd "$BACKUP_DIR" && sha256sum *.dump globals.sql > SHA256SUMS)
   ```
   `$BACKUP_DIR` nằm **ngoài repository**. `globals.sql` chứa hash mật khẩu: giới hạn quyền thư mục (Windows:
   `icacls <dir> /inheritance:r /grant:r "%USERNAME%:(OI)(CI)F"`).
3. Ghi lại số dòng từng bảng và các số liệu nghiệp vụ chính (đơn theo trạng thái, tổng tiền, tồn kho).

## 3. Kiểm khôi phục (bắt buộc trước mọi migration)

Khôi phục vào **PostgreSQL 16 tạm trên volume riêng**, không phải container đang chạy:

```bash
docker volume create bs3p-restore-check
docker run -d --name bs3p-restore-check -e POSTGRES_USER=bookstore_admin -e POSTGRES_PASSWORD=<tạm> \
  -v bs3p-restore-check:/var/lib/postgresql/data postgres:16-alpine
docker cp "$BACKUP_DIR/." bs3p-restore-check:/tmp/backup/
docker exec bs3p-restore-check sh -c 'cd /tmp/backup && sha256sum -c SHA256SUMS'
docker exec bs3p-restore-check psql -U bookstore_admin -d postgres -f /tmp/backup/globals.sql   # lỗi "bookstore_admin already exists" là bình thường
docker exec bs3p-restore-check psql -U bookstore_admin -d postgres -c 'CREATE DATABASE order_db OWNER order_user'   # lặp cho từng database
docker exec bs3p-restore-check pg_restore -U bookstore_admin --exit-on-error -d order_db /tmp/backup/order_db.dump
```

Đạt khi: checksum khớp; số dòng và băm nội dung từng bảng khớp bản gốc; mọi FK `convalidated` và không có dòng mồ côi;
`python infra/db/schema_fingerprint.py compare <gốc> <khôi phục>` in `MATCH`. P6-00 đã làm đủ các bước này
(`docs/P6_00_VERIFICATION_REPORT.md` mục 4).

## 4. Đưa database cũ vào Alembic (stamp)

Database do mã baseline tạo **không** được `upgrade 0001` (bảng đã có). Chỉ stamp sau khi chứng minh khớp:

```powershell
py infra/db/verify_and_stamp.py order-service `
  --database-url "postgresql://order_user:<pw>@<host>:<port>/order_db" `
  --reference-url "postgresql://<role tạo được db>:<pw>@<host>:<port>/<database TRỐNG dùng làm tham chiếu>"
```

Script từ chối (không thay đổi gì) khi: database đã có `alembic_version`; database tham chiếu không trống; schema khác
`0001_baseline` (in danh sách khác biệt). Thêm `--dry-run` để chỉ so sánh. Stamp chỉ tạo bảng `alembic_version` với một dòng.

## 5. Thêm `notification_db` vào volume đang có

```powershell
# .env cần NOTIFICATION_DB_PASSWORD (infra/scripts/generate-env sinh cho .env mới; .env cũ: thêm tay một giá trị ngẫu nhiên)
docker compose up -d postgres
docker compose exec -T postgres sh /docker-entrypoint-initdb.d/01-init-databases.sh
```

Script tạo role/database còn thiếu; không xóa, không đổi mật khẩu role đã có; chạy lại không đổi gì. Thiếu
`NOTIFICATION_DB_PASSWORD` thì bỏ qua Notification (tương thích `.env` cũ). Sau đó:
`alembic -c services/notification-service/alembic.ini upgrade head` với role `notification_user`.

## 6. Nâng cấp (expand → chuyển dữ liệu → siết ràng buộc → thu gọn)

Thứ tự service (ERD 10.5): auth → catalog → payment → shipping → order → notification.

```powershell
$env:MIGRATION_DATABASE_URL = "postgresql+psycopg://order_user:<pw>@<host>:<port>/order_db"
$env:MIGRATION_EXPECTED_DB = "order_db"
alembic -c services/order-service/alembic.ini upgrade head
alembic -c services/order-service/alembic.ini current
```

- `0002_expand` là bước **duy nhất** đã có ở P6-00 và đã diễn tập trên bản sao dữ liệu cũ (dữ liệu các cột cũ không đổi;
  14 test hồi quy baseline vẫn qua trên schema đã mở rộng).
- Chuyển dữ liệu (BR-MIG-04) và siết ràng buộc (`ADD CONSTRAINT … NOT VALID` rồi `VALIDATE CONSTRAINT`) là revision của các
  giai đoạn sau, **chỉ** chạy sau khi danh sách kiểm tra thủ công (`docs/P6_00_VERIFICATION_REPORT.md` mục 8) được xử lý.
  Không tự sửa số tiền, cộng tồn, xóa đơn hay tạo dữ liệu giả để vượt ràng buộc.
- Xem trước SQL mà không chạy: `alembic -c ... upgrade head --sql`.

### 6.1. Payment `0003_contract` tại P6-05

Database mới của merchant2 chạy ở `0003_contract`. Kiểm migration test gồm roundtrip trên database trống, lưu trữ bản legacy, precondition và từ chối downgrade khi đã có dữ liệu mới. COD CANCELLED chỉ chuyển `cancelled_at` từ log `CANCEL` cũ có đủ bằng chứng.

**AC-MIG-01 NOT PASSED.** Bản sao diễn tập legacy vẫn ở `0002_expand` do hai COD PAID thiếu bằng chứng Shipping được duyệt. Kết quả trên database merchant mới và bộ test không thay thế đối soát liên service. Cổng P6-10 cần bằng chứng Shipping, diễn tập nâng cấp và khôi phục trên bản sao đã duyệt, kèm đối chiếu dữ liệu trước và sau. [Báo cáo nghiệm thu P6-05](../../docs/P6_05_FINAL_ACCEPTANCE_REPORT.md)

### 6.2. Shipping `0003_contract` tại P6-06

Shipping chạy Alembic khi khởi động. Database mới lên schema mục tiêu gồm `shipments` và `tracking_events`. Revision khóa cả hai bảng và chỉ thay schema khi cả hai bảng rỗng. Database baseline có bảng nhưng chưa stamp bị startup từ chối. Baseline có vận đơn hoặc hành trình giữ nguyên revision và dữ liệu khi nâng cấp bị từ chối. Downgrade qua `0003_contract` cũng yêu cầu hai bảng rỗng.

PostgreSQL QA kiểm roundtrip và rollback với fixture baseline có dữ liệu. Kiểm trên bản sao tạm của legacy từ P6-00 xác nhận guard giữ nguyên revision, 13 vận đơn và 23 sự kiện. Cần duyệt cách đối chiếu trạng thái vận đơn với Order/COD, định danh và người thao tác của tracking event, rồi kiểm migration và phục hồi ở P6-10. **AC-MIG-01 NOT PASSED.** [Báo cáo kiểm chứng P6-06](../../docs/P6_06_VERIFICATION_REPORT.md)

## 7. Quay lui

- Bước mở rộng: `alembic downgrade 0001_baseline` (đã kiểm: schema trở về đúng `0001_baseline`). Downgrade xóa bảng và
  cột do `0002_expand` thêm — chỉ dùng khi các bảng/cột đó chưa có dữ liệu cần giữ.
- Lỗi nghiêm trọng: khôi phục bản sao lưu mục 2 theo mục 3 vào volume mới, đổi service sang volume đó; **không** xóa volume cũ
  cho đến khi chủ dự án xác nhận.

## 8. Kiểm chứng tự động

```powershell
# PostgreSQL 16 tạm, bỏ đi được (KHÔNG trỏ vào database có dữ liệu thật)
$env:TARGET_DB_ADMIN_URL = "postgresql://bookstore_admin:<pw>@127.0.0.1:55440/postgres"
py -m pytest tests/db -v
```

`tests/db/test_target_schema.py`: 34 bảng, cột/kiểu/NULL, PK, 27 FK, UNIQUE, unique index một phần/biểu thức,
`NULLS NOT DISTINCT`, 123 CHECK, chỉ mục, trigger, hàm ISBN, 42 ca CHECK, các lệnh ghi sai bị từ chối.
`tests/db/test_migrations.py`: bước mở rộng chỉ cộng thêm; upgrade → downgrade → upgrade cho 6 lịch sử; chặn nhầm database.
