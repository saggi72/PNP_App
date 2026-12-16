# Changelog

## 0.1.0

- Khung dự án: `python -m pnp_studio --version`, `tools/check.ps1`.
- Lõi: `ErrorCode`/`ERROR_CATALOG`/`PnpError`, `EventBus`, `MachineStateMachine`,
  thư mục dữ liệu người dùng, logging xoay vòng.
- Miền: `Location` bất biến (cộng, trừ, `distance_xy`, `with_z`).
- Cấu hình: schema pydantic cho máy, file mẫu `default_machine.yaml`,
  đọc/ghi nguyên tử, sao lưu (giữ 20 bản), migration.
- Transport: `Transport` (Protocol), `SerialTransport`, `LoopbackTransport`.
- HAL: `MotionDriver` (Protocol), `SimMotionDriver`, `GcodeMotionDriver`.
- Dịch vụ: `MachineController` với luồng worker, watchdog, soft limit,
  nâng safe-Z trước XY, E-STOP chốt và xả hàng đợi.
- Giao diện: `QtEventBridge`, `MainWindow` (thanh bên 10 mục, thanh trạng thái, E-STOP),
  `MachinePage` (kết nối, home, jog, van, áp suất, reset).
- Simulator sát máy thật: áp suất có độ trễ (`sim.vacuum_ramp_s`), tọa độ nội suy theo thời gian,
  thời gian chuyển động tính gia tốc, E-STOP giữ nguyên vị trí, home mất thời gian thật.
- Bảng **Giả lập** trên trang Máy (driver sim): giả lập mất kết nối, timeout, home thất bại,
  hút không đạt (E301), chỉnh tốc độ mô phỏng và nhật ký sự kiện.
- SimLab: bàn giả lập phần cứng `pnp_simlab` — kéo thả linh kiện trên mặt bằng 2D (mm),
  kiểm tra hợp lệ layout, server motion TCP 5555 / feeder 5556 / HTTP camera 8765,
  engine mô phỏng (đồng hồ, động học, nhặt/đặt, 18 lỗi), trace, đồ thị, kết quả,
  kịch bản tự động `run-scenario` kèm báo cáo Markdown/JSON.
- SimLab 3D: tab 3D dựng máy từ layout (pyvista/VTK) — đồng bộ engine, góc nhìn chuẩn,
  ẩn/hiện lớp, vỏ trong suốt, mặt cắt, đo khoảng cách, vệt đường đi, chụp ảnh/quay video,
  fps + LOD tự động, mô hình CAD thật (STL/OBJ/PLY/GLB/VRML), render camera 3D
  (`camera_render: "3d"`).
- Bộ mô hình 3D dựng sẵn `tools/pnp_models`: 69 mô hình GLB/STL cho khung, truyền động,
  đầu máy, nozzle, camera, feeder, phụ trợ (đợt G0–G7), giao diện PyQt6, kiểm tra tự động,
  manifest + layout snippet; nối vào SimLab qua `model_source` (giữ vật liệu từng phần),
  script `attach_to_layout.py`, layout mẫu `co_ban_2_nozzle_glb.yaml` và
  `co_ban_2_nozzle_full_glb.yaml`.
- App thống nhất `pnp_app`: một cửa sổ gộp MS PnP Studio và SimLab — thanh bên Studio,
  trang Máy điều khiển trực tiếp world của SimLab qua `SimLabMotionDriver` (không qua TCP),
  trang SimLab chứa mặt bằng 2D, view 3D, engine và server; `SimLabPage` tách từ
  `MainWindow` để nhúng được; `run.bat` mở app thống nhất.
- Hoàn thiện 9 trang thanh bên (hết "Sắp có"): Bảng điều khiển, Hiệu chuẩn, Thư viện,
  Feeder, Job (chạy gắp-đặt thật qua controller), Chạy, Bảo trì, Báo cáo (xuất CSV),
  Trợ giúp; dữ liệu lưu trong `%APPDATA%\MSPnPStudio`; thanh bên đặt chiều rộng tối
  thiểu để không cắt nhãn.
- Giao diện thân thiện: theme sáng dùng chung `pnp_studio/ui/theme.py` cho cả ba cửa sổ
  (nền xám nhạt, khung bo góc, nút chính xanh, E-STOP đỏ); icon + tooltip cho thanh bên
  và thanh công cụ SimLab; trang Bảng điều khiển thành trang chào mừng có nút **Mở SimLab**.
