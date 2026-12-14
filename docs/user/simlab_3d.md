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
| fps | Hiện góc phải thanh công cụ; dưới 20 fps tự hạ mức chi tiết (LOD) |

## 3. Mức chi tiết (LOD)

- **Đơn giản** (0): hộp bao — máy yếu
- **Chuẩn** (1): hình dạng chính — mặc định
- **Chi tiết** (2): rãnh T, bước ren, đèn vòng, nhãn feeder

Tự hạ mức khi fps dưới 20, tự nâng khi fps trên 40.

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
trên board). Khi phát hiện va chạm, sự kiện `collision` ghi vào nhật ký engine.

## 8. Xử lý sự cố

| Hiện tượng | Cách xử lý |
|---|---|
| Tab 3D trắng hoặc không hiện | Kiểm tra driver GPU; thử tắt **Vỏ trong suốt** và hạ LOD |
| fps thấp | Giảm số feeder/linh kiện, tắt bóng đổ, dùng LOD Đơn giản |
| Mô hình CAD sai kích thước | Kiểm tra đơn vị file (mm), dùng `scale` trong `model_source` |
| Mô hình CAD lệch vị trí | Dùng `offset_mm` và `rotation_deg`; đọc quy ước gốc tọa độ |
| Không có ffmpeg | Cài ffmpeg và thêm vào PATH, hoặc dùng chuỗi PNG |
