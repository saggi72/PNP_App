# Hướng dẫn vận hành — MS PnP Studio (phần nền)

Tài liệu này dành cho người vận hành máy. Giai đoạn hiện tại là **phần nền**: chạy được với
driver mô phỏng (`sim`) và driver G-code qua cổng COM. Chưa có camera, hiệu chuẩn, feeder, job.

---

## 1. Khởi động

| Cách | Lệnh |
| --- | --- |
| Bấm đúp | `run.bat` |
| PowerShell | `powershell -ExecutionPolicy Bypass -File .\run.ps1` |
| Chỉ xem phiên bản | `powershell -ExecutionPolicy Bypass -File .\run.ps1 --version` |

Lần chạy đầu, `run.ps1` tự tạo `.venv` và cài thư viện nếu chưa có (cần mạng).
Các lần sau mở thẳng giao diện.

> Nếu PowerShell báo lỗi chính sách: dùng đúng dòng lệnh có `-ExecutionPolicy Bypass` ở trên,
> hoặc bấm đúp `run.bat`.

---

## 2. Màn hình chính

```text
┌──────────────┬──────────────────────────────────────────────┐
│ Thanh bên    │  Trang nội dung                              │
│ 10 mục       │  (Máy: kết nối, home, jog, van, áp suất)     │
├──────────────┴──────────────────────────────────────────────┤
│ Thanh trạng thái: kết nối | trạng thái máy | tọa độ 6 trục  │
├─────────────────────────────────────────────────────────────┤
│ Thanh công cụ: [ E-STOP ] đỏ — luôn hiển thị                │
└─────────────────────────────────────────────────────────────┘
```

- **Thanh bên theo nhóm**: *Vận hành* (Bảng điều khiển, Chuẩn bị chạy, Job, Chạy), *Chuẩn bị*
  (Feeder, Hiệu chuẩn, Thư viện), *Bảo trì & báo cáo*, *Kỹ thuật* (Máy, SimLab), *Trợ giúp*.
  Chế độ Vận hành chỉ thấy các nhóm có trang được phép.
- **Đầu cửa sổ**: E-STOP, chip trạng thái máy lớn (màu theo trạng thái), khối tọa độ các trục,
  ô **Người vận hành**, nút **A+ Chữ lớn**, nút **☾ Tối / ☀ Sáng**, nút chế độ Kỹ sư.
- **Trước khi chạy**: mở **Chuẩn bị chạy**, làm hết 6 bước tới khi đều ✔ — nếu chưa, nút
  **Bắt đầu** ở trang Chạy bị khóa.
- **Khi có lỗi**: hộp lỗi có nút **Xem hướng dẫn**; mọi lỗi lưu trong *Lịch sử lỗi* (Trợ giúp,
  hoặc nút trên Bảng điều khiển).
- **Bảo trì**: dải cam trên Bảng điều khiển báo việc bảo trì đến hạn/sắp đến hạn; bấm để mở trang
  Bảo trì, làm xong thì ghi vào nhật ký với tên việc (ví dụ "Vệ sinh nozzle").
- **Nhật ký ca**: nhập tên ở ô Người vận hành; mỗi job được ghi lại, xem/xuất CSV ở trang Báo cáo.
- **E-STOP**: bấm bất cứ lúc nào để dừng khẩn cấp.

---

### Màn hình vận hành chính (trang "Vận hành")

Trong app thống nhất, trang **Vận hành** là nơi người vận hành làm việc hằng ngày: chọn cổng COM và
bấm **Kết nối**, **HOME**, nạp file .pos/.csv, xem bản đồ bàn máy, jog bằng các nút X±/Y±/Z±/C± với
bước 0.1–25 mm, bật/tắt bơm hút, thổi nhả, đèn camera, rồi **Chạy tự động** hoặc **Gắp từng con**.
Nút E-STOP đỏ ở góc phải (hoặc phím Esc) dừng khẩn cấp. Chi tiết: `docs/user/unified_app.md`.

### Lần đầu chạy máy thật

