# Xem 3D — MS PnP SimLab

Tab **3D** trong cửa sổ SimLab dựng mô hình máy PNP từ layout kéo thả và
chuyển động đồng bộ với engine mô phỏng.

## 1. Mở tab 3D

1. Chạy SimLab: `run.bat` hoặc `python -m pnp_simlab gui --layout simlab_layouts/co_ban_2_nozzle.yaml`
2. Chọn tab **3D** ở giữa cửa sổ (cạnh tab **Mặt bằng 2D**)
3. Bật server và chạy mô phỏng — mô hình 3D tự cập nhật theo engine

## 2. Điều khiển

| Thao tác | Cách dùng |
|---|---|
| Xoay | Giữ chuột trái và kéo |
| Pan | Giữ chuột giữa (hoặc Shift + chuột trái) và kéo |
| Zoom | Lăn chuột |
| Góc nhìn chuẩn | Nút **Trước**, **Trên**, **Phải**, **Iso** |
| Bám đầu máy | Nút **Bám đầu máy** — camera đi theo đầu máy |
| Nhìn từ camera | Nút **Camera trên** / **Camera dưới** — đặt camera ảo đúng vị trí, hướng và trường nhìn tính từ độ phân giải × µm/pixel |
| Chọn bộ phận | Click vào bộ phận — viền sáng vàng, thuộc tính hiện bên phải, chọn đồng bộ với mặt bằng 2D |
| Ẩn/hiện lớp | Checkbox **Khung**, **Chuyển động**, **Đầu máy**, **Feeder**, **PCB**, **Vỏ**, **Trợ giúp** |
| Vỏ trong suốt | Checkbox **Vỏ trong suốt** — vỏ che mờ 25 % |
| Mặt cắt | Checkbox **Mặt cắt** + chọn trục X/Y/Z + kéo thanh trượt |
| Đo khoảng cách | Bật nút **Đo**, click 2 điểm — hiện khoảng cách mm với 3 chữ số thập phân |
| Vệt đường đi | Checkbox **Vệt đường đi** — vẽ đường đi của đầu máy |
| Chụp ảnh | Nút **Chụp ảnh** — lưu PNG vào thư mục `captures/` |
| Quay video | Nút **Quay video** — ghi chuỗi PNG; có ffmpeg trong PATH thì ghép MP4, không có thì giữ PNG và báo |
| fps | Hiện góc phải thanh công cụ; fps thấp kéo dài tự hạ mức chi tiết (LOD) |

## 3. Mức chi tiết (LOD)

- **Đơn giản** (0): hộp bao — máy yếu
- **Chuẩn** (1): hình dạng chính (có rãnh T, đèn vòng) — mặc định
- **Chi tiết** (2): thêm bước ren trục vít và nhãn feeder, viền cạnh, khử răng cưa

Tự hạ mức khi fps dưới 20 kéo dài, tự nâng khi fps trên 40 kéo dài — cần 10 khung
liên tiếp và chờ 2 giây sau mỗi lần đổi để mô hình không nhấp nháy.

## 4. Thay bộ phận bằng mô hình CAD thật

1. Xuất mô hình từ CAD (SolidWorks, Fusion 360...) sang **STL**, **OBJ**, **PLY**
   hoặc **GLB**. STEP không đọc trực tiếp — hãy xuất STL/GLB.
2. Đặt file vào `assets/models/` — đọc `assets/models/README.md` để biết quy
   ước đơn vị (mm), trục (Z hướng lên) và gốc tọa độ từng loại bộ phận.
3. Khai báo trong layout YAML:

```yaml
- id: head
  kind: head
  model_source:
    file: head_plate.stl
    scale: 1.0
    offset_mm: [0.0, 0.0, 0.0]
    rotation_deg: [0.0, 0.0, 0.0]
    material_override: aluminum_anodized
```

4. Mở lại layout — bộ phận hiển thị bằng mô hình thật. Nếu bounding box lệch
   quá 5 % so với kích thước trong layout, nhật ký có cảnh báo.

### Bộ mô hình dựng sẵn của dự án

`tools/pnp_models` sinh sẵn bộ mô hình GLB/STL cho mọi bộ phận máy PNP (khung,
truyền động, đầu máy, nozzle, camera, feeder, phụ trợ). Cách dùng **trong app**:

