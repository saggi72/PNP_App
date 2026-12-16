# Hướng dẫn vận hành — MS PnP (app thống nhất)

Tài liệu cho **người vận hành** máy gắp đặt linh kiện (pick-and-place). Đi theo đúng thứ tự các
bước dưới đây trong một ca làm việc. Đưa một máy mới vào dùng lần đầu: xem
[docs/user/dua_may_that_vao_su_dung.md](docs/user/dua_may_that_vao_su_dung.md). Chi tiết từng trang:
[docs/user/unified_app.md](docs/user/unified_app.md).

Thuật ngữ dùng trong tài liệu:

| Từ | Nghĩa |
| --- | --- |
| **Home** | Cho máy chạy về gốc tham chiếu để biết vị trí thật của các trục |
| **Nozzle** | Đầu hút linh kiện |
| **Feeder** | Khay/băng cấp linh kiện |
| **Fiducial** | Dấu tròn trên mạch in dùng để căn vị trí mạch |
| **Chạy khô** | Máy chạy đủ đường đi nhưng không bật hút, không gắp linh kiện |
| **Giới hạn mềm** | Vùng hành trình phần mềm cho phép, ngoài vùng này lệnh bị từ chối |

---

## 1. Mở app

- Bấm đúp `run.bat` (hoặc `powershell -ExecutionPolicy Bypass -File .\run.ps1`). Lần đầu app tự
  tạo môi trường Python, cần mạng.
- App mở ở **Bảng điều khiển**. Thanh bên trái chia nhóm: *Vận hành*, *Chuẩn bị*,
  *Bảo trì & báo cáo*, *Kỹ thuật*, *Trợ giúp*. Ở chế độ **Vận hành** chỉ thấy các trang được phép;
  Kỹ sư bấm nút chế độ ở đầu cửa sổ và nhập PIN để thấy đủ.
- Nhập tên vào ô **Người vận hành** ở đầu cửa sổ — tên này được ghi vào nhật ký ca.
- Nút **A+ Chữ lớn** và **☾ Tối / ☀ Sáng** ở đầu cửa sổ đổi cỡ chữ và màu nền; lựa chọn được lưu.

## 2. Chọn hồ sơ máy

Ô **Hồ sơ** ở đầu cửa sổ cho biết app đang điều khiển máy nào: `SimLab` (máy mô phỏng) hay một máy
thật (driver G-code). Chỉ Kỹ sư đổi được hồ sơ. Khi đổi, app ngắt kết nối an toàn rồi dựng lại
driver ở nền: thanh trạng thái báo *"Đang chuyển…"* và nút Kết nối bị khóa tới khi xong. Không đổi
được hồ sơ khi job đang chạy hoặc máy đang lỗi.

## 3. Kết nối

1. Mở trang **Vận hành**.
2. Với máy thật, chọn cổng COM và tốc độ baud (nút **↻** quét lại danh sách cổng).
3. Bấm **Kết nối**. Chip trạng thái lớn ở đầu cửa sổ chuyển sang **Đã kết nối**.

Lần kết nối đầu tiên tới máy thật trong phiên: app hỏi xác nhận, giới hạn tốc độ **20 %** và bắt
job đầu tiên **chạy khô**. Chỉ Kỹ sư gỡ được giới hạn này.

## 4. Home

Bấm **HOME** và xác nhận. Đứng gần nút E-STOP khi máy chạy. Xong, chip chuyển **Sẵn sàng**.
Chưa Home thì không jog và không chạy job được (lỗi E201).

## 5. Nạp job

- Trang **Vận hành** → **Nạp file .CSV / .POS** (hoặc trang **Job** → **Nhập .pos KiCad** /
  **Nhập CSV**). Bảng placement hiện mỗi dòng một linh kiện; bản đồ bàn máy vẽ vị trí.
- App kiểm tra package có trong **Thư viện** và nozzle đang gắn có hợp với package không; nếu
  không, app báo trước khi chạy.
