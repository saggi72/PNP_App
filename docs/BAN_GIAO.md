# Đặc tả kỹ thuật — MS PnP Studio + SimLab

Tài liệu bàn giao cho dev: mô tả kiến trúc, API từng gói, hợp đồng dữ liệu, luồng chính,
điểm mở rộng và các bẫy kỹ thuật. Đọc kèm mã nguồn; mọi đường dẫn tính từ gốc repo.

Cập nhật: 2026-12-16 · 741 test đạt (1 skip, ~3 phút 15 s; cả thứ tự xáo `PNP_TEST_SHUFFLE=1`) · ruff sạch · mypy sạch (139 file).

---

## 1. Kiến trúc tổng thể

```
┌─────────────────────────────────────────────────────────────────────┐
│  src/pnp_app  — app thống nhất (PyQt6)                              │
│  UnifiedWindow ─┬─ MachinePage (dùng lại từ pnp_studio)             │
│                 ├─ SimLabPage  (dùng lại từ pnp_simlab)             │
│                 └─ 9 trang khác (dashboard, job, reports, ...)      │
│  SimLabMotionDriver ──► điều khiển trực tiếp World của SimLab       │
└──────────────┬──────────────────────────────┬───────────────────────┘
               │                              │
┌──────────────▼──────────────┐  ┌────────────▼───────────────────────┐
│ src/pnp_studio — lõi Studio │  │ src/pnp_simlab — bàn giả lập       │
│ core / config / transport   │  │ model / engine / servers / view3d  │
│ hal / services / ui         │  │ ui (2D, 3D, RunPanel, ...)         │
└─────────────────────────────┘  └────────────┬───────────────────────┘
                                              │ đọc GLB/STL
                                 ┌────────────▼───────────────────────┐
                                 │ tools/pnp_models — sinh mô hình 3D │
                                 │ 69 mô hình G0–G7 → assets/models/  │
                                 └────────────────────────────────────┘
```

**Nguyên tắc phụ thuộc:**

- `pnp_app` phụ thuộc cả `pnp_studio` và `pnp_simlab`.
- `pnp_simlab.view3d` (scene, builder, animator, collision, materials, assets) **không
  import Qt** — chỉ `pnp_simlab.ui.*` mới dùng PyQt6/pyvistaqt.
- `pnp_studio` không phụ thuộc `pnp_simlab`; cầu nối nằm ở `pnp_app.hal.simlab_driver`.
- `tools/pnp_models` độc lập, chỉ ghi vào `assets/models/`; app đọc qua `ModelCache`.

---

## 2. `src/pnp_app` — App thống nhất

### 2.1 Entry point — `__main__.py`

```python
python -m pnp_app [--layout PATH]     # mặc định simlab_layouts/co_ban_2_nozzle.yaml
```

`main(argv)` → `Layout.load(path)` → `QApplication` → `UnifiedWindow(layout)` → `app.exec()`.

### 2.1c Màn hình vận hành chính và công cụ máy (P5.4, P6)

- `pnp_app/ui/operation_page.py` — trang **Vận hành**: HMI 3 cột (bản đồ bàn máy `MachineMap`, nhật
  ký G-code, bảng placement dùng chung `JobPage`/`JobRunner`, DRO, jog, bơm hút/thổi/đèn). Đây là
  màn hình vận hành chính. Logic thuần: `pnp_app/hmi.py`.
- `pnp_app/ui/tools_page.py` + `pnp_app/machine_tools.py` — console G-code, macro, vị trí đã lưu.
- `pnp_app/alignment.py`, `panelize.py`, `kicad_pos.py`, `run_options.py` — căn chỉnh fiducial,
  panel N×M, nhập KiCad .pos, tùy chọn chạy (khô, từng bước, từ dòng N, kiểm tra chân không).
- `pnp_app/nozzles.py` (tip, thay tip, nhật ký), `pnp_app/camera.py` (nguồn camera, tìm fiducial),
  `pnp_app/backup.py` (sao lưu zip an toàn), `pnp_app/pin.py` (PIN băm), `pnp_app/ui/settings_page.py`.
- An toàn máy thật: kiểm giới hạn mềm/NaN trong `GcodeMotionDriver.move` và `send_raw`, xả `ok` cũ,
  `MachineController.speed_limit` + `connect_guard` (xác nhận "máy thật" lần đầu, 20 % tốc độ).

### 2.1b Module vận hành (P3/P4, 2026-12-15)

Lớp thuần (không Qt, mypy strict) — test trong `tests/app/`:

