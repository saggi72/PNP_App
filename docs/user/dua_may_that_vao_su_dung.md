# Đưa máy thật vào sử dụng

Quy trình cho **Kỹ sư** khi nối app với một máy pick-and-place thật lần đầu (hoặc sau khi thay
bo điều khiển/firmware). Làm đúng thứ tự; mỗi bước chỉ qua khi bước trước đạt. Luôn có một người
đứng cạnh nút E-STOP **phần cứng** của máy — E-STOP trên màn hình chỉ là lệnh phần mềm.

## Bước 1 — Kiểm tra cơ khí và điện (máy tắt nguồn)

- [ ] Các trục di chuyển bằng tay nhẹ, không kẹt; dây đai căng, vít siết chặt.
- [ ] Công tắc hành trình (endstop) gắn chắc, bấm thử nghe/thấy đèn báo.
- [ ] Không có dụng cụ, linh kiện rơi trên bàn máy và đường chạy.
- [ ] Nguồn đúng điện áp; nối đất; E-STOP phần cứng cắt được nguồn động cơ.
- [ ] Bơm chân không, ống hút, van nối đúng; nozzle đã lắp.
- [ ] Cáp USB nối máy tính ↔ bo điều khiển, không chung đường với dây động cơ.

## Bước 2 — Cấu hình hồ sơ G-code

1. Mở chế độ Kỹ sư (PIN). Trang **Hồ sơ máy** → tạo hồ sơ mới từ mẫu G-code.
2. Điền:
   - **Firmware** (`flavor`): `marlin`, `duet` hoặc `grbl` — chọn sai thì app hiểu sai phản hồi.
   - **Cổng COM** và **baud** (Marlin thường 115200 hoặc 250000; GRBL 115200).
   - **Trục**: chữ G-code (`X`, `Y`, `Z`, `A`…), `min_mm`/`max_mm` (= **giới hạn mềm**, đặt hẹp hơn
     hành trình cơ khí vài mm), tốc độ tối đa, gia tốc.
   - **Nozzle**: trục Z, trục xoay, van hút/thổi, cảm biến áp suất, độ lệch so với nozzle 1.
   - **Độ cao an toàn** `safe_z_mm`: các trục Z lên độ cao này trước mỗi lần di chuyển XY.
3. Lưu, rồi chọn hồ sơ đó ở ô **Hồ sơ** đầu cửa sổ.

### Bảng lệnh theo dialect

App chọn lệnh theo `flavor`; không cần gõ tay:

| Việc | Marlin | Duet (RepRapFirmware) | GRBL |
| --- | --- | --- | --- |
| Hỏi firmware | `M115` | `M115` | `$I` |
| Home | `G28` | `G28` | `$H` |
| Di chuyển | `G0` | `G1` | `G0` |
| Chờ chuyển động xong | `M400` | `M400` | `G4 P0` |
| Hỏi vị trí | `M114` | `M114` | `?` (báo cáo trạng thái, không có `ok`) |
| Dừng khẩn cấp | `M112` | `M112` | Ctrl-X (`0x18`) |
| Nhận "xong" | `ok` | `ok` | `ok` |
| Nhận "lỗi" | `Error…`, `!!` | `Error…` | `error…`, `ALARM…` |
| Đang bận (vẫn sống) | `echo:busy` | `busy` | `[MSG:…]` |
| Số dòng + checksum | Có (tuỳ chọn) | Có (tuỳ chọn) | Không |
| Đồng bộ lại sau timeout | `G4 P0` | `G4 P0` | `G4 P0` |

### Đổi bảng lệnh vào/ra trong hồ sơ

Van, bơm, đèn và cảm biến khác nhau giữa các máy nên **khai báo trong hồ sơ**, không nằm trong
dialect:

| Mục hồ sơ | Ví dụ (Marlin) | Ý nghĩa |
| --- | --- | --- |
| `outputs.pump.on` / `.off` | `M42 P8 S255` / `M42 P8 S0` | Bật/tắt bơm qua chân 8 |
| `outputs.n1_vac.on` / `.off` | `M42 P9 S255` / `M42 P9 S0` | Van hút nozzle 1 |
| `outputs.n1_blow.on` / `.off` | `M42 P10 S255` / `M42 P10 S0` | Van thổi nozzle 1 |
| `sensors.n1_pressure.command` | `M105 T0` | Lệnh đọc áp suất |
| `sensors.n1_pressure.regex` | `T0:(?P<value>-?\d+(?:\.\d+)?)` | Lấy số kPa từ phản hồi (nhóm `value`) |
| `blow_pulse_ms` | `100` | Độ dài xung thổi nhả |

