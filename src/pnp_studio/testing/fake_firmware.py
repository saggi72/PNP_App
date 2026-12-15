"""Fake Marlin / Duet / GRBL firmware for LoopbackTransport tests (never a real port)."""
from __future__ import annotations

import re

from pnp_studio.hal.dialects import checksum

MOVE = re.compile(r"^G[01]\b")
WORD = re.compile(r"([A-Z])(-?\d+(?:\.\d+)?)")


class FakeFirmware:
    """Answers G-code lines like the chosen firmware would."""

    def __init__(self, flavor: str, letters: str = "XYZABC") -> None:
        self.flavor = flavor
        self.letters = letters
        self.position = dict.fromkeys(letters, 0.0)
        self.homed = False
        self.pins: dict[str, int] = {}
        self.pressure = {"T0": -55.0, "T1": -54.0}
        self.busy_before_ok = 0
        self.fail_next = ""
        self.silent = False
        self.estopped = False
        self.received: list[str] = []
        self.expected_line = 1
        self.relative = False
        # Answer the next command only when the one after it arrives (a late reply).
        self.late_next = False
        self._held: list[str] = []

    def __call__(self, raw: str) -> list[str]:
        held, self._held = self._held, []
        replies = held + self._reply(raw)
        if self.late_next and not held:
            self.late_next = False
            self._held = replies
            return []
        return replies

    def _reply(self, raw: str) -> list[str]:
        self.received.append(raw)
        if self.silent:
            return []
        line = raw.strip()
        if line == "\x18":
            self.estopped = True
            return ["Grbl 1.1h ['$' for help]"]
        if line.startswith("N") and "*" in line:
            body, _, given = line.rpartition("*")
            if int(given) != checksum(body):
                return ["Error:checksum mismatch", f"Resend: {self.expected_line}", "ok"]
            number_text, _, line = body.partition(" ")
            self.expected_line = int(number_text[1:]) + 1
        if self.fail_next:
            message, self.fail_next = self.fail_next, ""
            return [message] if self.flavor == "grbl" else [message, "ok"]
        replies = self._answer(line)
        busy = ["echo:busy: processing"] * self.busy_before_ok if self.flavor != "grbl" else []
        self.busy_before_ok = 0
        if line == "?":
            return replies  # realtime report: no ok
        if replies and replies[-1].startswith("ok"):
            return busy + replies  # Marlin puts data on the ok line (M105)
        return busy + replies + ["ok"]

    def _answer(self, line: str) -> list[str]:
        if line in ("M115", "$I"):
            name = {"marlin": "Marlin 2.1", "duet": "RepRapFirmware 3.5", "grbl": "[VER:1.1h]"}
            return [f"FIRMWARE_NAME:{name[self.flavor]}"]
        if line.startswith("M110"):
            self.expected_line = 1
            return []
        if line in ("G28", "$H"):
            self.homed = True
            self.position = dict.fromkeys(self.letters, 0.0)
            return []
        if line in ("G90", "G91"):
            self.relative = line == "G91"
            return []
        if MOVE.match(line):
            for letter, value in WORD.findall(line[2:]):
                if letter in self.position:
                    base = self.position[letter] if self.relative else 0.0
                    self.position[letter] = base + float(value)
            return []
        if line == "M114":
            return [" ".join(f"{k}:{v:.3f}" for k, v in self.position.items()) + " E:0.00 Count X:0"]
        if line == "?":
            values = ",".join(f"{self.position[k]:.3f}" for k in self.letters[:3])
            return [f"<Idle|MPos:{values}|FS:0,0>"]
        if line.startswith("M42"):
            words = dict(WORD.findall(line))
            self.pins[words.get("P", "?")] = int(float(words.get("S", "0")))
            return []
        if line.startswith("M105"):
            tool = line.split()[-1]
            return [f"ok {tool}:{self.pressure.get(tool, 0.0):.1f} /0.0"]
        if line == "M112":
            self.estopped = True
            return []
        return []
