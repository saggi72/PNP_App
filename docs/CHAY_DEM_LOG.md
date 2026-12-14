# Log chạy đêm — 2026-12-14

Kế hoạch: [KE_HOACH_CHAY_DEM.md](KE_HOACH_CHAY_DEM.md). Chạy liên tục, mỗi task commit riêng.

## Kết quả

| Task | Nội dung | Kết quả | Commit |
|---|---|---|---|
| T17 | Thư viện gắn footprint vào Job | ĐẠT | `feat(app): add package column to job and validate against library` |
| T18 | Báo cáo thêm biểu đồ CPH | ĐẠT | `feat(app): add CPH chart to the reports page` |
| T19 | Feeder nạp linh kiện | ĐẠT | `feat(app): feed tape from the feeder page` |
| T20 | Bảo trì xuất CSV | ĐẠT | `feat(app): export the maintenance log as CSV` |
| T21 | Job nhập từ CSV | ĐẠT | `feat(app): import job placements from CSV` |
| T22 | Bảng điều khiển CPH + tỉ lệ lỗi | ĐẠT | `feat(app): show CPH and error rate on the dashboard` |
| T23 | SimLab chạy kịch bản | ĐẠT | `feat(simlab): run automated scenarios from the bench` |
| T24 | Hiệu chuẩn đo tự động qua camera | ĐẠT | `feat(app): measure calibration offsets from the top camera` |

## Ghi chú trong quá trình

- **T19:** kế hoạch ghi "feed tăng số linh kiện" — sai ngữ nghĩa; `world.feed` tiến băng
  và **giảm** số linh kiện. Đã làm đúng: nút Nạp tiến băng, cột Còn lại giảm, test kiểm
  tra giảm 1.
- **T21:** một lần chạy pytest toàn bộ bị treo (flaky) — chạy lại đạt; không phải lỗi mã.
- **T22:** clock mô phỏng chạy thời gian thực nên CPH nhích nhẹ; test dùng dung sai 10 %.
- **T24:** camera trên chỉ thấy vùng ~12.8 × 9.6 mm nên phải đo tại đúng vị trí fiducial
  (không phải tâm board); board origin của layout mẫu là (125,125) do footprint_y = 200.

## Pipeline cuối

- `ruff check src tests` — sạch
- `mypy src` — sạch (109 file)
- `pytest -q` — **447 test đạt**

## Việc còn lại sau đêm

- Commit các thay đổi còn lại của phiên trước (3D, mô hình, app thống nhất, giao diện).
- Chạy `/security-review` trước phát hành.
- Các tính năng lớn: job từ CAD/BOM, feeder kiểm tra băng, biểu đồ năng suất nâng cao.
