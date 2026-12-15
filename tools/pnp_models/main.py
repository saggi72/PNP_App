"""Điểm chạy chính cho bộ công cụ sinh mô hình 3D PNP.

Chạy: python tools/pnp_models/main.py        -> mở giao diện đồ họa
      python tools/pnp_models/main.py --cli  -> menu chữ trong terminal
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.pnp_models import gen_models

MENU = """
=== MS PnP SimLab — sinh mô hình 3D ===
1. Sinh toàn bộ (G0–G7) + kiểm tra + preview + zip
2. Sinh một đợt (G0–G7) + kiểm tra + preview
3. Sinh một mô hình theo id + kiểm tra + preview
4. Kiểm tra chồng lấn (G7)
5. Đóng gói zip
0. Thoát
"""


def ask(prompt: str, default: str = "") -> str:
    """Đọc một dòng từ bàn phím, trả về giá trị mặc định khi để trống."""
    value = input(prompt).strip()
    return value or default


def run(args: list[str]) -> int:
    """Gọi CLI gen_models với tham số; trả về mã thoát."""
    try:
        return gen_models.main(args)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1


def cli_main() -> int:
    """Vòng lặp menu chữ."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    while True:
        print(MENU)
        choice = ask("Chọn: ")
        if choice == "0":
            return 0
        if choice == "1":
            code = run(["--group", "ALL", "--check", "--preview", "--zip"])
        elif choice == "2":
            group = ask("Đợt (G0–G7): ", "G1").upper()
            code = run(["--group", group, "--check", "--preview"])
        elif choice == "3":
            model_id = ask("id mô hình (ví dụ head/nozzle_juki_503): ")
            if not model_id:
                print("Cần id mô hình.")
                continue
            code = run(["--only", model_id, "--check", "--preview"])
        elif choice == "4":
            code = run(["--group", "G7", "--overlap"])
        elif choice == "5":
            code = run(["--group", "ALL", "--zip"])
        else:
            print("Lựa chọn không hợp lệ.")
            continue
        if code:
            print(f"Kết thúc với mã lỗi {code}.")
        else:
            print("Xong.")


def main(argv: list[str] | None = None) -> int:
    """Mở giao diện đồ họa, hoặc menu chữ khi có --cli."""
    args = sys.argv[1:] if argv is None else argv
    if "--cli" in args:
        return cli_main()
    from tools.pnp_models import gui

    return gui.main()


if __name__ == "__main__":
    raise SystemExit(main())
