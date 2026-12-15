"""G-code dialect table: Marlin, Duet (RepRapFirmware) and GRBL.

Each dialect lists the commands the driver sends and how replies are parsed.
The machine profile picks one by name; the driver never hard-codes a firmware.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

Flavor = Literal["marlin", "duet", "grbl"]
FLAVORS: tuple[Flavor, ...] = ("marlin", "duet", "grbl")

NUMBER = r"-?\d+(?:\.\d+)?"


@dataclass(frozen=True)
class Dialect:
    """Commands and reply patterns of one firmware family."""

    flavor: Flavor
    firmware_cmd: str
    home_cmd: str
    move_cmd: str
    wait_cmd: str
    position_cmd: str
    estop_cmd: str
    ok_regex: str
    error_regex: str
    busy_regex: str
    # True when the position query is a realtime status report without "ok" (GRBL "?").
    position_is_status: bool = False
    supports_checksum: bool = True

    def position_regex(self, letters: Sequence[str]) -> str:
        """Regex with one named group per axis letter for the position reply."""
        if self.position_is_status:
            # GRBL: <Idle|MPos:1.000,2.000,3.000|...> — values in axis order.
            # GRBL reports 3 values, grblHAL up to 6: later axes are optional.
            if not letters:
                return r"[MW]Pos:"
            first = f"(?P<{letters[0]}>{NUMBER})"
            rest = "".join(f"(?:,(?P<{letter}>{NUMBER}))?" for letter in letters[1:])
            return rf"[MW]Pos:{first}{rest}"
        lookaheads = "".join(
            rf"(?=(?:.*?\b{letter}:\s*(?P<{letter}>{NUMBER}))?)" for letter in letters
        )
        return rf"^{lookaheads}.*\b{letters[0]}:" if letters else r"^"


DIALECTS: dict[Flavor, Dialect] = {
    "marlin": Dialect(
        flavor="marlin",
        firmware_cmd="M115",
        home_cmd="G28",
        move_cmd="G0",
        wait_cmd="M400",
        position_cmd="M114",
        estop_cmd="M112",
        ok_regex=r"^ok\b",
        error_regex=r"^(?:Error|!!)",
        busy_regex=r"^echo:busy",
    ),
    "duet": Dialect(
        flavor="duet",
        firmware_cmd="M115",
        home_cmd="G28",
        move_cmd="G1",
        wait_cmd="M400",
        position_cmd="M114",
        estop_cmd="M112",
        ok_regex=r"^ok\b",
        error_regex=r"^Error",
        busy_regex=r"^(?:echo:)?busy",
    ),
    "grbl": Dialect(
        flavor="grbl",
        firmware_cmd="$I",
        home_cmd="$H",
        move_cmd="G0",
        wait_cmd="G4 P0",
        position_cmd="?",
        estop_cmd="\x18",
        ok_regex=r"^ok\b",
        error_regex=r"^(?:error|ALARM)",
        busy_regex=r"^\[MSG:",
        position_is_status=True,
        supports_checksum=False,
    ),
}


def dialect(flavor: str) -> Dialect:
    """The dialect for a flavor name (KeyError when unknown)."""
    return DIALECTS[flavor]  # type: ignore[index]


def checksum(line: str) -> int:
    """RepRap checksum: XOR of every byte of the line."""
    value = 0
    for byte in line.encode("ascii", errors="replace"):
        value ^= byte
    return value


def with_line_number(line: str, number: int) -> str:
    """``N<number> <line>*<checksum>`` as Marlin/Duet expect it."""
    body = f"N{number} {line}"
    return f"{body}*{checksum(body)}"
