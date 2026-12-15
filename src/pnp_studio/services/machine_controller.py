"""Machine controller: worker thread, safety rules and event publishing."""
from __future__ import annotations

import logging
import math
import queue
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from typing import Any, Protocol, runtime_checkable

from pnp_studio.config.schema import MachineConfig
from pnp_studio.core.errors import ErrorCode, PnpError
from pnp_studio.core.events import (
    TOPIC_MACHINE_ERROR,
    TOPIC_MACHINE_IO,
    TOPIC_MACHINE_POSITION,
    TOPIC_MACHINE_STATE,
    EventBus,
)
from pnp_studio.core.state_machine import MachineState, MachineStateMachine
from pnp_studio.hal.base import MotionDriver

logger = logging.getLogger(__name__)

_XY_AXES = frozenset({"X", "Y"})
_CONNECTED_STATES = frozenset(
    {
        MachineState.CONNECTED,
        MachineState.HOMING,
        MachineState.IDLE,
        MachineState.RUNNING,
        MachineState.PAUSED,
    }
)
_OFF_LIMIT_STATES = frozenset(
    {MachineState.DISCONNECTED, MachineState.ERROR, MachineState.ESTOP}
)

_Job = tuple[Future[Any], Callable[[], Any]]


@runtime_checkable
class SimulationControls(Protocol):
    """Optional fault injection and speed controls exposed by simulated drivers."""

    def inject_disconnect(self) -> None:
        """Make the next driver command fail with E102."""
        ...

    def inject_timeout(self) -> None:
        """Make the next driver command fail with E103."""
        ...

    def inject_home_failure(self) -> None:
        """Make the next home() fail with E203."""
        ...

    def inject_vacuum_failure(self) -> None:
        """Make the next pressure read with the vacuum on fail with E301."""
        ...

    def set_speedup(self, value: float) -> None:
        """Change the simulation speed factor."""
        ...


