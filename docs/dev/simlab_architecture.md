# Kiến trúc MS PnP SimLab

## 1. Mục tiêu

SimLab giả làm phần cứng của máy PnP: app MS PnP Studio kết nối qua socket giống bo thật.
SimLab KHÔNG thay `SimMotionDriver` (driver đó phục vụ unit test nhanh trong app);
SimLab phục vụ test tích hợp đầu-cuối và thử giao diện app.

## 2. Lớp và chiều import

```
ui → servers, emulators, engine, model, view3d, pnp_studio.config
scenario → servers, emulators, engine, model, pnp_studio.core, pnp_studio.hal,
           pnp_studio.services, pnp_studio.transport
servers → emulators, engine, model
emulators → render, engine, model
render → view3d, engine, model
view3d → engine, model
engine → model
model → pnp_studio.config, pnp_studio.core (CHỈ hai gói này của app)
```

- App (`pnp_studio`) KHÔNG BAO GIỜ import `pnp_simlab`.
- Ngoài `ui`, không lớp nào import PyQt6; `view3d` chỉ dùng numpy/pyvista, không Qt.
- Mọi số ngẫu nhiên lấy từ một `numpy.random.Generator` tạo từ seed → cùng seed cùng kết quả.
- Đơn vị: mm, mm/s, mm/s², độ, giây mô phỏng, kPa, µm/pixel.

## 3. Cây thư mục

```
src/pnp_simlab/
├── __init__.py
├── __main__.py              # gui | serve | run-scenario
├── model/                   # components, layout, validation, config_bridge
├── engine/                  # clock, kinematics, world, pickplace, faults, events
├── render/                  # camera_render, camera_render3d, shapes
├── emulators/               # gcode_firmware, feeder_bus, camera_service
├── servers/                 # line_server, http_server
├── scenario/                # scenario, runner, report
├── view3d/                  # scene, builder, animator, collision, materials, assets,
│                            #   recorder, geometry/
└── ui/                      # main_window, palette, canvas, items, property_editor,
                             #   run_panel, trace_view, fault_panel, camera_view,
                             #   plots, results_view, view3d_widget
simlab_layouts/              # co_ban_2_nozzle.yaml, day_du_20_feeder.yaml
scenarios/                   # smoke.yaml, feeder_jam.yaml, disconnect.yaml
assets/models/               # mô hình CAD thật (STL/OBJ/PLY/GLB/VRML) + README quy ước
tests/
├── sim/                     # test của SimLab; view3d/ cho tab 3D
└── integration/             # app ↔ SimLab
```

## 4. Hợp đồng kết nối app ↔ SimLab

### 4.1 Motion — TCP 127.0.0.1:5555

- Dòng văn bản, kết thúc LF. App mở `socket://127.0.0.1:5555` qua `serial.serial_for_url`.
- Lệnh: G0/G1 (chữ trục theo `gcode_letter`, F mm/phút), G28, G90/G91, M114, M115, M400,
  M112, M999, các lệnh actuator và sensor lấy từ `cfg.gcode`.
- Mỗi lệnh trả `ok`. M114 và sensor trả dòng dữ liệu trước rồi `ok`
  (driver app đọc tới `ok`). M400 chỉ trả `ok` khi chuyển động xong theo đồng hồ mô phỏng;
  G28 cũng vậy vì `GcodeMotionDriver.home` chờ `ok` rồi mới đi tiếp.
- Khi khởi động, SimLab tự kiểm tra: sinh câu trả lời mẫu rồi parse bằng chính
  `position_regex` / `sensor_regex` của app (`check_reply_templates`).
- Lỗi: lệnh lạ → `error: unknown command <lệnh>`; vượt soft limit → `error: soft limit <trục>`;
  chưa home mà G0 → `error: not homed`. M112 → dừng ngay, tắt mọi actuator, chốt;
  mọi lệnh sau trả `!! estop` cho tới M999.

### 4.2 Bus feeder — TCP 127.0.0.1:5556 (FSIM v0)

- `SCAN` → `SLOTS <s1>,<s2>,...` rồi `ok`.
- `INFO <slot>` → `INFO <slot> width=<mm> pitch=<mm> part=<mã> count=<n> state=<ready|jam|empty>` rồi `ok`.
- `FEED <slot> <mm>` → `ok` khi đẩy xong; lỗi → `error: <slot> jam` hoặc `error: <slot> empty`.
- `CLEAR <slot>` → xóa jam, `ok`.
- Địa chỉ bus của feeder băng là số slot dạng chuỗi (một rail mỗi bus).

### 4.3 HTTP 127.0.0.1:8765

- `GET /camera/<top|bottom>/frame.png` → PNG; camera tắt hoặc lỗi → 503.
- `GET /camera/<id>/info` → JSON width, height, um_per_px.
- `GET /debug/state` → JSON sự thật: vị trí, actuator, linh kiện trên nozzle, feeder,
  các lần đặt. CHỈ dùng cho test, app không được dùng.
- `POST /control/<load|start|pause|step|reset|speed|seed|fault>` với JSON.
- Layout chọn `camera_render: "3d"` → frame render từ cảnh 3D (pyvista) thay cho OpenCV;
  hợp đồng HTTP giữ nguyên.

## 5. Luồng dữ liệu

```
app GcodeMotionDriver ──socket──► LineServer ──► GcodeFirmware ──► World
                                                                    ▲
Tick loop (real-time hoặc headless) ──► clock.advance ──► world.update
                                                                    │
FaultManager ──► World (cờ lỗi)          PickPlaceEngine ──► World (nhặt/đặt)
                                                                    │
HttpServer ──► CameraService ──► CameraRenderer ──► PNG          EventLog
```

