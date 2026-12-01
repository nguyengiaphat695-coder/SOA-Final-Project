# P6-03 — Bảng đối chiếu ISBN và danh sách đối chiếu kho của dữ liệu legacy

Nguồn: bản sao legacy `bs3p-p600-legacy-copy` (chỉ đọc, ngày 01/12/2026). **Chưa áp dụng thay đổi nào.** Theo quyết định ngày
01/12/2026 và ERD 10.3: không tự tạo ISBN rồi gán cho sách có thật; mọi thay thế ISBN cần người duyệt đối chiếu bìa/ấn bản thật.
Cột *Ứng viên* chỉ liệt kê ISBN có bản ghi Open Library (`https://openlibrary.org/isbn/<isbn>`) cùng tên và tác giả; ấn bản
(NXB, năm in) có thể khác bản ghi legacy, nên trạng thái luôn là **cần duyệt**. Bản sao legacy vì vậy chưa contract được
(revision `0003_contract` dừng có kiểm soát, dữ liệu giữ nguyên — xem báo cáo P6-03).

| # | Mã sách (8 ký tự đầu) | Tên sách (legacy) | Tác giả | NXB / năm (legacy) | ISBN cũ | Hợp lệ? | Ứng viên có nguồn | Trạng thái | Người duyệt |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `3c5558f6` | Cho Tôi Xin Một Vé Đi Tuổi Thơ | Nguyễn Nhật Ánh | NXB Trẻ / 2022 | `9786041145672` | có | — | Hợp lệ về checksum nhưng **chưa có nguồn** xác nhận là ISBN của ấn bản này | |
| 2 | `c8f33e09` | Mắt Biếc | Nguyễn Nhật Ánh | NXB Trẻ / 2023 | `9786041152380` | có | — | Hợp lệ về checksum nhưng **chưa có nguồn** xác nhận là ISBN của ấn bản này | |
| 3 | `7805c150` | Số Đỏ | Vũ Trọng Phụng | Nhã Nam / 2021 | `9786043409123` | có | — | Hợp lệ về checksum nhưng **chưa có nguồn** xác nhận là ISBN của ấn bản này | |
| 4 | `c57bb032` | Nhà Giả Kim | Paulo Coelho | Nhã Nam / 2024 | `9786043234561` | **không** | 9786046948506 (NXB Văn Học, 2016; https://openlibrary.org/isbn/9786046948506) | Cần duyệt: ấn bản có nguồn khác NXB/năm của bản ghi legacy | |
| 5 | `2292f33c` | Rừng Na Uy | Haruki Murakami | Nhã Nam / 2023 | `9786043187654` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 6 | `be35c687` | Cha Giàu Cha Nghèo | Robert T. Kiyosaki | NXB Trẻ / 2023 | `9786041189012` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 7 | `64ddde19` | Nhà Đầu Tư Thông Minh | Benjamin Graham | NXB Thế Giới / 2022 | `9786047788991` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 8 | `f1bb256b` | Từ Tốt Đến Vĩ Đại | Jim Collins | NXB Trẻ / 2023 | `9786041195512` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 9 | `3b2a09a2` | Đắc Nhân Tâm | Dale Carnegie | NXB Tổng Hợp TP.HCM / 2024 | `9786045890123` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 10 | `20ac3faa` | Tuổi Trẻ Đáng Giá Bao Nhiêu | Rosie Nguyễn | Nhã Nam / 2023 | `9786043334455` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 11 | `fa9039e2` | Atomic Habits - Thay Đổi Tí Hon Hiệu Quả Bất Ngờ | James Clear | NXB Thế Giới / 2024 | `9786047755661` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 12 | `344ed0d2` | Hiểu Về Trái Tim | Minh Niệm | NXB Tổng Hợp TP.HCM / 2023 | `9786045844332` | **không** | 9786045855287 (First News - Trí Việt, Apr 20, 2017; https://openlibrary.org/isbn/9786045855287) | Cần duyệt: ấn bản có nguồn khác NXB/năm của bản ghi legacy | |
| 13 | `2319f315` | Dế Mèn Phiêu Lưu Ký | Tô Hoài | NXB Kim Đồng / 2023 | `9786042211223` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 14 | `37da9665` | Doraemon - Tuyển Tập Tranh Truyện Ngắn Tập 1 | Fujiko F. Fujio | NXB Kim Đồng / 2024 | `9786042288774` | có | — | Hợp lệ về checksum nhưng **chưa có nguồn** xác nhận là ISBN của ấn bản này | |
| 15 | `f5c8d2b5` | Đất Rừng Phương Nam | Đoàn Giỏi | NXB Kim Đồng / 2022 | `9786042255449` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 16 | `af535e98` | Clean Code - Mã Sạch Và Con Đường Trở Thành Lập Trình Viên Giỏi | Robert C. Martin | NXB Thế Giới / 2023 | `9786047711998` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 17 | `39adfb03` | Thiết Kế Hệ Thống Dữ Liệu Lớn (DDIA) | Martin Kleppmann | NXB Thế Giới / 2024 | `9786047722887` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 18 | `95016bd6` | Giải Thuật Và Lập Trình | Lê Minh Hoàng | NXB Tổng Hợp TP.HCM / 2022 | `9786045812345` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 19 | `ad0d7dea` | Tắt Đèn | Ngô Tất Tố | Nhã Nam / 2022 | `9786049000001` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 20 | `9946c534` | Chí Phèo | Nam Cao | Nhã Nam / 2023 | `9786049000002` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 21 | `326d967a` | Tôi Thấy Hoa Vàng Trên Cỏ Xanh | Nguyễn Nhật Ánh | NXB Trẻ / 2023 | `9786049000003` | có | — | Hợp lệ về checksum nhưng **chưa có nguồn** xác nhận là ISBN của ấn bản này | |
| 22 | `546a3e4c` | Cô Gái Đến Từ Hôm Qua | Nguyễn Nhật Ánh | NXB Trẻ / 2023 | `9786049000004` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 23 | `856f68ed` | Hoàng Tử Bé | Antoine de Saint-Exupéry | Nhã Nam / 2024 | `9786049000005` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 24 | `70224e73` | Hai Số Phận | Jeffrey Archer | NXB Thế Giới / 2023 | `9786049000006` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 25 | `86e67acf` | Cây Cam Ngọt Của Tôi | José Mauro de Vasconcelos | Nhã Nam / 2024 | `9786049000007` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 26 | `42076e0f` | Nghĩ Giàu Làm Giàu | Napoleon Hill | NXB Tổng Hợp TP.HCM / 2023 | `9786049000008` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 27 | `d692a7f1` | Chiến Tranh Tiền Tệ | Song Hongbing | NXB Thế Giới / 2022 | `9786049000009` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 28 | `96adfa82` | Khởi Nghiệp Tinh Gọn | Eric Ries | NXB Trẻ / 2023 | `9786049000010` | có | — | Hợp lệ về checksum nhưng **chưa có nguồn** xác nhận là ISBN của ấn bản này | |
| 29 | `f7b9faf8` | Từ 0 Đến 1 | Peter Thiel | NXB Thế Giới / 2023 | `9786049000011` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 30 | `612e29be` | Tư Duy Nhanh Và Chậm | Daniel Kahneman | NXB Thế Giới / 2024 | `9786049000012` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 31 | `c76ecb7c` | Bí Mật Tư Duy Triệu Phú | T. Harv Eker | NXB Tổng Hợp TP.HCM / 2023 | `9786049000013` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 32 | `8746c531` | Người Giàu Có Nhất Thành Babylon | George S. Clason | NXB Tổng Hợp TP.HCM / 2024 | `9786049000014` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 33 | `95a39bcb` | Quốc Gia Khởi Nghiệp | Dan Senor | NXB Thế Giới / 2023 | `9786049000015` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 34 | `f53fce00` | Chiến Lược Đại Dương Xanh | W. Chan Kim | NXB Trẻ / 2022 | `9786049000016` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 35 | `5f5ab88f` | Đời Thay Đổi Khi Chúng Ta Thay Đổi | Andrew Matthews | NXB Trẻ / 2023 | `9786049000017` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 36 | `55537a79` | Quẳng Gánh Lo Đi Và Vui Sống | Dale Carnegie | NXB Tổng Hợp TP.HCM / 2024 | `9786049000018` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 37 | `92bad750` | 7 Thói Quen Hiệu Quả | Stephen R. Covey | NXB Tổng Hợp TP.HCM / 2023 | `9786049000019` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 38 | `54069df3` | Nghệ Thuật Tập Trung | Damon Zahariades | NXB Thế Giới / 2024 | `9786049000020` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 39 | `215626de` | Dám Bị Ghét | Kishimi Ichiro | Nhã Nam / 2023 | `9786049000021` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 40 | `c900edda` | Trên Đường Băng | Tony Buổi Sáng | NXB Trẻ / 2023 | `9786049000022` | **không** | 9786041076945 (NXB Trẻ, 2015; https://openlibrary.org/isbn/9786041076945) | Cần duyệt: cùng NXB, khác năm in | |
| 41 | `a7b7bec5` | Cà Phê Cùng Tony | Tony Buổi Sáng | NXB Trẻ / 2023 | `9786049000023` | **không** | 9786041097933 (NXB Trẻ, 2018; https://openlibrary.org/isbn/9786041097933) | Cần duyệt: cùng NXB, khác năm in | |
| 42 | `f8cbac19` | Hiểu Mình Để Sống An Nhiên | Thích Nhất Hạnh | Nhã Nam / 2024 | `9786049000024` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 43 | `e64798bc` | Kính Vạn Hoa Tập 1 | Nguyễn Nhật Ánh | NXB Kim Đồng / 2023 | `9786049000025` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 44 | `e7138900` | Không Gia Đình | Hector Malot | NXB Kim Đồng / 2023 | `9786049000026` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 45 | `2a7873cf` | Những Tấm Lòng Cao Cả | Edmondo De Amicis | NXB Kim Đồng / 2022 | `9786049000027` | có | — | Hợp lệ về checksum nhưng **chưa có nguồn** xác nhận là ISBN của ấn bản này | |
| 46 | `b0bb852c` | Thần Đồng Đất Việt Tập 1 | Lê Linh | NXB Trẻ / 2023 | `9786049000028` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 47 | `0c8f61fe` | Conan Thám Tử Lừng Danh Tập 1 | Gosho Aoyama | NXB Kim Đồng / 2024 | `9786049000029` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 48 | `3913c714` | Alice Ở Xứ Sở Diệu Kỳ | Lewis Carroll | Nhã Nam / 2023 | `9786049000030` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 49 | `2c571c84` | Totto-Chan Bên Cửa Sổ | Tetsuko Kuroyanagi | Nhã Nam / 2024 | `9786049000031` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 50 | `61a85ac3` | Chú Bé Mang Pyjama Sọc | John Boyne | Nhã Nam / 2023 | `9786049000032` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 51 | `de76b065` | Bách Khoa Thư Vũ Trụ Cho Trẻ Em | DK Publishing | NXB Kim Đồng / 2024 | `9786049000033` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 52 | `c9bc186f` | Lập Trình Viên Thực Dụng (Pragmatic Programmer) | Andrew Hunt | NXB Thế Giới / 2023 | `9786049000034` | có | — | Hợp lệ về checksum nhưng **chưa có nguồn** xác nhận là ISBN của ấn bản này | |
| 53 | `2115c4fe` | Kiến Trúc Sạch (Clean Architecture) | Robert C. Martin | NXB Thế Giới / 2024 | `9786049000035` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 54 | `c708ea96` | Mẫu Thiết Kế Hướng Đối Tượng (Design Patterns) | Erich Gamma | NXB Thế Giới / 2022 | `9786049000036` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 55 | `777a1df5` | Tái Cấu Trúc Mã Nguồn (Refactoring) | Martin Fowler | NXB Thế Giới / 2023 | `9786049000037` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 56 | `da8a96f9` | Nhập Môn Thuật Toán (Grokking Algorithms) | Aditya Bhargava | NXB Trẻ / 2024 | `9786049000038` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 57 | `76dee8d3` | Tự Học Docker Và Kubernetes Thực Chiến | Phạm Minh Tuấn | NXB Tổng Hợp TP.HCM / 2024 | `9786049000039` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 58 | `c67b0a30` | FastAPI Hiện Đại Với Python | Lê Hoàng Nam | NXB Tổng Hợp TP.HCM / 2025 | `9786049000040` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 59 | `2b556fd7` | Tối Ưu Hóa PostgreSQL Và Cơ Sở Dữ Liệu | Nguyễn Đức Thắng | NXB Tổng Hợp TP.HCM / 2024 | `9786049000041` | có | — | Hợp lệ về checksum nhưng **chưa có nguồn** xác nhận là ISBN của ấn bản này | |
| 60 | `338a899f` | Kỹ Nghệ Kiến Trúc Microservices | Sam Newman | NXB Thế Giới / 2024 | `9786049000042` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 61 | `20c5e234` | Kien Truc Microservices 67F03A | TS. Pham Huynh | NXB Kim Đồng / 2026 | `9786049716635` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 62 | `6be47bb5` | Sach Kiem Thu E2E A610B59A | Tac Gia Kiem Thu | NXB Kim Đồng / 2025 | `9786046253722` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 63 | `ac7f0783` | Sach Kiem Thu E2E 0FBF40E4 | Tac Gia Kiem Thu | NXB Kim Đồng / 2025 | `9786042025359` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 64 | `07eee6b5` | Sach Kiem Thu E2E A86DEC8C | Tac Gia Kiem Thu | NXB Kim Đồng / 2025 | `9786047966257` | có | — | Hợp lệ về checksum nhưng **chưa có nguồn** xác nhận là ISBN của ấn bản này | |
| 65 | `0f1041a8` | Sach Kiem Thu E2E 49360EE7 | Tac Gia Kiem Thu | NXB Kim Đồng / 2025 | `9786049260345` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 66 | `8756c981` | Kien Truc Microservices 938EAF | TS. Pham Huynh | NXB Kim Đồng / 2026 | `9786042448006` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 67 | `86543f59` | Sach Kiem Thu E2E F2B2CCA8 | Tac Gia Kiem Thu | NXB Kim Đồng / 2025 | `9786042628011` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 68 | `9150b70f` | Sach Kiem Thu E2E 10ACEEB5 | Tac Gia Kiem Thu | NXB Kim Đồng / 2025 | `9786045363021` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 69 | `fd4155ff` | Sach Kiem Thu E2E B4E1B07E | Tac Gia Kiem Thu | NXB Kim Đồng / 2025 | `9786044338460` | có | — | Hợp lệ về checksum nhưng **chưa có nguồn** xác nhận là ISBN của ấn bản này | |
| 70 | `29b24bf3` | Sach Kiem Thu E2E 70F39C03 | Tac Gia Kiem Thu | NXB Kim Đồng / 2025 | `9786040703544` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 71 | `0db033be` | Sach Kiem Thu E2E 9A6C617B | Tac Gia Kiem Thu | NXB Kim Đồng / 2025 | `9786045358992` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 72 | `85f260d7` | Sach Kiem Thu E2E E18BF78A | Tac Gia Kiem Thu | NXB Kim Đồng / 2025 | `9786048389135` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 73 | `23a000fb` | Sach Kiem Thu E2E 07F3CEFE | Tac Gia Kiem Thu | NXB Kim Đồng / 2025 | `9786042746507` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 74 | `8e5170f1` | Sach Kiem Thu E2E 3F6E5A91 | Tac Gia Kiem Thu | NXB Kim Đồng / 2025 | `9786046820526` | **không** | — | Chưa có nguồn — giữ nguyên | |
| 75 | `340dbffe` | Sach Kiem Thu E2E 4CB72034 | Tac Gia Kiem Thu | NXB Kim Đồng / 2025 | `9786040733710` | **không** | — | Chưa có nguồn — giữ nguyên | |

Tổng: 75 sách; **64** ISBN sai checksum (khớp con số 64 của audit P6-00). Các sách tên `Sach Kiem Thu…` /
`Kien Truc Microservices…` là dữ liệu do test baseline tạo, không phải sách thật — đề xuất ngừng kinh doanh, không gán ISBN.

## Danh sách đối chiếu sổ kho legacy (ERD 10.4 — không tự xử lý)

| Loại cũ | Tham chiếu / ghi chú tự do | Số dòng | Tổng thay đổi | Xử lý đề xuất |
|---|---|---|---|---|
| ADMIN_ADJUST | INIT_BOOK | 15 | 103 | Không tự gán mã lý do (quyết định 01/12/2026); Admin kiểm kê thực tế rồi ghi điều chỉnh có lý do + ghi chú |
| ADMIN_ADJUST | KIEM_KE | 2 | -16 | Không tự gán mã lý do (quyết định 01/12/2026); Admin kiểm kê thực tế rồi ghi điều chỉnh có lý do + ghi chú |
| ADMIN_ADJUST | NHAP_KHO_BO_SUNG | 2 | 10 | Không tự gán mã lý do (quyết định 01/12/2026); Admin kiểm kê thực tế rồi ghi điều chỉnh có lý do + ghi chú |
| RELEASE | mã đơn BK3P-261130-80268C | 1 | 2 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RELEASE | mã đơn BK3P-261130-9BC5E5 | 1 | 2 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RELEASE | mã đơn BK3P-261130-A8752A | 1 | 2 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RELEASE | mã đơn BK3P-261130-D402B2 | 1 | 2 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RELEASE | mã đơn BK3P-261130-D864D8 | 1 | 2 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RESERVE | mã đơn BK3P-261130-06154C | 1 | -2 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RESERVE | mã đơn BK3P-261130-319554 | 1 | -2 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RESERVE | mã đơn BK3P-261130-446E69 | 1 | -1 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RESERVE | mã đơn BK3P-261130-6F3273 | 1 | -1 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RESERVE | mã đơn BK3P-261130-80268C | 1 | -2 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RESERVE | mã đơn BK3P-261130-9BC5E5 | 1 | -2 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RESERVE | mã đơn BK3P-261130-A8752A | 1 | -2 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RESERVE | mã đơn BK3P-261130-B400FD | 1 | -1 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RESERVE | mã đơn BK3P-261130-BAB480 | 1 | -1 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RESERVE | mã đơn BK3P-261130-BD3CD8 | 1 | -2 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RESERVE | mã đơn BK3P-261130-C3F9B2 | 1 | -2 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RESERVE | mã đơn BK3P-261130-C4D540 | 1 | -2 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RESERVE | mã đơn BK3P-261130-CA0750 | 1 | -1 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RESERVE | mã đơn BK3P-261130-D402B2 | 1 | -2 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RESERVE | mã đơn BK3P-261130-D76176 | 1 | -1 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RESERVE | mã đơn BK3P-261130-D864D8 | 1 | -2 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RESERVE | mã đơn BK3P-261130-DDFEB2 | 1 | -1 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |
| RESERVE | mã đơn BK3P-261130-E20922 | 1 | -2 | Cần `order_id` và trạng thái đơn từ bản xuất order_db (P6-04) để tái tạo phiếu giữ kho; không tự cộng/trừ kho |

Hai biến động giữ kho mồ côi (REPRO-11, P6-00) nằm trong nhóm RESERVE ở trên: bảo tồn, không tự cộng lại tồn.
