# Quy ước mô hình CAD cho MS PnP SimLab

Đặt file mô hình thật (STL/OBJ/PLY/GLB/VRML) vào thư mục này. STEP không đọc
trực tiếp — hãy xuất STL hoặc GLB từ CAD (SolidWorks, Fusion, KiCad...).

## Quy ước chung

- **Đơn vị: mm.** Nếu file xuất theo mét, đặt `scale: 1000` trong `model_source`.
- **Trục: Z hướng lên**, X sang phải, Y ra sau — trùng hệ tọa độ máy.
- **Gốc tọa độ** của file phải khớp gốc node của bộ phận (xem bảng dưới).
- Bộ phận chuyển động: gốc file trùng gốc node; dùng `offset_mm` và
  `rotation_deg` trong `model_source` để căn chỉnh khi cần.
- Kích thước bounding box nên khớp kích thước trong layout; lệch quá 5 % sẽ
  có cảnh báo trong nhật ký.

## Gốc tọa độ theo loại bộ phận

| Bộ phận | Gốc tọa độ |
|---|---|
| Tấm đầu máy | Tâm lỗ nozzle 1 tại mặt dưới |
| Cụm Z | Tâm mặt trên, trục Z hướng xuống |
| Nozzle | Tâm mặt lắp (trên), đầu tip hướng xuống |
| Camera | Tâm mặt kính (trước), thân hướng lên |
| Feeder băng | Tâm mặt đáy đầu băng, băng chạy theo +Y |
| Cuộn băng | Tâm cuộn, trục cuộn theo X |
| Bàn PCB | Tâm mặt đáy board |
| Trạm thay nozzle | Tâm mặt đáy |
| Hộp bỏ lỗi | Tâm mặt đáy |
| Bơm | Tâm mặt đáy |
| Khung nhôm | Tâm mặt đầu thanh, thanh chạy theo +X |

## Khai báo trong layout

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

`model_source: "procedural"` (mặc định) dùng hình học sinh tự động.