1. Trên thanh công cụ của SimLab, bấm **Sinh mô hình 3D**
2. Chọn đợt (hoặc nhập id mô hình), tick **Kiểm tra** / **Preview** / **Zip**
3. Bấm **Chạy** — log hiện bên trái, ảnh preview bên phải; xong thì view 3D tự
   dựng lại với mô hình mới

File ghi vào `assets/models/`, manifest và `layout_snippet.yaml` cập nhật theo.
Xem `assets/models/MODELS.md` để biết chi tiết từng đợt và cách sửa kích thước.

Layout mẫu dùng mô hình dựng sẵn: `simlab_layouts/co_ban_2_nozzle_glb.yaml`
(pump, safety, cam_top dùng GLB; các bộ phận khác vẫn hình thủ tục) và
`simlab_layouts/co_ban_2_nozzle_full_glb.yaml` (7 bộ phận dùng GLB). Gắn mô
hình vào layout có sẵn bằng script:

```powershell
python tools/pnp_models/attach_to_layout.py simlab_layouts/co_ban_2_nozzle.yaml
```

GLB do tool sinh giữ **tên vật liệu từng phần** — view 3D dùng đúng vật liệu
đó; tên lạ tự thay bằng vật liệu mặc định của bộ phận, và `material_override`
trong layout luôn thắng.

## 5. Xuất PCB từ KiCad

1. Trong KiCad: **File → Export → STEP** (hoặc **VRML**)
2. Chuyển STEP sang GLB/STL bằng FreeCAD hoặc công cụ chuyển đổi
3. Đặt file vào `assets/models/` và khai báo `model_source` cho `pcb_table`
4. Gốc tọa độ: tâm mặt đáy board, Z hướng lên

## 6. Render camera từ 3D

Mặc định camera dùng render 2D (OpenCV). Để dùng render 3D có bóng và phản xạ:

```yaml
name: layout_cua_toi
camera_render: "3d"
```

Hợp đồng HTTP `/camera/<id>/frame.png` giữ nguyên — app MS PnP Studio không
cần thay đổi.

## 7. Kiểm tra va chạm

View 3D kiểm tra hộp bao vùng đầu máy (nozzle, linh kiện trên nozzle, camera)
so với vật cố định (feeder, thanh gá, trạm thay nozzle, kẹp PCB, linh kiện cao
trên board). Phép kiểm tra chạy khi đầu máy di chuyển ngang (XY): quét đường đi
trước khi tới đích. Khi phát hiện va chạm, sự kiện `collision` ghi vào nhật ký
engine.

## 8. Chỉnh sửa ngay trong 3D

Không cần quay về mặt bằng 2D để thêm hoặc chỉnh vị trí linh kiện:

- **Thêm:** kéo một mục từ bảng linh kiện bên trái và thả lên mặt bàn trong tab 3D. Linh kiện
  xuất hiện đúng điểm thả (làm tròn theo lưới 1 mm) và được chọn sẵn.
- **Kéo:** bấm nút **Kéo vật**, rồi giữ chuột trái trên một linh kiện và kéo trên mặt bàn.
  Thả chuột để chốt vị trí. Kéo vào vùng trống vẫn xoay camera. Nút **Kéo vật** và **Đo**
  loại trừ nhau.
- **Nhập tọa độ:** chọn một linh kiện (click, hoặc từ 2D), rồi nhập **X** và **Y** (mm) vào hai ô
  phía trên khung 3D. Giá trị nhập tay được giữ nguyên, không làm tròn theo lưới.
- Mọi thao tác trên đều **hoàn tác được** (Ctrl+Z) và đồng bộ với mặt bằng 2D, bảng thuộc tính.
  Khi chỉnh, camera và vật đang chọn được giữ nguyên.

Chỉ các linh kiện của layout (feeder, camera, bàn PCB, ...) kéo được; khung máy và gantry thì không.

## 9. Xử lý sự cố

| Hiện tượng | Cách xử lý |
|---|---|
| Tab 3D trắng hoặc không hiện | Kiểm tra driver GPU; thử tắt **Vỏ trong suốt** và hạ LOD |
| fps thấp | Giảm số feeder/linh kiện, tắt bóng đổ, dùng LOD Đơn giản |
| Mô hình CAD sai kích thước | Kiểm tra đơn vị file (mm), dùng `scale` trong `model_source` |
| Mô hình CAD lệch vị trí | Dùng `offset_mm` và `rotation_deg`; đọc quy ước gốc tọa độ |
| Không có ffmpeg | Cài ffmpeg và thêm vào PATH, hoặc dùng chuỗi PNG |
