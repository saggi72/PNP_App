# Kế hoạch chạy đêm — 23:00 hôm nay đến 06:00 sáng mai

Mục tiêu: hoàn thành các tính năng còn lại của app thống nhất trong một đêm, mỗi task
nhỏ, kiểm chứng được, commit riêng. Không push. Dừng đúng 06:00.

## 1. Khung giờ

| Mốc | Việc |
|---|---|
| 23:00 | Khởi động: chạy pipeline sạch (ruff + mypy + pytest) làm mốc nền |
| 23:10 – 05:30 | Chạy lần lượt T17 → T24, mỗi task tối đa 45 phút |
| 05:30 – 06:00 | Tổng hợp: chạy pipeline cuối, cập nhật `docs/BAN_GIAO.md`, báo cáo |

Mỗi task tối đa 45 phút. Quá giờ → dừng task, ghi log, chuyển task kế tiếp.

## 2. Quy trình mỗi task (bắt buộc theo thứ tự)

1. Đọc file liên quan, xác nhận API hiện có.
2. Viết code + test.
3. Chạy `ruff check src tests` → `mypy src` → `pytest -q` (toàn bộ, không chỉ test mới).
4. Cả 3 bước đạt → commit riêng theo Conventional Commits:
   `feat(app): <mô tả>` hoặc `feat(simlab): ...`.
5. Không đạt → sửa tối đa 3 lần; vẫn không đạt → `git restore` file của task, ghi log
   "Txx thất bại", chuyển task kế tiếp.

## 3. Danh sách task

### T17 — Thư viện gắn footprint vào Job (23:10 – 23:55)

- **Làm gì:** `JobPage` thêm cột "Package"; khi thêm dòng, chọn package từ `LibraryPage`
  (đọc `library.yaml`); kiểm tra package tồn tại trước khi chạy job.
- **File:** `src/pnp_app/ui/job_page.py`, `src/pnp_app/ui/library_page.py`,
  `tests/app/test_pages.py`.
- **Kiểm chứng:** test thêm dòng có package, package lạ bị chặn khi chạy job.

### T18 — Báo cáo thêm biểu đồ năng suất (23:55 – 00:40)

- **Làm gì:** `ReportsPage` thêm biểu đồ CPH (linh kiện/giờ) bằng pyqtgraph, cập nhật khi
  `refresh()`; giữ bảng + CSV hiện có.
- **File:** `src/pnp_app/ui/reports_page.py`, `tests/app/test_pages.py`.
- **Kiểm chứng:** test refresh với world có placements → biểu đồ có dữ liệu.

### T19 — Feeder nạp linh kiện (00:40 – 01:25)

- **Làm gì:** `FeederPage` thêm nút "Nạp" mỗi dòng → gọi `world.feed(feeder_id)`; hiển thị
  số linh kiện còn lại; nút "Làm mới" cập nhật.
- **File:** `src/pnp_app/ui/feeder_page.py`, `tests/app/test_pages.py`.
- **Kiểm chứng:** test feed tăng số linh kiện trong `world.feeders`.

### T20 — Bảo trì xuất CSV (01:25 – 02:10)

- **Làm gì:** `MaintenancePage` thêm nút "Xuất CSV" ghi nhật ký bảo trì vào
  `%APPDATA%\MSPnPStudio\reports\maintenance_<stamp>.csv`.
- **File:** `src/pnp_app/ui/maintenance_page.py`, `tests/app/test_pages.py`.
- **Kiểm chứng:** test xuất file, đọc lại đúng nội dung.

### T21 — Job nhập từ CSV (02:10 – 02:55)

- **Làm gì:** `JobPage` thêm nút "Nhập CSV" — cột `part_code,feeder_id,target_x,target_y,rotation`;
  báo lỗi dòng sai; nạp vào bảng.
- **File:** `src/pnp_app/ui/job_page.py`, `tests/app/test_pages.py`.
- **Kiểm chứng:** test nhập file mẫu 3 dòng, dòng sai bị bỏ qua kèm thông báo.

### T22 — Bảng điều khiển thêm CPH và tỉ lệ lỗi (02:55 – 03:40)

- **Làm gì:** `DashboardPage` thêm 2 ô: CPH (placements / giờ mô phỏng) và tỉ lệ lỗi
  (sự kiện error / tổng sự kiện); cập nhật mỗi 500 ms.
- **File:** `src/pnp_app/ui/dashboard_page.py`, `tests/app/test_pages.py`.
- **Kiểm chứng:** test với world có placements + lỗi → số đúng.

### T23 — SimLab thêm nút chạy kịch bản (03:40 – 04:25)

- **Làm gì:** `SimLabPage` thêm nút "Chạy kịch bản" chọn file YAML trong `scenarios/`,
  chạy qua `scenario` runner hiện có, log kết quả vào Trace.
- **File:** `src/pnp_simlab/ui/simlab_page.py`, `tests/sim/test_ui_simlab_page.py` (mới).
- **Kiểm chứng:** test chạy kịch bản `smoke.yaml` ở chế độ headless.

### T24 — Hiệu chuẩn: đo bù lệch qua camera (04:25 – 05:30)

- **Làm gì:** `CalibrationPage` thêm nút "Đo tự động": render ảnh camera dưới qua
  `CameraRenderer3D`, phát hiện fiducial đơn giản (ngưỡng màu), tính bù lệch X/Y, điền vào ô.
- **File:** `src/pnp_app/ui/calibration_page.py`, `tests/app/test_pages.py`.
- **Kiểm chứng:** test với layout mẫu → bù lệch trong khoảng hợp lý (±2 mm).
- **Ghi chú:** task rủi ro nhất; nếu quá 45 phút → dừng, ghi log, giữ bản thủ công.

## 4. Điều kiện dừng

- **06:00** — dừng mọi task, chạy pipeline cuối, viết báo cáo.
- **3 lần sửa liên tiếp thất bại** trên cùng task → bỏ task, ghi log.
- **Pipeline đỏ toàn cục** (test cũ hỏng do task) → `git restore` task đó ngay.
- **Không commit** khi ruff/mypy/pytest chưa sạch.

## 5. An toàn

- Không `git push`, không sửa git config, không bỏ qua hook.
- Commit từng task, message theo Conventional Commits, không gộp.
- Không xóa file ngoài phạm vi task; không đụng `.venv`, `assets/models/` (trừ task có nêu).
- Log mỗi task vào `docs/CHAY_DEM_LOG.md`: task, thời gian, kết quả, commit hash.

## 6. Kiểm chứng cuối đêm

```powershell
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m mypy src
.venv\Scripts\python.exe -m pytest -q
git log --oneline -10
```

Kỳ vọng: pipeline sạch, 8 commit mới (T17–T24), `docs/BAN_GIAO.md` cập nhật trạng thái.

## 7. Báo cáo sáng 06:00

1. Bảng task: ĐẠT / THẤT BẠI / BỎ QUA, thời gian, commit hash.
2. Pipeline cuối: số test, ruff, mypy.
3. Việc còn lại sau đêm.
4. Log chi tiết: `docs/CHAY_DEM_LOG.md`.
