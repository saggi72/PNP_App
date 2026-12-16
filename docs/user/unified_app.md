# App thống nhất — MS PnP Studio + SimLab

Một cửa sổ duy nhất: thanh bên điều khiển máy (MS PnP Studio) và bàn giả lập
SimLab (mặt bằng 2D, view 3D, engine, server) nằm chung. Trang **Máy** điều
khiển **trực tiếp** world của SimLab — không qua TCP, không cần bật server.

## 1. Chạy

```powershell
run.bat
# hoặc
powershell -ExecutionPolicy Bypass -File .\run.ps1
# chọn layout khác
powershell -ExecutionPolicy Bypass -File .\run.ps1 --layout simlab_layouts\co_ban_2_nozzle_glb.yaml
```

Lần đầu chạy sẽ tạo `.venv` và cài thư viện (vài phút).

## 2. Thanh bên

Giao diện dùng theme sáng thân thiện dùng chung cho cả ba cửa sổ (Studio, SimLab, app
thống nhất): nền xám nhạt, khung bo góc, nút chính màu xanh, E-STOP đỏ. Mỗi mục thanh
bên có **icon** và **tooltip** mô tả chức năng.

Thanh bên chia thành các **nhóm theo vai trò**, mỗi nhóm có tiêu đề (không bấm chọn được):

| Nhóm | Trang |
|---|---|
| Vận hành | Bảng điều khiển, Vận hành, Chuẩn bị chạy, Job, Chạy |
| Chuẩn bị | Feeder, Hiệu chuẩn, Thư viện |
| Bảo trì & báo cáo | Bảo trì, Báo cáo |
| Kỹ thuật | Máy, Hồ sơ máy, Console & vị trí, SimLab, Cài đặt |
| Trợ giúp | Trợ giúp |

Icon là ký hiệu trắng trên ô vuông bo góc, màu theo nhóm (vẽ bằng QPainter, không cần file
ảnh). Ở chế độ Vận hành, nhóm không còn trang nào hiển thị (Chuẩn bị, Kỹ thuật) sẽ ẩn luôn
tiêu đề.

