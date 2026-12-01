# BookStore3P — Báo cáo kiểm chứng P6-03: Catalog & Inventory

Ngày: 01/12/2026 · Người thực hiện: nhóm phát triển (trợ lý AI) · Trạng thái: **PASS trong phạm vi development/demo** (Architect, 01/12/2026); catalog legacy migration **PARTIAL**; commit cục bộ khi đóng (mục 12), chưa push.
Môi trường: PostgreSQL 16.16, stack thử nghiệm mới `bs3p-p603` (volume trống), bản sao legacy `bs3p-p600-legacy-copy` (chỉ diễn tập),
PostgreSQL tạm `bs3p-p600-scratch`. Volume gốc của dự án **không** bị chạm tới.

## 1. Kết quả đóng P6-02

- Architect: **P6-02 CONDITIONAL PASS**. Các kiểm bổ sung đã làm và đạt (chi tiết ở `P6_02_VERIFICATION_REPORT.md` mục 12):
  - Access token chỉ nằm trong bộ nhớ (AD-11). Refresh qua cookie HttpOnly. Làm mới tuần tự giữa các tab bằng Web Locks. Đã kiểm trong trình duyệt thật với Khách hàng và Admin.
  - **Lỗi thật đã sửa:** đăng nhập bằng mật khẩu cũ chạy song song với đặt lại mật khẩu vẫn tạo được phiên hợp lệ (7/8 vòng trước khi sửa). Sau khi sửa: 8/8 vòng với đặt lại, 4/4 vòng với đổi mật khẩu.
  - UC04 không áp dụng cho Admin.
  - Seed không xác minh và không nâng quyền một tài khoản trùng email seed.
- Hồi quy khi đóng: **231 passed, 0 skip**.
- Commit cục bộ **`b6fc42f`** `feat(auth): implement account lifecycle and notification service`. Working tree sạch sau commit. **Không push.**
- Gmail:
  - Đã ghi nhận ngoại lệ dùng Gmail cá nhân do chủ dự án chọn (O-04, BR-NTF-11).
  - Hướng dẫn cấu hình: `GMAIL_SMTP_SETUP.md`.
  - `.env` chưa có cấu hình SMTP (chỉ kiểm khóa có hay không, không đọc giá trị) → G-01…G-03 và AC-NTF-03 vẫn **NOT VERIFIED**.
- AC-MIG-01 vẫn NOT PASSED.

## 2. Phạm vi P6-03 đã làm

| Hạng mục | Kết quả |
|---|---|
| Migration `catalog_db` Backfill + Contract (N-09) | `0003_contract`. DB mới: khớp ERD trừ 2 cột deprecated. Bản sao legacy: **dừng đúng điều kiện, dữ liệu giữ nguyên → PARTIAL** |
| Dữ liệu sách | Seed demo mới gồm 26 ấn bản có ISBN xác minh. Bảng đối chiếu 75 sách legacy (64 ISBN sai) ở `P6_03_ISBN_MAPPING.md`, chưa áp dụng |
| UC07, UC17 | Danh sách / tìm / lọc / sắp xếp / phân trang ≤ 50; chi tiết theo id hoặc slug; quản lý sách, thể loại, NXB, tác giả; ngừng/mở bán; không xóa cứng sách; không sửa tồn qua form sách |
| UC18, UC19 | Nhập kho có chứng từ; điều chỉnh có mã lý do + ghi chú; kiểm kê có tính phần đang giữ; sổ biến động chỉ thêm; cảnh báo tồn thấp (SHOULD) |
| S1, S2, A2 | Tra cứu nhiều sách; giữ kho tất cả-hoặc-không theo `order_id`; trả (tombstone); tiêu thụ; đã giao; kiểm hàng hoàn |
| Tương thích | API nội bộ baseline (`/internal/books/batch`, `/internal/inventory/{reserve,release}`) chạy trên mô hình phiếu giữ kho mới cho Order baseline đến P6-04 |
| Frontend | Trang chủ (lọc thêm "chỉ còn hàng", sắp xếp bán chạy/đánh giá), chi tiết sách (tác giả/người dịch, nhãn "Ngừng kinh doanh", ẩn nút mua), Admin sách/kho |

Không thêm Microservice, Elasticsearch, Kafka, Redis, Kubernetes. Không triển khai Order Saga hay Review (chỉ có API đọc đánh giá công khai).

## 3. Migration `catalog_db` (`services/catalog-service/migrations/versions/0003_contract.py` + `sql/0003_contract*.sql`)

