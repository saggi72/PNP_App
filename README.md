# MS PnP Studio — phần nền

Phần mềm điều khiển máy gắp-đặt linh kiện SMD (PNP) tự thiết kế. Giai đoạn này là **phần nền**:
lõi, cấu hình, mô hình miền, transport, HAL (driver mô phỏng và driver G-code), bộ điều khiển máy
và giao diện tối thiểu để chạy thử với simulator. Camera, hiệu chuẩn, feeder và job chưa có.

## Yêu cầu

- Windows, Python 3.12, Git for Windows.
- Không cần phần cứng: driver mô phỏng (`sim`) chạy được ngay.

## Cài đặt

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

## Chạy

Cách nhanh nhất: bấm đúp **`run.bat`** (tự tạo `.venv` và cài thư viện nếu chưa có).

Hoặc bằng PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\run.ps1            # mở giao diện với simulator
powershell -ExecutionPolicy Bypass -File .\run.ps1 --version  # in phiên bản
```

Hướng dẫn vận hành chi tiết: [HUONG_DAN_VAN_HANH.md](HUONG_DAN_VAN_HANH.md).

Với driver `sim`, trang **Máy** có nhóm **Giả lập** để thử lỗi (mất kết nối, timeout,
home thất bại, hút không đạt) và chỉnh tốc độ mô phỏng — tiện thử UX không cần phần cứng.

Trong giao diện: chọn driver `sim` → **Kết nối** → **Home** → jog từng trục.
Nút **E-STOP** đỏ luôn hiển thị ở thanh công cụ.

## Kiểm tra

```powershell
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m mypy src
.venv\Scripts\python.exe -m pytest -q
```

Hoặc chạy gộp: `powershell -ExecutionPolicy Bypass -File tools\check.ps1`.

## Cấu trúc

```text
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

Hướng dẫn: [docs/user/simlab.md](docs/user/simlab.md).
Kiến trúc: [docs/dev/simlab_architecture.md](docs/dev/simlab_architecture.md).

Tài liệu thêm: [docs/dev/architecture.md](docs/dev/architecture.md),
[docs/user/quick_start.md](docs/user/quick_start.md).
