"""Serial transport over pyserial."""
from __future__ import annotations

import contextlib
import time

import serial

from pnp_studio.core.errors import ErrorCode, PnpError


class SerialTransport:
    """Line based transport over a USB serial port or a socket URL.

    Accepts plain port names ("COM3") and pyserial URL handlers
    ("socket://127.0.0.1:5555") through serial.serial_for_url.
    """

    def __init__(self, port: str, baud: int) -> None:
        self._port = port
        self._baud = baud
        self._serial: serial.SerialBase | None = None

    def open(self) -> None:
        self.close()
        try:
            self._serial = serial.serial_for_url(self._port, self._baud, timeout=0.1)
        except serial.SerialException as exc:
            raise PnpError(ErrorCode.CONNECT_FAILED, f"{self._port}: {exc}") from exc

    def close(self) -> None:
        if self._serial is not None:
            with contextlib.suppress(serial.SerialException):
                self._serial.close()
            self._serial = None

    def is_open(self) -> bool:
        return self._serial is not None and self._serial.is_open

    def write_line(self, line: str) -> None:
        handle = self._require_open()
        try:
            handle.write((line + "\n").encode("utf-8"))
            handle.flush()
        except serial.SerialException as exc:
            raise PnpError(ErrorCode.CONNECTION_LOST, str(exc)) from exc

    def read_line(self, timeout_s: float) -> str | None:
        handle = self._require_open()
        deadline = time.monotonic() + timeout_s
        buffer = b""
        try:
            while time.monotonic() < deadline:
                chunk = handle.read(1)
                if not chunk:
                    continue
                if chunk == b"\n":
                    return buffer.decode("utf-8", errors="replace").rstrip("\r")
                buffer += chunk
        except serial.SerialException as exc:
            raise PnpError(ErrorCode.CONNECTION_LOST, str(exc)) from exc
        return None

    def _require_open(self) -> serial.SerialBase:
        if self._serial is None or not self._serial.is_open:
            raise PnpError(ErrorCode.CONNECTION_LOST, "serial port is not open")
        return self._serial