Revision chạy trong **một** transaction:

1. **Kiểm tra trước — dừng nếu có vấn đề, không tự sửa:**
   - ISBN không hợp lệ sau chuẩn hóa (bỏ gạch/khoảng trắng; ISBN-10 → 978).
   - ISBN trùng sau chuẩn hóa.
   - Thể loại/NXB trùng tên không phân biệt hoa thường.
   - Giá hoặc thuộc tính vật lý ngoài ràng buộc.
   - **Biến động kho cũ** (cần `order_id` từ order_db hoặc lý do do người duyệt — ERD 10.4).
2. **Backfill:**
   - `isbn13`.
   - **Mỗi lần xuất hiện (sách, tác giả) cũ tạo một bản ghi tác giả.** Không gộp người trùng tên; `disambiguation` ghi nguồn để Admin rà soát.
   - `slug` = tên không dấu + ISBN-13.
   - `search_text`; giá trị mặc định cho các cột mới.
3. **Contract:**
   - Tiền chuyển sang `BIGINT`; `publish_year` sang `SMALLINT`.
   - NOT NULL, đổi tên khóa theo ERD.
   - `ck_books_isbn13` / `ck_books_prices` / `ck_books_physical` thêm `NOT VALID` rồi `VALIDATE`.
   - UNIQUE `lower(name)`, chỉ mục một phần, khóa ngoại `RESTRICT`.
   - 8 CHECK của sổ kho, UNIQUE (đơn, sách, loại), trigger chỉ thêm.
   - Cột cũ `books.isbn`, `books.author` giữ lại (nullable, đánh dấu DEPRECATED). Cột sổ kho cũ (rỗng) bị bỏ.
4. **Tồn đầu kỳ:**
   - Dòng `RECEIPT` mang chứng từ `MIGRATION-OPENING-BALANCE`, ghi chú nguồn, tác nhân `SYSTEM`.
   - Chỉ cho sách chưa từng có biến động; tách biệt với phiếu nhập thật.

| Kiểm chứng | Kết quả |
|---|---|
| DB mới (test + stack `bs3p-p603` khởi động từ volume trống) | 0001 → 0003 OK. So với `infra/db/target/catalog_db.sql` chỉ khác 2 cột deprecated `books.isbn`, `books.author`. downgrade → upgrade OK |
| Dữ liệu dạng legacy sạch (ISBN có gạch, ISBN-10, 2 sách cùng tên tác giả) | Chuẩn hóa đúng; hai "Tác Giả Chung" là **2 bản ghi**; slug có ISBN; tồn đầu kỳ đúng số tồn, đúng chứng từ; tiền `bigint`; tìm không dấu được |
| Dữ liệu bẩn: ISBN sai, ISBN trùng, biến động cũ, thể loại trùng hoa thường | Dừng với `catalog_db contract stopped (no change made)`; vẫn ở `0002_expand`; hash dữ liệu không đổi; 0 tác giả được tạo |
| Bộ migrate khởi động gặp DB baseline chưa stamp | Từ chối (exit 3) |
| **Bản sao legacy** (vai trò `catalog_user`, `MIGRATION_EXPECTED_DB=catalog_db`) | **Dừng đúng điều kiện:** `ISBN không hợp lệ sau chuẩn hóa: 64; biến động kho cũ chưa đối chiếu: 42`. Vẫn ở `0002_expand`. Hash trước/sau trùng nhau: books 75 dòng `2ff43da5…`, inventory_logs 42 dòng `8dc61469…`, authors 0. Trạng thái: **PARTIAL** |

Điều kiện để contract bản sao legacy:
- Người duyệt chốt bảng đối chiếu ISBN.
- Đối chiếu 23 biến động RESERVE/RELEASE với đơn hàng: cần bản xuất order_db, làm ở P6-04 cùng việc tái tạo phiếu giữ kho.
- Xử lý 19 điều chỉnh `ADMIN_ADJUST` qua kiểm kê thực tế có lý do. Không tự tạo lý do.
- Bảo tồn hai RESERVE mồ côi, không tự cộng lại tồn.

**AC-MIG-01 không đánh dấu PASS.**

## 4. Dữ liệu sách

