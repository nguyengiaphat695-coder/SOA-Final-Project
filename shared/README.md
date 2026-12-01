# `bookstore_shared` — nền tảng dùng chung (P6-01)

Gói Python nhỏ, dùng lại ở mọi service. Không thêm hạ tầng (không broker, không Redis). Phụ thuộc đã có sẵn trong
`requirements.txt` của service: FastAPI, SQLAlchemy async + asyncpg, PyJWT, prometheus-client; `httpx` cho client nội bộ.

| Module | Nội dung |
|---|---|
| `request_context` | `X-Request-ID`: nhận ID hợp lệ (`[A-Za-z0-9._-]{8,64}`) hoặc sinh mới, trả lại trong phản hồi, gắn vào log và lời gọi nội bộ. `AccessLogMiddleware`: access log JSON **không có query string**. `configure_logging()`: log JSON có `request_id` |
| `errors` | Định dạng lỗi `{"error": {"code","message","details"}, "request_id"}` (+ `detail` cho frontend cũ trong giai đoạn chuyển tiếp) |
| `internal_auth` | `X-Internal-Token` so sánh thời gian hằng + danh sách bên gọi theo endpoint (`X-Service-Name`) |
| `auth` | Giải mã JWT, kiểm vai trò, kiểm chủ sở hữu (tài nguyên của người khác → `404`) |
| `http_client`, `contracts` | Client nội bộ dùng chung connection pool; timeout/retry theo hợp đồng S1–S9; chỉ retry thao tác idempotent, không retry `4xx` |
| `outbox` | Transactional outbox: `append_event()` trong transaction nghiệp vụ; `OutboxWorker` nhận việc bằng lease; `HttpEventSender`; metric tồn đọng |

## Đưa vào service

`docker-compose.yml` khai báo `additional_contexts: shared: ./shared` cho từng service; Dockerfile chép gói bằng
`COPY --from=shared bookstore_shared ./bookstore_shared`. Build bằng `docker compose build` (lệnh `docker build` đơn lẻ
cần thêm `--build-context shared=./shared`).

## Outbox — cách dùng và bảo đảm

```python
async with engine.begin() as conn:                       # transaction nghiệp vụ
    await conn.execute(...)                              # thay đổi nghiệp vụ
    await append_event(conn, aggregate_type="ORDER", aggregate_id=order_id, event_type="RESERVATION_RELEASE",
                       destination="catalog", payload={"order_id": str(order_id), "reason": "CANCELLED"})
```

Worker: `OutboxWorker(engine, HttpEventSender(...), lease_s=30, batch_size=5, send_timeout_s=5).run_forever(stop)`.

- **Thứ tự:** chỉ nhận sự kiện **đầu hàng đợi** của mỗi đối tượng (tính trên mọi sự kiện `PENDING`); đầu đang bị nhận hoặc chưa đến hạn → bỏ qua cả đối tượng.
- **Không giữ khóa khi gọi mạng:** nhận việc, gia hạn, ghi kết quả là các transaction ngắn riêng; HTTP nằm ngoài transaction.
- **Lease:** mỗi sự kiện có `claim_token` riêng; gia hạn có điều kiện ngay trước khi gửi; ghi kết quả `WHERE claim_token = <của mình>`.
  Ràng buộc cấu hình `batch_size × (send_timeout_s + 1) ≤ lease_s` để một lô không bao giờ dài hơn lease của nó.
- **Gửi ít nhất một lần — không phải đúng một lần.** Gửi trùng xảy ra khi worker chết hoặc bị treo giữa lúc gửi.
- **FIFO thuộc về bên gửi**, toàn đối tượng và qua mọi đích: sự kiện `n+1` (dù gửi tới service khác) chỉ đi sau khi sự kiện `n` đã `DISPATCHED`/`SKIPPED`.
- **D-47 cho Order chuyển tiếp:** các đích hoãn rõ ràng được loại trước bước chọn head. Các đích đang bật vẫn dùng cùng FIFO theo đối tượng, kể cả khi head chờ backoff hoặc lease. Khi không có đích hoãn, worker xét toàn bộ hàng `PENDING`. Auth không dùng ngoại lệ. [Quyết định D-47](../docs/DESIGN_REVIEW_GATE.md)
- **Hợp đồng bên nhận nghiệp vụ** (BR-OBX-03, ERD): idempotent bằng **khóa tự nhiên** (`event_key`, UNIQUE `order_id`/`attempt_id`, PK phiếu giữ kho…)
  và **cập nhật trạng thái có điều kiện** (`UPDATE … WHERE status = …`), nên bản trùng đến muộn không làm trạng thái đi lùi.
  Bên nhận **không** được đòi `aggregate_seq` liên tục: một đích chỉ nhận phần sự kiện gửi cho nó, và sự kiện `SKIPPED` không bao giờ được giao.
  Không dùng một `last_seq` chung cho nhiều nguồn; không cần bảng inbox. Quy tắc `seq = đã áp dụng + 1` chỉ có ở service nhận **mẫu dùng để test**
  (nhận toàn bộ luồng của đối tượng) nhằm chứng minh FIFO của bên gửi.
- **Thời gian gửi bị chặn tổng:** mỗi lần gọi bị cắt ở `timeout_s` cho cả lần thử (không chỉ từng pha của httpx); `OutboxWorker` từ chối
  bộ gửi có `max_duration_s` (gồm retry, backoff) lớn hơn `send_timeout_s` dùng để tính lease.
- **Không bao giờ bỏ sự kiện:** lỗi → thử lại lùi dần (2 s … tối đa 10 phút); `4xx` khác `409 NOT_READY` vẫn giữ và đếm `contract_error`.
- **Thư chứa token:** token hết hạn trước khi gửi → `SKIPPED`, không gửi; `secret_link` bị xóa khỏi payload khi sự kiện `DISPATCHED`/`SKIPPED`.
- **Metric:** `outbox_dispatch_total{destination,outcome}`, `outbox_backlog{destination}`, `outbox_oldest_pending_age_seconds{destination}` — không có ID hay dữ liệu cá nhân trong label.

## Giới hạn của xác thực nội bộ (nêu rõ, không che)

Một token nội bộ dùng chung + `X-Service-Name`: danh sách bên gọi ngăn **nhầm lẫn** và ghi rõ hợp đồng, nhưng **không chứng minh danh tính**.
Ai có token đều có thể xưng là service bất kỳ. Không tuyên bố chống giả mạo service. Lớp bảo vệ thực sự ở phạm vi đồ án: Gateway chặn
`/internal/*`, service không mở cổng ra host, Gateway xóa `X-Internal-Token`/`X-Service-Name` do client gửi. Token riêng cho từng cặp
gọi hoặc mTLS là hướng mở rộng (MICROSERVICES_ARCHITECTURE.md R-05).

## Kiểm thử

`tests/shared` (không cần database), `tests/outbox` (PostgreSQL 16 tạm: `TARGET_DB_ADMIN_URL`), `tests/gateway` (stack đang chạy:
`GATEWAY_BASE_URL`, tùy chọn `PROMETHEUS_URL`). Chi tiết kết quả: `docs/P6_01_VERIFICATION_REPORT.md`.