Lần kết nối đầu tiên tới máy G-code trong mỗi phiên, app hỏi xác nhận, giới hạn tốc độ 20 % và bật
**Chạy khô** cho job đầu. Chạy khô một lần, quan sát đường đi, rồi nhờ Kỹ sư gỡ giới hạn tốc độ.

## 3. Quy trình vận hành chuẩn

### Bước 1 — Kết nối

1. Vào mục **Máy**.
2. Chọn driver:
   - `sim` — chạy thử, không cần phần cứng.
   - `gcode` — máy thật qua USB serial.
3. Chọn cổng COM (ví dụ `COM3`).
4. Bấm **Kết nối**. Thanh trạng thái chuyển "Đã kết nối".

### Bước 2 — Home

Bấm **Home**. Máy chạy về gốc tham chiếu; trạng thái chuyển "Sẵn sàng" (IDLE).
**Chưa home thì không jog được** — phần mềm chặn bằng lỗi E201.

### Bước 3 — Jog (di chuyển từng trục)

1. Chọn bước: `0.01` / `0.1` / `1` / `10` mm.
2. Bấm `X −` / `X +` … cho từng trục (X, Y, Z1, Z2, A, B).
3. Tọa độ hiển thị 3 chữ số thập phân, cập nhật ngay trên trang Máy và thanh trạng thái.

Khi jog hoặc di chuyển có X/Y, phần mềm **tự nâng các trục Z lên `safe_z_mm` trước**
để đầu hút không va chạm.

### Bước 4 — Van và áp suất

- Bấm nút **pump**, **n1_vac**, **n1_blow**, **n2_vac**, **n2_blow** để bật/tắt (nút lõm = đang bật).
- Áp suất `n1_pressure`, `n2_pressure` hiển thị cạnh đó, cập nhật ~5 lần/giây.
- Với simulator: bật `n1_vac` → áp suất hiện **−60.0 kPa**; tắt → **0.0 kPa**.

### Bước 5 — Kết thúc

Bấm **Ngắt** để ngắt kết nối, rồi đóng cửa sổ.

---

## 4. Giả lập để thử UX (chỉ driver sim)

Khi chạy với driver `sim`, trang **Máy** có thêm nhóm **Giả lập** để thử các tình huống
mà không cần phần cứng:

| Nút | Tác dụng |
| --- | --- |
| Mất kết nối | Lệnh kế tiếp báo E102 → máy vào ERROR, hộp thoại lỗi hiện ra |
| Timeout lệnh | Lệnh kế tiếp báo E103 |
| Home thất bại | Lần Home kế tiếp báo E203 |
| Hút không đạt | Lần đọc áp suất kế tiếp khi van hút đang bật báo E301 |

- **Tốc độ mô phỏng**: 1× / 10× / 100× / 1000× — tăng để thao tác nhanh khi thử UX.
- **Nhật ký**: khung log ngay dưới trang ghi lại thay đổi trạng thái, bật/tắt van và lỗi.

Simulator mô phỏng sát máy thật:

- Áp suất tăng/giảm dần theo `sim.vacuum_ramp_s` (mặc định 0.3 giây), không nhảy tức thì.
- Tọa độ nội suy theo thời gian thật; thời gian chuyển động tính cả gia tốc.
- E-STOP giữa chừng thì máy đứng tại vị trí đang chạy, không nhảy về đích.
- Home mất thời gian thật theo hành trình và tốc độ trục.

---

## 5. An toàn

| Tình huống | Hành động |
| --- | --- |
| Nguy hiểm, cần dừng ngay | Bấm **E-STOP** đỏ |
| Máy báo lỗi (trạng thái đỏ) | Đọc hộp thoại lỗi, xử lý theo cột "Cách khắc phục", rồi bấm **Reset** |
| Muốn chạy lại sau E-STOP | Bấm **Reset** — máy về "Đã kết nối", phải **Home** lại trước khi jog |

**ERROR** và **ESTOP** là trạng thái chốt: máy không tự thoát, chỉ thoát bằng **Reset**.

Khi có lỗi, phần mềm tự **tắt pump và mọi van** để an toàn.

---

