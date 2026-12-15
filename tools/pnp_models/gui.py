"""Mở hộp thoại sinh mô hình 3D của app SimLab.

Giao diện duy nhất nằm trong app: ``src/pnp_simlab/ui/model_gen_dialog.py``.
Trong app, mở bằng nút **Sinh mô hình 3D** trên thanh công cụ; chạy độc lập
bằng ``python tools/pnp_models/main.py`` (cùng hộp thoại đó).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for path in (ROOT, ROOT / "src"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from pnp_simlab.ui.model_gen_dialog import run_dialog


def main() -> int:
    """Mở hộp thoại sinh mô hình."""
    return run_dialog()


if __name__ == "__main__":
    raise SystemExit(main())