- **Demo mới** (`app/seed.py`): 26 ấn bản (5 tiếng Việt, 21 ngoại văn).
  - Mỗi ISBN được kiểm với bản ghi `https://openlibrary.org/isbn/<isbn13>`: tên, NXB, năm, số trang lấy từ bản ghi đó.
  - Tác giả lấy theo bản ghi; khi bản ghi không ghi tác giả thì lấy theo bản ghi tác phẩm.
  - Đã loại các bản ghi mâu thuẫn hoặc thiếu dữ liệu: Pragmatic Programmer (bản ghi rác), Intelligent Investor (năm 1949 mâu thuẫn), Norwegian Wood, Rich Dad Poor Dad, các bản ghi thiếu số trang, Building Microservices (số trang nghi sai).
  - Ảnh bìa là minh họa. Tồn ban đầu ghi bằng chứng từ `SEED-OPENING-BALANCE`. README mục 4.3 ghi rõ.
  - Bằng chứng tra cứu: `evidence/p6-03/ol_isbn.json`, `ol_results.json`.
- **60 sách demo cũ** không dùng lại: chỉ 9/60 qua checksum và cả 9 cũng không có nguồn (vd. dãy `9786049000003`).
- **Bảng đối chiếu legacy** `P6_03_ISBN_MAPPING.md`:
  - 75 sách, 64 ISBN sai (khớp audit P6-00).
  - 4 ứng viên có nguồn, đều ở trạng thái **cần duyệt** vì NXB/năm in khác bản ghi legacy.
  - Sách do test baseline tạo được đề xuất ngừng kinh doanh, không gán ISBN.
  - Kèm danh sách đối chiếu 42 biến động kho.

## 5. Từng Use Case

- **UC07:**
  - `GET /api/v1/books` với q, category/publisher (id hoặc slug), price_min/max, in_stock, featured, sort (newest, price_asc/desc, discount, bestseller, rating), page, size. `size` lớn hơn 50 bị chặn về 50.
  - Chỉ hiện sách `ACTIVE`.
  - Tìm theo ISBN (có gạch / ISBN-10) và theo từ khóa không dấu trên `search_text` (tên, tác giả, người dịch, NXB, ISBN).
  - `GET /books/home`: sách mới 30 ngày, nổi bật, bán chạy.
  - `GET /books/{id|slug}`: trả cả sách ngừng bán kèm trạng thái `INACTIVE`.
  - `GET /books/{id}/reviews`: chỉ trường công khai.
  - Danh sách thể loại/NXB.
- **UC17:**
  - Thêm/sửa sách: chuẩn hóa ISBN, `422 ISBN_INVALID`, `409 ISBN_EXISTS`; 1–10 tác giả và 0–5 người dịch theo thứ tự.
  - Đổi ISBN của sách đã có trong đơn → `409 ISBN_LOCKED` (ấn bản khác phải là sách mới).
  - `PATCH …/status` để ngừng/mở bán và đặt nổi bật.
  - Thể loại/NXB/tác giả: thêm/sửa/xóa. Xóa khi còn sách tham chiếu → `409 IN_USE`; trùng tên không phân biệt hoa thường → `409 NAME_EXISTS`.
  - Thêm `GET /api/v1/admin/authors` (ngoài 31 endpoint của spec) để Admin chọn đúng người khi trùng tên.
- **UC18:** nhập kho bắt buộc số chứng từ, ghi Admin thực hiện.
- **UC19:**
  - Điều chỉnh ± với lý do `DAMAGED`/`LOST`/`CORRECTION` + ghi chú (`STOCKTAKE` chỉ qua kiểm kê); tồn âm → `422 NEGATIVE_STOCK`.
  - Kiểm kê: chênh lệch = đếm − (có thể bán + đang giữ); đếm < đang giữ → `422 BELOW_HELD`; khớp thì không ghi dòng nào.
  - Sổ biến động có lọc theo sách; cảnh báo tồn thấp; số liệu tổng cho dashboard.
- **Quyền:** kiểm vai trò Admin ở backend. Khách hàng gọi API quản trị → 403, không token → 401.

## 6. Giữ kho và API nội bộ

- **Khóa:** đầu phiếu trước, rồi các sách bằng một câu `SELECT … ORDER BY id FOR UPDATE`. Điều chỉnh của Admin chỉ khóa sách. Catalog không gọi mạng khi đang giữ khóa.
- **Giữ kho:**
  - `INSERT … ON CONFLICT (order_id) DO NOTHING`; đơn đã có phiếu → khóa đầu phiếu.
  - Cùng nội dung (hash sha256 của danh sách đã gộp) → `200` kết quả cũ. Khác nội dung → `409 RESERVATION_MISMATCH`. Phiếu đã `RELEASED`/`CONSUMED` → `409 RESERVATION_CLOSED`.
  - Thiếu tồn → `409 INSUFFICIENT_STOCK` liệt kê mọi dòng thiếu, rollback toàn bộ.
  - Đơn giá lấy tại thời điểm giữ.