| Module | Nội dung |
|---|---|
| `pnp_app/prefs.py` | `UiPrefs` (dark_theme, large_font, operator_name, maintenance_warn_ratio) ↔ `ui_prefs.yaml` |
| `pnp_app/error_history.py` | `ErrorHistory` (200 lỗi gần nhất, `error_history.yaml`), `ErrorRecord` |
| `pnp_app/readiness.py` | `evaluate(ReadinessInputs) -> Readiness`: 6 bước Kết nối/Home/Feeder/Hiệu chuẩn/Job/Sẵn sàng |
| `pnp_app/maintenance_schedule.py` | `MaintenanceTask`, `task_status`, `reminder_text`; lịch ở `maintenance_schedule.yaml` |
| `pnp_app/shift_log.py` | `JobRecord`, `make_record`, `append_record`/`load_records` (`shift_log.csv`), `export_csv` |

UI (`pnp_app/ui/`): `sidebar.py` (`GroupedSidebar`, `SIDEBAR_GROUPS`, tiêu đề nhóm vẽ bằng delegate —
mỗi dòng vẫn là một trang), `touch.py` (`make_touch_friendly`, 48 px), `prep_page.py` (`PrepPage`,
phát `readiness_changed` → `RunPage.set_checks` khóa nút Bắt đầu; `set_allow_override` cho Kỹ sư),
`help_page.py` (mục lỗi có anchor theo mã, `show_error(code)`, lịch sử lỗi).
Theme: `pnp_studio/ui/theme.py` có `Palette`, `LIGHT`, `DARK`, `build_stylesheet(palette, font_scale)`,
`apply_theme(app, palette, font_scale)` (đặt cả QPalette), `current_palette()`; màu chữ trạng thái theo
theme qua `pnp_app.ui.labels.text_color(kind, theme)`.

Bẫy: test app tự đặt `PNP_STUDIO_HOME` về thư mục tạm (`tests/app/conftest.py`, autouse) và trả theme
về sáng sau mỗi test — đừng bỏ fixture này, nếu không test sẽ ghi vào `%APPDATA%` thật.

### 2.2 `hal/simlab_driver.py` — `SimLabMotionDriver`

Implement `pnp_studio.hal.base.MotionDriver` trên `SimContext` của SimLab (không qua TCP).

| Phương thức | Hành vi |
|---|---|
| `connect() -> str` | đặt cờ, trả `"SimLab direct"` |
| `disconnect()` / `is_connected()` | cờ nội bộ |
| `home()` | `world.home()` rồi `wait_motion_done(30s)` |
| `move(targets, feedrate_mm_s)` | `world.start_move(targets, feedrate)` — trả ngay |
| `wait_motion_done(timeout_s)` | poll `world.moving()` mỗi 10 ms; quá hạn → `PnpError(E103)` |
| `get_position()` | `world.get_position()` |
| `set_actuator(name, on)` | `world.set_actuator` |
| `read_sensor(name)` | `world.read_sensor` (kPa cho cảm biến áp) |
| `emergency_stop()` | `world.emergency_stop()` |

**Ánh xạ lỗi world → mã lỗi Studio:**

| Lỗi world | Mã Studio |
|---|---|
| `SoftLimitError` | `E202` SOFT_LIMIT |
| `HomeSwitchError` | `E203` HOMING_FAILED |
| `EstopError` / `RuntimeError` | `E204` INVALID_STATE |
| `KeyError` (trục/actuator/sensor lạ) | `E902` INTERNAL |

### 2.3 `ui/unified_window.py` — `UnifiedWindow`

```python
UnifiedWindow(layout: Layout)
```

Khởi tạo theo thứ tự:

1. `self.context = SimContext(layout)` rồi **`_ = self.context.world`** — dựng world ngay để
   timer RunPanel bắt đầu tick (nếu bỏ bước này, máy không chuyển động).
2. `self.cfg = layout_to_config(layout)` — `MachineConfig` cho controller và các trang.
3. `EventBus` → `SimLabMotionDriver(context)` → `MachineController(driver, cfg, bus)` →
   `QtEventBridge(bus)` → `JobRunner(controller, context, cfg)`.
4. `_build_ui()`: thanh bên 11 mục + `QStackedWidget` 11 trang; thanh trạng thái (driver,
   trạng thái, thông báo, vị trí 6 trục, thời gian mô phỏng); toolbar E-STOP.
5. `controller.start()`; nối `bridge.state_changed / position_changed / error_raised`.

`closeEvent`: `job_runner.stop()` → `controller.stop()` → `simlab_page.stop()` →
`bridge.close()`.

`_on_error` hiển thị hộp thoại **non-modal** (modal từ signal hàng đợi có thể crash khi
teardown) và chỉ khi cửa sổ đang hiện.

### 2.4 `ui/labels.py`

`STATE_LABELS`, `STATE_COLORS`, `CONNECTED_STATES` — nhãn/màu tiếng Việt dùng chung.

### 2.5 11 trang thanh bên

