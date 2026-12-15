# MS PnP Studio — phần mềm vận hành máy gắp-đặt (PnP)

Phần mềm điều khiển máy gắp-đặt linh kiện SMD tự thiết kế, trong **một cửa sổ** (app thống nhất
`src/pnp_app`). Máy thật nối qua **driver G-code** (Marlin, Duet/RepRapFirmware, GRBL) theo
**hồ sơ máy**; **SimLab** (bàn giả lập 2D/3D) chỉ là một driver để thử khi chưa có máy.

Điểm chính:

- **Trang Vận hành** — màn hình vận hành chính kiểu HMI: bản đồ bàn máy, camera trực tiếp, nhật ký
  G-code, danh sách linh kiện (nạp KiCad .pos/CSV), DRO, jog, bơm hút/thổi/đèn, chạy tự động / từng con.
- **Hồ sơ máy**: cổng serial, firmware, trục, nozzle, van, cảm biến, camera, bộ nozzle tip; đổi hồ sơ
  an toàn, giao diện trục tự dựng lại.
- **An toàn**: E-STOP (nút + phím Esc), vai trò Vận hành/Kỹ sư (PIN băm), xác nhận trước lệnh nguy
  hiểm, giới hạn mềm kiểm trước khi gửi, lần đầu nối máy thật chạy 20 % tốc độ + chạy khô.
- **Quy trình**: wizard Chuẩn bị chạy, căn chỉnh fiducial, panel N×M, kiểm tra chân không, quản lý
  nozzle tip, nhắc bảo trì, nhật ký ca, lịch sử lỗi, sao lưu/khôi phục dữ liệu.

## Yêu cầu

- Windows 10/11, Python 3.13 (3.12 vẫn chạy), Git for Windows.
- Không cần phần cứng: hồ sơ **SimLab** chạy ngay. Máy thật: cổng COM/USB tới bo Marlin/Duet/GRBL;
  camera USB tùy chọn (OpenCV).

## Cài đặt

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev,sim,models]"
```

## Chạy

Bấm đúp **`run.bat`** (tự tạo `.venv` và cài thư viện nếu chưa có), hoặc:

```powershell
powershell -ExecutionPolicy Bypass -File .\run.ps1
powershell -ExecutionPolicy Bypass -File .\run.ps1 --layout simlab_layouts\co_ban_2_nozzle_glb.yaml
```

Lần đầu: trang **Vận hành** → **Kết nối** → **HOME** → **Tải mẫu PCB** → **Chạy tự động**. Với máy
thật: Kỹ sư (nút "Mở khóa Kỹ sư", PIN mặc định 1234 — đổi ngay ở **Cài đặt**) tạo hồ sơ ở **Hồ sơ
máy**, chọn cổng COM ở trang Vận hành, kết nối và xác nhận "Máy thật".

Tài liệu:

- Hướng dẫn vận hành: [HUONG_DAN_VAN_HANH.md](HUONG_DAN_VAN_HANH.md)
- App thống nhất (từng trang): [docs/user/unified_app.md](docs/user/unified_app.md)
- Đặc tả kỹ thuật, bàn giao dev: [docs/BAN_GIAO.md](docs/BAN_GIAO.md)
- Thay đổi: [CHANGELOG.md](CHANGELOG.md)

## Kiểm tra

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m mypy src
.venv\Scripts\python.exe -m pytest -q          # ~3 phút, không cần máy thật
```

Hoặc gộp: `powershell -ExecutionPolicy Bypass -File tools\check.ps1`. Test không bao giờ mở cổng
serial thật (dùng `LoopbackTransport` + firmware giả). `PNP_TEST_SHUFFLE=<seed>` chạy test theo thứ
tự ngẫu nhiên.

## Cấu trúc

```text
src/pnp_app/        # app thống nhất
├── ui/             # UnifiedWindow và các trang (Vận hành, Chạy, Job, Hồ sơ máy, Cài đặt, ...)
├── hal/            # SimLabMotionDriver (driver trên world của SimLab)
└── *.py            # logic thuần không Qt: hmi, camera, alignment, panelize, kicad_pos, nozzles,
                    # readiness, shift_log, backup, pin, prefs, machine_tools, run_options, ...
src/pnp_studio/
├── core/           # mã lỗi, EventBus, máy trạng thái, thư mục dữ liệu, ghi tệp nguyên tử
├── config/         # schema, hồ sơ máy (profile.py, profile_store.py)
├── transport/      # serial (COM, socket://), loopback, liệt kê cổng
├── hal/            # MotionDriver, driver G-code + dialect Marlin/Duet/GRBL
├── services/       # MachineController (luồng worker, luật an toàn, tự kết nối lại)
├── testing/        # FakeFirmware cho test
└── ui/             # theme sáng/tối, QtEventBridge, MachinePage
src/pnp_simlab/     # bàn giả lập (xem dưới)
tools/pnp_models/   # sinh model 3D (profile_models.py chỉ cần trimesh)
```

## MS PnP SimLab — bàn giả lập kéo thả

`src/pnp_simlab` là ứng dụng giả lập phần cứng: kéo thả cụm máy lên mặt bằng, chỉnh thông số,
chạy mô phỏng, rồi để MS PnP Studio kết nối qua `socket://127.0.0.1:5555` giống bo thật.
Có server feeder (5556), camera HTTP (8765), tiêm lỗi, đồ thị và kịch bản tự động.

```powershell
.venv\Scripts\python.exe -m pip install -e ".[sim]"
.venv\Scripts\python.exe -m pnp_simlab gui --layout simlab_layouts\co_ban_2_nozzle.yaml
.venv\Scripts\python.exe -m pnp_simlab serve --layout simlab_layouts\co_ban_2_nozzle.yaml --headless
.venv\Scripts\python.exe -m pnp_simlab run-scenario scenarios\smoke.yaml --report reports
```

Hướng dẫn: [docs/user/simlab.md](docs/user/simlab.md),
[docs/user/simlab_3d.md](docs/user/simlab_3d.md) (tab 3D).
Kiến trúc: [docs/dev/simlab_architecture.md](docs/dev/simlab_architecture.md).

Tài liệu thêm: [docs/dev/architecture.md](docs/dev/architecture.md),
[docs/user/quick_start.md](docs/user/quick_start.md).
