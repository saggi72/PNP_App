"""Asyncio TCP line server for the g-code firmware.

The server owns a simulation tick loop: in real-time mode it advances the
world clock with wall time, in headless mode it advances a fixed step as fast
as possible. M400 and G28 replies are held back until the motion finishes.
"""
from __future__ import annotations

import asyncio
import contextlib
import threading
from collections.abc import Callable

from pnp_simlab.emulators.gcode_firmware import GcodeFirmware
from pnp_simlab.engine.faults import FaultManager
from pnp_simlab.engine.world import World
from pnp_simlab.model.layout import Layout

TICK_S = 0.01

TraceCallback = Callable[[float, str, str], None]


class SimContext:
    """World plus its firmware and fault manager; can load a new layout.

    The world is built lazily so the UI can hold a context for a layout that
    is still being edited and not yet valid.
    """

    def __init__(self, layout: Layout) -> None:
        self.layout = layout
        self._world: World | None = None
        self._firmware: GcodeFirmware | None = None
        self._faults: FaultManager | None = None

    @property
    def world(self) -> World:
        """The running world; built on first use."""
        if self._world is None:
            self._world = World(self.layout)
            self._firmware = GcodeFirmware(self._world)
            self._faults = FaultManager(self._world)
        return self._world

    @property
    def firmware(self) -> GcodeFirmware:
        """The g-code firmware bound to the world."""
        _ = self.world
        assert self._firmware is not None
        return self._firmware

    @property
    def faults(self) -> FaultManager:
        """The fault manager bound to the world."""
        _ = self.world
        assert self._faults is not None
        return self._faults

    def load(self, layout: Layout) -> None:
        """Replace the running world with a fresh one for the new layout."""
        self.layout = layout
        self._world = None
        self._firmware = None
        self._faults = None

    @property
    def loaded(self) -> bool:
        """True when the world has been built (avoids building it just to ask)."""
        return self._world is not None


class LineServer:
    """Line based TCP server; runs its own asyncio loop in a thread."""

    def __init__(
        self,
        context: SimContext,
        host: str = "127.0.0.1",
        port: int = 5555,
        headless: bool = False,
        trace: TraceCallback | None = None,
    ) -> None:
        self.context = context
        self.host = host
        self.port = port
        self.headless = headless
        self.trace = trace
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._server: asyncio.base_events.Server | None = None
        self._ready = threading.Event()
        self._stop_event: asyncio.Event | None = None
        self._clients: set[asyncio.StreamWriter] = set()

    def start(self) -> None:
        """Start the server thread and wait until the port is open."""
        self._thread = threading.Thread(target=self._run, daemon=True, name="simlab-line")
        self._thread.start()
        if not self._ready.wait(5.0):
            raise RuntimeError("line server did not start")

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
        ticker = asyncio.create_task(self._tick_loop())
        await self._stop_event.wait()
        ticker.cancel()
        self._server.close()
        for writer in list(self._clients):
            writer.close()
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(self._server.wait_closed(), timeout=2.0)

    async def _tick_loop(self) -> None:
        while True:
            world = self.context.world
            if self.headless:
                world.clock.advance_by(TICK_S)
                dt_sim = TICK_S
                await asyncio.sleep(0)
            else:
                before = world.clock.sim_time
                world.clock.advance()
                dt_sim = world.clock.sim_time - before
                await asyncio.sleep(TICK_S)
            world.update()
            world.update_pressures(dt_sim)
            if world.faults is not None:
                world.faults.update()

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
                world = self.context.world
                if self.trace is not None:
                    self.trace(world.clock.sim_time, "motion>", text)
                if world.m400_hang and text.strip().upper() == "M400":
                    while not world.disconnected:
                        await asyncio.sleep(0.05)
                    break
                reply = self.context.firmware.handle_line(text)
                if reply.wait_motion:
                    while world.moving():
                        await asyncio.sleep(0.005)
                lines = reply.lines
                if world.suppress_ok:
                    lines = [out for out in lines if out != "ok"]
                for out in lines:
                    if self.trace is not None:
                        self.trace(world.clock.sim_time, "motion<", out)
                    writer.write((out + "\n").encode("utf-8"))
                await writer.drain()
                if world.disconnected:
                    break
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            self._clients.discard(writer)
            writer.close()
