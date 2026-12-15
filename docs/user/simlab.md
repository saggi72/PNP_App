# MS PnP SimLab — Hướng dẫn sử dụng

SimLab là bàn giả lập kéo thả cho máy gắp-đặt linh kiện (PNP). SimLab giả làm **phần cứng**:
ứng dụng MS PnP Studio kết nối tới SimLab qua socket giống hệt kết nối tới bo điều khiển thật.

## 1. Khởi động

```powershell
# Mở giao diện
.venv\Scripts\python.exe -m pnp_simlab gui

# Mở giao diện với layout có sẵn
.venv\Scripts\python.exe -m pnp_simlab gui --layout simlab_layouts\co_ban_2_nozzle.yaml

# Chạy server không giao diện (headless)
.venv\Scripts\python.exe -m pnp_simlab serve --layout simlab_layouts\co_ban_2_nozzle.yaml --headless
```

Cần cài nhóm phụ thuộc `sim` (pyqtgraph, opencv-python):

```powershell
.venv\Scripts\python.exe -m pip install -e ".[sim]"
```

## 2. Kéo thả linh kiện

- **Trái**: bảng linh kiện theo nhóm (Máy, Camera, Cấp liệu, Bàn và trạm).
  Kéo một mục vào mặt bằng để thêm; rê chuột lên mục để xem tooltip mô tả.
- **Giữa**: mặt bằng nhìn từ trên, đơn vị mm. Lưới 10 mm, vạch đậm mỗi 50 mm.
  - Lăn chuột để zoom, kéo chuột phải/giữa để pan.
  - Kéo linh kiện để di chuyển; bám lưới theo `snap_mm` (mặc định 1 mm).
  - Chọn nhiều bằng khung chọn; Ctrl+Z / Ctrl+Y để hoàn tác / làm lại.
- **Phải**: bảng thuộc tính của linh kiện đang chọn. Sửa giá trị là áp dụng ngay
  và có thể hoàn tác. Kiểm tra hợp lệ chạy lại tự động sau mỗi thay đổi.
- **Dưới**: tab **Kiểm tra** liệt kê mọi vấn đề kèm cách sửa cụ thể.
- **Tab 3D** (cạnh **Mặt bằng 2D**): dựng mô hình máy từ layout và chuyển động theo
  engine — xem [simlab_3d.md](simlab_3d.md).

Quy tắc hợp lệ chính:

| Quy tắc | Cách sửa |
| --- | --- |
| Thiếu vùng làm việc / gantry / đầu máy / bàn PCB / bơm / an toàn | Kéo linh kiện còn thiếu từ bảng trái |
| Trùng id | Đổi tên một trong hai linh kiện |
| Ngoài tầm với của nozzle | Di chuyển linh kiện vào hình chữ nhật tầm với, hoặc tăng hành trình gantry |
| Chồng lấn | Dời hai linh kiện để không chạm nhau |
| Trùng slot / slot ngoài phạm vi / rail không tồn tại | Chọn slot khác hoặc sửa `rail_id` |
| Fiducial không đủ 2–3 | Thêm fiducial trong thuộc tính bàn PCB |

## 3. Chạy mô phỏng

Thanh công cụ có cụm **Chạy**:

| Nút | Tác dụng |
| --- | --- |
| Bật server | Mở cổng motion 5555, feeder 5556, HTTP 8765 (đổi được trong ô cổng) |
| Chạy | Tiếp tục chạy theo thời gian thực |
| Tạm dừng | Đóng băng thời gian mô phỏng |
| Từng bước | Tiến 10 ms mô phỏng |
| Reset | Đưa máy ảo về trạng thái ban đầu |
| Tốc độ | Hệ số thời gian 0.1× – 50× |
| Seed | Seed cho mọi số ngẫu nhiên; cùng seed cho cùng kết quả |

Tab dưới khi chạy:

- **Trace**: mọi lệnh/phản hồi motion và feeder kèm thời gian mô phỏng; lọc theo từ khóa,
  tạm dừng, xuất CSV.
