"""List serial ports for the profile and connection pickers."""
from __future__ import annotations

from dataclasses import dataclass

from serial.tools import list_ports


@dataclass(frozen=True)
class PortInfo:
    """One serial port: device name and a human description."""

    device: str
    description: str

    def label(self) -> str:
        return f"{self.device} — {self.description}" if self.description else self.device


def list_serial_ports() -> list[PortInfo]:
    """Serial ports present on this computer, sorted by device name."""
    ports = [
        PortInfo(str(port.device), str(port.description or "")) for port in list_ports.comports()
    ]
    return sorted(ports, key=lambda port: port.device)