| Trang | Constructor | Chức năng | Dữ liệu |
|---|---|---|---|
| `DashboardPage` | `(controller, bridge, context, cfg)` | trạng thái, vị trí, thời gian, sự kiện, nút Kết nối/Home/E-STOP | — |
| `MachinePage` (Studio) | `(controller, cfg, bridge)` | kết nối, home, jog, van, áp suất, nhật ký | — |
| `SimLabPage` (SimLab) | `(layout, parent, context=)` | 2D, 3D, RunPanel, Trace, Lỗi, Camera, Đồ thị, Kết quả, Kiểm tra | — |
| `CalibrationPage` | `(controller, context)` | 6 bù lệch nozzle/camera; đưa đầu máy tới camera dưới | `calibration.yaml` |
| `LibraryPage` | `()` | bảng footprint package | `library.yaml` |
| `FeederPage` | `(context)` | đọc feeder/thanh gá của layout | — |
| `JobPage` | `(runner, context)` | bảng gắp-đặt; `steps()` tra vị trí feeder | — |
| `RunPage` | `(runner, start_job)` | tiến trình job, nhật ký, Dừng | — |
| `MaintenancePage` | `(context)` | bộ đếm mô phỏng + nhật ký bảo trì | `maintenance.yaml` |
| `ReportsPage` | `(context)` | kết quả đặt linh kiện, xuất CSV | `reports\*.csv` |
| `HelpPage` | `()` | phiên bản, phím tắt, tài liệu | — |

Dữ liệu người dùng: `pnp_studio.core.paths.user_data_dir()` →
`%APPDATA%\MSPnPStudio` (đổi bằng `PNP_STUDIO_HOME`).

### 2.6 `ui/job_page.py` — `JobRunner`

`QObject` chạy job trong luồng nền:

```python
JobRunner(controller, context, cfg)
signals: progress(int step, int total, str message), finished(bool ok, str message)
start(steps) / stop() / running()
```

Mỗi bước: `move_to(feeder_x, feeder_y)` → `set_actuator(vacuum, True)` →
`move_to(target_x, target_y)` → `set_actuator(vacuum, False)`. Van hút lấy từ
`cfg.nozzles[0].vacuum_actuator`. Timeout: move 30 s, IO 5 s.

Bổ sung vòng 3 (2026-12-16):

- `feeder_remaining: Callable[[str], int | None]` — số linh kiện còn trong feeder (mặc định đọc thế
  giới SimLab, `None` = không biết). Hết thì `FeederEmptyError` (`run_options.py`) trước khi nhặt.
- `held_at_gate: threading.Event` — luồng job đang đứng ở cổng tạm dừng (dùng cho test, không chờ cố
  định). `join(timeout_s)` — chờ có giới hạn; `closeEvent` gọi sau `controller.stop()`.
- `MachineController._submit` sau `stop()` trả Future lỗi `INVALID_STATE` ngay (không treo).

### 2.7 An toàn G-code và đổi hồ sơ (vòng 3)

- `GcodeMotionDriver.send_raw` theo dõi `G90/G91` (`_relative`), kiểm đích G0–G3/`$J=` theo vị trí
  hiện tại khi tương đối; chặn `G92`, `G20`. `move()` gửi `G90` trước nếu console để `G91`.
- Timeout đặt `_needs_sync`; lệnh sau gọi `_resync()`: đọc bỏ tới khi im 0,2 s, gửi `G4 P0`, chờ `ok`,
  xả phần đến muộn. Lý do: `SerialTransport.read_line(0)` không đọc gì nên `_drain()` không đủ trên cổng
  thật. `FakeFirmware.late_next` giả lập trả lời muộn.
- `UnifiedWindow.switch_profile/set_serial_port` không chặn UI: `_start_reconfigure` gắn callback vào
  Future của controller, phát `_reconfigured` về luồng UI; `profile_switching`, `cancel_profile_switch()`,
  tín hiệu `profile_switched(bool)`. Tắt camera không `join` trên luồng UI.
- `shift_log.csv_cell` chống chèn công thức (CSV injection) khi xuất CSV.
- Test mới: `test_console_modes.py`, `test_failure_scenarios.py`, `test_performance.py`,
  `test_operator_docs.py`.

---

## 3. `src/pnp_studio` — Lõi Studio

### 3.1 `core/errors.py`

- `ErrorCode(StrEnum)`: E1xx lệnh, E2xx chuyển động, E3xx cấu hình, E4xx transport, E9xx nội bộ.
- `ErrorInfo(title_vi, cause_vi, fix_vi)`; `ERROR_CATALOG: dict[ErrorCode, ErrorInfo]`.
- `PnpError(code, detail)` — `str()` → `"E202: ..."`.

### 3.2 `core/events.py` — `EventBus`