| Mục | Nội dung |
|---|---|
| **Bảng điều khiển** | Trang chào mừng: trạng thái máy, vị trí trục, thời gian mô phỏng, sự kiện gần đây, nút Kết nối/Home/**Mở SimLab**/E-STOP |
| **Máy** | Kết nối, home, jog, van, áp suất, nhật ký |
| **SimLab** | Mặt bằng 2D, view 3D, RunPanel, Trace, Lỗi giả lập, Camera, Đồ thị, Kết quả, Kiểm tra |
| **Hiệu chuẩn** | Bù lệch nozzle 1/2 và camera dưới; lưu vào `%APPDATA%\MSPnPStudio\calibration.yaml`; nút đưa đầu máy tới camera dưới |
| **Thư viện** | Bảng footprint package (0201…QFP-32), thêm/xóa/sửa, lưu vào `library.yaml` |
| **Feeder** | Danh sách feeder và thanh gá của layout hiện tại |
| **Job** | Bảng gắp-đặt (linh kiện, feeder, đích X/Y, xoay); nút Chạy job |
| **Chạy** | Màn hình vận hành: đèn trạng thái, nút Bắt đầu/Tạm dừng/Tiếp tục/Dừng, số liệu (đã đặt, thời gian, còn lại, CPH, lỗi) bảng từng placement và **view 3D trực tiếp** bên cạnh; khi một placement lỗi chọn Thử lại / Bỏ qua / Hủy job |
| **Bảo trì** | Bộ đếm mô phỏng (thời gian, linh kiện, lỗi) + nhật ký bảo trì lưu vào `maintenance.yaml` |
| **Báo cáo** | Kết quả đặt linh kiện của mô phỏng, xuất CSV vào `reports\` |
| **Trợ giúp** | Phiên bản, phím tắt, luồng cơ bản, danh sách tài liệu |

Dữ liệu người dùng nằm trong `%APPDATA%\MSPnPStudio` (đổi bằng biến môi trường
`PNP_STUDIO_HOME`).

### Vận hành PnP — màn hình vận hành chính

Trang **Vận hành** (nhóm Vận hành, Operator và Kỹ sư đều thấy) là **màn hình vận hành chính của máy
PnP**; SimLab chỉ là một driver. Kiểu HMI công nghiệp phẳng, mật độ cao (giống OpenPnP), màu theo
theme sáng/tối (bộ tối: nền #181a1f, panel #1e2229, DRO #58a6ff, font Consolas — khai báo trong
`Palette` của `pnp_studio.ui.theme`, không rải màu cứng).

- **Thanh trên**: cổng COM (quét cổng thật bằng pyserial, nút ↻), baudrate, **Kết nối/Ngắt kết nối**
  (cổng/baud mới được lưu vào hồ sơ G-code đang dùng rồi dựng lại driver), huy hiệu trạng thái,
  nút **E-STOP** — dùng chung đường E-STOP của cửa sổ (nút đầu cửa sổ, phím Esc, banner).
- **Cột trái**: bản đồ bàn máy (lưới 10 mm theo hành trình thật của hồ sơ, bank feeder F1..Fn bên
  trái X<0, khung PCB, fiducial vàng, linh kiện tô theo trạng thái và xoay theo góc, tâm ngắm đầu hút
  đỏ khi đang hút / xanh khi không, nhãn linh kiện đang mang). Bấm lên bản đồ = đưa đầu máy tới (máy
  thật phải xác nhận). Nút Camera Nhìn Xuống/Nhìn Lên (tắt kèm tooltip nếu hồ sơ không có camera),
  **Quét Fiducial** (đưa đầu máy tới fiducial đầu tiên; đo và tính căn chỉnh ở trang Job). Dưới là
  **Nhật ký G-code & Hệ thống**: mốc `[HH:MM:SS]`, màu lệnh gửi/phản hồi/lỗi, tối đa 1000 dòng,
  Xóa/Xuất.
- **Camera**: nguồn camera theo hồ sơ — SimLab vẽ ảnh từ thế giới giả lập; máy thật dùng camera USB
  qua OpenCV khi hồ sơ khai `camera.top_usb_index`/`bottom_usb_index` (≥ 0) và `top_um_per_px`; không
  có thì nút camera tắt kèm giải thích. **Camera trực tiếp** thay bản đồ bằng ảnh camera (~4 hình/giây,
  chụp ở luồng nền, DOWN CAM = camera trên, UP CAM = camera dưới). **Quét Fiducial** khi có camera:
  đưa camera trên lần lượt tới từng fiducial, tìm đốm sáng, điền cột "Đo được" của bảng căn chỉnh
  trang Job (rồi bấm **Tính căn chỉnh**). Không có camera: chỉ đưa đầu máy tới fiducial đầu.
  Logic thuần: `pnp_app.camera` (`SimLabCamera`, `UsbCamera`, `StillCamera`, `find_bright_blob`).
- **Cột giữa**: danh sách placement — cùng dữ liệu với trang Job (một nguồn sự thật) và cùng
  `JobRunner` với trang Chạy. Bộ đếm "N / M đã gắp"; **Nạp file .CSV / .POS** (KiCad .pos hoặc CSV
  job; feeder gán theo package, không xoay vòng), **Tải mẫu PCB**, **Đặt lại trạng thái**; bảng Ký
  hiệu/Giá trị/Footprint/Feeder/X/Y/Góc/Trạng thái (PENDING/ĐANG GẮP/DONE/ERROR/SKIP); chọn dòng tô
  vàng trên bản đồ, nhấp đúp = đưa đầu hút tới. Nút **Chạy tự động**, **Gắp từng con (Step)**
  (lần đầu bắt đầu ở chế độ từng bước, các lần sau làm con kế), **Tạm dừng/Tiếp tục**, **Dừng** —
  khóa theo wizard Chuẩn bị chạy như trang Chạy.
- **Cột phải (330 px)**: DRO X/Y/Z/C (Z, C là trục Z và xoay của nozzle 1), bước nhảy 0.1/1/10/25,
  jog X±/Y±/Z±/C±15° và HOME (hỏi xác nhận), **Bơm hút** ON/OFF (bật cả `pump` nếu hồ sơ có),
  **Thổi nhả** (xung `blow_pulse_ms` của hồ sơ, mặc định 100 ms), **Đèn LED camera** (đầu ra tên
  `led`/`light`/`camera_led` của hồ sơ, nếu không có thì tắt). Lệnh thật do driver dịch theo dialect
  và bảng đầu ra của hồ sơ; giao diện chỉ gọi `MachineController` (không chặn UI).
- Jog/van chỉ bật ở IDLE (HOME từ CONNECTED/IDLE), tắt khi ESTOP/ERROR hoặc khi job chạy.
- Logic thuần (test không cần Qt): `pnp_app.hmi` — `CanvasMapper` (máy ↔ canvas), `machine_area`,
  `grid_lines`, `part_state`, `placed_count`, `log_line`.

### Đầu cửa sổ

Thanh trên cùng luôn hiện: nút **E-STOP**, **chip trạng thái máy** lớn (Chưa kết nối, Đang home,
Sẵn sàng, Đang chạy, Tạm dừng, Lỗi, Dừng khẩn cấp — màu theo trạng thái) và **khối vị trí trục**
(X, Y, Z, R… chữ to, font monospace, 3 số lẻ, có dấu). Thanh trạng thái dưới đáy giữ nguyên.

### Màn cảm ứng và cỡ chữ lớn

- Trên các trang vận hành (Bảng điều khiển, Job, Chạy, Bảo trì, Báo cáo) mọi nút và ô nhập
  cao tối thiểu **48 px**, khoảng cách giữa các nút 12 px (`pnp_app.ui.touch`).
- Nút **A+** (Chữ lớn) ở đầu cửa sổ nhân cỡ chữ toàn app ×1.25. Lựa chọn lưu trong
  `%APPDATA%\MSPnPStudio\ui_prefs.yaml` (`pnp_app.prefs`) và tự áp dụng lần mở sau.
  Các nhãn đã có cỡ chữ riêng lớn (chip, ô số liệu) giữ nguyên cỡ.

### Chế độ sáng / tối

Nút **☾ Tối / ☀ Sáng** ở đầu cửa sổ đổi theme cho toàn app (stylesheet + QPalette, nên cả
ô văn bản Trợ giúp, bảng, tooltip cũng đổi). Lựa chọn lưu trong `ui_prefs.yaml`. Màu chữ trạng
thái trong bảng placement (Chờ/Đang chạy/Xong/Lỗi/Bỏ qua) lấy theo theme (`labels.text_color`),
đạt tương phản ≥ 4.5:1; chip trạng thái dùng nền màu + chữ trắng đậm, tương phản ≥ 3:1 trên cả
hai theme (cam đổi sang `#e65100`, xám sang `#6b7280` để đủ đọc).

