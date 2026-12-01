# BookStore3P — Báo cáo kiểm chứng P6-01: Nền tảng dùng chung

> **Ngày:** 01/12/2026. **Kết luận Architect: PASS** ở phạm vi thư viện và nền tảng dùng chung (đóng kèm các kiểm bổ sung ở mục 4.3). P6-00: CONDITIONAL PASS (`eeec1d2`).
> **Phạm vi:** chỉ P6-01 của [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md). Không thêm chức năng nghiệp vụ, không thêm broker/Redis/Kubernetes,
> không migration trên volume gốc, không xóa volume, không credentials thật. Tài liệu thư viện: [`shared/README.md`](../shared/README.md).
> **Bằng chứng gốc** (log test): `C:\Nam3 HK1\Kien Truc Huong Vu\BookStore3P_backups\P6-00_2026-12-01\evidence\p6-01\` (ngoài repository).

## 1. Kết luận

| Hạng mục | Kết quả |
|---|---|
| Đóng P6-00 | Quyết định Architect đã ghi vào plan/progress/báo cáo P6-00; commit **`eeec1d2`** `feat(db): establish verified database and migration foundation` (71 file, không push) |
| Quy ước dùng chung (lỗi, request id, client nội bộ, timeout/retry, JWT/vai trò/chủ sở hữu) | Đạt — 14 test |
| Xác thực nội bộ (token thời gian hằng + danh sách bên gọi theo endpoint) | Đạt — đã áp vào 10 endpoint nội bộ của baseline; giới hạn token dùng chung nêu rõ (mục 5) |
| Transactional outbox | Đạt — 17 test trên PostgreSQL 16.16, gồm 6 kịch bản tiến trình thật |
| Gateway, access log, request id, healthcheck, metrics | Đạt — 9 test trên stack đang chạy |
| Hồi quy tích lũy | 14/14 baseline + 94/94 database P6-00 |
| AC-OBX-02, AC-OBX-03 | **Đạt ở mức thư viện, trên service nhận mẫu**; chưa đạt ở Order thật (P6-04) |
| **Final verdict P6-01** | **PASS** cho phạm vi P6-01; các tiêu chí nghiệp vụ dùng outbox chỉ được tính khi service thật dùng nó |

## 2. File thay đổi (chưa commit)

| Nhóm | File |
|---|---|
| Thư viện mới | `shared/bookstore_shared/{__init__, request_context, errors, internal_auth, auth, http_client, contracts, outbox}.py`, `shared/README.md` |
| 5 service baseline | `app/exceptions.py` (thân lỗi chung + `request_id`, xử lý `ApiError`), `app/main.py` (middleware request id, access log JSON, log JSON), `Dockerfile` (chép gói dùng chung; tắt access log của uvicorn vì in query string); Catalog/Order/Payment/Shipping: `app/security.py` (token thời gian hằng, `internal_caller`), `app/routers/internal.py` (danh sách bên gọi từng endpoint); Order/Payment/Shipping: `app/clients.py` (gửi `X-Service-Name`, `X-Request-ID`) |
| Hạ tầng | `docker-compose.yml` (`additional_contexts: shared`), `infra/nginx/nginx.conf` |
| Test | `tests/shared/`, `tests/outbox/` (gồm service nhận mẫu và worker chạy tiến trình riêng), `tests/gateway/` |

Không đổi logic nghiệp vụ, router công khai, schema hay dữ liệu.

## 3. Outbox — cơ chế thực tế

| Bước | Thực hiện |
|---|---|
| Ghi | `append_event()` bắt buộc nằm trong transaction nghiệp vụ; `pg_advisory_xact_lock(hashtextextended('outbox:<loại>:<id>'))` rồi `aggregate_seq = MAX + 1`; ghi `request_id` hiện tại vào `payload._meta` |
| Nhận việc | Một câu lệnh: `DISTINCT ON` lấy sự kiện đầu hàng đợi trên **mọi** sự kiện `PENDING` của từng đối tượng → chỉ giữ đầu đã đến hạn và không có lease còn hiệu lực → `UPDATE … SET claim_token = gen_random_uuid(), locked_until = now() + lease, attempts + 1` → commit |
| Gia hạn | Ngay trước khi gửi: `UPDATE … WHERE id AND claim_token = <của mình> AND status = 'PENDING'`; thất bại → `lease_lost`, không gửi |
| Gửi | HTTP ngoài transaction; client dùng chung pool; header `X-Event-Id`, `X-Aggregate-Seq`, `X-Request-ID`, `X-Service-Name`, `X-Internal-Token` |
| Ghi kết quả | `DISPATCHED` / `SKIPPED` (thư token hết hạn) / thử lại lùi dần — luôn `WHERE claim_token = <của mình>`; xóa `secret_link` khi rời hàng đợi |
| Cấu hình lô | `batch_size × (send_timeout_s + 1) ≤ lease_s` kiểm ngay khi khởi tạo; mặc định 5 × (5 + 1) = 30 s |
| Bên nhận nghiệp vụ | Idempotent bằng khóa tự nhiên/`event_key` + cập nhật trạng thái có điều kiện; **không** đòi `aggregate_seq` liên tục (một đích chỉ nhận một phần sự kiện; `SKIPPED` không được giao). Service nhận **mẫu** dùng `seq = đã áp dụng + 1` chỉ để chứng minh FIFO của bên gửi khi nó nhận toàn bộ luồng — không áp dụng cho service thật (mục 4.3) |
| Bảo đảm | **Ít nhất một lần**, không phải đúng một lần; tác động nghiệp vụ đúng một lần nhờ bên nhận idempotent |

## 4. Kết quả kiểm thử đồng thời và sự cố (PostgreSQL 16.16)

### 4.1. Trong tiến trình (`tests/outbox/test_outbox_db.py`, 11 test)

| Kịch bản | Kết quả |
|---|---|
| 30 transaction đồng thời ghi cùng đối tượng, 6 rollback | `aggregate_seq` = 1…24 liên tục, không trùng, không lỗ |
| Ghi ngoài transaction | Bị từ chối |
| Hai worker tranh cùng một sự kiện (30 vòng) | Mỗi vòng đúng 1 worker nhận |
| Sự kiện đầu đang bị nhận | Worker khác không lấy sự kiện thứ hai của đối tượng đó |
| Sự kiện đầu chưa đến hạn thử lại | Cả đối tượng bị bỏ qua đến khi đến hạn |
| Lease hết hạn khi worker cũ bị treo | Worker mới nhận lại (mã khác); worker cũ gia hạn thất bại → không gửi, không ghi |
| Thư chứa token đã hết hạn | `SKIPPED`, không gọi gửi, `secret_link` bị xóa, các trường khác giữ nguyên |
| Gửi thành công | `secret_link` bị xóa khỏi payload |
| Lỗi liên tiếp (timeout, 422, 5xx) | Thử lại lùi 0,2 / 0,5 / 1,0 s; `last_error` ghi mã lỗi; `4xx` đếm `contract_error`; lần 4 `DISPATCHED`, không bỏ sự kiện |
| Trong lúc gọi mạng | 0 kết nối "idle in transaction", 0 khóa trên `outbox_events` của worker |
| Cấu hình lô vượt lease | Bị từ chối khi khởi tạo |
| Label metric | Chỉ `destination`, `outcome` |

### 4.2. Tiến trình thật (`tests/outbox/test_outbox_faults.py`, 6 test)

Worker là tiến trình hệ điều hành riêng; bên nhận là service FastAPI chạy bằng uvicorn, nhận qua HTTP thật, ghi tác động vào database riêng.

| Kịch bản | Kết quả |
|---|---|
| 1 000 sự kiện / 50 đối tượng / 2 worker; 10 % sự kiện bị bên nhận trả 503 một hoặc hai lần, 2 % bên nhận commit rồi trả lời sau timeout | Xong trong 59 s; 1 000/1 000 `DISPATCHED`; **1 000 tác động, mỗi sự kiện đúng một lần**; thứ tự tác động trong mọi đối tượng = 1…20; 1 146 lần giao (124 lỗi 503 mô phỏng, 22 bản trùng do mất phản hồi — không tạo tác động); **0** vi phạm FIFO; 2 worker chia việc 483/517; **0** `lease_lost`; `X-Request-ID` của bên ghi tới bên nhận |
| Worker chết sau nhận việc, trước HTTP | Sự kiện giữ lease; worker khác **không** nhận được khi lease còn hạn; sau khi hết hạn: gửi 1 lần, `DISPATCHED`, `attempts = 2`; bên nhận chỉ nhận 1 lần |
| Worker chết sau HTTP, trước khi ghi kết quả (AC-OBX-03) | Sau khi lease hết hạn, worker khác gửi lại đúng sự kiện đó; bên nhận: `applied` rồi `duplicate`; 1 tác động |
| Bên nhận đã commit nhưng worker mất phản hồi | `retry` rồi `dispatched`; bên nhận: `applied`, `duplicate`; 1 tác động |
| Lease hết hạn khi worker cũ bị treo 6 s; bản gửi muộn của worker cũ đến **sau** khi sự kiện kế tiếp đã áp dụng | Worker mới gửi seq 1 và 2; worker cũ: `lease_lost`, không ghi đè (hàng `outbox_events` trước và sau giống hệt); bên nhận: `(1, applied), (2, applied), (1, duplicate)` — không lùi trạng thái, không tác động lại |
| Gửi chậm (0,9 s/sự kiện) theo lô 3, 2 worker | 0 `lease_lost`, 30 lần giao cho 30 sự kiện (0 trùng) |

**Phát hiện trong quá trình kiểm:**
- Bản đầu tạo `httpx.AsyncClient` mới cho mỗi lời gọi nên rất chậm (~3 sự kiện/s). Đã sửa: dùng chung một client có connection pool → ~20 sự kiện/s kể cả khi có lỗi mô phỏng.
- Một lần đo có `lease_lost` vì harness đọc log của worker bằng pipe không được xả: worker bị chặn khi ghi log, tức là "bị treo" thật. Lease xử lý đúng (worker khác nhận lại, không trùng tác động). Harness đã chuyển sang ghi file. Công thức lô cũng được siết từ `batch × timeout + 1` thành `batch × (timeout + 1)`.

### 4.3. Kiểm bổ sung khi đóng P6-01 (yêu cầu của Architect)

| Kiểm tra | Kết quả |
|---|---|
| Một đối tượng, 4 sự kiện cho 3 đích (payment seq 1 và 4, shipping seq 2, notification seq 3); seq 1 bị 503 hai lần; 2 worker | Mỗi đích chỉ nhận sự kiện của mình (có khoảng trống seq); **FIFO toàn đối tượng giữ nguyên**: lần giao đầu tiên của seq k+1 luôn sau lần giao thành công của seq k; 4 tác động |
| seq 1 là thư token đã hết hạn (`SKIPPED`), seq 2–3 bình thường | seq 1 không bao giờ tới bên nhận, `secret_link` bị xóa; seq 2, 3 được giao bình thường; trạng thái cuối `CONFIRMED` |
| Bản trùng đến muộn ở bên nhận nghiệp vụ (k1, k2 rồi lại k1) | Lần thứ ba: không tạo tác động mới, trạng thái không lùi |
| Hạn chót tổng của lời gọi | Bên nhận trả lời chậm 2 s, hợp đồng 0,3 s → `UPSTREAM_TIMEOUT` trong < 0,9 s (`asyncio.wait_for` cắt cả lần thử) |
| Ngân sách gửi so với lease | Bộ gửi có retry tối đa 14 s với `send_timeout_s` 5 s → `OutboxWorker` từ chối khởi tạo |
| Gateway xóa header nội bộ (lúc chạy) | Thay tạm `catalog-service` bằng container echo cùng tên mạng: upstream **không** nhận `X-Internal-Token`/`X-Service-Name` do client giả gửi; vẫn nhận `X-Request-ID` |

**Thứ tự phát và thứ tự tác động:** thứ tự phát là `aggregate_seq`, do bên gửi bảo đảm FIFO theo đối tượng. Thứ tự tác động là thứ tự bên nhận áp dụng, có thể nhận bản trùng đến muộn. Test kiểm cả hai: mọi tác động trùng khớp `(đối tượng, seq)` của outbox, và bản trùng đến muộn không làm trạng thái đi lùi.

## 5. Gateway, xác thực, quan sát

| Kiểm tra (`tests/gateway`, stack thử nghiệm `bs3p-p600-base`) | Kết quả |
|---|---|
| 82 endpoint công khai/khách hàng/Admin/callback của `API_SPECIFICATION.md` | Đi đúng service (đối chiếu từ access log Gateway); thêm tuyến `/api/v1/admin/*`, `/checkout`, `/reviews`, `/tracking` theo đặc tả. Tuyến Notification đã có nhưng trả 502 cho tới P6-02 vì service chưa tồn tại |
| 23 endpoint nội bộ của đặc tả + 6 đường dẫn nội bộ của baseline, `GET`/`POST`, kèm token đoán | 403 tại Gateway |
| Access log | JSON, dùng `$uri`: không query string, không `Authorization`, không email trong URL; token trong query và JWT giả không xuất hiện trong log Gateway và log Catalog |
| `X-Request-ID` | ID hợp lệ của client được giữ; ID sai dạng bị thay bằng ID 32 ký tự hex; chỉ một header trong phản hồi; cùng ID xuất hiện trong log Gateway → `order-service` → `catalog-service /internal/books/batch` |
| Thân lỗi | `{"error": {...}, "request_id": ..., "detail": ...}` |
| Header nội bộ do client gửi | Bị xóa trước khi chuyển tiếp — **đã kiểm lúc chạy** (mục 4.3) |
| Healthcheck | 10/10 container healthy; `/gateway/health` 200 |
| Metrics HTTP (Prometheus) | Label chỉ `handler` (mẫu đường dẫn), `method`, `status`, `instance`, `job`; không UUID, không email |
| Metrics outbox | `outbox_dispatch_total{destination,outcome}`, `outbox_backlog{destination}`, `outbox_oldest_pending_age_seconds{destination}` (kiểm ở mức thư viện) |

**Xác thực nội bộ:** token so sánh bằng `hmac.compare_digest`; mỗi endpoint nội bộ của baseline có danh sách bên gọi lấy từ đồ thị gọi thật:

| Endpoint | Bên gọi được phép |
|---|---|
| Catalog `/internal/books/batch`, `/internal/inventory/{reserve,release}` | `order-service` |
| Order `/internal/orders/{id}/payment-result` | `payment-service` |
| Order `/internal/orders/{id}/delivery-result` | `shipping-service` |
| Payment `/internal/payments`, `…/cod-paid`, `…/cancel` | `order-service` |
| Shipping `/internal/shipments`, `…/cancel` | `order-service` |

**Giới hạn (nêu rõ):** với một token dùng chung, `X-Service-Name` là lời tự xưng, không chứng minh danh tính. Ai có token đều xưng được là service bất kỳ, nên **không** tuyên bố chống giả mạo service. Lớp bảo vệ thực tế là: Gateway chặn `/internal/*` (đã test), service không mở cổng ra host, Gateway xóa header nội bộ do client gửi (đã kiểm lúc chạy). Token riêng theo cặp gọi hoặc mTLS là hướng mở rộng (R-05).

**JWT/vai trò/chủ sở hữu:** thư viện `auth` (từ chối token hết hạn, sai khóa, thiếu `sub`, vai trò lạ; tài nguyên của người khác → 404) đã kiểm bằng test đơn vị. Các service baseline **giữ** kiểm JWT hiện có; việc dùng `ensure_owner` cho API mục tiêu làm cùng từng giai đoạn nghiệp vụ.

## 6. Hồi quy

| Bộ | Kết quả |
|---|---|
| Baseline E2E trên stack đã tích hợp P6-01 (secret VNPay giả lập) | **14/14**, 0 skip |
| `tests/db` (P6-00) | **94/94** |
| `tests/shared` + `tests/gateway` | **15/15 + 10/10** (gồm kiểm bổ sung khi đóng) |
| `tests/outbox` | **20/20** (gồm đa đích, `SKIPPED`, bản trùng đến muộn) |
| **Tổng** | **153 test, 0 lỗi, 0 skip** (lần chạy khi đóng P6-01; lần bàn giao trước: 148) |

## 7. Tiêu chí nghiệm thu

| Tiêu chí | Trạng thái | Ghi chú |
|---|---|---|
| AC-OBX-02 (Order ngừng giữa chuỗi sự kiện → gửi đủ, đúng thứ tự sau khi khởi động lại) | **Đạt ở mức thư viện** | Worker chết/khởi động lại, thứ tự theo đối tượng (mục 4). Đạt ở Order thật khi P6-04 dùng outbox cho chuỗi hủy đơn |
| AC-OBX-03 (worker dừng sau HTTP, trước khi ghi kết quả) | **Đạt ở mức thư viện** | Kịch bản 4.2 dòng 3. Đạt ở Order thật ở P6-04 |
| AC-OBX-01 (hủy vận đơn đến trước tạo vận đơn) | Chưa | Thuộc Shipping (P6-06) |
| NFR-SEC-02 (token nội bộ, Gateway chặn `/internal/*`) | Đạt | Thêm thời gian hằng + danh sách bên gọi |
| NFR-SEC-03 (không ghi token/liên kết/mật khẩu vào log) | Đạt cho Gateway và access log service | Log nghiệp vụ của từng service kiểm tiếp khi viết mã mới |
| NFR-REL-03 (lỗi phụ thuộc → 503/504, không treo) | Đạt ở client dùng chung | Client baseline giữ timeout 8 s hiện có; hợp đồng S1–S9 áp dụng khi viết lại lời gọi ở từng giai đoạn |
| NFR-API-01 (định dạng lỗi thống nhất) | Đạt (5 service) | Thêm `request_id` |
| NFR-OBS-01 / AC-OBS-01 | Một phần | Metrics HTTP + metric outbox ở thư viện; dashboard nghiệp vụ thuộc P6-09 |
| NFR-REL-02 (outbox bền vững) | Đạt ở mức thư viện | Chưa service nào dùng outbox (bắt đầu từ P6-02) |

Không tiêu chí nghiệp vụ nào được đánh dấu PASS chỉ vì thư viện đã xong.

## 8. Rủi ro, blocker, NOT VERIFIED

| Mục | Ghi chú |
|---|---|
| Token nội bộ dùng chung | Giới hạn đã nêu ở mục 5; không phải blocker ở phạm vi đồ án |
| Client baseline chưa dùng `InternalClient` | Chỉ thêm header; timeout/retry theo hợp đồng áp dụng khi viết lại lời gọi ở P6-02…P6-06 |
| Tuyến Notification trả 502 | Đến khi Notification Service có ở P6-02 |
| `docker build` đơn lẻ | Cần `--build-context shared=./shared`; `docker compose build` đã cấu hình sẵn |
| Thông lượng outbox | Khoảng 20 sự kiện/s trong môi trường thử (Windows, Docker Desktop, có lỗi mô phỏng); đủ cho quy mô đồ án, chưa đo trên máy demo |
| NOT VERIFIED | VNPay, Gmail, ngrok (không đổi); outbox chưa chạy trong service thật |

Không có blocker cho P6-02.

## 9. Môi trường thử nghiệm còn lại

Không xóa volume. Stack `bs3p-p600-base` (container `bookstore-*`, cổng 18080/19090/13000, cổng PostgreSQL 55441 qua file override trong scratchpad) và `bs3p-p600-scratch` (55440) đã dừng sau khi kiểm. Database thử nghiệm `obx_*`, `rcv_*`, `tgt_*`, `mig_*` nằm trong volume `bs3p-p600-scratch-data`.