```python
subscribe(topic, handler) -> unsubscribe()   # thread-safe
publish(topic, payload: dict)
```

Topics: `machine.state` `{state}`, `machine.position` `{position}`,
`machine.io` `{...}`, `machine.error` `{code, detail}`.

### 3.3 `core/state_machine.py`

`MachineState`: DISCONNECTED, CONNECTED, HOMING, IDLE, RUNNING, PAUSED, ERROR, ESTOP.
Bảng chuyển trạng thái `_ALLOWED`; ERROR/ESTOP **chốt** (chỉ `reset()` thoát);
`homed` = IDLE/RUNNING/PAUSED.

### 3.4 `config/schema.py` — `MachineConfig`

```
MachineConfig(name, axes[], nozzles[], actuators[], sensors[], safe_z_mm, motion, gcode, sim)
AxisConfig(name, gcode_letter, soft_min_mm, soft_max_mm, max_feedrate_mm_s, max_accel_mm_s2, home_mm)
NozzleConfig(id, z_axis, rotation_axis, vacuum_actuator, blow_actuator, pressure_sensor)
MotionConfig(driver, port, command_timeout_s, home_timeout_s, watchdog_s, auto_reconnect, reconnect_interval_s)
GcodeConfig(ok_regex, error_regex, firmware_cmd, home_cmd, move_cmd, wait_cmd, position_cmd, position_regex, estop_cmd)
SimConfig(speedup, vacuum_on_kpa, vacuum_off_kpa, vacuum_ramp_s)
```

`config/store.py`: `load_config`, `save_config` (ghi nguyên tử, sao lưu, migration).

### 3.5 `hal/base.py` — `MotionDriver` (Protocol)

10 phương thức: `connect, disconnect, is_connected, home, move, wait_motion_done,
get_position, set_actuator, read_sensor, emergency_stop`.
Cài đặt: `SimMotionDriver` (mô phỏng nội bộ), `GcodeMotionDriver` (serial/socket),
`SimLabMotionDriver` (trong `pnp_app`).

### 3.6 `services/machine_controller.py` — `MachineController`

```python
MachineController(driver, cfg, bus)
start() / stop()
connect() / disconnect() / home() / jog(axis, delta_mm) / move_to(targets, speed_factor)
set_actuator(name, on) / read_sensor(name)      # -> Future
estop() / reset()
state -> MachineState ; simulation -> SimulationControls | None
```

Luồng worker riêng; watchdog `motion.watchdog_s`; **luật an toàn**: chưa home thì jog bị
chặn (E201), jog/move X/Y tự nâng Z lên `safe_z_mm` trước, soft limit E202, E-STOP chốt
trạng thái + tắt mọi van + xả hàng đợi. Tự kết nối lại theo `motion.reconnect_interval_s`.

### 3.7 `ui/qt_bridge.py` — `QtEventBridge`

```python
QtEventBridge(bus)   # signals: state_changed(str), position_changed(dict),
                     #          io_changed(dict), error_raised(str, str)
close()              # hủy đăng ký
```

`ui/machine_page.py`: `MachinePage(controller, cfg, bridge)` — chỉ gọi controller, không tự
tạo driver.

### 3.8 `ui/theme.py` — theme dùng chung

`apply_theme(app)` áp stylesheet sáng cho cả ba cửa sổ: nền `#f5f7fa`, khung bo góc,
nút chính `#1565c0` (objectName `primary`), E-STOP `#c62828` (objectName `danger`),
thanh bên `QListWidget#sidebar` có mục chọn nổi bật. Icon lấy từ bộ chuẩn Qt
(`QStyle.StandardPixmap`), không cần file ảnh.

---

## 4. `src/pnp_simlab` — Bàn giả lập

### 4.1 `model/layout.py` — `Layout`

```python
Layout(name, seed, camera_render: "2d"|"3d", components: list[Component])
Layout.load(path) / save(path) / by_kind(kind)
```

### 4.2 `model/components.py` — 15 loại bộ phận

`work_area, gantry, head, nozzle_tip, camera_top, camera_bottom, feeder_rail, tape_feeder,
strip_feeder, ic_tray, pcb_table, nozzle_changer, reject_bin, vacuum_pump, safety`.

`ComponentBase` có `id, x_mm, y_mm, model_source` — `"procedural"` hoặc
`ModelSourceSpec(file, scale, offset_mm, rotation_deg, material_override)`.

### 4.3 `model/config_bridge.py`

`layout_to_config(layout) -> MachineConfig` (trục X/Y/Z1/Z2/A/B, soft limit, nozzle,
actuator, sensor, safe_z) và `config_to_layout(cfg) -> Layout`.

`model/validation.py`: `validate_layout(layout) -> list[Issue(code, message, fix)]`.