- **Trả giữ kho:** chưa có phiếu → tombstone `RELEASED`. `HELD` → cộng đúng các dòng đã giữ (số lượng bên gọi gửi bị bỏ qua). `RELEASED` → không làm gì. `CONSUMED` → `409 RESERVATION_CONSUMED` + ghi cảnh báo.
- **Tiêu thụ:** `HELD` → `CONSUMED`, dòng `CONSUME` không đổi tồn có thể bán.
- **Đã giao:** chỉ ghi một lần; bản gửi trùng đến muộn không đổi giá trị.
- **Kiểm hàng hoàn:** bán được + hỏng = số đã xuất, mỗi dòng một lần; gửi lại cùng số → không làm gì; khác số → `409`; đơn đã giao → `409`.
- **Không có trạng thái đi lùi:** trigger `reservation_no_reopen` + UNIQUE (đơn, sách, loại). Bên nhận **không** đòi `aggregate_seq` liên tục.
- **Tương thích Order baseline:** `order_id = uuid5(namespace, order_code)`, nên thử lại, tombstone và "giữ sau khi trả" cư xử như hợp đồng mục tiêu. **Giới hạn:** Order baseline không gọi consume, nên phiếu của đơn baseline đã giao vẫn ở `HELD` và được tính vào "đang giữ" khi kiểm kê. Sẽ đúng khi P6-04 chuyển sang hợp đồng mục tiêu.

## 7. Tiêu chí nghiệm thu (đúng phạm vi P6-03)

| AC | Kết quả | Bằng chứng |
|---|---|---|
| AC-CAT-01 | PASS | ISBN sai checksum → `422 ISBN_INVALID` |
| AC-CAT-02 | PASS | 2 sách cùng tên khác ISBN → cả hai `201`, slug khác |
| AC-CAT-03 | PASS | xóa thể loại còn sách → `409 IN_USE` |
| AC-CAT-04 | PASS | ngừng bán: không trong danh sách/tìm; chi tiết `INACTIVE` (UI ẩn nút mua); thêm giỏ `409` (qua Order baseline); Admin vẫn thấy |
| AC-SRC-01 | PASS | "mat biec" (sách seed có nguồn), tên NXB không dấu, ISBN có gạch |
| AC-SRC-03 | PASS | từng tác giả của sách nhiều tác giả, người dịch, ISBN có gạch |
| AC-SRC-04 | PASS | lọc thể loại + 50–150k + còn hàng + giá tăng; xin 100/trang → 50; sách tồn 0 không xuất hiện |
| AC-SRC-02 | PASS **phía Catalog** | A (giao 2) xếp trên B (giao 1, hoàn 5, hủy 7); đơn chỉ giữ không tính. Sự kiện `DELIVERED` thật từ Order: P6-04/06 |
| AC-INV-01 | PASS | giữ 2 lần cùng mã → trừ 1 lần; 8 lệnh song song cùng mã → một `201` + bảy `200` |
| AC-INV-02 | PASS | trả mã chưa từng giữ → tombstone, tồn không đổi |
| AC-INV-03 | PASS **phía Catalog** | trả sau khi tiêu thụ → `409`, tồn không đổi |
| AC-INV-05 | PASS | đếm < đang giữ → `422 BELOW_HELD` |
| AC-INV-06 | PASS **phía Catalog** | tiêu thụ không đổi tồn có thể bán; sổ ghi `RESERVE 2 (−2)`, `CONSUME 2 (0)` |
| AC-INV-10 | PASS | nhập kho thiếu chứng từ `422`; có chứng từ → +20, sổ ghi chứng từ và Admin |
| AC-INV-11 | PASS | tồn 3, ngưỡng 5 → có trong danh sách; tồn 0 đánh dấu hết hàng |
| AC-INV-04 | Phía Catalog đạt | 2 bán được + 1 hỏng → +2; làm lại khác số → từ chối. Hoàn tất khi có luồng hàng hoàn ở P6-06 |
| AC-INV-07 | Phía Catalog đạt | trả trước → giữ sau `409 RESERVATION_CLOSED`. Phần Order: P6-04 |
| AC-INV-08, AC-INV-09 | Chưa kiểm | cần Order Saga (P6-04) |

## 8. Kiểm thử đồng thời và REPRO-09