- **Lỗi giả lập**: bật/tắt từng lỗi, đặt đối tượng và giá trị, thêm lịch kích hoạt.
- **Camera**: ảnh camera trên/dưới trực tiếp.
- **Đồ thị**: vị trí trục và áp suất chân không (pyqtgraph).
- **Kết quả**: tán xạ sai số đặt, histogram so với mục tiêu ±0.03 mm, CPH, số lần nhặt hỏng.

## 4. Nối app MS PnP Studio vào SimLab

1. Trong SimLab: bấm **Bật server**.
2. Trong MS PnP Studio: chọn driver `gcode`, cổng `socket://127.0.0.1:5555`, bấm **Kết nối**.
3. App gửi M115 để nhận firmware, G28 để home, G0/M400 để di chuyển — giống bo thật.

Xuất cấu hình cho app: **Xuất cấu hình app** trong thanh công cụ SimLab tạo file YAML
mà MS PnP Studio đọc được (driver `gcode`, cổng socket, đúng trục/nozzle/actuator/cảm biến).

## 5. Tiêm lỗi

Tab **Lỗi giả lập** có 18 lỗi theo 4 kiểu kích hoạt:

| Kiểu | Ý nghĩa |
| --- | --- |
| Thủ công | Bật/tắt bằng checkbox |
| Tại thời điểm t | Tự bật khi thời gian mô phỏng đạt t giây |
| Sau N lần nhặt | Tự bật sau N lần nhặt thành công |
| Xác suất mỗi sự kiện | Mỗi sự kiện roll xác suất p |

Danh mục: mất kết nối, không trả ok, M400 treo, mất bước trục, công tắc home hỏng,
rò chân không, cảm biến kẹt, feeder kẹt/hết, túi băng trôi, sai linh kiện,
linh kiện dựng đứng, rơi linh kiện, camera mất tín hiệu/mờ/đổi sáng, E-STOP, mở cửa.

Ví dụ: chọn dòng **Feeder kẹt**, đặt đối tượng `f1`, tick **Bật** — lệnh FEED kế tiếp
trả `error: 0 jam`; app nhận lỗi tương ứng qua cổng motion nếu lỗi thuộc motion.

## 6. Kịch bản tự động

```powershell
.venv\Scripts\python.exe -m pnp_simlab run-scenario scenarios\smoke.yaml --report reports
```

File kịch bản YAML:

```yaml
name: smoke
layout: ../simlab_layouts/co_ban_2_nozzle.yaml
seed: 7
speed: 10.0
max_placements: 5
faults:
  - kind: feeder_jam
    mode: at_time
    at_time_s: 0.0
    target: f1
expectations:
  min_placements: 5
  max_error_mm: 0.5
  app_error_codes: [E102]
  feeder_errors: ["error: 0 jam"]
```

Kết quả: báo cáo Markdown + JSON trong thư mục `--report`, mỗi kỳ vọng Đạt/Không đạt,
thống kê sai số và dòng thời gian sự kiện. Mã thoát 0 khi ĐẠT, 1 khi KHÔNG ĐẠT.

Kịch bản mẫu: `smoke` (đặt 5 linh kiện), `feeder_jam` (kẹt feeder), `disconnect` (mất kết nối).

## 7. Xử lý sự cố

| Hiện tượng | Cách xử lý |
| --- | --- |
| Không mở được server | Cổng đang bị chiếm — đổi cổng trong ô Motion/Feeder/HTTP |
| App không kết nối | Kiểm tra SimLab đã bật server và cổng khớp `socket://127.0.0.1:5555` |
| Camera trả 503 | Camera đang bật lỗi mất tín hiệu — tắt lỗi trong tab Lỗi giả lập |
| Layout không hợp lệ | Xem tab Kiểm tra, mỗi dòng có cách sửa cụ thể |
| Kết quả khác lần trước | Kiểm tra seed — cùng seed phải cho cùng kết quả |