- Sửa: canvas 2D fit sau khi show; giới hạn chiều cao dock dưới.
- Sửa nhấp nháy view 3D: vệt đường đi cập nhật dataset tại chỗ (không xóa/tạo actor mỗi
  khung), auto-LOD cần 10 khung liên tiếp + chờ 2 giây sau mỗi lần đổi (hết dao động
  hộp bao ↔ chi tiết, AA bật/tắt), bỏ render khi trạng thái không đổi (máy đứng yên
  render 1 lần thay vì 50 lần/giây).
- Chất lượng: mypy sạch toàn bộ `src` (108 file) — bọc `cast` cho các chỗ pyvista trả
  `Any` (merge/extrude), sửa kiểu `assets.py`, `camera_render3d.py` (window_size list,
  background_color), `__main__.py`; thêm `pnp_app.ui.*` vào miền miễn trừ mypy của UI
  (stub PyQt6 dùng `typing.Self`/`arguments`); hết cảnh báo `stepMode=True` deprecated
  trong `results_view.py` (đổi sang `stepMode="center"`).
- Tài liệu: README, kiến trúc, hướng dẫn nhanh, hướng dẫn vận hành; SimLab:
  `docs/user/simlab.md`, `docs/user/simlab_3d.md`, `docs/dev/simlab_architecture.md`.
- An toàn vận hành (`pnp_app.ui.safety`): nút **E-STOP** lớn (180×56) kèm phím tắt **Esc**
  toàn ứng dụng; banner đỏ toàn chiều rộng khi ở trạng thái ESTOP có nút **Reset**;
  hai chế độ **Vận hành** (chỉ thấy Bảng điều khiển, Job, Chạy, Bảo trì, Báo cáo, Trợ giúp)
  và **Kỹ sư** (đủ 11 trang, vào bằng PIN, mặc định `1234`, đổi bằng biến môi trường
  `PNP_ENGINEER_PIN`); hỏi xác nhận trước khi Home, Chạy job và Xóa dòng job.
  App luôn khởi động ở chế độ Vận hành. +12 test (459 test đạt).
- Trang **Chạy** thành màn hình vận hành: đèn trạng thái, nút Bắt đầu / Tạm dừng / Tiếp tục / Dừng
  (cao 56 px), ô số liệu lớn (đã đặt, thời gian, còn lại, CPH, lỗi), bảng placement có trạng thái
  màu; `JobRunner` thêm tạm dừng/tiếp tục giữa các placement và, khi một placement lỗi, chờ
  chọn **Thử lại / Bỏ qua / Hủy job** thay vì hủy cả job (tắt van sau lỗi). +9 test (468 test đạt).
- Chỉnh sửa trong 3D: kéo linh kiện từ bảng thả lên mặt bàn 3D để thêm, nút **Kéo vật** để kéo
  linh kiện trên mặt bàn (làm tròn lưới 1 mm), ô **X/Y** để nhập tọa độ chính xác; tất cả hoàn tác
  được qua `MoveComponentCommand`, đồng bộ với 2D và bảng thuộc tính, giữ nguyên camera và vật
  đang chọn khi dựng lại (`View3DWidget.rebuild(keep_view=True)`). Sửa lỗi 3D không cập nhật khi
  di chuyển trong 2D hoặc sửa thuộc tính. Trang **Chạy** có view 3D trực tiếp cạnh bảng placement.
- Thanh bên **nhóm theo vai trò** (`pnp_app.ui.sidebar`): Vận hành / Chuẩn bị / Bảo trì & báo cáo /
  Kỹ thuật / Trợ giúp; tiêu đề nhóm vẽ bằng delegate nên mỗi dòng vẫn đúng một trang (không phá
  chỉ số trang), tiêu đề không chọn được và tự ẩn khi nhóm rỗng theo vai trò; icon ký hiệu vẽ bằng
  QPainter, màu theo nhóm.
- Đầu cửa sổ có **chip trạng thái máy** lớn (nhãn + màu theo `STATE_LABELS`/`STATE_COLORS`, cập nhật
  theo `state_changed`) và **khối vị trí trục** chữ to monospace; thanh trạng thái giữ nguyên.
- Tối ưu màn cảm ứng: nút/ô nhập trên trang vận hành cao ≥ 48 px, giãn khoảng cách; tùy chọn
  **Chữ lớn** (×1.25, lưu trong `ui_prefs.yaml` qua `pnp_app.prefs`); `theme.py` tách `Palette` +
  `build_stylesheet(palette, font_scale)`. Sửa lỗi timer dựng lại 3D của SimLab bắn khi cửa sổ
  đang hủy.
