# Hướng dẫn nhanh — chạy thử với simulator

## 1. Chuẩn bị máy mới

1. Cài Python 3.12 từ python.org (tick "Add python.exe to PATH") và Git for Windows.
2. Mở PowerShell tại thư mục dự án và tạo môi trường:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

## 2. Mở ứng dụng

```powershell
.venv\Scripts\python.exe -m pnp_studio
```

Ứng dụng mở với driver mô phỏng (`sim`) và cấu hình mẫu `default_machine.yaml`.

## 3. Kết nối và home

1. Mục **Máy** ở thanh bên trái.
2. Chọn driver `sim`, bấm **Kết nối** — thanh trạng thái chuyển "Đã kết nối".
3. Bấm **Home** — máy về gốc tham chiếu, trạng thái "Sẵn sàng".

## 4. Jog và van

1. Chọn bước `1 mm`, bấm **X +** — tọa độ X tăng 1.000.
2. Bấm nút **n1_vac** — áp suất `n1_pressure` hiển thị −60.0 kPa; bấm lần nữa để tắt.
3. Bấm **E-STOP** đỏ để dừng khẩn cấp; bấm **Reset** để thoát trạng thái dừng.

## 5. Kiểm tra

```powershell
.venv\Scripts\python.exe -m pytest -q
```

Toàn bộ test chạy không cần phần cứng.