### Hộp lỗi, hướng dẫn và lịch sử lỗi

Khi máy báo lỗi, hộp lỗi (không chặn, không modal) có nút **Xem hướng dẫn**: mở trang Trợ giúp
đúng mục mã lỗi (E101…E902, mỗi mục có Nguyên nhân / Cách khắc phục). Mọi lỗi được ghi vào
**lịch sử lỗi** (`error_history.yaml`, giữ 200 lỗi gần nhất, có thời điểm); xem ở khung
*Lịch sử lỗi* cuối trang Trợ giúp hoặc bấm **Lịch sử lỗi** trên Bảng điều khiển. Bấm một dòng
lịch sử để nhảy tới hướng dẫn của mã lỗi đó.

### Chuẩn bị chạy (wizard)

Trang **Chuẩn bị chạy** (nhóm Vận hành, cả Operator dùng được) liệt kê 6 bước, mỗi bước có
dấu ✔/✖, mô tả và nút hành động tại chỗ; trạng thái tự cập nhật mỗi giây và khi máy đổi trạng thái:

1. **Kết nối** — nút Kết nối.
2. **Home** — nút Home (có hộp xác nhận).
3. **Kiểm tra feeder** — mọi feeder dùng trong job phải có trong layout, không kẹt và còn đủ
   linh kiện cho số dòng job dùng nó (số lượng đọc từ world SimLab; chưa có world thì bỏ qua đếm).
4. **Hiệu chuẩn** — đã có `calibration.yaml` với số liệu.
5. **Nạp job** — ≥ 1 dòng, không dòng sai định dạng, mọi package có trong Thư viện.
6. **Sẵn sàng chạy** — mọi bước trên đạt.