- **Chế độ tối**: `theme.DARK` + công tắc ở đầu cửa sổ, lưu trong `ui_prefs.yaml`; áp cả QPalette;
  màu trạng thái cứng trong `run_page` (`STEP_COLORS` → `step_color` theo theme), Bảng điều khiển
  (chip trạng thái) và `STATE_COLORS` chỉnh lại cho đủ tương phản; test kiểm tra tỉ lệ tương phản.
- Hộp lỗi có nút **Xem hướng dẫn** (mở Trợ giúp đúng mục mã lỗi); trang Trợ giúp thêm mục
  *Lỗi thường gặp* sinh từ `ERROR_CATALOG` và khung **Lịch sử lỗi** (`pnp_app.error_history`, lưu
  `error_history.yaml`, 200 lỗi gần nhất); nút **Lịch sử lỗi** trên Bảng điều khiển.
- Trang **Chuẩn bị chạy** (wizard Kết nối → Home → Feeder → Hiệu chuẩn → Job → Sẵn sàng) với dấu
  tick tự cập nhật và nút hành động tại chỗ; logic thuần `pnp_app.readiness`; khóa nút **Bắt đầu**
  ở trang Chạy đến khi sẵn sàng, Kỹ sư có nút **Bỏ qua kiểm tra** kèm xác nhận. Thanh bên 12 mục.
- **Nhắc bảo trì** trên Bảng điều khiển: lịch bảo trì (`pnp_app.maintenance_schedule`, mặc định 4
  việc, tùy chỉnh bằng `maintenance_schedule.yaml`) so với nhật ký bảo trì; ngưỡng "sắp đến hạn"
  mặc định 10 % chu kỳ (`maintenance_warn_ratio`); bấm dải cảnh báo để mở trang Bảo trì.
  Quyết định: chưa có chu kỳ trong dữ liệu cũ nên chu kỳ tính theo ngày từ lần làm gần nhất.
- **Nhật ký vận hành theo ca** (`pnp_app.shift_log`): ô tên người vận hành ở đầu cửa sổ; mỗi job
  ghi vào `shift_log.csv` (thời điểm, người, vai trò, số linh kiện, thời gian, CPH, lỗi, kết quả);
  trang Báo cáo hiển thị và xuất CSV.
