# Bộ mô hình 3D máy PNP cho MS PnP SimLab

Thư mục này chứa mô hình 3D sinh bằng code Python cho chế độ xem 3D của SimLab
(tab **3D**). Mọi mô hình sinh từ `tools/pnp_models/`, kích thước đọc từ
`tools/pnp_models/config/pnp_models_config.yaml`.

## Cài đặt

```powershell
pip install trimesh shapely mapbox-earcut manifold3d pyyaml matplotlib
# tuỳ chọn, để kiểm tra đọc file giống SimLab và render preview đẹp hơn:
pip install pyvista
```

Python 3.12. Không cần CadQuery, FreeCAD, Blender hay OpenSCAD.

## Sinh mô hình

Cách dùng chính — **trong app SimLab**: mở app rồi bấm nút **Sinh mô hình 3D**
trên thanh công cụ (hộp thoại có đợt, kiểm tra, preview, zip, log, ảnh preview).

Chạy độc lập (cùng hộp thoại đó, không cần mở app):

```powershell
python tools/pnp_models/main.py
```

Menu chữ trong terminal:

```powershell
python tools/pnp_models/main.py --cli
```

Lệnh trực tiếp:

```powershell
# một đợt
python tools/pnp_models/gen_models.py --group G1 --check --preview

# một mô hình
python tools/pnp_models/gen_models.py --only motion/gantry_y --check

# toàn bộ
python tools/pnp_models/gen_models.py --group ALL --check --preview

# kiểm tra chồng lấn cụm đầu máy với cụm cố định
python tools/pnp_models/gen_models.py --group G7 --overlap

# đóng gói zip cuối đợt
python tools/pnp_models/gen_models.py --group ALL --zip
```

Tùy chọn khác: `--lod chuan,hd`, `--gltf-std` (ghi thêm bản mét, Y hướng lên vào
`assets/models/preview/gltf_std/`).

## Sửa kích thước

Mở `tools/pnp_models/config/pnp_models_config.yaml`, sửa số, chạy lại lệnh sinh.
Mỗi giá trị có comment "mặc định — sửa cho khớp layout/hàng thật". Chỗ nào chưa
chắc, code ghi `ASSUMPTION:` và mục `assumptions` trong manifest để đo lại trên
hàng thật.

## Gắn vào SimLab

1. Sinh mô hình, xem `assets/models/manifest.yaml`.
2. Trong layout SimLab, đặt `model_source` của bộ phận theo mục `model_source`
   trong manifest (đã có sẵn `file`, `scale: 1.0`, `offset_mm`, `rotation_deg`).
3. Bản dán nhanh: `assets/models/layout_snippet.yaml`.
4. SimLab đọc GLB bằng `Plotter.import_gltf` (giữ nhiều vật liệu), đọc STL bằng
   `pyvista.read`. GLB ghi theo quy ước SimLab: mm, Z hướng lên.

## Thay bằng CAD thật

Khi có CAD thật của một bộ phận, thay `model_source.file` trỏ tới file CAD đã
xuất GLB/STL, giữ nguyên `scale`, `offset_mm`, `rotation_deg` nếu gốc tọa độ
trùng anchor tương ứng trong manifest. Nếu gốc khác, chỉnh `offset_mm` theo
anchor ghi trong manifest.

## Cấu trúc

```
tools/pnp_models/
├── gen_models.py          # CLI
├── config/pnp_models_config.yaml
├── lib/                   # primitives, materials, export, checks, preview
└── parts/                 # helper, frame, motion, motors, head, vision,
                           # feeder, fixture, auxiliary, assembly
assets/models/
├── helper/ frame/ motion/ head/ vision/ feeder/ fixture/ auxiliary/ preview/
├── manifest.yaml
├── layout_snippet.yaml
└── preview/               # ảnh iso từng mô hình + contact sheet từng đợt
```

## Đợt

| Đợt | Nội dung |
|---|---|
| G0 | Nền + mẫu kiểm tra `helper/calib_axes` |
| G1 | Khung: cụm khung, tấm đế, thanh định hình, chân chỉnh, ke góc |
| G2 | Truyền động XY: ray, con trượt, vít me, gối đỡ, khớp nối, cảm biến, gantry Y, carriage X, động cơ NEMA 17/23 |
| G3 | Đầu máy: tấm đầu máy, trượt Z1/Z2, động cơ trục rỗng, khớp quay, đầu gá nozzle, nozzle Juki 501–506 |
| G4 | Thị giác: camera trên, camera dưới, gá chỉnh camera |
| G5 | Cấp linh kiện: feeder băng điện, cuộn 7 inch, thanh gá feeder, giá cuộn, feeder dải, khay JEDEC, gá khay |
| G6 | Giữ PCB và phụ trợ: bàn kẹp PCB, chốt đỡ, trạm thay nozzle, thùng phế, tấm hiệu chuẩn, hệ chân không, nút dừng khẩn, hộp điện, vỏ máy, mắt xích dẫn cáp |
| G7 | Tổng hợp: lắp toàn máy ở home, kiểm tra chồng lấn |

## Kiểm tra tự động

`--check` chạy cho từng mô hình:

1. Đọc lại GLB bằng trimesh: bounding box khớp giá trị kỳ vọng ±0.01 mm; gốc
   đúng quy tắc.
2. Có pyvista: `pyvista.read` cho cùng bounding box (cách SimLab đọc).
3. Tên vật liệu thuộc bảng vật liệu; không NaN; không mặt suy biến; số tam giác
   trong ngân sách; cảnh báo nếu khối đặc không kín.
4. Anchors nằm trong hoặc trên bounding box (trừ anchor ảo như `focus_point`).
5. So các kích thước catalog chính với bảng trong code.
6. Sinh ảnh preview và contact sheet từng đợt.

Có lỗi thì exit code khác 0.
