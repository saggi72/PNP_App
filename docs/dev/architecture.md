# Kiến trúc phần nền

## 5 lớp và chiều phụ thuộc

```text
ui → services, core, config
services → hal, domain, config, core
hal → transport, config, core
transport → core
domain → core
config → core
```

Không có chiều ngược lại. Chỉ `ui/` được import PyQt6.

| Lớp | Nội dung |
| --- | --- |
| `core` | `errors`, `events`, `state_machine`, `paths`, `logging_setup` |
| `config` | `schema` (pydantic v2), `store` (đọc/ghi/sao lưu/migration), `default_machine.yaml` |
| `domain` | `geometry.Location` |
| `transport` | `base.Transport` (Protocol), `serial_transport`, `loopback` |
| `hal` | `base.MotionDriver` (Protocol), `sim_driver`, `gcode_driver` |
| `services` | `machine_controller.MachineController` |
| `ui` | `qt_bridge`, `main_window`, `machine_page` |

## Luồng dữ liệu

1. UI gửi lệnh qua `MachineController` (mọi hàm public trả `Future`, chạy trong luồng worker).
2. Worker gọi driver (`MotionDriver`) → transport → phần cứng hoặc simulator.
3. Kết quả và sự kiện được publish lên `EventBus` với các topic chuẩn:
   `machine.state`, `machine.position`, `machine.io`, `machine.error`.
4. `QtEventBridge` đổi sự kiện thành Qt signal để widget cập nhật trên luồng UI.

## Máy trạng thái

`DISCONNECTED → CONNECTED → HOMING → IDLE ⇄ RUNNING ⇄ PAUSED`, thêm `DISCONNECTED` từ
`CONNECTED`/`IDLE`. Mọi trạng thái đều có thể chuyển sang `ERROR` hoặc `ESTOP`.
`ERROR` và `ESTOP` là trạng thái chốt: chỉ thoát bằng `reset(connected)` →
`CONNECTED` nếu còn kết nối, ngược lại `DISCONNECTED`. Chuyển sai ném `PnpError` E204.

## Luật an toàn của MachineController

1. Chưa home thì không chuyển động (E201); trạng thái không cho phép → E204.
2. Kiểm tra soft limit trước khi gửi lệnh (E202).
3. `move_to`/`jog` có X hoặc Y → nâng mọi trục Z lên `safe_z_mm` và chờ xong trước.
4. Mọi `PnpError` trong worker → tắt pump và mọi van, chuyển `ERROR`,
   publish `machine.error {code, detail}`.
5. Watchdog: driver không phản hồi quá `motion.watchdog_s` → xử lý như E102.
6. `estop()` chạy ngay từ mọi luồng: `driver.emergency_stop()`, tắt mọi actuator,
   chuyển `ESTOP`, hủy các lệnh đang chờ trong hàng đợi.

## Quy ước

- Đơn vị: mm, mm/s, mm/s², độ, giây, kPa. Tọa độ hiển thị 3 chữ số thập phân.
- Mọi chuỗi lệnh G-code và regex phản hồi nằm trong `default_machine.yaml`, không viết cứng.
- Lỗi ném `PnpError` với `ErrorCode`; nội dung tiếng Việt trong `ERROR_CATALOG`.