### 4.4 `engine/world.py` — `World`

```python
World(layout)
start_move(targets, feedrate_mm_s=None) / home(axes=None) / update()
moving() / motion_remaining_s() / get_position()
set_actuator(name, on) / read_sensor(name) / pressure_snapshot() / update_pressures(dt)
feed(feeder_id, mm=None) / clear_feeder(feeder_id)
emergency_stop() / reset()
```

Trạng thái: `axes: dict[str, float]`, `actuators`, `nozzles: dict[str, NozzleState]`,
`feeders: dict[str, FeederState]`, `placements: list[PlacementResult]`,
`events: EventLog`, `clock: SimClock`, `homed`, `estop`.

Lỗi: `SoftLimitError(axis)`, `EstopError`, `HomeSwitchError(axis)`,
`FeederJamError(id)`, `FeederEmptyError(id)`.

`engine/clock.py`: `SimClock` — `speed, sim_time, paused`; `advance()`, `advance_by(dt)`,
`pause/resume/step/reset`. `engine/kinematics.py`: `TrapezoidProfile`, `MultiAxisMove`.
`engine/events.py`: `EventLog.add(sim_time, category, message)`, `to_csv`, `to_json`.

### 4.5 `servers/` — `SimContext` và các server

```python
SimContext(layout)
world -> World          # dựng trễ ở lần truy cập đầu
firmware -> GcodeFirmware
faults -> FaultManager
load(layout) / loaded
```

- `LineServer` — G-code TCP **5555** (G28 home, G0 move, M400 wait, M114 position,
  M112 estop, M115 firmware).
- Feeder server **5556**, camera HTTP **8765**.

### 4.6 `view3d/` — cảnh 3D (không phụ thuộc Qt)

**`scene.py`** — `Layer(FRAME, MOTION, HEAD, FEEDER, PCB, COVER, HELPERS)`;
`SceneNode(name, parent, layer, meshes, detail_meshes, local_matrix, visible)`;
`SceneGraph`: `add_node, add_mesh, add_detail_mesh, set_local_matrix, node, world_matrix,
nodes, nodes_in_layer, __contains__`; `translation/rotation_x/y/z/compose`;
`add_kinematic_chain(graph, nozzle_count)` — **nhánh**: `z1/z2` là con của `head`,
`rotate_*` con của `z*`, `nozzle_tip_*` con của `rotate_*`, `component_*` con của
`nozzle_tip_*`.

**`builder.py`** — `build_scene(layout) -> SceneGraph`. Hằng chiều cao: `HEAD_Z_MM=120`,
`GANTRY_Z_MM=60`, `BEAM_Z_MM=90`, `NOZZLE_HANG_MM=10`. Helper `_add_model_source` thay
hình thủ tục bằng GLB khi bộ phận có `model_source`.

**`animator.py`** — `Snapshot(axes, actuators, nozzle_parts, feeder_advance, placements,
sim_time)`; `Animator(graph, nozzle_count=2, pcb_origin_mm=(0,0), pcb_top_z_mm=1.6)`;
`update(snapshot, dt=0.1)` nội suy trục, đặt linh kiện trên nozzle, gộp linh kiện đã đặt
vào node `placed_parts` (chỉ dựng lại khi số lượng đổi).

**`collision.py`** — `Box3D`, `head_volume`, `obstacles_from_graph` (loại node động dưới
`head` và `placed_parts`), `placement_obstacles`, `head_z_range`,
`CollisionChecker.check/sweep`, `report_collision(events, sim_time, names)`.

**`materials.py`** — bảng vật liệu PBR + `material_kwargs(name)`.

**`assets.py`** — `ModelSource(file, scale, offset_mm, rotation_deg, material_override)`;
`ModelCache(root=None)` — `resolve, load, load_parts, clear`; cache theo (đường dẫn, mtime);
`load_parts` giữ **vật liệu từng phần** của GLB; tự phát hiện file VTK (`asset.generator ==
"VTK"`) để xoay 90° — GLB của trimesh đọc đúng ngay.

**`recorder.py`** — `Recorder`: `capture_png`, `start_sequence`, `stop_sequence`,
`capture_frame`; `FRAME_RATE = 10`.

**`geometry/`** — `extrusion` (nhôm định hình có rãnh T), `ballscrew` (`threaded_shaft`),
`nozzle`, `feeder` (`feeder_label`), `camera`, `head`, `packages`
(`PACKAGE_SIZES_MM`, `package_kind_for`), `misc`.

### 4.7 `ui/` — giao diện SimLab

**`simlab_page.py`** — `SimLabPage(layout, parent=None, context=None)`; signals
`status_message(str)`, `sim_status(str)`; `stop()`. Nhận `context` từ ngoài để dùng chung
world với app thống nhất.

