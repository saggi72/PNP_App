"""Per-profile saved positions and G-code macros, plus the console safety check (no Qt)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from pnp_studio.config.profile_store import safe_file_stem
from pnp_studio.core.paths import atomic_write_text, user_data_dir

TOOLS_DIR = "machine_tools"

DEFAULT_POSITIONS: dict[str, dict[str, float]] = {
    "Home": {"X": 0.0, "Y": 0.0},
    "Thay nozzle": {"X": 20.0, "Y": 20.0},
    "Hộp bỏ lỗi": {"X": 380.0, "Y": 20.0},
    "Camera dưới": {"X": 355.0, "Y": 50.0},
}

DEFAULT_MACROS: dict[str, list[str]] = {
    "Đọc vị trí": ["M114"],
    "Thông tin firmware": ["M115"],
}

# Lines that move the machine, switch outputs or change firmware state.
_DANGEROUS = re.compile(
    r"^\s*(?:N\d+\s+)?(?:G0*[0-3]\b|G28|G29|G92|G38|\$H|\$J|\$X|M3\b|M4\b|M5\b|M42|M106|M107|"
    r"M112|M500|M502|M999|M17|M18|M84|T\d|M10[49]\b|M140|M190|M303|M851|M92\b|M201|M203|"
    r"M206|M211|\$RST|\$\d+\s*=|\$SLP|M410|M120|M121)",
    re.IGNORECASE,
)


# Commands refused by the console unless the profile's tools file lists otherwise.
DEFAULT_BLOCKED = ["M500", "M502", "$RST", "M303"]


def command_word(line: str) -> str:
    """First command word of a line, upper case, line number stripped (``N10 g1 x1`` -> ``G1``)."""
    words = line.strip().upper().split()
    if words and re.fullmatch(r"N\d+", words[0]):
        words = words[1:]
    if not words:
        return ""
    word = words[0]
    if word.startswith("$"):
        return word.split("=")[0]
    match = re.match(r"([A-Z])0*(\d+(?:\.\d+)?)", word)
    return f"{match.group(1)}{match.group(2)}" if match else word


def is_blocked(line: str, blocked: list[str]) -> bool:
    """True when the command word of ``line`` is in the blocked list."""
    word = command_word(line)
    return bool(word) and word in {command_word(item) for item in blocked}


def is_dangerous(line: str) -> bool:
    """True for console lines that need a confirmation before sending."""
    return bool(_DANGEROUS.match(line))


@dataclass
class MachineTools:
    """Saved positions and macros of one machine profile."""

    positions: dict[str, dict[str, float]]
    macros: dict[str, list[str]]
    blocked: list[str] = field(default_factory=lambda: list(DEFAULT_BLOCKED))
    # Nozzle id -> mounted tip id, and the saved positions visited to change a tip.
    mounted: dict[str, str] = field(default_factory=dict)
    change_steps: list[str] = field(default_factory=lambda: ["Thay nozzle"])


def tools_path(profile_name: str) -> Path:
    """File holding the positions and macros of a profile."""
    folder = user_data_dir() / TOOLS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{safe_file_stem(profile_name)}.yaml"


def _positions(raw: Any) -> dict[str, dict[str, float]]:
    result: dict[str, dict[str, float]] = {}
    if not isinstance(raw, dict):
        return result
    for name, axes in raw.items():
        if not isinstance(axes, dict):
            continue
        try:
            result[str(name)] = {str(axis): float(value) for axis, value in axes.items()}
        except (TypeError, ValueError):
            continue
    return result


def _macros(raw: Any) -> dict[str, list[str]]:
    if not isinstance(raw, dict):
        return {}
    return {
        str(name): [str(line) for line in lines]
        for name, lines in raw.items()
        if isinstance(lines, list)
    }


def load_tools(profile_name: str, path: Path | None = None) -> MachineTools:
    """Positions and macros of a profile; defaults when nothing is saved yet."""
    target = path or tools_path(profile_name)
    if not target.is_file():
        return MachineTools(
            {k: dict(v) for k, v in DEFAULT_POSITIONS.items()},
            {k: list(v) for k, v in DEFAULT_MACROS.items()},
        )
    try:
        data = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    blocked = data.get("blocked")
    mounted = data.get("mounted")
    steps = data.get("change_steps")
    return MachineTools(
        _positions(data.get("positions")),
        _macros(data.get("macros")),
        [str(item) for item in blocked] if isinstance(blocked, list) else list(DEFAULT_BLOCKED),
        {str(k): str(v) for k, v in mounted.items()} if isinstance(mounted, dict) else {},
        [str(item) for item in steps] if isinstance(steps, list) else ["Thay nozzle"],
    )


def save_tools(profile_name: str, tools: MachineTools, path: Path | None = None) -> Path:
    """Write positions and macros of a profile."""
    target = path or tools_path(profile_name)
    text = yaml.safe_dump(
        {
            "positions": tools.positions,
            "macros": tools.macros,
            "blocked": tools.blocked,
            "mounted": tools.mounted,
            "change_steps": tools.change_steps,
        },
        allow_unicode=True,
        sort_keys=False,
    )
    atomic_write_text(target, text)
    return target