| Kịch bản | Kết quả |
|---|---|
| **REPRO-09**: giữ 2 lần cùng mã; trả mã lạ ×5; trả mã đã giữ ×50 | Tồn **`[10, 8, 8, 8, 10]`** (baseline: `[10, 8, 6, 11, 61]`) |
| 20 lệnh giữ đồng thời, tồn 5 | Đúng 5 × `201`, 15 × `409`; tồn 0; sổ có 5 dòng RESERVE |
| Giữ nhiều sách, một sách thiếu | `409`, không giữ dòng nào, không có đầu phiếu |
| 8 lệnh giữ đồng thời cùng mã | 1 × `201`, 7 × `200`, tồn trừ một lần |
| Giữ / trả / tiêu thụ tranh nhau cùng một đơn (6 vòng × 6 thao tác) | Trạng thái cuối luôn hợp lệ; tồn khớp trạng thái; mỗi loại biến động tối đa 1 dòng |
| 10 lệnh giữ ∥ 5 điều chỉnh −1, tồn 10 | Đúng 10 thao tác thành công, tồn 0, không âm, không mất |
| Sổ biến động khớp tồn (toàn database sau cả phiên) | Mọi sách: tồn = Σ thay đổi trong sổ; mọi phiếu `HELD` có dòng RESERVE |
| Sổ chỉ thêm | UPDATE/DELETE `inventory_logs` bị trigger từ chối |

## 9. Hồi quy và test baseline thay đổi

`pytest tests`: **267 passed, 0 skipped** (8 phút 32 giây) = 231 (đến hết đóng P6-02) + 36 test P6-03 (12 catalog + 17 kho/giữ kho + 7 migration).

Test baseline phải cập nhật theo API_SPECIFICATION 2.2 và BR đã duyệt. Bằng chứng trước khi sửa: `evidence/p6-03/baseline_conflicts_before_update.log`, 12 failed / 2 passed trên code mới.

- **`tests/conftest.py` — `book_factory`:**
  - Cũ: `POST /api/v1/books` với tác giả chuỗi và tồn ban đầu.
  - Mới: tạo tác giả, `POST /api/v1/admin/books`, rồi nhập kho có chứng từ (BR-CAT-05/15, BR-INV-03).
  - ISBN test có checksum đúng (BR-CAT-02); tên sách rõ là dữ liệu test.
- **`test_02_catalog.py`:** viết lại theo tham số mới (`size`, `category`, `price_min`…) và nghiệp vụ nhập kho/kiểm kê, thay cho `PATCH /books/{id}/inventory`.
- **`test_03`…`test_06`:** đọc `available` thay cho `stock_quantity` từ chi tiết sách.
- **`test_01`:** kiểm quyền trên `POST /api/v1/admin/categories` thay cho `POST /api/v1/categories`.
- **`tests/db/test_migrations.py`:** head của catalog là `0003_contract`.

Không xóa test nào. Luồng đơn COD/VNPay/hủy/chống bán lố của Order baseline vẫn qua toàn bộ.

## 10. Giao diện (đã thử trong trình duyệt thật trên stack thử nghiệm)

- Trang chủ: tìm "mat biec" ra đúng sách.
- Chi tiết theo slug `mat-biec-9786041005143`: đủ tác giả, NXB, ISBN, năm, số trang, tồn.
- Admin:
  - Danh sách cột "Có thể bán / Đang giữ"; nút Ngừng bán / Mở bán.
  - Modal Kho 3 chế độ: nhập kho, điều chỉnh, kiểm kê. Sổ biến động hiển thị đúng dòng nhập kho và giữ cho đơn.
  - Bộ chọn tác giả/người dịch có thứ tự (176 tác giả để chọn); cảnh báo tồn thấp.
- Không thiết kế lại website.

## 11. Blocker, giới hạn, NOT VERIFIED

**Blocker cho dữ liệu legacy:** bảng đối chiếu ISBN cần người duyệt; biến động kho cũ cần bản xuất order_db (P6-04). Việc này **không** chặn môi trường development/demo mới.

**Giới hạn đã biết:**
- **Phiếu giữ kho của đơn baseline** (API chuyển tiếp):
  - Order baseline không gọi consume, nên phiếu của đơn đã giao vẫn ở `HELD`.
  - "Đang giữ" và kiểm kê vì vậy cao hơn thực tế cho các đơn baseline đã giao, cho tới P6-04.