**`main_window.py`** — `MainWindow(layout)` vỏ mỏng quanh `SimLabPage` + delegation cho test.

**`view3d_widget.py`** — `View3DWidget(layout)`; signal `component_selected(str)`.
`rebuild, update_from_world, set_view, set_layer_visible, set_lod, select_component,
record_frame, capture_png, toggle_recording, set_measure_mode, set_section_*,
add_trail_point, clear_trails`. Hằng chống nhấp nháy: `FPS_LOW=20`, `FPS_HIGH=40`,
`LOD_SAMPLES=10`, `LOD_COOLDOWN_S=2.0`, `TRAIL_MIN_STEP_MM=0.5`.

**`run_panel.py`** — `RunPanel(context, layout_getter)`: bật server, chạy/tạm dừng/từng
bước/reset, tốc độ, seed, cổng; **timer 50 ms tick world** (`world.update()`).

**Khác** — `fault_panel.py` (tiêm lỗi), `camera_view.py`, `plots.py`, `results_view.py`,
`trace_view.py`, `property_editor.py`, `palette.py`, `model_gen_dialog.py` (hộp thoại sinh
mô hình, chạy `tools/pnp_models` trong QThread).

### 4.8 `render/` — ảnh camera

`camera_render.py` (render 2D bằng OpenCV) và `camera_render3d.py`
(`CameraRenderer3D.render_top/render_bottom` — render cảnh 3D bằng pyvista off-screen,
dùng khi layout đặt `camera_render: "3d"`); `shapes.py` — hình vẽ cho ảnh 2D.
`emulators/camera_service.py` gọi renderer này cho server camera HTTP 8765.

---

## 5. `tools/pnp_models` — Sinh mô hình 3D

### 5.1 CLI — `gen_models.py`

> **Lưu ý Python 3.13:** `gen_models.py` cần `shapely`. `.venv` hiện có của máy dev mang bản build
> cp312 của shapely nên lỗi khi import trên 3.13; sửa bằng
> `.venv\Scripts\python.exe -m pip install --force-reinstall --no-cache-dir shapely` (PyPI có bánh xe
> cp313 từ shapely 2.0.6; CI cài mới nên không gặp lỗi). Bộ model theo hồ sơ máy dùng
> `tools/pnp_models/profile_models.py`, chỉ cần trimesh.

```powershell
python tools/pnp_models/gen_models.py --group G1 --check --preview
python tools/pnp_models/gen_models.py --only head/nozzle_juki_503 --check
python tools/pnp_models/gen_models.py --group ALL --check --preview --zip
python tools/pnp_models/gen_models.py --group G7 --overlap
```

Tùy chọn: `--group G0..G7|ALL`, `--only <id>`, `--lod chuan,hd`, `--check`, `--preview`,
`--gltf-std`, `--zip`, `--overlap`, `--all`.

`main.py` — GUI PyQt6 (mặc định) hoặc menu chữ `--cli`; `gui.py` — wrapper mở
`ModelGenDialog` của app; `attach_to_layout.py` — gắn `model_source` vào layout có sẵn.

### 5.2 `lib/`

- `primitives.py` — `beveled_box, cylinder, tube, extrude_profile, revolve,
  helical_thread, hole_array, arrow, merge, bbox_of`.
- `materials.py` — bảng vật liệu (12 chuẩn + vật liệu phụ).
- `export.py` — `PartNode(node, mesh, material)`;
  `ModelSpec(id, ten, dot, nhom, kieu_goc, goc, truc, chuyen_dong, simlab_node, anchors,
  vat_lieu, extra_materials, params, nguon_kich_thuoc, assumptions, expected_bbox,
  standard, hd, catalog_checks)`; `export_model, manifest_entry, write_manifest,
  write_layout_snippet`.
- `checks.py` — `run_checks(spec, output_dir) -> list[CheckResult]`, `print_results`;
  ngân sách tam giác `TRIANGLE_BUDGET` (20k/200k) và `BIG_ASSEMBLY_BUDGET` (60k/200k cho
  head/feeder/motion/preview).
- `preview.py` — ảnh iso từng mô hình + contact sheet từng đợt.

### 5.3 `parts/`

Mỗi module một nhóm, hàm `build_all(cfg) -> list[ModelSpec]`:
`frame, motion, motors, head, vision, feeder, fixture, auxiliary, assembly, helper`.

### 5.4 `config/pnp_models_config.yaml`

Toàn bộ tham số kích thước (khung, hành trình, ray, vít me, động cơ, nozzle, camera,
feeder, khay, phụ trợ). Mỗi giá trị có comment "mặc định — sửa cho khớp layout/hàng thật".

### 5.5 Quy ước hình học