- **Hồ sơ máy** (`pnp_studio.config.profile`, `profile_store`): mô tả máy PnP thật (driver sim/gcode,
  serial, firmware marlin/duet/grbl, trục, soft limit, safe-Z, nozzle + offset, van/cảm biến dạng
  lệnh G-code, camera, khung/feeder, tốc độ) → `to_machine_config()`; lưu từng file trong
  `profiles\`, sao lưu + migration như store cấu hình; tên file an toàn trên Windows (tránh
  `aux/con/nul/com1…`). Hồ sơ SimLab sinh từ layout. Trang **Hồ sơ máy** (Kỹ sư) + ô chọn hồ sơ ở
  đầu cửa sổ; `MachineController.reconfigure` tắt van, ngắt kết nối rồi đổi driver/cấu hình; nhớ
  hồ sơ cuối. Bảng lệnh firmware `pnp_studio.hal.dialects`.
- Driver G-code hoàn thiện: 3 dialect Marlin/Duet/GRBL (home `$H`, vị trí `?` không `ok`, E-STOP
  `0x18`), bỏ qua dòng busy, đọc dữ liệu trên dòng `ok`, đánh số dòng + checksum tùy chọn,
  `reconnect()`, `send_raw()` + listener cho console, ánh xạ lỗi firmware → E201/E202/E203/E104;
  liệt kê cổng COM; firmware giả cho test cả 3 dialect.
- Bộ **model 3D + layout từ hồ sơ máy** (`tools/pnp_models/profile_models.py`, CLI + nút ở trang Hồ sơ
  máy): khung/đầu máy/dàn feeder tham số theo hành trình, số nozzle, khung, số feeder; layout mẫu
  `simlab_layouts/may_pnp_moi.yaml` dùng GLB. View 3D cho phép `work_area` có `model_source` (thay khung
  thủ tục). Lý do không dùng `gen_models.py`: shapely trong `.venv` (Python 3.13) chỉ có bản build
  cp312 nên không import được; generator mới chỉ dùng trimesh.
- Trang **Console & vị trí** (Kỹ sư): console G-code (log hai chiều, lịch sử, xác nhận lệnh nguy hiểm,
  chạy nền), macro và vị trí đã lưu theo hồ sơ với nút **Đến vị trí** (`pnp_app.machine_tools`).
- Job: **nhập .pos KiCad** (ASCII/CSV, mm/inch, ánh xạ footprint→package, tự điền feeder), **panel**
  N×M có bỏ bản lỗi, **căn chỉnh fiducial** 1–3 điểm (tịnh tiến + xoay + tỉ lệ tùy chọn, bình phương
  tối thiểu, hiện sai số); bước job mang cột xoay.
- Chạy job nâng cao (`RunOptions`): chạy khô, từng bước, chạy lại từ dòng N, kiểm tra chân không có
  thử lại + hộp bỏ lỗi, xoay theo cột Xoay, tốc độ theo package; điều khiển trên trang Chạy.
- Trang **Vận hành** — màn hình vận hành chính kiểu HMI (3 cột: bản đồ bàn máy + nhật ký G-code;
  danh sách placement dùng chung job/runner; DRO, bước nhảy, jog, bơm hút/thổi/đèn). Theme tối mang
  bộ màu HMI (#181a1f…) và `Palette` thêm `card/button/warn/dro/canvas`; hồ sơ máy thêm
  `blow_pulse_ms`. Đặt sau Bảng điều khiển trong nhóm Vận hành (trang mở đầu vẫn là Bảng điều khiển
  để giữ thói quen và test cũ).
- An toàn máy thật: driver G-code từ chối đích NaN/ngoài giới hạn mềm và kẹp feedrate (cả dòng G0/G1
  ở console); xả phản hồi cũ sau lỗi/timeout (sửa lỗi `ok` cũ bị tính cho lệnh sau); xác nhận "máy
  thật" + giới hạn 20 % tốc độ + chạy khô mặc định lần kết nối đầu; danh sách lệnh chặn cấu hình
  được; mất kết nối giữa job dừng ngay, tắt van. Chọn **từ chối** thay vì kẹp tọa độ: kẹp im lặng
  đưa máy tới vị trí không ai định.
- Kiểm tra trực quan (ảnh chụp mọi trang, sáng/tối, chữ thường/lớn, 1366×768): trang lớn hơn màn hình
  nay cuộn trong vùng trang thay vì phình cửa sổ (`CurrentPageStack` chỉ lấy kích thước trang đang
  xem); đầu cửa sổ gọn một hàng (khối trục 3 cột × 2 hàng, nút A+, ô tên người vận hành); trang Vận
  hành vừa 1366×768 không cuộn (DRO 2×2, nhãn dài co lại, nút chạy 2×2); hàng nút 3D nhúng ở trang Chạy
  cuộn ngang; thanh bên rộng tối thiểu 210 px, không thanh cuộn ngang, bỏ khung focus. Test hồi quy
  `tests/app/test_screen_fit.py`.
- Test nhanh hơn: 11 phút → ~2 phút 40 giây, không bỏ test nào. Nguyên nhân: fixture trả theme mặc định
  gọi `setStyleSheet` toàn app sau mỗi test, phải tô lại mọi widget cũ chưa xóa (cửa sổ đã đóng nhưng
  chưa `deleteLater`). Nay chỉ trả theme khi test có đổi và xóa thật widget đã đóng sau mỗi test.
  `PNP_TEST_SHUFFLE=<seed>` xáo thứ tự test để kiểm độc lập. Không cần tắt 3D.
- Quản lý nozzle tip: bảng tip trong hồ sơ (mẫu package glob), tip đang gắn theo nozzle, quy trình
  thay dựng từ vị trí đã lưu (xác nhận, chạy qua controller), nhật ký `nozzle_changes.csv`, chặn chạy
  job khi tip không hợp package. Không có dữ liệu cơ khí thật nên quy trình là danh sách vị trí cấu
  hình được (chưa điều khiển khóa/kẹp tip).
- Trang **Cài đặt** (Kỹ sư): giao diện, ngưỡng nhắc bảo trì, đổi PIN kỹ sư (lưu băm PBKDF2 có salt,
  cảnh báo khi còn PIN 1234), sao lưu/khôi phục toàn bộ dữ liệu người dùng ra .zip có manifest và
  checksum (chặn zip-slip, sao lưu dữ liệu cũ trước khi ghi đè). Giới hạn máy để ở Hồ sơ máy, có nút
  liên kết. `ui_prefs.yaml` và tệp vị trí/macro ghi nguyên tử.
- Đổi sang hồ sơ có bộ trục khác: dựng lại ngay khối trục đầu cửa sổ, thanh trạng thái, trang Máy và
  Bảng điều khiển; bỏ yêu cầu khởi động lại app.
- Camera: nguồn camera trừu tượng (SimLab, USB qua OpenCV nạp lười, ảnh tĩnh), xem trực tiếp trên
  trang Vận hành ở luồng nền ~4 hình/giây, Quét Fiducial chụp ảnh thật và điền bảng căn chỉnh.
  Sửa vị trí fiducial/khung PCB trên bản đồ (bo mạch nằm giữa bàn PCB như SimLab vẽ). Hồ sơ máy thêm
  `camera.top_usb_index`, `bottom_usb_index`, `top_um_per_px`. Với camera USB chưa có hiệu chuẩn
  hướng ảnh: quy ước ảnh +x = máy +X, ảnh +y = máy +Y như SimLab.
- Rà soát: listener console lỗi không còn làm hỏng lệnh máy; ghi dữ liệu người dùng nguyên tử
  (lịch sử lỗi, hiệu chuẩn, thư viện, bảo trì); .pos/.csv giới hạn 20 MB và báo lỗi rõ; nhắc đổi PIN
  1234 khi mở khóa. Chi tiết trong `docs/CHAY_DEM_LOG.md`.
- README viết lại theo app thống nhất (hồ sơ máy, driver G-code, trang Vận hành, cách chạy/test); CI có
  giới hạn thời gian; ghi chú cài lại shapely cho `gen_models.py` trên Python 3.13.
- An toàn (vòng 3): console theo dõi `G90/G91` và kiểm đích tương đối; chặn `G92`, `G20`; driver ép `G90`
  trước lệnh di chuyển của mình; đồng bộ lại sau timeout (`G4 P0`) để `ok` đến muộn không bị tính cho
  lệnh sau. Đổi hồ sơ/đổi cổng không còn chặn luồng UI (khóa nút, báo "Đang chuyển…", hủy được khi
  chưa bắt đầu); tắt camera không chờ luồng. Test bỏ chờ cố định 300 ms (dùng `held_at_gate` và kiểm
  đồng bộ).
- Kịch bản lỗi (vòng 3): job kiểm số linh kiện còn trong feeder trước khi nhặt (SimLab biết số
  lượng; máy thật chưa có nguồn số liệu nên bỏ qua) và báo "Feeder X hết băng" để Thử lại/Bỏ qua;
  controller đã dừng thì lệnh mới thất bại ngay; đóng cửa sổ chờ luồng job tối đa 2 s. Thêm 11 test
  hồi quy (mất kết nối, E-STOP lúc nhặt/đặt rồi chạy lại từ dòng N, hút hụt liên tiếp, Dừng khi Tạm
  dừng, đóng cửa sổ khi đang chạy, đổi hồ sơ khi đang chạy).
- Tải (vòng 3): đo job 1000 placement — dựng bảng ~0,1 s, UI khựng tối đa ~0,25 s khi chạy, bộ nhớ
  tăng ~2 MB sau 3 job liên tiếp; không cần ảo hóa bảng. Bảng nhật ký ca chỉ hiện 500 job mới nhất
  (file và CSV xuất vẫn đủ). Log console (1000/2000 dòng), sự kiện bảng điều khiển (100) và lịch sử
  lỗi (200) đã có giới hạn. Test hiệu năng ngưỡng rộng: `tests/app/test_performance.py`.
- Tài liệu (vòng 3): viết lại `HUONG_DAN_VAN_HANH.md` theo luồng một ca (mở app → hồ sơ → kết nối →
  Home → nạp job → fiducial → chạy khô → chạy thật → xử lý lỗi → kết ca) kèm bảng mã lỗi và FAQ; thêm
  `docs/user/dua_may_that_vao_su_dung.md` (10 bước đưa máy thật vào dùng, bảng lệnh theo dialect,
  cách khai báo lệnh vào/ra trong hồ sơ). Test giữ bảng mã lỗi và bảng lệnh khớp với mã nguồn. Không
  kèm ảnh chụp: chế độ offscreen vẽ chữ sai (ô vuông) nên ảnh không dùng được.
- Nghiệm thu vòng 3: 741 test đạt (1 skip) cả thứ tự thường và xáo; ruff, mypy sạch; app thật mở/đóng
  sau 23 s, thoát mã 0, không còn luồng nền. Xuất CSV (nhật ký ca, báo cáo, nhật ký thay nozzle) chặn
  chèn công thức bảng tính: ô bắt đầu bằng `= + - @` (trừ số) được thêm dấu `'`.
