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
- Tài liệu: README, kiến trúc, hướng dẫn nhanh, hướng dẫn vận hành.