- **Bán chạy:** trống cho tới khi Order gửi sự kiện `DELIVERED` (P6-04/06). Không dùng lượt giữ kho thay cho doanh số.
- **`409 RESERVATION_CONSUMED`:** theo spec khi trả sau tiêu thụ. Order (P6-04) phải coi là kết thúc, không thử lại mãi.
- **Tác giả chuyển từ legacy:** tạo theo từng lần xuất hiện. Chưa có chức năng gộp tác giả; Admin chọn lại người đúng khi sửa sách.
- **Tìm kiếm:** dùng `LIKE` trên `search_text` đã bỏ dấu (đủ cho danh mục nhỏ; không thêm Elasticsearch). Giữa câu không bỏ dấu, ngoài phạm vi.
- **Dữ liệu demo:** phần lớn là sách ngoại văn vì ấn bản tiếng Việt có nguồn công khai xác minh được còn ít. Số trang theo bản ghi Open Library của đúng ấn bản.
- **Cột deprecated** `books.isbn`, `books.author`: còn trong `catalog_db`; dọn ở revision sau.
- **Stack thử nghiệm:** khởi động với giá trị chỉ dùng cho thử nghiệm từ biến môi trường shell, không phải thông tin thật.

**NOT VERIFIED:**
- Gmail thật (G-01…G-03, AC-NTF-03).
- ngrok.
- AC-INV-08/09 và phần Order của AC-INV-03/04/06/07, AC-SRC-02 (P6-04/P6-06).
- Contract `catalog_db` trên bản sao legacy (PARTIAL).
- AC-MIG-01.

**Môi trường còn lại:**
- Stack `bs3p-p603` đang chạy: gateway 18080, catalog 127.0.0.1:18002, auth 18001, notification 18006, Mailpit 18025, PostgreSQL 55441.
- `bs3p-p602` đã `down`, volume giữ nguyên.
- `bs3p-p600-legacy` đã dừng; catalog_db ở `0002_expand`, auth_db ở `0003`.
- Không xóa volume nào.

## Final Verdict P6-03

**Đề xuất của người thực hiện:**
- **PASS** cho phạm vi P6-03 trên môi trường development/demo: UC07, UC17, UC18, UC19, S1/S2/A2, migration DB mới, các AC trong phạm vi.
- Chuyển đổi catalog của bản sao legacy ở trạng thái **PARTIAL** đúng điều kiện cho phép: dừng có kiểm soát, dữ liệu giữ nguyên, có bảng đối chiếu chờ duyệt.

Quyết định nghiệm thu thuộc Architect. P6-03 chưa commit, chưa push, chưa bắt đầu P6-04.

## 12. Đóng P6-03 (Architect, 01/12/2026)

- Architect: **P6-03 PASS** trong phạm vi development/demo. Catalog legacy migration **PARTIAL**. Chấp thuận REPRO-09 và các kiểm thử đồng thời.
- Chấp thuận 26 ấn bản demo có nguồn Open Library. Không mở rộng danh mục lúc này; **không** tự duyệt 4 ISBN ứng viên khác NXB/năm; không tạo ISBN giả.
- **Đồng bộ đặc tả:** thêm `GET /api/v1/admin/authors` vào `API_SPECIFICATION.md` mục 2.2 (Catalog 32 endpoint, tổng 106). Test Gateway `test_spec_parsed` đổi kỳ vọng 105/82 → 106/83 theo thay đổi đã duyệt; log trước khi đổi (1 failed do đếm) ở `evidence/p6-03/full_regression_closure.log`.
- **Khóa đổi ISBN:**
  - Trước đây chỉ dựa vào việc có dòng phiếu giữ kho. Dòng phiếu ở mọi trạng thái vẫn còn sau khi trả kho, nhưng tombstone thì không có dòng.
  - Nay khóa khi sách có dòng phiếu giữ kho ở **bất kỳ** trạng thái nào, có dòng sổ kho gắn với đơn, hoặc là sách chuyển từ baseline (`books.isbn` còn giá trị, vì đơn cũ đã chụp ISBN này).
  - Test `test_isbn_locked_once_book_was_in_any_order`: sách chưa từng vào đơn sửa được; sách thuộc đơn đã trả kho và đơn đã tiêu thụ → `409 ISBN_LOCKED`; các trường khác vẫn sửa được.
- **Hồi quy khi đóng:** chạy toàn bộ được 267 passed + 1 failed (chỉ do đếm endpoint). Sau khi cập nhật kỳ vọng, chạy lại bộ Gateway được 10/10. Tổng **268 test**, 0 skip.
