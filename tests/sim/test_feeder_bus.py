"""Tests for the feeder bus emulator (FSIM v0)."""
from __future__ import annotations

import socket

from pnp_simlab.emulators.feeder_bus import FeederBus, FeederBusServer
from pnp_simlab.engine.world import World
from pnp_simlab.model.layout import Layout


def make_bus(layout: Layout) -> tuple[World, FeederBus]:
    world = World(layout)
    return world, FeederBus(world)


def test_scan_lists_slots(base_layout: Layout) -> None:
    _world, bus = make_bus(base_layout)
    assert bus.handle_line("SCAN") == ["SLOTS 0", "ok"]


def test_info_reports_feeder(base_layout: Layout) -> None:
    _world, bus = make_bus(base_layout)
    reply = bus.handle_line("INFO 0")
    assert reply == ["INFO 0 width=8 pitch=4 part=R0603 count=1000 state=ready", "ok"]


def test_info_states(base_layout: Layout) -> None:
    world, bus = make_bus(base_layout)
    world.feeders["f1"].jammed = True
    assert "state=jam" in bus.handle_line("INFO 0")[0]
    world.feeders["f1"].jammed = False
    world.feeders["f1"].count = 0
    assert "state=empty" in bus.handle_line("INFO 0")[0]


def test_feed_decrements_count(base_layout: Layout) -> None:
    world, bus = make_bus(base_layout)
    assert bus.handle_line("FEED 0 4") == ["ok"]
    assert world.feeders["f1"].count == 999


def test_feed_jam_error(base_layout: Layout) -> None:
    world, bus = make_bus(base_layout)
    world.feeders["f1"].jammed = True
    assert bus.handle_line("FEED 0 4") == ["error: 0 jam"]


def test_feed_empty_error(base_layout: Layout) -> None:
    world, bus = make_bus(base_layout)
    world.feeders["f1"].count = 0
    assert bus.handle_line("FEED 0 4") == ["error: 0 empty"]


def test_clear_removes_jam(base_layout: Layout) -> None:
    world, bus = make_bus(base_layout)
    world.feeders["f1"].jammed = True
    assert bus.handle_line("CLEAR 0") == ["ok"]
    assert not world.feeders["f1"].jammed


def test_unknown_slot(base_layout: Layout) -> None:
    _world, bus = make_bus(base_layout)
    assert bus.handle_line("INFO 9") == ["error: unknown slot 9"]
    assert bus.handle_line("FEED 9 4") == ["error: unknown slot 9"]
    assert bus.handle_line("CLEAR 9") == ["error: unknown slot 9"]


def test_unknown_command(base_layout: Layout) -> None:
    _world, bus = make_bus(base_layout)
    assert bus.handle_line("HELLO") == ["error: unknown command HELLO"]


def read_lines(client: socket.socket, count: int) -> list[str]:
    buffer = b""
    while buffer.count(b"\n") < count:
        chunk = client.recv(1024)
        if not chunk:
            break
        buffer += chunk
    return buffer.decode("utf-8").splitlines()


def test_server_roundtrip(base_layout: Layout) -> None:
    world, bus = make_bus(base_layout)
    server = FeederBusServer(bus, port=0)
    server.start()
    try:
        with socket.create_connection(("127.0.0.1", server.port), timeout=5) as client:
            client.sendall(b"SCAN\n")
            assert read_lines(client, 2) == ["SLOTS 0", "ok"]
            client.sendall(b"FEED 0 4\n")
            assert read_lines(client, 1) == ["ok"]
        assert world.feeders["f1"].count == 999
    finally:
        server.stop()