- Đơn vị **mm**, hệ tay phải, **Z hướng lên**; GLB ghi theo quy ước SimLab (mm, Z-up) để
  SimLab dùng `scale 1.0`; `--gltf-std` ghi thêm bản mét/Y-up.
- Gốc `may_home` (cụm máy, tọa độ máy ở home) hoặc `cuc_bo` (bộ phận dùng nhiều lần).
- `anchors` chính xác ±0.01 mm; anchor ảo (ví dụ `focus_point`) đánh dấu `virtual: true`.
- Mỗi mô hình: `<id>.glb` (Chuẩn), `<id>_hd.glb` (Chi tiết), `<id>.stl` (nhị phân, gộp).

---

## 6. Hợp đồng dữ liệu

### 6.1 Layout YAML (`simlab_layouts/*.yaml`)

```yaml
name: co_ban_2_nozzle
seed: 1
camera_render: "2d"          # hoặc "3d"
components:
  - id: f1
    kind: tape_feeder
    x_mm: 40.0
    y_mm: 340.0
    slot: 0
    rail_id: rail
    width_mm: 8
    model_source:            # tuỳ chọn; bỏ trống = hình thủ tục
      file: feeder/feeder_elec_8.glb
      scale: 1.0
      offset_mm: [0.0, 0.0, 0.0]
      rotation_deg: [0.0, 0.0, 0.0]
      material_override: null
```

### 6.2 `model_source`

| Trường | Ý nghĩa |
|---|---|
| `file` | đường dẫn trong `assets/models/` (GLB/STL) |
| `scale` | hệ số tỉ lệ, mặc định 1.0 |
| `offset_mm` | dịch sau khi nạp (mm) |
| `rotation_deg` | xoay X/Y/Z (độ) |
| `material_override` | tên vật liệu thắng mọi vật liệu gốc |

### 6.3 `assets/models/manifest.yaml`

Mỗi mô hình một mục: `id, ten, dot, nhom, files{glb, glb_hd, stl}, kieu_goc, goc, truc,
chuyen_dong, simlab_node, bbox_mm, anchors, vat_lieu, extra_materials, params,
nguon_kich_thuoc, assumptions, tam_giac, model_source`.

### 6.4 EventBus topics

| Topic | Payload |
|---|---|
| `machine.state` | `{state: str}` |
| `machine.position` | `{position: dict[str, float]}` |
| `machine.io` | trạng thái van/cảm biến |
| `machine.error` | `{code: str, detail: str}` |

### 6.5 G-code (TCP 5555)

`M115` firmware, `G28` home, `G0` move, `M400` wait, `M114` position, `M112` estop.

---

## 7. Luồng chính

### 7.1 Khởi động app

```
main() → Layout.load → UnifiedWindow
  → SimContext(layout) + dựng world
  → layout_to_config → MachineConfig
  → EventBus → SimLabMotionDriver → MachineController → QtEventBridge → JobRunner
  → 11 trang + thanh trạng thái + E-STOP
  → controller.start()
```

### 7.2 Điều khiển máy

```
MachinePage "Kết nối" → controller.connect() → Future
  → worker thread → driver.connect() → state CONNECTED
  → bus.publish(machine.state) → QtEventBridge.state_changed → nhãn UI
Jog: controller.jog("X", 1.0) → luật an toàn (home? safe-Z?) → driver.move
  → world.start_move → RunPanel timer tick world → 3D update_from_world
```

### 7.3 Mô phỏng

```
RunPanel "Bật server" → LineServer TCP 5555 (G-code)
RunPanel "Chạy" → timer 50 ms → world.update() → placements/events
  → View3DWidget.update_from_world (animator + va chạm + render khi đổi trạng thái)
```

### 7.4 Sinh mô hình → 3D

```
Nút "Sinh mô hình 3D" → ModelGenDialog → QThread → gen_models.main()
  → GLB/STL + manifest + preview vào assets/models/
  → generation_finished → view3d.rebuild(layout) → ModelCache nạp file mới
```

---

## 8. Điểm mở rộng

| Muốn thêm | Làm gì |
|---|---|
| Trang thanh bên mới | Tạo `QWidget` trong `pnp_app/ui/`, thêm vào nhóm phù hợp trong `SIDEBAR_GROUPS` (`pnp_app/ui/sidebar.py`; `SIDEBAR_ITEMS` sinh tự động) và dict `page_widgets` trong `unified_window.py` |
| Loại bộ phận SimLab mới | Pydantic model trong `components.py` + thêm vào union `Component` + nhánh dựng trong `builder.py` + mục palette |
| Mô hình 3D mới | Module trong `tools/pnp_models/parts/`, đăng ký nhóm trong `gen_models.py`, chạy `--check` |
| Driver mới | Implement `MotionDriver` (10 phương thức), truyền vào `MachineController` |
| Vật liệu mới | Thêm vào `view3d/materials.py` (SimLab) và `tools/pnp_models/lib/materials.py` (tool) |