Khi còn bước chưa xong, nút **Bắt đầu** ở trang Chạy bị khóa (tooltip ghi lý do). Ở chế độ Kỹ sư
có thêm nút **Bỏ qua kiểm tra** (hỏi xác nhận) để chạy thử; quyền này mất khi khóa về Vận hành.
Logic kiểm tra nằm ở lớp thuần `pnp_app.readiness` (không Qt).

### Nhắc bảo trì

Trang Bảo trì hiện **lịch bảo trì** (mặc định: Vệ sinh nozzle 7 ngày, Vệ sinh camera 14 ngày,
Tra dầu ray 30 ngày, Kiểm tra dây đai 90 ngày; sửa trong `maintenance_schedule.yaml` dạng
`tasks: [{name, interval_days}]`). Một việc tính là đã làm khi nhật ký bảo trì có dòng mà cột
*Hành động* chứa tên việc (không phân biệt hoa thường), lấy lần gần nhất. Việc **quá hạn** (hoặc
chưa từng làm) hay **sắp đến hạn** (còn ≤ 10 % chu kỳ — đổi bằng `maintenance_warn_ratio` trong
`ui_prefs.yaml`) hiện thành dải cam trên Bảng điều khiển; bấm vào để mở trang Bảo trì. Logic ở
`pnp_app.maintenance_schedule` (không Qt), kiểm tra lại mỗi phút và mỗi lần đổi trang.

### Nhật ký vận hành theo ca

