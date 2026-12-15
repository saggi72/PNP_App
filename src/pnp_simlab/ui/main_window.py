"""SimLab main window: a thin shell around :class:`SimLabPage`.

The bench itself lives in :mod:`pnp_simlab.ui.simlab_page` so the unified app
can embed it; this window adds the status bar and keeps the attribute names the
existing tests use.
"""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtWidgets import QLabel, QMainWindow

from pnp_simlab.model.layout import Layout
from pnp_simlab.ui.simlab_page import SimLabPage


class MainWindow(QMainWindow):
    """The standalone SimLab window."""

    def __init__(self, layout: Layout | None = None) -> None:
        super().__init__()
        self.setWindowTitle("MS PnP SimLab")
        self.resize(1400, 900)
        self.page = SimLabPage(layout, self)
        self.setCentralWidget(self.page)
        self._build_status_bar()
        self.page.status_message.connect(self.status_label.setText)
        self.page.sim_status.connect(self.sim_label.setText)

    def _build_status_bar(self) -> None:
        self.status_label = QLabel("Sẵn sàng")
        self.statusBar().addWidget(self.status_label)
        self.ports_label = QLabel("Server: tắt")
        self.statusBar().addPermanentWidget(self.ports_label)
        self.sim_label = QLabel("t=0.00s")
        self.statusBar().addPermanentWidget(self.sim_label)

    # ---- delegation kept for the existing tests and callers ----
    @property
    def scene(self) -> object:
        return self.page.scene

    @property
    def view(self) -> object:
        return self.page.view

    @property
    def center_tabs(self) -> object:
        return self.page.center_tabs

    @property
    def properties(self) -> object:
        return self.page.properties

    @property
    def issues(self) -> object:
        return self.page.issues

    @property
    def context(self) -> object:
        return self.page.context

    @property
    def run_panel(self) -> object:
        return self.page.run_panel

    @property
    def view3d(self) -> object:
        return self.page.view3d

    @property
    def action_models(self) -> object:
        return self.page.action_models

    @property
    def model_gen(self) -> object:
        return self.page.model_gen

    def open_model_gen(self) -> None:
        self.page.open_model_gen()

    def _models_generated(self, code: int) -> None:
        self.page._models_generated(code)

    def _update_view3d(self) -> None:
        self.page._update_view3d()

    def _revalidate(self) -> None:
        self.page._revalidate()

    def closeEvent(self, event: object) -> None:
        self.page.stop()
        super().closeEvent(event)


def run_gui(layout_path: str | None = None) -> int:
    """Open the SimLab window and run the Qt event loop."""
    from PyQt6.QtWidgets import QApplication

    from pnp_studio.ui.theme import apply_theme

    app = QApplication.instance() or QApplication([])
    apply_theme(app)
    layout = Layout.load(Path(layout_path)) if layout_path else None
    window = MainWindow(layout)
    window.show()
    return app.exec()