---

## 9. Kiểm thử

- `tests/conftest.py`: `QT_QPA_PLATFORM=offscreen`; fixture `base_layout` (layout nhỏ hợp lệ).
- `tests/sim/`: engine, servers, UI SimLab, `view3d/` (scene, builder, animator, collision,
  geometry, assets, widget); thêm `test_builder_model_source.py` (5 — nối GLB qua
  `model_source`), `test_ui_view3d_collision.py` (4 — va chạm cấp widget),
  `test_ui_model_gen_dialog.py` (8 — hộp thoại sinh mô hình).
- `tests/app/`: `test_simlab_driver.py` (9), `test_unified_window.py` (7),
  `test_pages.py` (11).
- Tổng: xem dòng "Cập nhật" đầu file; toàn bộ suite ~2 phút 40 giây (Windows, offscreen). Kiểm
  thứ tự độc lập: `PNP_TEST_SHUFFLE=<seed> pytest -q` xáo trộn thứ tự test. Chạy: `pytest -q`; lint: `ruff check src tests`;
  kiểu: `mypy src`.

**Chính sách mypy:** `strict = true` cho toàn bộ `src`, trừ các gói UI
(`pnp_studio.ui.*`, `pnp_simlab.ui.*`, `pnp_app.ui.*`) — stub PyQt6 dùng `typing.Self`
cho `parent` và đòi `arguments` cho `pyqtSignal` nhiều tham số, nên UI được kiểm bằng
pytest-qt thay vì mypy (khai báo trong `pyproject.toml`). Code không phải UI phải sạch
mypy; các chỗ pyvista trả `Any` (`merge`, `extrude`, `json.loads`) được bọc `cast`.

**Cảnh báo runtime:** đã sửa `stepMode=True` deprecated trong `results_view.py` (đổi sang
`stepMode="center"`, đúng chuẩn pyqtgraph cho dữ liệu histogram dạng edges/counts).

---

## 10. Bẫy kỹ thuật (gotchas)

1. **Hai world khác nhau**: `SimLabPage` phải nhận `context` từ ngoài. Nếu để page tự tạo
   `SimContext`, driver và view 3D dùng hai world khác nhau → jog không thấy, home treo.
2. **World phải dựng sớm**: `UnifiedWindow` gọi `_ = self.context.world` khi khởi động;
   nếu không, timer RunPanel bỏ qua mọi tick.
3. **GLB trimesh vs VTK**: GLB của tool đọc đúng ngay; chỉ file VTK `export_gltf` cần xoay
   90° — loader tự phát hiện qua `asset.generator == "VTK"`.
4. **`add_mesh(name=...)` ghi đè actor trùng tên** — view 3D dùng tên duy nhất
   `f"{node.name}#{index}"`.
5. **pyvista picking**: `disable_picking()` trước `clear()` và trước mỗi lần bật lại; sự
   kiện thả chuột gắn vào interactor style để gỡ được observer.
6. **Hộp thoại lỗi không được modal** trong `UnifiedWindow._on_error`.
7. **`MachineController` không có thuộc tính `cfg` công khai** — các trang nhận `cfg` tường minh.
8. **Console Windows cp1252**: script in tiếng Việt cần
   `sys.stdout.reconfigure(encoding="utf-8", errors="replace")`.
9. **CLI tương tác**: không chạy qua shell nền (không có stdin) — dùng GUI hoặc
   `cmd //c start` mở cửa sổ thật.
10. **`world.reset()` thay `__dict__`**: view 3D phát hiện qua `world is not self._last_world`
    hoặc `sim_time` lùi.

---

## 11. Việc còn lại

Đã xong trong đêm 2026-12-14 (xem [CHAY_DEM_LOG.md](CHAY_DEM_LOG.md)): thư viện gắn
footprint vào job, biểu đồ CPH ở Báo cáo, feeder nạp linh kiện, bảo trì xuất CSV, job
nhập từ CSV, CPH + tỉ lệ lỗi ở Bảng điều khiển, chạy kịch bản trong SimLab, hiệu chuẩn
đo tự động qua camera.

| Ưu tiên | Việc |
|---|---|
| Cao | Commit các thay đổi còn lại của phiên trước (3D, mô hình, app thống nhất, giao diện) |
| Cao | Chạy `/security-review` trước phát hành |
| Trung bình | Job từ file CAD/BOM (hiện CSV) |
| Trung bình | Feeder: kiểm tra băng tự động |
| Thấp | Báo cáo: biểu đồ năng suất nâng cao |

Kế hoạch chạy đêm: [KE_HOACH_CHAY_DEM.md](KE_HOACH_CHAY_DEM.md).