Ô **Người vận hành** ở đầu cửa sổ nhận tên ngắn (≤ 40 ký tự, lưu trong `ui_prefs.yaml`; không
phải tài khoản). Mỗi job kết thúc (xong hoặc dừng) được ghi một dòng vào `shift_log.csv` trong thư
mục dữ liệu: thời điểm bắt đầu/kết thúc, người vận hành, vai trò (Vận hành/Kỹ sư), số dòng job,
số đã đặt (gồm bỏ qua), thời gian, CPH (theo thời gian thực), số lỗi, kết quả. Trang **Báo cáo**
có bảng *Nhật ký vận hành theo ca* (mới nhất trên cùng) và nút **Xuất nhật ký ca CSV** (tiêu đề cột
tiếng Việt, UTF-8 có BOM để Excel đọc đúng dấu) vào thư mục `reports\`.

### Hồ sơ máy (máy thật hoặc SimLab)

App điều khiển **máy PnP thật**; SimLab chỉ là một driver. Mỗi máy là một **hồ sơ**
(`%APPDATA%\MSPnPStudio\profiles\*.yaml`, `pnp_studio.config.profile.MachineProfile`):

- `driver`: `sim` (world SimLab) hoặc `gcode` (máy thật qua serial)
- `serial`: `port` (COM3…), `baud`, `flavor` (`marlin` | `duet` | `grbl`), `line_numbers`
  (đánh số dòng + checksum cho Marlin/Duet), timeout lệnh/home, tự kết nối lại
- `axes`: tên, chữ G-code, hành trình `min_mm`/`max_mm` (soft limit), tốc độ, gia tốc, home
- `safe_z_mm`, `nozzles` (trục Z/R, offset X/Y, van hút/thổi, cảm biến áp)
- `outputs`: lệnh bật/tắt cho từng van/bơm (ví dụ `M42 P9 S255`), `sensors`: lệnh đọc + regex có
  nhóm `value` (ví dụ `M105 T0` / `T0:(?P<value>…)`)
- `camera`, `frame` (kích thước khung, số feeder — dùng sinh model 3D), `speed_factor`

Hồ sơ **SimLab** luôn có, sinh lại từ layout đang mở mỗi lần chạy app. Trang **Hồ sơ máy** (chỉ
Kỹ sư): Tạo mới (từ mẫu máy 2 nozzle Marlin), Nhân bản, sửa YAML rồi **Lưu** (kiểm tra hợp lệ, bản cũ
sao lưu vào `profiles\backups`, giữ 20 bản), Xóa (không xóa được SimLab và hồ sơ đang dùng), Nhập /
Xuất YAML, **Dùng hồ sơ này**. Ô **Máy:** ở đầu cửa sổ chọn nhanh hồ sơ (chỉ Kỹ sư). Đổi hồ sơ: hỏi
xác nhận, từ chối khi máy đang chạy/đang lỗi, tắt van, ngắt kết nối an toàn rồi dựng lại driver và
cấu hình (`MachineController.reconfigure`). Việc đổi hồ sơ/đổi cổng chạy ở luồng controller: giao diện không đứng, thanh trạng thái báo "Đang
chuyển…", nút Kết nối, ô hồ sơ và trang Hồ sơ máy bị khóa tới khi xong; nếu controller chưa bắt
đầu thì `cancel_profile_switch()` hủy được (đang làm dở thì chờ xong để máy không ở trạng thái nửa
chừng). App khởi động theo hồ sơ dùng lần cuối. Nếu hồ sơ mới
có bộ trục khác, khối trục ở đầu cửa sổ, thanh trạng thái, trang Máy và Bảng điều khiển được dựng lại
ngay (không cần khởi động lại app).

### Driver G-code (Marlin / Duet / GRBL)

`GcodeMotionDriver` dùng bảng lệnh theo firmware (`pnp_studio.hal.dialects`):

| | Marlin | Duet (RRF) | GRBL |
|---|---|---|---|
| Thông tin firmware | `M115` | `M115` | `$I` |
| Home | `G28` | `G28` | `$H` |
| Di chuyển | `G0 … F` | `G1 … F` | `G0 … F` |
| Chờ chuyển động xong | `M400` | `M400` | `G4 P0` |
| Vị trí | `M114` | `M114` | `?` (báo cáo `<…|MPos:…>`, không có `ok`) |
| E-STOP | `M112` | `M112` | soft-reset `0x18` |
| Dòng "đang bận" | `echo:busy` (gia hạn timeout) | `busy` | `[MSG:` |

Van/bơm và cảm biến dùng lệnh trong hồ sơ (`M42`, `M106`, `M3`, `M105`…); số liệu nằm trên dòng
`ok` (kiểu Marlin `ok T0:-55.0`) vẫn đọc được. Tùy chọn `line_numbers` gửi `M110 N0` rồi khung
`N<n> lệnh*checksum` (Marlin/Duet; GRBL bỏ qua). Lỗi firmware ánh xạ sang mã: `ALARM` khi home →
E203, chạm giới hạn → E202, "Home axes first" → E201, còn lại E104; hết giờ → E103; mất cổng →
E102 (`reconnect()` mở lại). Nút **Cổng COM** ở trang Hồ sơ máy liệt kê cổng serial
(`pnp_studio.transport.ports.list_serial_ports`). Test dùng `LoopbackTransport` + firmware giả
`pnp_studio.testing.fake_firmware.FakeFirmware`, không bao giờ mở cổng thật.

### An toàn khi điều khiển máy thật

- Driver G-code từ chối mọi đích NaN/vô cực hoặc ngoài giới hạn mềm của hồ sơ **trước khi gửi**
  (không kẹp im lặng: kẹp sẽ đưa máy tới chỗ người vận hành không định), kẹp feedrate về tối đa của
  trục; dòng `G0–G3` gõ ở console cũng được kiểm: driver theo dõi `G90/G91` (kể cả viết chung dòng
  `G91 G0 X2`) và tính đích tuyệt đối từ vị trí hiện tại; `$J=` của GRBL kiểm theo chế độ riêng của
  dòng đó. `G92` (dời hệ tọa độ) và `G20` (inch) **bị chặn** ở console vì giới hạn mềm tính theo mm
  máy. Lệnh di chuyển của driver tự gửi `G90` trước nếu console để máy ở `G91`. (`M82/M83` chỉ là
  chế độ đùn của máy in, không ảnh hưởng.)
- Sau **timeout**, lệnh kế tiếp không được gửi ngay: driver chờ đường truyền im 0,2 s, gửi `G4 P0` và
  đợi đúng `ok` của nó, xả phản hồi đến muộn rồi mới gửi. Đồng bộ thất bại thì báo lỗi và thử lại
  ở lệnh sau.
- Sau một dòng lỗi (Marlin/Duet vẫn gửi `ok` theo sau) hoặc timeout, phản hồi cũ bị xả trước lệnh
  kế, để `ok` cũ không bị hiểu là lệnh mới đã xong.
- **Lần đầu kết nối** hồ sơ driver `gcode` trong phiên: hộp xác nhận "Máy thật", tốc độ giới hạn
  20 % và **Chạy khô** bật sẵn cho job đầu. Nút "Tốc độ 20 % — gỡ giới hạn" ở đầu cửa sổ: chỉ Kỹ sư.
- Console/macro: lệnh nguy hiểm (chuyển động, đầu ra, `M112`, `M500/M502`, `M999`, `$RST`, `$n=`,
  `G92`, nhiệt `M104/M109/M140/M190`…) phải xác nhận; danh sách **chặn** (mặc định `M500, M502,
  $RST, M303`) lưu trong `machine_tools\<hồ sơ>.yaml` khóa `blocked`, sửa được.
- Mất kết nối / E-STOP / lỗi máy giữa job: job dừng ngay (không chờ Thử lại), tắt van hút, báo
  "Đã dừng job: máy mất kết nối ở linh kiện i/n …"; không tự chạy tiếp.

### Bộ model 3D theo hồ sơ máy

`tools/pnp_models/profile_models.py` sinh bộ model tham số hóa theo hồ sơ: **khung** (tấm đế theo
`frame.size_*`, 4 trụ, 2 ray Y dài theo hành trình Y), **đầu máy** (N nozzle theo offset), **dàn
feeder** (theo `frame.feeder_count`) và layout SimLab dùng GLB (khung gắn vào `work_area`, dàn feeder
vào `feeder_rail`, camera/bàn PCB dùng model sẵn có). Chỉ cần trimesh (không cần shapely).

```bat
python tools\pnp_models\profile_models.py --profile "Máy PnP thật"
python tools\pnp_models\profile_models.py --profile-file may.yaml --out assets\models\may\x --layout simlab_layouts\x.yaml
```

Mặc định ghi vào `assets\models\may\<tên hồ sơ an toàn>\` và `simlab_layouts\may_pnp_moi.yaml`
(đã sinh sẵn từ hồ sơ mẫu "Máy PnP thật"). Trang **Hồ sơ máy** có nút **Sinh model 3D từ hồ sơ**.

### Console G-code và vị trí đã lưu (Kỹ sư)

Trang **Console & vị trí**:

- **Console**: gõ lệnh, Enter để gửi (↑/↓ duyệt lịch sử 100 lệnh), log hai chiều `>`/`<` của mọi
  lệnh driver gửi/nhận (kể cả lệnh của job). Lệnh làm máy chuyển động / đổi đầu ra (`G0–G3`, `G28`,
  `$H`, `M42`, `M106`, `M3`, `M112`, `T…`…) phải xác nhận. Chỉ bật với hồ sơ driver G-code. Lệnh
  chạy ở luồng nền, không đứng giao diện.
- **Macro**: danh sách lệnh lưu sẵn theo hồ sơ (mặc định "Đọc vị trí", "Thông tin firmware"); nút
  **Lưu lịch sử thành macro**.
- **Vị trí đã lưu** theo hồ sơ (mặc định Home, Thay nozzle, Hộp bỏ lỗi, Camera dưới): **Đến vị trí**
  (xác nhận; controller tự nâng Z an toàn), **Lưu vị trí hiện tại…**, **Xóa vị trí**. Lưu trong
  `machine_tools\<hồ sơ>.yaml`.

### Cài đặt (Kỹ sư)

- **Giao diện**: tối/sáng, chữ lớn (đồng bộ với nút ở đầu cửa sổ); ngôn ngữ hiện chỉ tiếng Việt.
- **Máy và bảo trì**: ngưỡng nhắc bảo trì (% chu kỳ còn lại). Giới hạn tốc độ/gia tốc, safe-Z, timeout,
  cổng serial nằm trong **Hồ sơ máy** (nút "Mở Hồ sơ máy") — không lặp lại ở đây.
- **PIN kỹ sư**: cảnh báo khi còn PIN gốc 1234; đổi PIN 4–12 chữ số. Chỉ lưu băm PBKDF2-SHA256 có
  salt (`engineer_pin_hash` trong `ui_prefs.yaml`), không lưu PIN thô. Thứ tự: băm đã lưu → biến
  `PNP_ENGINEER_PIN` → 1234.
- **Sao lưu / khôi phục**: một tệp `.zip` gồm toàn bộ thư mục dữ liệu người dùng (hồ sơ, thư viện, job,
  vị trí đã lưu, nhật ký, tùy chọn) + `manifest.json` (định dạng, phiên bản app, SHA-256 từng tệp).
  Khôi phục: kiểm manifest, chặn zip-slip (`..`, đường dẫn tuyệt đối, ổ đĩa, `\`), kiểm checksum,
  giới hạn 512 MB, hỏi xác nhận, **sao lưu dữ liệu hiện tại** vào `backups\truoc_khoi_phuc_*.zip`
  rồi mới ghi đè. Tệp không có trong bản sao lưu được giữ nguyên. Khởi động lại app sau khi khôi
  phục. Logic thuần: `pnp_app.backup`, `pnp_app.pin`.

### Quản lý nozzle tip

- Hồ sơ máy có bảng **tips** (`id`, `tip_type`, `diameter_mm`, `packages` — mẫu glob như `SOIC*`,
  rỗng = mọi package). Hồ sơ mới mặc định bộ N08/N14/N24 (sửa theo thư viện thật).
- Trang **Console & vị trí** → khung **Đầu hút (nozzle tip)**: chọn nozzle, xem tip đang gắn, chọn tip
  mới, **Thay nozzle…** (xác nhận, đi lần lượt qua các vị trí đã lưu ở ô "Bước thay", mặc định
  "Thay nozzle", qua controller ở luồng nền) hoặc **Chỉ ghi nhận** khi thay tay. Tip đang gắn lưu
  trong `machine_tools\<hồ sơ>.yaml` (`mounted`, `change_steps`); mỗi lần thay ghi
  `nozzle_changes.csv` (thời gian, hồ sơ, nozzle, tip cũ/mới, người vận hành).
- **Chạy job** bị chặn khi tip trên nozzle 1 không gắp được package nào đó trong job (thông báo liệt
  kê package). Chưa ghi nhận tip nào thì không chặn. Logic thuần: `pnp_app.nozzles`.

### Job: nhập KiCad, panel, căn chỉnh fiducial

- **Nhập .pos KiCad**: đọc file `.pos` (ASCII, mm hoặc inch) hoặc CSV của KiCad, lấy mặt trên;
  footprint ánh xạ sang package thư viện (`C_0603_…` → `0603`, `LQFP-32…` → `QFP-32`…); feeder tự
  điền theo feeder trong layout giữ package đó. Cột **Xoay** được dùng khi chạy.
- **Panel**: số cột × hàng, bước X/Y, danh sách bản lỗi bỏ qua (`cột,hàng; …`, đánh số từ 1). Job chạy
  lặp cho mọi bản tốt.
- **Căn chỉnh fiducial**: nhập tọa độ thiết kế của 1–3 fiducial, đo vị trí thật (jog camera trên tới
  fiducial rồi bấm **Lấy vị trí đầu máy cho dòng chọn**, hoặc nhập tay), bấm **Tính căn chỉnh**: phép
  tịnh tiến + xoay (+ tỉ lệ nếu chọn) bình phương tối thiểu, hiện sai số RMS/lớn nhất; áp cho mọi
  placement (sau khi nhân panel) khi bấm Chạy job. Logic thuần: `pnp_app.alignment`,
  `pnp_app.panelize`, `pnp_app.kicad_pos`.

### Chạy job nâng cao

Trang Chạy có thêm: **Chạy khô (không hút)** — đi đủ đường nhưng không bật van; **Từng bước** — tạm
dừng sau mỗi linh kiện, bấm Tiếp tục để làm con kế; **Từ dòng N** — chạy lại từ dòng N (các dòng trước
đánh dấu Bỏ qua); **Kiểm tra chân không** — đọc áp sau khi hút, không đạt ngưỡng (mặc định −30 kPa)
thì đưa vào hộp bỏ lỗi (nếu có vị trí) và hút lại, quá 2 lần thì báo lỗi dòng đó (Thử lại/Bỏ qua/Hủy).
Đầu hút xoay theo cột Xoay trước khi đặt; tốc độ theo package qua `RunOptions.package_speed`
(`pnp_app.run_options`). Tùy chọn được chụp lại khi bắt đầu job (luồng chạy không đọc giao diện).

## 3. Trang Máy

1. **Kết nối** — nối vào world của SimLab (driver `sim`, hiện `SimLab direct`)
2. **Home** — đưa mọi trục về 0
3. **Jog** — chọn bước (0.01 / 0.1 / 1 / 10 mm), bấm `X +`, `Y −`…
4. **Van và cảm biến** — bật/tắt `pump`, `n1_vac`, `n1_blow`…; áp suất cập nhật mỗi 200 ms
5. **Nhật ký** — trạng thái máy, IO, lỗi

Luật an toàn giữ nguyên như Studio: chưa home thì jog bị chặn (E201); jog X/Y tự
nâng Z lên `safe_z_mm` trước; soft limit báo E202; E-STOP chốt trạng thái và tắt
mọi van.

## 4. Trang SimLab

Giống hệt bàn SimLab cũ: kéo thả linh kiện, sửa thuộc tính, chạy mô phỏng, xem
3D, tiêm lỗi, chạy kịch bản. Nút **Sinh mô hình 3D** vẫn nằm trên thanh công cụ.

Điểm khác: world được dựng ngay khi mở app và tự tick bằng timer của RunPanel,
nên jog trên trang Máy làm đầu máy chuyển động ngay trong tab 3D.

## 5. Luồng thử nhanh

1. Trang **Máy** → **Kết nối** → **Home**
2. Bấm `X +` với bước 1 mm → vị trí X tăng 1.000
3. Chuyển trang **SimLab** → tab **3D** → đầu máy đã ở vị trí mới
4. Quay lại **Máy**, bật `n1_vac` → áp suất hiển thị đổi
5. Bấm **E-STOP** → trạng thái ESTOP, van tắt

## 6. Vẫn chạy riêng được

- Bàn SimLab riêng: `python -m pnp_simlab gui --layout ...`
- Studio riêng: `python -m pnp_studio`

## 7. Kiến trúc

- `src/pnp_app/hal/simlab_driver.py` — `SimLabMotionDriver` implement `MotionDriver`
  trên `SimContext`; ánh xạ lỗi world sang mã lỗi Studio (E202, E203, E204, E902).
- `src/pnp_simlab/ui/simlab_page.py` — bàn SimLab dạng widget nhúng được
  (`SimLabPage`); `MainWindow` của SimLab chỉ còn là vỏ mỏng.
- `src/pnp_app/ui/unified_window.py` — cửa sổ thống nhất: thanh bên, `MachinePage`
  (dùng lại từ Studio), `SimLabPage`, E-STOP, thanh trạng thái.

## An toàn vận hành

- **E-STOP**: nút đỏ lớn góc trên trái, hoặc bấm phím **Esc** ở bất kỳ trang nào. Khi máy dừng
  khẩn cấp, một banner đỏ hiện trên đầu cửa sổ; bấm **Reset** để thoát trạng thái ESTOP.
- **Chế độ Vận hành** (mặc định): chỉ hiện Bảng điều khiển, Chuẩn bị chạy, Job, Chạy, Bảo trì, Báo cáo, Trợ giúp.
- **Chế độ Kỹ sư**: bấm nút ở góc trên phải, nhập PIN (mặc định `1234`; đặt PIN riêng bằng
  biến môi trường `PNP_ENGINEER_PIN`) để thấy đủ các trang Máy, SimLab, Hiệu chuẩn, Thư viện, Feeder.
  Bấm lại nút đó để quay về chế độ Vận hành.
- Có hộp xác nhận trước khi **Home**, **Chạy job** và **Xóa dòng** trong job.

Xem thêm: quy trình ca làm việc ở `HUONG_DAN_VAN_HANH.md`; đưa máy thật vào dùng lần đầu ở
`docs/user/dua_may_that_vao_su_dung.md` (kiểm tra, cấu hình hồ sơ, bảng lệnh theo dialect).
