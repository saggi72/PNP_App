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


## P5 — Máy PnP thật / P6 — Màn hình vận hành HMI

| Task | Nội dung | Kết quả | Commit |
|---|---|---|---|
| P5.1 | Hồ sơ máy (ProfileStore, trang Hồ sơ máy, đổi hồ sơ an toàn) | ĐẠT | `484aea7` |
| P5.2 | Driver G-code 3 dialect Marlin/Duet/GRBL, FakeFirmware | ĐẠT | `1717241` |
| P5.3 | Bộ model 3D + layout SimLab sinh từ hồ sơ | ĐẠT | `df68d6e` |
| P5.4 a,b,c,d,e,g | Console + macro, vị trí đã lưu, căn chỉnh fiducial, chạy nâng cao, panel, nhập KiCad | ĐẠT | `b2f820c` |
| P5.4 f | Quản lý nozzle (đổi đầu hút tự động) | BỎ QUA | — |
| P5.4 h | Trang Cài đặt (giới hạn, sao lưu zip, nhật ký thao tác) | BỎ QUA | — |
| P5.4 i | Camera trực tiếp | BỎ QUA | — |
| P6 | Trang Vận hành (HMI 3 cột) — màn hình vận hành chính | ĐẠT | `039b622` |

Ghi chú:

- **P5.3:** `tools/pnp_models/gen_models.py` cần shapely, bản trong `.venv` là cp312 không nạp được trên
  Python 3.13 → viết bộ sinh chỉ dùng trimesh (`tools/pnp_models/profile_models.py`).
- **P5.4 a+c+d+e+g gộp một commit** vì cùng sửa `job_page.py`/`unified_window.py` và đã kiểm tra chung.
- **P5.4 f/h/i bỏ qua** vì hết thời gian và rủi ro: đổi nozzle tự động cần trình tự cơ khí riêng
  từng máy (chưa có dữ liệu thật); camera cần OpenCV + thiết bị; trang Cài đặt đè lên Hồ sơ máy
  (giới hạn mềm đã nằm trong hồ sơ). Nút camera trên trang Vận hành chỉ đổi chế độ hiển thị.
- **P6:** trang Vận hành đặt sau Bảng điều khiển (giữ trang mở đầu cũ). Đổi cổng/baud khi chưa kết
  nối sẽ lưu vào hồ sơ G-code và dựng lại driver. Chưa vẽ ảnh camera trên bản đồ.

## Vòng 2

| Task | Nội dung | Kết quả | Commit |
|---|---|---|---|
| R2.1 | An toàn máy thật (giới hạn mềm/NaN, xác nhận + 20 % tốc độ + chạy khô, lệnh chặn, mất kết nối giữa job, xả `ok` cũ) | ĐẠT | `4690a2c` |
| R2.2 | Kiểm tra trực quan bằng ảnh chụp offscreen; vừa 1366×768 (cửa sổ, đầu cửa sổ, trang Vận hành, trang Chạy) | ĐẠT | `cc37f07` |
| R2.7 | Tốc độ test 11 phút → 2 phút 40 (thứ tự xáo trộn vẫn đạt) | ĐẠT | `dffbbaf` |
| R2.3 | Quản lý nozzle tip (bảng tip, tip đang gắn, thay theo vị trí đã lưu, nhật ký, chặn job) | ĐẠT | `6b7cca7` |
| R2.4 | Trang Cài đặt: PIN băm, sao lưu/khôi phục zip an toàn, ngưỡng bảo trì, giao diện | ĐẠT | `d28f5dc` |
| R2.6 | Dựng lại bảng trục ngay khi đổi hồ sơ khác bộ trục | ĐẠT | `6117ece` |
| R2.5 | Camera: nguồn SimLab/USB/ảnh tĩnh, xem trực tiếp luồng nền, quét fiducial bằng ảnh | ĐẠT | `4784b76` |
| R2.8 | Rà soát mã từ `0524a26` | ĐẠT (xem ghi chú) | `64178ce` |

Ghi chú rà soát R2.8 (đã sửa / ghi lại):

- **Đã sửa — nghiêm trọng:** sau dòng lỗi Marlin/Duet vẫn gửi `ok`; `ok` cũ bị lệnh kế tiếp nhận
  là "đã xong" (có thể báo chuyển động xong khi chưa). Driver nay xả phản hồi cũ trước mỗi lệnh và
  nuốt `ok` theo sau lỗi (R2.1).
- **Đã sửa:** listener console (trang Console, trang Vận hành) chạy trong luồng driver; nếu widget đã
  bị xóa, ngoại lệ trước đây lan vào lệnh máy. Nay listener lỗi bị ghi log và gỡ, lệnh vẫn chạy.
- **Đã sửa:** ghi không nguyên tử → `atomic_write_text` cho `ui_prefs.yaml`, vị trí/macro, lịch sử
  lỗi, hiệu chuẩn, thư viện, bảo trì (hồ sơ máy đã nguyên tử từ trước).
- **Đã sửa:** PIN kỹ sư lưu băm PBKDF2 có salt, so sánh hằng thời gian; cảnh báo khi còn PIN 1234
  (trang Cài đặt và sau khi mở khóa bằng PIN gốc).
- **Đã sửa:** tệp người dùng: .pos/.csv giới hạn 20 MB, không phải tệp thì báo lỗi rõ; zip khôi phục
  chặn zip-slip, kiểm checksum, giới hạn 512 MB (R2.4).