- Mở **Chuẩn bị chạy** và làm cho đủ 6 bước có dấu ✔: Kết nối → Home → Feeder → Hiệu chuẩn →
  Job → Sẵn sàng. Bước nào chưa xong thì nút **Bắt đầu** bị khóa.

## 6. Căn fiducial

1. Trang **Job** → nhóm mạch in: nhập toạ độ fiducial theo file thiết kế.
2. Đưa camera tới từng fiducial (jog) rồi bấm **Lấy vị trí đầu máy cho dòng chọn**, hoặc bấm
   **Quét Fiducial** ở trang Vận hành để app tự tìm.
3. Bấm **Tính căn chỉnh**. App báo độ lệch và góc xoay; mọi toạ độ đặt được tự hiệu chỉnh.
   **Bỏ căn chỉnh** để quay về toạ độ thiết kế.

## 7. Chạy khô

Trang **Chạy** → tick **Chạy khô (không hút)** → **Bắt đầu**. Quan sát đường đi của đầu máy: phải
đi đúng feeder và đúng vị trí trên mạch, không va chạm. **Từng bước** dừng sau mỗi linh kiện để
kiểm tra kỹ.

## 8. Chạy thật

1. Bỏ tick **Chạy khô**; nên tick **Kiểm tra chân không** để phát hiện gắp hụt.
2. Bấm **Bắt đầu** và xác nhận.
3. Trong lúc chạy: **Tạm dừng** / **Tiếp tục** giữa hai linh kiện; **Dừng** kết thúc job sau bước
   đang làm; **E-STOP** (hoặc phím Esc) dừng khẩn cấp ngay.
4. Các ô số liệu hiện số đã đặt, số lỗi, thời gian và tốc độ CPH.

## 9. Xử lý lỗi trong lúc chạy

| Tình huống | App làm gì | Người vận hành làm gì |
| --- | --- | --- |
| Gắp hụt (chân không yếu) | Thử lại 2 lần, mỗi lần bỏ linh kiện vào khay loại, rồi hỏi | Kiểm tra nozzle/feeder → **Thử lại**, **Bỏ qua** hoặc **Hủy** |
| Feeder hết băng | Dừng trước khi gắp, báo tên feeder | Nạp băng → **Thử lại**, hoặc **Bỏ qua** |
| Mất kết nối | Tắt hút, kết thúc job, báo dòng đang làm | Kiểm tra cáp/nguồn → Kết nối → Home → chạy lại với **Từ dòng** = dòng báo |
| E-STOP | Máy dừng, tắt hút | Gỡ nguyên nhân → **Reset** → Home → chạy lại **Từ dòng** |
| Lỗi khác | Hộp lỗi có mã lỗi và nút **Xem hướng dẫn** | Làm theo bảng mã lỗi bên dưới |

Mọi lỗi được lưu ở **Lịch sử lỗi** (trang Trợ giúp, hoặc nút trên Bảng điều khiển).

## 10. Kết ca

1. Chờ job kết thúc (hoặc **Dừng**). Tắt bơm hút.
2. Xem **Báo cáo** → **Nhật ký ca**: mỗi job có thời gian, người chạy, số linh kiện, CPH, số lỗi,
   kết quả. **Xuất CSV** nếu cần gửi đi.
3. Xem dải cảnh báo bảo trì trên **Bảng điều khiển**; việc đến hạn thì làm và ghi ở trang **Bảo trì**.
4. Ngắt kết nối rồi đóng app. Đóng app khi job còn chạy vẫn an toàn (app dừng job và tắt cổng),
   nhưng không nên làm vậy.

---

## 11. An toàn

- **E-STOP** đỏ luôn ở đầu cửa sổ; phím **Esc** cũng dừng khẩn cấp.
- **ERROR** và **ESTOP** là trạng thái chốt: máy chỉ thoát bằng **Reset**, sau đó phải Home lại.
- Khi có lỗi, app tự tắt bơm và mọi van.
- Lệnh gõ ở Console được kiểm giới hạn mềm (cả chế độ tương đối `G91`); `G92`, `G20` và các lệnh
  nguy hiểm bị chặn hoặc phải xác nhận.

