"""Feeder bus emulator speaking the FSIM v0 protocol on TCP 127.0.0.1:5556.

ASSUMPTION: the bus address of a tape feeder is its slot number as a string;
one rail per bus keeps the addresses unique (layout validation enforces unique
slots per rail).
"""
from __future__ import annotations

import asyncio
import contextlib
import threading
from collections.abc import Callable

from pnp_simlab.engine.world import FeederEmptyError, FeederJamError, FeederState, World


class FeederBus:
    """FSIM v0 protocol handler on top of the world's feeders."""

    def __init__(self, world: World) -> None:
        self.world = world

    def handle_line(self, line: str) -> list[str]:
        """Process one bus command and return the reply lines."""
        text = " ".join(line.split())
        if not text:
            return []
        parts = text.split()
        command = parts[0].upper()
        if command == "SCAN":
            slots = ",".join(feeder.slot for feeder in self._bus_feeders())
            return [f"SLOTS {slots}", "ok"]
        if command == "INFO":
            if len(parts) != 2:
                return ["error: usage INFO <slot>"]
            feeder = self._feeder(parts[1])
            if feeder is None:
                return [f"error: unknown slot {parts[1]}"]
            state = "jam" if feeder.jammed else ("empty" if feeder.count <= 0 else "ready")
            return [
                (f"INFO {feeder.slot} width={feeder.width_mm} pitch={feeder.pitch_mm:g} "
                f"part={feeder.part_code} count={feeder.count} state={state}"),
                "ok",
            ]
        if command == "FEED":
            if len(parts) != 3:
                return ["error: usage FEED <slot> <mm>"]
            feeder = self._feeder(parts[1])
            if feeder is None:
                return [f"error: unknown slot {parts[1]}"]
            try:
                mm = float(parts[2])
            except ValueError:
                return ["error: usage FEED <slot> <mm>"]
            try:
                self.world.feed(feeder.id, mm)
            except FeederJamError:
                return [f"error: {feeder.slot} jam"]
            except FeederEmptyError:
                return [f"error: {feeder.slot} empty"]
            return ["ok"]
        if command == "CLEAR":
            if len(parts) != 2:
                return ["error: usage CLEAR <slot>"]
            feeder = self._feeder(parts[1])
            if feeder is None:
                return [f"error: unknown slot {parts[1]}"]
            self.world.clear_feeder(feeder.id)
            return ["ok"]
        return [f"error: unknown command {text}"]

    def _bus_feeders(self) -> list[FeederState]:
        return [feeder for feeder in self.world.feeders.values() if feeder.slot]

    def _feeder(self, slot: str) -> FeederState | None:
        for feeder in self._bus_feeders():
            if feeder.slot == slot:
                return feeder
        return None


class FeederBusServer:
    """Asyncio TCP server for the feeder bus; runs in its own thread."""

    def __init__(
        self,
        bus: FeederBus,
        host: str = "127.0.0.1",
        port: int = 5556,
        trace: Callable[[float, str, str], None] | None = None,
    ) -> None:
        self.bus = bus
        self.host = host
        self.port = port
        self.trace = trace
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._server: asyncio.base_events.Server | None = None
        self._ready = threading.Event()
        self._stop_event: asyncio.Event | None = None
        self._clients: set[asyncio.StreamWriter] = set()

    def start(self) -> None:
        """Start the server thread and wait until the port is open."""
        self._thread = threading.Thread(target=self._run, daemon=True, name="simlab-feeder")
        self._thread.start()
        if not self._ready.wait(5.0):
            raise RuntimeError("feeder bus server did not start")

    def stop(self) -> None:
        """Stop the server and close the port."""
        if self._loop is None:
            return
        self._loop.call_soon_threadsafe(self._request_stop)
        if self._thread is not None:
            self._thread.join(timeout=5.0)
        self._thread = None
        self._loop = None

    def _request_stop(self) -> None:
        if self._stop_event is not None:
            self._stop_event.set()

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._main())
        finally:
            loop.close()

    async def _main(self) -> None:
        self._stop_event = asyncio.Event()
        self._server = await asyncio.start_server(self._handle_client, self.host, self.port)
        self.port = self._server.sockets[0].getsockname()[1]
        self._ready.set()
        await self._stop_event.wait()
        self._server.close()
        for writer in list(self._clients):
            writer.close()
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(self._server.wait_closed(), timeout=2.0)

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self._clients.add(writer)
        try:
            while True:
                line = await reader.readline()
                if not line:
                    break
                text = line.decode("utf-8", errors="replace").rstrip("\r\n")
                if self.trace is not None:
                    self.trace(self.bus.world.clock.sim_time, "feeder>", text)
                for out in self.bus.handle_line(text):
                    if self.trace is not None:
                        self.trace(self.bus.world.clock.sim_time, "feeder<", out)
                    writer.write((out + "\n").encode("utf-8"))
                await writer.drain()
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            self._clients.discard(writer)
            writer.close()
