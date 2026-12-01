# P6-04 — Đối chiếu biến động kho legacy với đơn hàng legacy (chỉ đọc)

Nguồn là 5 CSV có checksum từ bản sao legacy, gồm bản xuất Shipping. Công cụ ở `infra/db/reconcile_reservations.py` đối chiếu 23 biến động RESERVE/RELEASE trên 18 mã tham chiếu. Bản tổng hợp bỏ mã đơn, khóa phiếu và chi tiết từng dòng. Bản chi tiết và CSV được giữ cục bộ cùng bằng chứng P6-04.

| Trạng thái | Số mã | Kết luận từ dữ liệu |
|---|---:|---|
| CONFIRMED | 9 | Đủ bằng chứng để tái tạo `HELD`. Vận đơn vẫn chờ bàn giao. |
| PENDING_PAYMENT | 2 | Đủ bằng chứng giữ kho để tái tạo `HELD`. Xử lý thanh toán theo kết quả đối soát. |
| CANCELLED | 3 | Đủ bằng chứng để tái tạo `RELEASED`. |
| DELIVERED | 2 | Đủ bằng chứng Shipping để đề xuất `CONSUMED` và thời điểm giao. |
| Không có đơn tương ứng | 2 | Danh sách thủ công REPRO-11. Không tạo phiếu hoặc tự cộng tồn. |

Không phát hiện biến động trùng, đơn chưa hủy thiếu RESERVE hoặc chênh lệch tồn so với sổ kho. Khóa phiếu của đơn baseline dùng `uuid5(LEGACY_RESERVATION_NS, order_code)`. Kết quả là đề xuất đối soát, mọi dữ liệu vẫn giữ nguyên. `order_db` trên bản sao dừng an toàn ở `0002_expand`. **AC-MIG-01 NOT PASSED**.