## 12. Bảng mã lỗi

| Mã | Nghĩa | Nguyên nhân thường gặp | Cách xử lý |
| --- | --- | --- | --- |
| E101 | Không mở được cổng kết nối | Cổng COM sai, bị chương trình khác chiếm, chưa cắm cáp | Kiểm tra cáp USB, đóng phần mềm khác đang dùng cổng, chọn lại COM rồi kết nối lại |
| E102 | Mất kết nối với máy | Rút cáp, bo điều khiển khởi động lại, nhiễu | Kiểm tra cáp và nguồn bo, kết nối lại và Home lại |
| E103 | Hết thời gian chờ phản hồi | Firmware không trả lời, lệnh bị mất | Kiểm tra firmware và cáp; lặp lại thì khởi động lại bo điều khiển |
| E104 | Firmware báo lỗi | Lệnh sai cú pháp hoặc quá giới hạn | Đọc chi tiết lỗi, kiểm tra lệnh và giới hạn hành trình rồi thử lại |
| E201 | Máy chưa Home | Ra lệnh chuyển động trước khi Home | Bấm **Home** trước khi jog hoặc chạy job |
| E202 | Vượt giới hạn hành trình | Đích nằm ngoài giới hạn mềm | Giảm khoảng di chuyển hoặc kiểm tra toạ độ đích |
| E203 | Home thất bại | Công tắc hành trình không báo, có vật cản | Kiểm tra công tắc hành trình và đường chạy rồi Home lại |
| E204 | Trạng thái không cho phép | Thao tác khi máy đang ở trạng thái khác | Đưa máy về đúng trạng thái (kết nối, Home hoặc Reset) rồi làm lại |
| E301 | Không đạt độ chân không | Rò hoặc tắc đầu hút, ống, bơm | Kiểm tra nozzle, ống dẫn và bơm chân không rồi thử lại |
| E901 | Cấu hình không hợp lệ | File cấu hình/hồ sơ sai định dạng | Sửa theo thông báo, hoặc khôi phục từ bản sao lưu (Cài đặt → Khôi phục) |
| E902 | Lỗi nội bộ | Lỗi phần mềm hoặc dữ liệu lạ | Ghi lại thao tác vừa làm, gửi kèm file log cho người phát triển |

Bảng này lấy từ `ERROR_CATALOG` trong `src/pnp_studio/core/errors.py`; hộp lỗi trong app hiện đúng
nội dung đó.

## 13. Câu hỏi thường gặp / sự cố

| Hiện tượng | Cách xử lý |
| --- | --- |
| Nút **Bắt đầu** xám | Mở **Chuẩn bị chạy**, xem bước nào chưa ✔ (di chuột lên nút để xem lý do) |
| Nút Home/Jog xám | Chưa kết nối, hoặc máy đang ERROR/ESTOP → Reset, Kết nối, Home |
| Không thấy trang Máy, Console, Hồ sơ | Đang ở chế độ Vận hành; nhờ Kỹ sư mở khóa |
| Máy chạy chậm bất thường | Lần đầu nối máy thật bị giới hạn 20 % tốc độ; Kỹ sư gỡ ở đầu cửa sổ |
| Linh kiện đặt lệch đều một hướng | Căn fiducial lại; kiểm tra hiệu chuẩn camera/nozzle ở trang **Hiệu chuẩn** |
| Gắp hụt liên tục ở một feeder | Kiểm tra băng đã kéo đúng bước, vị trí feeder, nozzle có hợp package |
| Báo E103 rồi lệnh sau vẫn chạy | Bình thường: sau timeout app tự đồng bộ lại với firmware trước lệnh kế |
| Lệnh `G92` ở Console bị từ chối | Cố ý: dời hệ toạ độ làm giới hạn mềm sai. Dùng Home |
| Cửa sổ không mở / báo thiếu thư viện | Chạy lại `run.ps1` để cài; xem `docs/BAN_GIAO.md` |
| Chữ quá nhỏ trên màn cảm ứng | Bấm **A+ Chữ lớn** |
