"""Error codes, error catalog and the PnpError exception."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ErrorCode(StrEnum):
    """Stable error codes used across the whole application."""

    CONNECT_FAILED = "E101"
    CONNECTION_LOST = "E102"
    COMMAND_TIMEOUT = "E103"
    FIRMWARE_ERROR = "E104"
    NOT_HOMED = "E201"
    SOFT_LIMIT = "E202"
    HOMING_FAILED = "E203"
    INVALID_STATE = "E204"
    VACUUM_NOT_REACHED = "E301"
    CONFIG_INVALID = "E901"
    INTERNAL = "E902"


@dataclass(frozen=True)
class ErrorInfo:
    """Human readable description of an error code."""

    title_vi: str
    title_en: str
    cause_vi: str
    fix_vi: str


ERROR_CATALOG: dict[ErrorCode, ErrorInfo] = {
    ErrorCode.CONNECT_FAILED: ErrorInfo(
        title_vi="Không mở được cổng kết nối",
        title_en="Connection failed",
        cause_vi="Cổng COM sai, đang bị chương trình khác chiếm, hoặc cáp USB chưa cắm.",
        fix_vi="Kiểm tra cáp USB, đóng phần mềm khác đang dùng cổng, chọn lại cổng COM rồi kết nối lại.",
    ),
    ErrorCode.CONNECTION_LOST: ErrorInfo(
        title_vi="Mất kết nối với máy",
        title_en="Connection lost",
        cause_vi="Cáp USB bị rút, bo điều khiển khởi động lại, hoặc nhiễu đường truyền.",
        fix_vi="Kiểm tra cáp và nguồn bo điều khiển, sau đó kết nối lại và home lại máy.",
    ),
    ErrorCode.COMMAND_TIMEOUT: ErrorInfo(
        title_vi="Hết thời gian chờ phản hồi",
        title_en="Command timeout",
        cause_vi="Firmware không trả lời lệnh trong thời gian cho phép, hoặc lệnh bị mất.",
        fix_vi="Kiểm tra firmware và cáp kết nối; nếu lặp lại, khởi động lại bo điều khiển.",
    ),
    ErrorCode.FIRMWARE_ERROR: ErrorInfo(
        title_vi="Firmware báo lỗi",
        title_en="Firmware error",
        cause_vi="Firmware trả về dòng lỗi cho lệnh vừa gửi, ví dụ lệnh sai cú pháp hoặc quá giới hạn.",
        fix_vi="Đọc chi tiết lỗi, kiểm tra lệnh và giới hạn hành trình, rồi thử lại.",
    ),
    ErrorCode.NOT_HOMED: ErrorInfo(
        title_vi="Máy chưa home",
        title_en="Machine not homed",
        cause_vi="Lệnh chuyển động được gửi khi máy chưa home nên vị trí chưa xác định.",
        fix_vi="Bấm Home để máy về gốc tham chiếu trước khi jog hoặc chạy job.",
    ),
    ErrorCode.SOFT_LIMIT: ErrorInfo(
        title_vi="Vượt giới hạn hành trình",
        title_en="Soft limit exceeded",
        cause_vi="Tọa độ đích nằm ngoài vùng hành trình an toàn của trục.",
        fix_vi="Giảm khoảng di chuyển hoặc kiểm tra lại tọa độ đích.",
    ),
    ErrorCode.HOMING_FAILED: ErrorInfo(
        title_vi="Home thất bại",
        title_en="Homing failed",
        cause_vi="Máy không hoàn tất home trong thời gian cho phép, hoặc công tắc hành trình không báo.",
        fix_vi="Kiểm tra công tắc hành trình và vật cản trên đường chạy, rồi home lại.",
    ),
    ErrorCode.INVALID_STATE: ErrorInfo(
        title_vi="Trạng thái máy không cho phép thao tác",
        title_en="Invalid state",
        cause_vi="Thao tác được yêu cầu khi máy đang ở trạng thái không phù hợp.",
        fix_vi="Đưa máy về trạng thái đúng (kết nối, home hoặc reset) rồi thực hiện lại.",
    ),
    ErrorCode.VACUUM_NOT_REACHED: ErrorInfo(
        title_vi="Không đạt độ chân không",
        title_en="Vacuum not reached",
        cause_vi="Áp suất hút không đạt ngưỡng trong thời gian cho phép, có thể do rò hoặc tắc.",
        fix_vi="Kiểm tra đầu hút, ống dẫn và bơm chân không, rồi thử lại.",
    ),
    ErrorCode.CONFIG_INVALID: ErrorInfo(
        title_vi="Cấu hình không hợp lệ",
        title_en="Config invalid",
        cause_vi="File cấu hình sai định dạng, thiếu trường bắt buộc hoặc giá trị không hợp lệ.",
        fix_vi="Sửa file cấu hình theo thông báo lỗi, hoặc khôi phục từ bản sao lưu trong thư mục backups.",
    ),
    ErrorCode.INTERNAL: ErrorInfo(
        title_vi="Lỗi nội bộ",
        title_en="Internal error",
        cause_vi="Lỗi không mong đợi trong phần mềm hoặc dữ liệu đầu vào không có trong cấu hình.",
        fix_vi="Ghi lại thao tác vừa làm và báo cho người phát triển kèm file log.",
    ),
}


class PnpError(Exception):
    """Exception carrying an ErrorCode and an operator friendly message."""

    def __init__(self, code: ErrorCode, detail: str = "") -> None:
        self.code = code
        self.detail = detail
        super().__init__(str(self))

    def __str__(self) -> str:
        info = ERROR_CATALOG[self.code]
        text = f"{self.code.value}: {info.title_en}"
        if self.detail:
            text += f" — {self.detail}"
        return text
