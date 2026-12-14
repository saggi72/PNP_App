"""Tests for the loopback transport and the serial/socket transport."""
from __future__ import annotations

import socket
import threading

import pytest

from pnp_studio.core.errors import ErrorCode, PnpError
from pnp_studio.transport.loopback import LoopbackTransport
from pnp_studio.transport.serial_transport import SerialTransport


def responder(line: str) -> list[str]:
    if line == "M114":
        return ["X:1.000 Y:2.000", "ok"]
    return ["ok"]


def test_loopback_returns_responder_lines() -> None:
    transport = LoopbackTransport(responder)
    transport.open()
    transport.write_line("G0 X1")
    assert transport.read_line(1.0) == "ok"
    transport.write_line("M114")
    assert transport.read_line(1.0) == "X:1.000 Y:2.000"
    assert transport.read_line(1.0) == "ok"


def test_loopback_records_sent_lines() -> None:
    transport = LoopbackTransport(responder)
    transport.open()
    transport.write_line("G0 X1")
    transport.write_line("M400")
    assert transport.sent == ["G0 X1", "M400"]


def test_read_line_returns_none_on_timeout() -> None:
    transport = LoopbackTransport(lambda line: [])
    transport.open()
    transport.write_line("G0 X1")
    assert transport.read_line(0.05) is None


def test_disconnect_raises_e102() -> None:
    transport = LoopbackTransport(responder)
    transport.open()
    transport.disconnect()
    with pytest.raises(PnpError) as excinfo:
        transport.write_line("G0 X1")
    assert excinfo.value.code is ErrorCode.CONNECTION_LOST
    with pytest.raises(PnpError) as excinfo:
        transport.read_line(0.1)
    assert excinfo.value.code is ErrorCode.CONNECTION_LOST


class LineEchoServer:
    """Tiny TCP server that answers every received line with 'ok'."""

    def __init__(self) -> None:
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind(("127.0.0.1", 0))
        self._server.listen(1)
        self.port = self._server.getsockname()[1]
        self.received: list[str] = []
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self) -> None:
        try:
            conn, _ = self._server.accept()
        except OSError:
            return
        with conn:
            buffer = b""
            while True:
                try:
                    data = conn.recv(1024)
                except OSError:
                    return
                if not data:
                    return
                buffer += data
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    self.received.append(line.decode("utf-8"))
                    conn.sendall(b"ok\n")

    def close(self) -> None:
        self._server.close()


def test_socket_url_transport_roundtrip() -> None:
    server = LineEchoServer()
    transport = SerialTransport(f"socket://127.0.0.1:{server.port}", 115200)
    try:
        transport.open()
        assert transport.is_open()
        transport.write_line("M115")
        assert transport.read_line(2.0) == "ok"
        transport.write_line("G0 X1.000")
        assert transport.read_line(2.0) == "ok"
        assert server.received == ["M115", "G0 X1.000"]
    finally:
        transport.close()
        server.close()


def test_socket_url_connect_failure_raises_e101() -> None:
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    free_port = probe.getsockname()[1]
    probe.close()
    transport = SerialTransport(f"socket://127.0.0.1:{free_port}", 115200)
    with pytest.raises(PnpError) as excinfo:
        transport.open()
    assert excinfo.value.code is ErrorCode.CONNECT_FAILED