Sửa ở trang **Hồ sơ máy** (hoặc file JSON trong `%APPDATA%\MSPnPStudio\profiles\`, rồi chọn lại
hồ sơ). Với GRBL dùng lệnh tương ứng của bo (ví dụ `M8`/`M9` cho coolant làm van). Sao lưu trước khi
sửa: **Cài đặt → Sao lưu**.

## Bước 3 — Thử kết nối (động cơ chưa cần chạy)

1. Bật nguồn bo, cắm USB. Trang **Vận hành** → chọn cổng → **Kết nối**, đồng ý hộp *Máy thật*.
2. Đạt khi: chip **Đã kết nối**, log hiện tên firmware. Nếu E101: sai cổng hoặc cổng đang bị chiếm.
   Nếu E103: sai baud hoặc sai `flavor`.
3. Trang **Console & vị trí**: gõ `M114` (GRBL: `?`) — phải thấy toạ độ trả về.

## Bước 4 — Jog vài mm

Khi chưa Home, app chặn jog (E201). Nếu firmware cho phép, Kỹ sư có thể kiểm tra chiều trục bằng
Console với bước nhỏ (`G91` rồi `G0 X2`, sau đó `G90`) — app vẫn kiểm giới hạn mềm theo vị trí hiện
tại. Đạt khi: mỗi trục đi **đúng chiều** và **đúng quãng** (đo bằng thước). Sai chiều → sửa firmware
(đảo chiều động cơ), sai quãng → sửa steps/mm trong firmware.

## Bước 5 — Home

Tay đặt trên E-STOP phần cứng, bấm **HOME**. Đạt khi: mọi trục chạm công tắc và dừng, chip
**Sẵn sàng**, toạ độ về giá trị `home_mm`. Nếu trục chạy ngược ra xa công tắc: E-STOP ngay, sửa chiều
home trong firmware.

## Bước 6 — Kiểm giới hạn mềm

1. Jog từng trục tới gần `max_mm` với bước 1 mm: lệnh vượt `max_mm` phải bị từ chối (E202).
2. Đo vị trí thật ở `max_mm`: còn cách giới hạn cơ khí ít nhất 2–3 mm.
3. Thử ở Console `G0 X<max+10>` → phải bị từ chối, không có lệnh nào gửi xuống máy.

## Bước 7 — Thử chân không

1. Bật bơm, bật van hút nozzle 1. Áp suất phải giảm xuống dưới ngưỡng (mặc định −30 kPa).
2. Bịt đầu nozzle bằng linh kiện: áp suất xuống sâu hơn; bỏ ra: tăng lại.
3. **Thổi nhả**: linh kiện rời nozzle. Tắt van → áp suất về gần 0.

## Bước 8 — Chạy khô

Nạp một job thật, căn fiducial, chạy với **Chạy khô** (lần đầu nối máy thật app bắt buộc chạy khô,
tốc độ 20 %). Quan sát: đi đúng feeder, đúng điểm đặt, Z không chạm mạch, không va chạm.

## Bước 9 — Job 1 linh kiện

Tạo job chỉ một dòng (một linh kiện lớn, dễ nhìn, ví dụ 1206). Bỏ **Chạy khô**, tick **Kiểm tra
chân không** và **Từng bước**. Kiểm tra linh kiện nằm đúng vị trí, đúng góc. Lệch đều → hiệu chuẩn
camera/nozzle lại ở trang **Hiệu chuẩn**.

## Bước 10 — Job đầy đủ

Kỹ sư gỡ giới hạn tốc độ (nút ở đầu cửa sổ), chạy job đầy đủ ở tốc độ vừa phải, sau đó mới tăng
tốc độ. Ghi lại thông số đã dùng vào hồ sơ và sao lưu (**Cài đặt → Sao lưu**).
