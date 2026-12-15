"""Hộp thoại sinh mô hình 3D tích hợp trong app SimLab.

Mở từ thanh công cụ của cửa sổ chính (**Sinh mô hình 3D**). Hộp thoại chạy
``tools/pnp_models/gen_models.py`` trong luồng nền, hiện log và ảnh preview;
mô hình ghi vào ``assets/models/`` — đúng thư mục view 3D đọc qua
``model_source``.

Chạy độc lập (không cần mở app): ``python tools/pnp_models/main.py``.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PyQt6.QtCore import Qt, QThread, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QFont, QPixmap, QTextCursor
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

# Gốc dự án: src/pnp_simlab/ui/model_gen_dialog.py -> parents[3].
ROOT = Path(__file__).resolve().parents[3]
PREVIEW_DIR = ROOT / "assets" / "models" / "preview"
GROUPS = ["ALL", "G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7"]


class _SignalWriter:
    """Thay sys.stdout để đẩy log lên giao diện qua signal."""

    def __init__(self, emit) -> None:
        self._emit = emit

    def write(self, text: str) -> None:
        if text:
            self._emit(text)

    def flush(self) -> None:
        pass


class _Worker(QThread):
    """Chạy gen_models.main trong luồng nền."""

    log = pyqtSignal(str)
    done = pyqtSignal(int)

    def __init__(self, args: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.args = args

    def run(self) -> None:
        writer = _SignalWriter(self.log.emit)
        old_stdout = sys.stdout
        sys.stdout = writer
        try:
            # Nạp trễ: app vẫn mở được khi thiếu thư viện sinh mô hình.
            if str(ROOT) not in sys.path:
                sys.path.insert(0, str(ROOT))
            from tools.pnp_models import gen_models

            code = gen_models.main(self.args)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
        except Exception as exc:  # noqa: BLE001 - hiện lỗi lên giao diện
            self.log.emit(f"\nLỖI: {exc}\n")
            code = 1
        finally:
            sys.stdout = old_stdout
        self.done.emit(code)


class PreviewLabel(QLabel):
    """Nhãn hiển thị ảnh preview, tự co giãn theo khung."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setText("Chưa có ảnh preview")
        self._pixmap: QPixmap | None = None

    def set_image(self, path: Path) -> bool:
        """Nạp ảnh từ đường dẫn; trả về True nếu đọc được."""
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            self.setText(f"Không đọc được ảnh: {path.name}")
            return False
        self._pixmap = pixmap
        self._rescale()
        return True

    def _rescale(self) -> None:
        if self._pixmap is None:
            return
        size = self.size()
        if size.width() < 10 or size.height() < 10:
            return
        self.setPixmap(
            self._pixmap.scaled(
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._rescale()


class ModelGenDialog(QDialog):
    """Sinh mô hình GLB/STL cho view 3D từ tools/pnp_models."""

    generation_finished = pyqtSignal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Sinh mô hình 3D")
        self.resize(1000, 640)
        self.worker: _Worker | None = None
        self.last_code: int | None = None
        self._build()

    def _build(self) -> None:
        layout = QVBoxLayout(self)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Đợt:"))
        self.group = QComboBox()
        self.group.addItems(GROUPS)
        controls.addWidget(self.group)

        controls.addWidget(QLabel("Mô hình:"))
        self.model = QLineEdit()
        self.model.setPlaceholderText("id mô hình (để trống = theo đợt)")
        self.model.setMinimumWidth(240)
        controls.addWidget(self.model)

        self.check = QCheckBox("Kiểm tra")
        self.check.setChecked(True)
        self.preview = QCheckBox("Preview")
        self.preview.setChecked(True)
        self.zip = QCheckBox("Zip")
        self.overlap = QCheckBox("Chồng lấn")
        for box in (self.check, self.preview, self.zip, self.overlap):
            controls.addWidget(box)

        self.run_button = QPushButton("Chạy")
        self.run_button.clicked.connect(self.run_generation)
        controls.addWidget(self.run_button)

        self.open_button = QPushButton("Mở thư mục preview")
        self.open_button.clicked.connect(self._open_preview_dir)
        controls.addWidget(self.open_button)
        controls.addStretch(1)
        layout.addLayout(controls)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setFont(QFont("Consolas", 9))
        splitter.addWidget(self.log)
        self.preview_label = PreviewLabel()
        splitter.addWidget(self.preview_label)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, 1)

        self.status = QLabel("Sẵn sàng")
        layout.addWidget(self.status)

    def build_args(self) -> list[str]:
        """Tham số dòng lệnh cho gen_models từ trạng thái giao diện."""
        args: list[str] = []
        model_id = self.model.text().strip()
        if model_id:
            args.extend(["--only", model_id])
        else:
            args.extend(["--group", self.group.currentText()])
        if self.check.isChecked():
            args.append("--check")
        if self.preview.isChecked():
            args.append("--preview")
        if self.zip.isChecked():
            args.append("--zip")
        if self.overlap.isChecked():
            args.append("--overlap")
        return args

    def run_generation(self) -> None:
        """Chạy sinh mô hình trong luồng nền."""
        if self.worker is not None and self.worker.isRunning():
            return
        args = self.build_args()
        self.log.clear()
        self.run_button.setEnabled(False)
        self.status.setText("Đang chạy: " + " ".join(args))
        self.worker = _Worker(args, self)
        self.worker.log.connect(self._append_log)
        self.worker.done.connect(self._finish)
        self.worker.start()

    def _append_log(self, text: str) -> None:
        cursor = self.log.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.log.setTextCursor(cursor)
        self.log.insertPlainText(text)

    def _finish(self, code: int) -> None:
        self.last_code = code
        self.run_button.setEnabled(True)
        self.status.setText("Xong" if code == 0 else f"Kết thúc với mã lỗi {code}")
        self._show_preview()
        self.generation_finished.emit(code)

    def _show_preview(self) -> None:
        model_id = self.model.text().strip()
        candidates: list[Path] = []
        if model_id:
            candidates.append(PREVIEW_DIR / f"{model_id}.png")
        group = self.group.currentText()
        if group != "ALL":
            candidates.append(PREVIEW_DIR / f"contact_sheet_{group}.png")
        candidates.extend(sorted(PREVIEW_DIR.glob("contact_sheet_*.png"), reverse=True))
        for path in candidates:
            if path.exists() and self.preview_label.set_image(path):
                return

    def _open_preview_dir(self) -> None:
        PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(PREVIEW_DIR)))

    def closeEvent(self, event) -> None:
        if self.worker is not None and self.worker.isRunning():
            QMessageBox.information(
                self, "Đang sinh mô hình", "Vui lòng chờ quá trình sinh mô hình kết thúc."
            )
            event.ignore()
            return
        super().closeEvent(event)


def run_dialog() -> int:
    """Mở hộp thoại độc lập (dùng khi chạy ngoài app)."""
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv)
    dialog = ModelGenDialog()
    dialog.show()
    return app.exec()