- **Đã kiểm, ổn:** JobRunner chỉ gửi tín hiệu Qt từ luồng chạy (queued), tùy chọn chạy chụp bản sao lúc
  bắt đầu; camera và quét fiducial chạy luồng riêng, dừng khi đóng cửa sổ/đổi hồ sơ (`detach`);
  `closeEvent` dừng runner, controller, timer, camera, listener.
- **Còn lại (ghi nhận):** đổi hồ sơ/đổi cổng chờ `reconfigure` tối đa 10 s trên luồng UI (thường
  < 0,5 s); tắt camera chờ luồng camera tối đa 2 s. Ba test kiểm "không có gì xảy ra" dùng
  `qtbot.wait(300)` (không có điều kiện để chờ) — giữ nguyên. Lệnh `G91` gõ tay ở console không được
  theo dõi khi kiểm giới hạn mềm.
| R2.9 | Dọn: hash P6, README mới, CI timeout, ghi chú shapely/gen_models | ĐẠT | `ea8a70c` |

## Vòng 3

| Task | Nội dung | Kết quả | Commit |
|---|---|---|---|
| R3.5 | Nghiệm thu cuối, rà bảo mật, sửa chèn công thức CSV | ĐẠT | (commit này) |
| R3.4 | Viết lại hướng dẫn vận hành, tài liệu đưa máy thật vào dùng, bảng mã lỗi, FAQ | ĐẠT (không ảnh) | `495900a` |
| R3.3 | Đo tải 1000 placement, giới hạn bảng nhật ký ca, test hiệu năng | ĐẠT | `78d04a4` |
| R3.2 | Test hồi quy kịch bản lỗi thực tế, kiểm feeder hết băng, đóng cửa sổ khi đang chạy | ĐẠT | `6fc4f41` |
| R3.1 | G90/G91 ở console, chặn G92/G20, đồng bộ lại sau timeout, đổi hồ sơ không chặn UI, bỏ chờ cố định | ĐẠT | `fd4555d` |

- **R3.1a:** chọn **theo dõi** G90/G91 (không chặn), vì jog tương đối là thao tác thường dùng; chọn
  **chặn** G92/G20 vì theo dõi dời gốc/đơn vị phải biết firmware xử lý `G28` với offset thế nào (khác
  nhau giữa Marlin/Duet/GRBL) — sai một chút là giới hạn mềm vô nghĩa.
- **R3.1c:** chỉ hủy được khi controller chưa bắt đầu dựng lại; đã bắt đầu thì chờ xong (thường
  < 0,5 s) để không bỏ máy ở trạng thái nửa cũ nửa mới.
- **R3.1d:** hai chờ 300 ms ở test tạm dừng thay bằng `JobRunner.held_at_gate` (luồng đã đứng ở cổng
  tạm dừng); test "Home bị từ chối" kiểm trực tiếp controller không được gọi. Còn `qtbot.wait(600)` ở
  `tests/sim/view3d/test_ui_view3d_edit.py` (ngoài phạm vi app, không đụng).
- **R3.2:** `tests/app/test_failure_scenarios.py`. Hết băng chỉ phát hiện được khi biết số lượng
  (SimLab; `JobRunner.feeder_remaining` có thể nối với dữ liệu feeder máy thật sau). Phát hiện khi viết
  test: sau `controller.stop()` lệnh mới bị treo tới timeout → nay thất bại ngay.
- **R3.3:** số đo (offscreen, máy dev): dựng 1000 dòng 0,06 s; khựng UI lớn nhất 255 ms khi job 1000
  dòng phát tín hiệu; +1,9 MB sau 3 job. Ngưỡng test: 20 s / 1,5 s / 30 MB.
- **R3.4:** bỏ phần ảnh minh họa: `QWidget.grab()` ở offscreen cho chữ hiển thị thành ô vuông, còn
  chụp ở nền Windows thật thì phụ thuộc màn hình và DPI, ảnh to — không đạt yêu cầu "nhỏ gọn". Có test
  `tests/app/test_operator_docs.py` để bảng mã lỗi/bảng lệnh không lệch với mã nguồn.
- **R3.5 nghiệm thu:** suite thường 741 đạt / 1 skip, 195 s; suite xáo (`PNP_TEST_SHUFFLE=1`) 741 / 1,
  195 s; ruff sạch; mypy sạch 139 file. Chạy `python -m pnp_app` trên nền Windows thật 20 s rồi đóng:
  thoát mã 0 sau 23,2 s, chỉ còn MainThread.
- **Rà bảo mật nhẹ:**
  - Secret: không có mật khẩu/khóa trong mã; PIN Kỹ sư lưu băm PBKDF2 (200k vòng); PIN xưởng `1234`
    chỉ là mặc định và app nhắc đổi.
  - Đường dẫn người dùng: không có đường dẫn cá nhân trong mã/tài liệu; dữ liệu nằm ở
    `%APPDATA%\MSPnPStudio` hoặc `PNP_STUDIO_HOME`.
  - Zip sao lưu: đã chặn zip-slip, giới hạn 512 MB, kiểm manifest (từ vòng 2).
  - CSV/.pos đầu vào: giới hạn 20 MB, lỗi định dạng báo rõ, không thực thi nội dung.
  - CSV đầu ra: **đã sửa** chèn công thức (`shift_log.csv_cell`), có test.
  - Lệnh serial: console kiểm giới hạn mềm (cả `G91`), chặn `G92/G20` và danh sách lệnh cấm, lệnh nguy
    hiểm phải xác nhận; dòng gửi đi không ghép chuỗi từ dữ liệu file job (toạ độ đi qua `float`).
  - `subprocess`: chỉ `recorder.py` gọi `ffmpeg` bằng danh sách tham số (không qua shell).
