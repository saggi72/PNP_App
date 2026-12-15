# MS PnP Studio — app thống nhất (máy + SimLab)

Phần mềm điều khiển máy gắp-đặt linh kiện SMD (PNP) tự thiết kế, gộp chung với bàn
giả lập SimLab trong **một cửa sổ**: thanh bên điều khiển máy, trang **SimLab** chứa
mặt bằng 2D, view 3D, engine và server. Trang **Máy** điều khiển trực tiếp world của
SimLab — không qua TCP. Camera, hiệu chuẩn, feeder và job chưa có.

## Yêu cầu

- Windows, Python 3.12, Git for Windows.
- Không cần phần cứng: driver mô phỏng (`sim`) chạy được ngay.

## Cài đặt

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev,sim,models]"
```

## Chạy

Cách nhanh nhất: bấm đúp **`run.bat`** (tự tạo `.venv` và cài thư viện nếu chưa có).

Hoặc bằng PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\run.ps1            # mở app thống nhất
powershell -ExecutionPolicy Bypass -File .\run.ps1 --layout simlab_layouts\co_ban_2_nozzle_glb.yaml
```

Hướng dẫn vận hành chi tiết: [HUONG_DAN_VAN_HANH.md](HUONG_DAN_VAN_HANH.md).
Hướng dẫn app thống nhất: [docs/user/unified_app.md](docs/user/unified_app.md).
**Đặc tả kỹ thuật (bàn giao dev): [docs/BAN_GIAO.md](docs/BAN_GIAO.md)** — kiến trúc,
API từng gói, hợp đồng dữ liệu, luồng chính, điểm mở rộng và bẫy kỹ thuật.

Trong giao diện: trang **Máy** → **Kết nối** → **Home** → jog từng trục; chuyển trang
**SimLab** để xem đầu máy chuyển động trong tab 3D. Nút **E-STOP** đỏ luôn hiển thị ở
thanh công cụ.

## Kiểm tra

```powershell
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m mypy src
.venv\Scripts\python.exe -m pytest -q
```

Hoặc chạy gộp: `powershell -ExecutionPolicy Bypass -File tools\check.ps1`.

## Cấu trúc

```text
src/pnp_app/      # app thống nhất: cửa sổ, driver cầu nối SimLab
├── hal/         # SimLabMotionDriver (MotionDriver trên world của SimLab)
└── ui/          # UnifiedWindow (thanh bên + MachinePage + SimLabPage)
src/pnp_studio/
├── core/        # mã lỗi, EventBus, máy trạng thái, thư mục dữ liệu, logging
├── config/      # schema pydantic, đọc/ghi/sao lưu/migration, default_machine.yaml
├── domain/      # Location
├── transport/   # Transport (Protocol), serial (COM và socket://), loopback
├── hal/         # MotionDriver (Protocol), driver mô phỏng, driver G-code
├── services/    # MachineController (luồng worker, luật an toàn, tự kết nối lại)
└── ui/          # QtEventBridge, MainWindow, MachinePage (PyQt6 chỉ ở đây)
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
