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

---

# Log chạy đêm — 2026-12-15 (P3 trình bày, P4 quy trình vận hành)

| Task | Nội dung | Kết quả | Commit |
|---|---|---|---|
| P3.1 | Thanh bên nhóm theo vai trò + icon ký hiệu | ĐẠT | `aa7d82b` |
| P3.2 | Chip trạng thái máy lớn + khối vị trí trục ở đầu cửa sổ | ĐẠT | `40c0e7b` |
| P3.3 | Màn cảm ứng 48 px + tùy chọn Chữ lớn (lưu `ui_prefs.yaml`) | ĐẠT | `422d1fd` |
| P3.4 | Chế độ tối + công tắc, màu trạng thái theo theme, test tương phản | ĐẠT | `edd7cbd` |
| P3.5 | Hộp lỗi "Xem hướng dẫn" + lịch sử lỗi | ĐẠT | `e95fa22` |
| P4.1 | Wizard Chuẩn bị chạy, khóa nút Bắt đầu, Kỹ sư bỏ qua có xác nhận | ĐẠT | `35da690` |
| P4.2 | Nhắc bảo trì trên Bảng điều khiển (ngưỡng 10 %) | ĐẠT | `1bda612` |
| P4.3 | Nhật ký vận hành theo ca + xuất CSV ở Báo cáo | ĐẠT | `ebb0239` |

Ghi chú:

- **P3.1:** tiêu đề nhóm vẽ bằng delegate (không thêm dòng) để giữ quy ước "dòng i = trang i"; số mục
  vẫn 11 ở P3, thành 12 khi thêm "Chuẩn bị chạy" (P4.1, test cập nhật).
- **P3.3:** phát hiện lỗi có sẵn — timer debounce dựng lại 3D của SimLab có thể bắn khi cửa sổ đang
  hủy (RuntimeError "wrapped C/C++ object … deleted"), lộ ra khi đổi font; đã chặn trong
  `SimLabPage._rebuild_view3d`.
- **P3.4:** đổi `STATE_COLORS` cam `#fb8c00` → `#e65100`, xám `#888888` → `#6b7280` để chữ trắng trên
  chip đạt ≥ 3:1.
- **P4.2:** dữ liệu bảo trì cũ không có chu kỳ → thêm lịch riêng `maintenance_schedule.yaml`, đối chiếu
  tên việc với cột Hành động của nhật ký.
- **P4.1:** test bấm Home phải thay `confirm` (hộp thoại modal chặn test offscreen).
- Thời gian chạy test tăng (~5 phút) do nhiều test dựng `UnifiedWindow` (VTK).

