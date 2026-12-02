# Tài Liệu Kiểm Thử Tự Động E2E (`pytest` + `httpx`)

Nghiệm thu triển khai cuối Phase 07 dùng smoke tập trung, SQL chỉ đọc và xác nhận Operator. Hai giao dịch VNPay Sandbox và xác nhận trên điện thoại được ghi riêng với các lượt QA/mock. Lịch sử full regression P6-10 giữ nguyên từng lượt. [Báo cáo Phase 07 và ma trận nghiệm thu](PHASE_07_DEPLOYMENT_REPORT.md)

Tài liệu này mô tả chiến lược kiểm thử, bộ test E2E trong thư mục `tests/` (chạy trực tiếp qua Nginx API Gateway tại `GATEWAY_BASE_URL`, mặc định `http://localhost:8080`) và kết quả chạy thực tế.

---

## 1. Phạm vi & Cách thực thi kiểm thử

- **Công cụ**: `pytest==8.3.4`, `httpx==0.28.1` (khai báo trong `tests/requirements.txt`).
- **Điểm truy cập kiểm thử**: Tất cả request đi qua **Nginx API Gateway (`http://localhost:8080`)** — không gọi tắt vào cổng nội bộ của từng microservice.
- **Lệnh thực thi**:
  ```powershell
  pip install -r tests/requirements.txt
  docker compose up -d --build
  python -m pytest tests -v --tb=short
  ```
- **Cách đọc cấu hình VNPay cho test callback**: `tests/conftest.py` đọc `VNPAY_HASH_SECRET`, `SEED_ADMIN_PASSWORD` và `GATEWAY_BASE_URL` từ biến môi trường hoặc tệp `.env` (hoặc tệp chỉ định bởi `TEST_ENV_FILE`; `GATEWAY_BASE_URL` mặc định `http://localhost:8080`). Không có giá trị bí mật mặc định: thiếu `VNPAY_HASH_SECRET` thì test callback VNPay bị `SKIPPED`. Test tính chữ ký `HMAC-SHA512` giống hệt `services/payment-service/app/vnpay_adapter.py`.

---

## 2. Kết quả chạy kiểm thử E2E thực tế

- **Thời điểm chạy sau bản sửa cuối cùng**: `2026-11-28 09:41` (GMT+7)
- **Môi trường thực thi**: `Windows (win32)` · `Python 3.13.2` · `pytest-8.3.4` · `httpx-0.28.1` · Toàn bộ `10/10` container Docker ở trạng thái `running (healthy)`
- **Lệnh đã chạy**: `python -m pytest tests -v --tb=short`
- **Tổng kết**: **`14 passed in 13.26s` (`14/14 PASS`, `0 FAILED`, `0 ERROR`, `0 SKIPPED`)**