## 6. Bảng mã lỗi

| Mã | Nghĩa | Cách khắc phục nhanh |
| --- | --- | --- |
| E101 | Không mở được cổng kết nối | Kiểm tra cáp USB, đóng phần mềm khác đang dùng cổng, chọn lại COM |
| E102 | Mất kết nối với máy | Kiểm tra cáp và nguồn bo điều khiển, kết nối lại, home lại |
| E103 | Hết thời gian chờ phản hồi | Kiểm tra firmware/cáp; lặp lại thì khởi động lại bo điều khiển |
| E104 | Firmware báo lỗi | Đọc chi tiết, kiểm tra cú pháp lệnh và giới hạn hành trình |
| E201 | Máy chưa home | Bấm **Home** trước khi jog/chạy |
| E202 | Vượt giới hạn hành trình | Giảm khoảng di chuyển hoặc kiểm tra tọa độ đích |
| E203 | Home thất bại | Kiểm tra công tắc hành trình, vật cản; home lại |
| E204 | Trạng thái máy không cho phép thao tác | Đưa máy về trạng thái đúng (kết nối/home/reset) rồi làm lại |
| E301 | Không đạt độ chân không | Kiểm tra đầu hút, ống dẫn, bơm chân không |
| E901 | Cấu hình không hợp lệ | Sửa file cấu hình theo thông báo, hoặc khôi phục từ `backups/` |
| E902 | Lỗi nội bộ | Ghi lại thao tác vừa làm, gửi kèm file log cho người phát triển |

---

## 7. Cấu hình máy

File cấu hình: `src/pnp_studio/config/default_machine.yaml`.

| Nhóm | Sửa khi nào |
| --- | --- |
| `axes` | Hành trình (`soft_min_mm`, `soft_max_mm`), tốc độ, gia tốc, vị trí home |
| `nozzles` | Gán trục Z/xoay, van hút/thổi, cảm biến áp suất cho từng nozzle |
| `actuators`, `sensors` | Danh sách tên thiết bị |
| `safe_z_mm` | Độ cao an toàn khi di chuyển XY |
| `motion` | Driver (`sim`/`gcode`), cổng, baud, timeout, watchdog |
| `gcode` | Lệnh và regex phản hồi — **sửa khi chốt firmware** |
| `sim` | Tốc độ mô phỏng, áp suất hút/ngả |

> Giá trị trong file hiện là **mẫu**. Sửa xong chạy lại `run.bat`.
> File hỏng sẽ báo E901 kèm tên trường sai.

---

## 8. Kiểm tra và chạy test

```powershell
.venv\Scripts\python.exe -m pytest -q          # toàn bộ test, không cần phần cứng
.venv\Scripts\python.exe -m ruff check src tests
powershell -ExecutionPolicy Bypass -File tools\check.ps1   # gộp ruff + mypy + pytest
```

> Bước `mypy` trong `check.ps1` hiện chưa chạy được trên máy này (chưa cài được mypy do mạng
> chặn tải). Đây là kiểm tra tham khảo, không ảnh hưởng chạy ứng dụng.

---

## 9. Xử lý sự cố thường gặp

| Hiện tượng | Nguyên nhân | Cách xử lý |
| --- | --- | --- |
| `No module named pnp_studio` | Chạy python trực tiếp không có `PYTHONPATH` | Dùng `run.bat` / `run.ps1` |
| Cửa sổ không mở | Thiếu PyQt6 | Chạy `run.ps1` để tự cài, hoặc `.venv\Scripts\python.exe -m pip install PyQt6` |
| Nút Home/Jog xám | Chưa kết nối hoặc chưa home | Kết nối → Home theo thứ tự |
| Nút Reset xám | Máy không ở ERROR/ESTOP | Chỉ bấm Reset khi máy đang lỗi/dừng khẩn cấp |
| Áp suất không đổi | Chưa kết nối, hoặc van chưa bật | Kết nối, bật van hút tương ứng |
| Kết nối `gcode` báo E101 | Sai cổng COM / cổng bị chiếm | Kiểm tra Device Manager, đóng phần mềm khác |