- `SimContext` giữ layout, world, firmware, fault manager; world dựng lazy để UI mở được
  layout chưa hợp lệ. `load(layout)` thay world mới.
- `LineServer` chạy asyncio trong luồng riêng, có tick loop: real-time (GUI) hoặc headless
  (nhanh nhất có thể). M400/G28 giữ phản hồi tới khi chuyển động xong.
- `FeederBusServer` chạy asyncio riêng cho bus feeder.
- `HttpServer` dùng `ThreadingHTTPServer`; frame provider dựng lại `CameraService`
  khi world đổi.

## 6. Engine

- **Clock**: thời gian thực × hệ số 0.1–50, tạm dừng, từng bước; headless dùng `advance_by`.
- **Kinematics**: profile hình thang từng trục; nhiều trục chạy đồng thời, xong khi trục
  chậm nhất xong; backlash khi đảo chiều; nhiễu vị trí và mất bước theo cấu hình.
- **World**: trục, actuator, nozzle, feeder, áp suất (rò, nhiễu, kẹt), placements.
- **PickPlace**: nhặt thành công khi đúng túi (dung sai 0.3 mm), Z chạm, van hút mở,
  nozzle hợp package; tư thế linh kiện = túi + lệch ngẫu nhiên; xác suất dựng đứng.
  Đặt ghi vị trí thực và sai số so với đích.
- **Faults**: 18 lỗi, 4 kiểu kích hoạt (thủ công, tại thời điểm, sau N lần nhặt, xác suất).
- **Events**: nhật ký mọi lệnh, phản hồi, đổi trạng thái, lỗi, kết quả nhặt/đặt kèm thời gian;
  xuất CSV/JSON.

## 7. Giao diện

- `MainWindow`: palette trái, canvas giữa, thuộc tính phải, tab dưới (Trace, Lỗi giả lập,
  Camera, Đồ thị, Kết quả, Kiểm tra), thanh trạng thái (cổng, thời gian, tốc độ).
- `CanvasScene`/`CanvasView`: QGraphicsView đơn vị mm, lưới, thước, zoom/pan, bám lưới,
  QUndoStack cho thêm/di chuyển/sửa thuộc tính.
- `RunPanel`: bật/tắt server, chạy/tạm dừng/từng bước/reset, tốc độ, seed, cổng.
- `View3DWidget` (tab **3D** cạnh **Mặt bằng 2D**): pyvista/VTK dựng máy từ layout qua
  `view3d.builder`, `Animator` đồng bộ engine mỗi khung hình, góc nhìn chuẩn, ẩn/hiện lớp,
  vỏ trong suốt, mặt cắt, đo khoảng cách, vệt đường đi, chụp ảnh/quay video, fps + LOD
  tự động. Chọn linh kiện ở mặt bằng 2D → tô sáng ở 3D.
- Trace nhận callback từ server qua Qt signal (an toàn luồng).

## 8. Test

- `tests/sim/`: model, engine, emulators, servers, render, ui (pytest-qt), scenario,
  view3d (scene, builder, animator, collision, materials, assets, recorder, geometry,
  camera render 3D, tab 3D).
- `tests/integration/test_app_with_simlab.py`: bật SimLab headless trong luồng, tạo
  `GcodeMotionDriver` của app với cổng socket, chạy `MachineController` connect → home →
  move_to, so với `/debug/state`; kiểm tra tự kết nối lại khi SimLab tắt rồi bật lại.
- Chạy: `python -m pytest tests/sim tests/integration -q`.

## 9. View 3D

- `scene.SceneGraph`: node có tên, ma trận cục bộ 4×4 (mm, Z hướng lên), lớp hiển thị
  (`Layer`) và danh sách `(mesh, vật liệu)`. Ma trận thế giới = tích từ gốc xuống.
- Chuỗi động học: `base → gantry_y → beam_x → carriage_x → head → z1 → rotate_a →
  nozzle_tip_1 → component_1` (nhánh tương tự cho nozzle 2). Chữ nozzle là A, B, C, D
  cho chỉ số 0..3.
- `builder.build_scene(layout)`: mỗi linh kiện thành một node theo id; hình học sinh
  tự động từ `geometry/` hoặc nạp mô hình CAD thật qua `assets.ModelCache`
  (STL/OBJ/PLY/GLB/VRML; cache theo đường dẫn + thời gian sửa; cảnh báo khi bounding
  box lệch quá 5 % so với layout).
- `animator.Animator`: chỉ đọc engine — nội suy vị trí trục giữa các snapshot, cập nhật
  ma trận node; không dựng lại mesh mỗi khung hình; linh kiện đã đặt gộp một mesh mỗi
  vật liệu.
- `collision.CollisionChecker`: hộp bao đầu máy (nozzle, linh kiện trên nozzle, camera)
  so với vật cố định; `sweep` lấy mẫu đường XY trước khi di chuyển; `report_collision`
  ghi sự kiện `collision` vào `EventLog`.
- `materials`: bảng PBR (màu, metallic, roughness, opacity) → tham số `add_mesh(pbr=True)`.
- `recorder`: chụp PNG, chuỗi PNG, ghép MP4 bằng ffmpeg nếu có trong PATH.
- `ui.view3d_widget`: nơi DUY NHẤT import PyQt6 + pyvistaqt cho tab 3D; `view3d` không
  import Qt.

Hướng dẫn dùng tab 3D: [docs/user/simlab_3d.md](../user/simlab_3d.md).
