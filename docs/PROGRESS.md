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
| 06 | Triển khai theo giai đoạn P6-00 … P6-10 | P6-00: **đang thực hiện** | — |

## 2. Baseline thiết kế đã đóng băng

6 microservice · 6 logical database · 34 bảng nghiệp vụ mục tiêu · 31 Use Case · 202 Business Rules · 61 FR · 18 NFR · 104 Acceptance Criteria · 105 endpoint · 19 luồng giao tiếp.

Phạm vi sản phẩm đóng băng: không bổ sung chức năng kinh doanh hoặc microservice mới. Thay đổi thiết kế phát sinh khi triển khai phải sửa tài liệu thiết kế trước và được duyệt (N-04).

## 3. Chưa kiểm chứng (NOT VERIFIED)

VNPay Sandbox (V-01 … V-10, chữ ký QueryDR O-06, tính duy nhất `vnp_TransactionNo`), Gmail SMTP (G-01 … G-03), ngrok, DDL mục tiêu trên PostgreSQL 16, diễn tập migration. Giảng viên **chưa** xác nhận phạm vi. Công nghệ seminar (O-05): UNKNOWN.

## 4. Phase 06

| Giai đoạn | Trạng thái | Ghi chú |
|---|---|---|
| P6-00 An toàn database và migration | Đang thực hiện | — |
| P6-01 … P6-10 | Chưa bắt đầu | Chỉ bắt đầu sau khi P6-00 được nghiệm thu |