class MachineController:
    """Runs every hardware call in a worker thread and enforces safety rules."""

    def __init__(self, driver: MotionDriver, cfg: MachineConfig, bus: EventBus) -> None:
        self._driver = driver
        self._cfg = cfg
        self._bus = bus
        self._sm = MachineStateMachine(on_change=self._publish_state)
        self._queue: queue.Queue[_Job | None] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._executor: ThreadPoolExecutor | None = None
        self._estop_lock = threading.Lock()
        self._reconnect_lock = threading.RLock()
        self._reconnect_timer: threading.Timer | None = None
        self._stopped = False
        self._worker_busy = False
        # Fraction of the axis feedrate allowed (lowered for a first run on a real machine).
        self.speed_limit = 1.0
        self.connect_guard: Callable[[], bool] | None = None

    @property
    def state(self) -> MachineState:
        return self._sm.state

    @property
    def simulation(self) -> SimulationControls | None:
        """Return simulation controls when the driver supports them."""
        if isinstance(self._driver, SimulationControls):
            return self._driver
        return None

    def start(self) -> None:
        """Start the worker thread."""
        if self._thread is not None:
            return
        self._stopped = False
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pnp-watchdog")
        self._thread = threading.Thread(target=self._worker, name="pnp-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the worker thread and close the driver."""
        self._stopped = True
        self._cancel_reconnect()
        self._cancel_pending()
        self._queue.put(None)
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None
        if self._executor is not None:
            self._executor.shutdown(wait=False, cancel_futures=True)
            self._executor = None
        try:
            self._driver.disconnect()
        except PnpError:
            logger.debug("driver disconnect during stop failed", exc_info=True)

    def connect(self) -> Future[str]:
        """Connect to the machine; runs in the worker thread.

        ``connect_guard`` (if set) is asked first, on the caller's thread; a refusal
        returns a future failed with ``INVALID_STATE``.
        """
        guard = self.connect_guard
        if guard is not None and not guard():
            refused: Future[str] = Future()
            refused.set_exception(PnpError(ErrorCode.INVALID_STATE, "connection not confirmed"))
            return refused
        return self._submit(self._do_connect)

    def disconnect(self) -> Future[None]:
        """Disconnect from the machine; runs in the worker thread."""
        return self._submit(self._do_disconnect)

    @property
    def driver(self) -> MotionDriver:
        """The motion driver in use."""
        return self._driver

    @property
    def config(self) -> MachineConfig:
        """The machine configuration in use."""
        return self._cfg

    def reconfigure(self, driver: MotionDriver, cfg: MachineConfig) -> Future[None]:
        """Swap driver and configuration (new machine profile); runs in the worker thread.

        Allowed only while disconnected, connected or idle: outputs are switched
        off and the old driver is disconnected safely before the swap.
        """
        return self._submit(lambda: self._do_reconfigure(driver, cfg))

    def _do_reconfigure(self, driver: MotionDriver, cfg: MachineConfig) -> None:
        state = self._sm.state
        if state not in (MachineState.DISCONNECTED, MachineState.CONNECTED, MachineState.IDLE):
            raise PnpError(ErrorCode.INVALID_STATE, f"reconfigure from {state}")
        self._cancel_reconnect()
        if state is not MachineState.DISCONNECTED:
            self._turn_off_outputs()
            try:
                self._driver.disconnect()
            except PnpError:
                logger.warning("old driver did not disconnect cleanly", exc_info=True)
            self._sm.transition(MachineState.DISCONNECTED)
        self._driver = driver
        self._cfg = cfg

    def home(self) -> Future[None]:
        """Run the homing sequence; runs in the worker thread."""
        return self._submit(self._do_home)

    def jog(self, axis: str, delta_mm: float) -> Future[None]:
        """Move one axis by a relative distance; runs in the worker thread."""
        return self._submit(lambda: self._do_jog(axis, delta_mm))

    def move_to(self, targets: dict[str, float], speed_factor: float = 1.0) -> Future[None]:
        """Move to absolute targets; runs in the worker thread."""
        return self._submit(lambda: self._do_move_to(targets, speed_factor))

    def set_actuator(self, name: str, on: bool) -> Future[None]:
        """Switch an actuator; runs in the worker thread."""
        return self._submit(lambda: self._do_set_actuator(name, on))

    def read_sensor(self, name: str) -> Future[float]:
        """Read a sensor; runs in the worker thread."""
        return self._submit(lambda: self._do_read_sensor(name))

    def estop(self) -> None:
        """Emergency stop: runs immediately, from any thread."""
        with self._estop_lock:
            self._cancel_reconnect()
            try:
                self._driver.emergency_stop()
            except Exception:
                logger.exception("emergency_stop failed")
            self._turn_off_outputs()
            self._sm.transition(MachineState.ESTOP)
            self._cancel_pending()

    def reset(self) -> None:
        """Leave ERROR/ESTOP; the target state depends on the driver connection."""
        self._sm.reset(self._driver.is_connected())

    def _submit(self, fn: Callable[[], Any]) -> Future[Any]:
        future: Future[Any] = Future()
        if self._stopped:  # no worker left: fail at once instead of hanging the caller
            future.set_exception(PnpError(ErrorCode.INVALID_STATE, "controller stopped"))
            return future
        self._queue.put((future, fn))
        return future

    def _worker(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                return
            future, fn = item
            if not future.set_running_or_notify_cancel():
                continue
            self._worker_busy = True
            try:
                result = self._run_with_watchdog(fn)
            except PnpError as exc:
                self._handle_error(exc)
                future.set_exception(exc)
            except Exception as exc:  # noqa: BLE001
                error = PnpError(ErrorCode.INTERNAL, str(exc))
                self._handle_error(error)
                future.set_exception(error)
            else:
                future.set_result(result)
            finally:
                self._worker_busy = False

    def _run_with_watchdog(self, fn: Callable[[], Any]) -> Any:
        if self._executor is None:
            return fn()
        future = self._executor.submit(fn)
        try:
            return future.result(timeout=self._cfg.motion.watchdog_s)
        except FuturesTimeoutError as exc:
            if future.done():
                raise
            raise PnpError(ErrorCode.CONNECTION_LOST, "watchdog timeout") from exc

    def _handle_error(self, error: PnpError) -> None:
        logger.error("machine error: %s", error)
        if self._sm.state not in (MachineState.ERROR, MachineState.ESTOP):
            self._sm.transition(MachineState.ERROR)
        self._turn_off_outputs()
        self._bus.publish(
            TOPIC_MACHINE_ERROR,
            {"code": error.code.value, "detail": error.detail},
        )
        if error.code in (
            ErrorCode.CONNECTION_LOST,
            ErrorCode.CONNECT_FAILED,
            ErrorCode.COMMAND_TIMEOUT,
        ):
            self._schedule_reconnect()

    def _schedule_reconnect(self) -> None:
        """Retry the connection after the configured interval, until it works."""
        if not self._cfg.motion.auto_reconnect or self._stopped:
            return
        interval = self._cfg.motion.reconnect_interval_s
        with self._reconnect_lock:
            if self._reconnect_timer is not None:
                self._reconnect_timer.cancel()
            timer = threading.Timer(interval, self._try_reconnect)
            timer.daemon = True
            self._reconnect_timer = timer
            timer.start()
        self._bus.publish(
            TOPIC_MACHINE_IO,
            {"event": "reconnect_scheduled", "delay_s": interval},
        )

    def _cancel_reconnect(self) -> None:
        with self._reconnect_lock:
            if self._reconnect_timer is not None:
                self._reconnect_timer.cancel()
                self._reconnect_timer = None

    def _try_reconnect(self) -> None:
        """One reconnect attempt; on failure another attempt is scheduled."""
        with self._reconnect_lock:
            if self._stopped:
                return
            state = self._sm.state
            if state is MachineState.ESTOP:
                return
            if state not in (MachineState.ERROR, MachineState.DISCONNECTED):
                return
            if self._worker_busy:
                self._schedule_reconnect()
                return
            try:
                info = self._driver.connect()
            except PnpError as exc:
                logger.warning("reconnect failed: %s", exc)
                self._bus.publish(
                    TOPIC_MACHINE_IO,
                    {"event": "reconnect_failed", "detail": str(exc)},
                )
                self._schedule_reconnect()
                return
            except Exception as exc:
                logger.exception("reconnect failed")
                self._bus.publish(
                    TOPIC_MACHINE_IO,
                    {"event": "reconnect_failed", "detail": str(exc)},
                )
                self._schedule_reconnect()
                return
            if state is MachineState.ERROR:
                self._sm.reset(connected=True)
            else:
                self._sm.transition(MachineState.CONNECTED)
            self._bus.publish(
                TOPIC_MACHINE_IO,
                {"event": "reconnected", "info": info},
            )

    def _turn_off_outputs(self) -> None:
        if not self._driver.is_connected():
            return
        names = ["pump"]
        for nozzle in self._cfg.nozzles:
            names.extend([nozzle.vacuum_actuator, nozzle.blow_actuator])
        for name in names:
            try:
                self._driver.set_actuator(name, False)
            except PnpError as exc:
                logger.warning("failed to turn off actuator %s: %s", name, exc)
                if exc.code in (ErrorCode.CONNECTION_LOST, ErrorCode.COMMAND_TIMEOUT):
                    return
            except Exception:
                logger.exception("failed to turn off actuator %s", name)

    def _publish_state(self, old: MachineState, new: MachineState) -> None:
        self._bus.publish(TOPIC_MACHINE_STATE, {"state": new.value})

    def _publish_position(self) -> None:
        self._bus.publish(TOPIC_MACHINE_POSITION, {"position": self._driver.get_position()})

    def _cancel_pending(self) -> None:
        while True:
            try:
                item = self._queue.get_nowait()
            except queue.Empty:
                return
            if item is None:
                self._queue.put(None)
                return
            future, _ = item
            future.cancel()

    def _do_connect(self) -> str:
        if self._sm.state is not MachineState.DISCONNECTED:
            raise PnpError(ErrorCode.INVALID_STATE, f"connect from {self._sm.state}")
        info = self._driver.connect()
        self._cancel_reconnect()
        self._sm.transition(MachineState.CONNECTED)
        return info

    def _do_disconnect(self) -> None:
        if self._sm.state not in (MachineState.CONNECTED, MachineState.IDLE):
            raise PnpError(ErrorCode.INVALID_STATE, f"disconnect from {self._sm.state}")
        self._driver.disconnect()
        self._cancel_reconnect()
        self._sm.transition(MachineState.DISCONNECTED)

    def _do_home(self) -> None:
        state = self._sm.state
        if state not in (MachineState.CONNECTED, MachineState.IDLE):
            raise PnpError(ErrorCode.INVALID_STATE, f"home from {state}")
        self._sm.transition(MachineState.HOMING)
        self._driver.home()
        if self._sm.state is MachineState.HOMING:
            self._sm.transition(MachineState.IDLE)
            self._publish_position()

    def _do_jog(self, axis: str, delta_mm: float) -> None:
        self._require_ready_for_motion()
        current = self._driver.get_position()
        if axis not in current:
            raise PnpError(ErrorCode.INTERNAL, f"unknown axis {axis!r}")
        target = current[axis] + delta_mm
        self._check_soft_limit({axis: target})
        if axis in _XY_AXES:
            self._raise_z_to_safe()
        feedrate = self._cfg.axis(axis).max_feedrate_mm_s
        self._driver.move({axis: target}, self._feed(feedrate))
        self._driver.wait_motion_done(self._cfg.motion.command_timeout_s)
        self._publish_position()

    def _do_move_to(self, targets: dict[str, float], speed_factor: float) -> None:
        self._require_ready_for_motion()
        if not targets:
            raise PnpError(ErrorCode.INTERNAL, "empty move target")
        self._check_soft_limit(targets)
        if _XY_AXES & targets.keys():
            self._raise_z_to_safe()
        feedrate = min(self._cfg.axis(name).max_feedrate_mm_s for name in targets)
        if not math.isfinite(speed_factor) or speed_factor <= 0:
            raise PnpError(ErrorCode.INTERNAL, f"bad speed factor {speed_factor!r}")
        self._driver.move(targets, self._feed(feedrate * min(speed_factor, 1.0)))
        self._driver.wait_motion_done(self._cfg.motion.command_timeout_s)
        self._publish_position()

    def _do_set_actuator(self, name: str, on: bool) -> None:
        if self._sm.state in _OFF_LIMIT_STATES:
            raise PnpError(ErrorCode.INVALID_STATE, f"set_actuator from {self._sm.state}")
        self._driver.set_actuator(name, on)
        self._bus.publish(TOPIC_MACHINE_IO, {"name": name, "on": on})

    def _do_read_sensor(self, name: str) -> float:
        if self._sm.state is MachineState.DISCONNECTED:
            raise PnpError(ErrorCode.INVALID_STATE, f"read_sensor from {self._sm.state}")
        return self._driver.read_sensor(name)

    def _require_ready_for_motion(self) -> None:
        if not self._sm.is_homed:
            raise PnpError(ErrorCode.NOT_HOMED, f"state {self._sm.state}")
        if self._sm.state is not MachineState.IDLE:
            raise PnpError(ErrorCode.INVALID_STATE, f"state {self._sm.state}")

    def _feed(self, feedrate: float) -> float:
        return feedrate * min(max(self.speed_limit, 0.01), 1.0)

    def _check_soft_limit(self, targets: dict[str, float]) -> None:
        for name, value in targets.items():
            axis = self._cfg.axis(name)
            if not math.isfinite(value):
                raise PnpError(ErrorCode.SOFT_LIMIT, f"{name}={value!r} is not a number")
            if value < axis.soft_min_mm or value > axis.soft_max_mm:
                raise PnpError(ErrorCode.SOFT_LIMIT, f"{name}={value:.3f}")

    def _raise_z_to_safe(self) -> None:
        z_axes = {nozzle.z_axis for nozzle in self._cfg.nozzles}
        targets = {name: self._cfg.safe_z_mm for name in z_axes}
        feedrate = min(self._cfg.axis(name).max_feedrate_mm_s for name in targets)
        self._driver.move(targets, self._feed(feedrate))
        self._driver.wait_motion_done(self._cfg.motion.command_timeout_s)