| Mã TC | Tệp / Hàm kiểm thử | Kịch bản & Điều kiện kiểm chứng | Trạng thái |
| --- | --- | --- | --- |
| `TC-01` | `tests/test_01_auth_rbac.py::test_gateway_blocks_internal_endpoints` | Gọi `GET /internal/orders/...` và `POST /internal/inventory/reserve` qua Gateway → trả `403` | `PASS` |
| `TC-02` | `tests/test_01_auth_rbac.py::test_register_duplicate_login_wrong_password_and_rbac` | Đăng ký (`201`), trùng email (`409 EMAIL_EXISTS`), sai mật khẩu (`401`), Customer gọi API Admin (`403`), Admin gọi thành công (`200`) | `PASS` |
| `TC-03` | `tests/test_01_auth_rbac.py::test_profile_and_address_crud` | Xem/cập nhật hồ sơ cá nhân, thêm/liệt kê/xóa địa chỉ mặc định | `PASS` |
| `TC-04` | `tests/test_02_catalog.py::test_public_catalog_list_search_and_filters` | Liệt kê 5 thể loại, 5 NXB, ≥60 sách; tìm theo từ khóa/ISBN; lọc & sắp xếp tăng giá | `PASS` |
| `TC-05` | `tests/test_02_catalog.py::test_admin_create_book_and_adjust_inventory` | Admin tạo sách (`201`), tăng tồn kho theo `delta` và đặt tồn kho tuyệt đối | `PASS` |
| `TC-06` | `tests/test_03_order_cod_lifecycle.py::test_cart_shipping_and_cod_full_delivery_lifecycle` | Thêm giỏ → tính ship TP.HCM (`18.000 ₫`) → đặt COD (`CONFIRMED`, xóa giỏ, trừ kho, vận đơn `READY_TO_SHIP`) → Admin cập nhật chặng `PICKED_UP` → `IN_TRANSIT` → `OUT_FOR_DELIVERY` → `DELIVERED` → tự động chốt đơn `DELIVERED` & thanh toán `PAID` | `PASS` |
| `TC-07` | `tests/test_04_vnpay_flow.py::test_vnpay_invalid_signature_rejected` | Return URL sai chữ ký (`400 INVALID_SIGNATURE`), IPN sai chữ ký (`RspCode="97"`), đơn giữ nguyên `PENDING_PAYMENT` | `PASS` |
| `TC-08` | `tests/test_04_vnpay_flow.py::test_vnpay_ipn_success_creates_shipment_and_is_idempotent` | IPN hợp lệ (`00`) → `CONFIRMED` + `PAID` + tự tạo vận đơn; IPN lặp lại → `RspCode="02"` idempotent | `PASS` |
| `TC-09` | `tests/test_04_vnpay_flow.py::test_vnpay_return_url_success_confirms_order` | Return URL hợp lệ (`00`) xác nhận đơn `CONFIRMED` và tự động tạo vận đơn | `PASS` |
| `TC-10` | `tests/test_04_vnpay_flow.py::test_vnpay_failed_callback_cancels_order_and_releases_stock` | Callback thất bại (`vnp_ResponseCode="24"`) → đơn `CANCELLED`, payment `FAILED`, tồn kho tự động cộng trả về số cũ | `PASS` |
| `TC-11` | `tests/test_05_cancel_idor.py::test_customer_cancel_cod_confirmed_releases_stock` | Customer hủy đơn COD `CONFIRMED` → `CANCELLED`, hoàn tồn kho, hủy vận đơn & giao dịch thanh toán | `PASS` |
| `TC-12` | `tests/test_05_cancel_idor.py::test_customer_cannot_cancel_paid_vnpay_and_idor_blocked` | Tự hủy đơn VNPay đã `PAID` bị chặn `409 CANNOT_CANCEL_PAID_VNPAY`; Customer B xem/hủy đơn hoặc tra cứu payment/shipment của Customer A bị chặn `403` | `PASS` |
| `TC-13` | `tests/test_06_idempotency_concurrency.py::test_order_idempotency_replay_and_conflict` | Gửi lặp cùng `Idempotency-Key` + cùng payload trả `200` không trừ kho kép; đổi payload cùng key trả `409 IDEMPOTENCY_CONFLICT` | `PASS` |
| `TC-14` | `tests/test_06_idempotency_concurrency.py::test_concurrent_last_stock_checkout_prevents_oversell` | Bắn đồng thời 6 request mua sách còn `stock_quantity=1` qua `Barrier` → đúng `1` đơn thành công (`201`), `5` request nhận `409`, tồn kho cuối `0` | `PASS` |

---

### 2.1. Chạy lại sau khi siết cấu hình bảo mật (30/11/2026)

- **Môi trường**: `Windows 11` · Docker Engine `29.9.2` · `Python 3.13.15` · `pytest-8.3.4` · stack riêng với volume mới, `10/10` container `healthy`.
- **Có khóa VNPay giả dành riêng cho test**: `14 passed`.
- **Chưa cấu hình VNPay**: `9 passed, 5 skipped` (5 test cần ký callback VNPay).
- Chưa kiểm thử với cổng VNPay Sandbox thật và `ngrok`.

---

## 3. Kiểm tra tĩnh & Chất lượng mã nguồn

- Toàn bộ **74 tệp `.py`** thuộc `services/` (`66` tệp) và `tests/` (`8` tệp) đã vượt qua kiểm tra `py_compile`, `tokenize` và `ast`: **0 lỗi cú pháp, 0 comment, 0 docstring**.
- Toàn bộ tệp `.html`, `.css`, `.js`, `.svg` trong `frontend/` và cấu hình `infra/`, `docker-compose.yml`, `.env.example` sạch comment.
