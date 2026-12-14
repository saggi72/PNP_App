"""Simulated motion driver: no hardware, realistic timing and injectable faults."""
from __future__ import annotations

import math
import threading
import time

from pnp_studio.config.schema import AxisConfig, MachineConfig
from pnp_studio.core.errors import ErrorCode, PnpError


class SimMotionDriver:
    """MotionDriver implementation that simulates the machine in memory."""

    def __init__(self, cfg: MachineConfig) -> None:
        self._cfg = cfg
        self._lock = threading.Lock()
        self._connected = False
        self._position: dict[str, float] = {axis.name: 0.0 for axis in cfg.axes}
        self._motion_start_pos: dict[str, float] = dict(self._position)
        self._motion_target: dict[str, float] = dict(self._position)
        self._motion_start = 0.0
        self._motion_end = 0.0
        self._actuators: dict[str, bool] = {name: False for name in cfg.actuators}
        self._vacuum_sensor: dict[str, str] = {
            nozzle.vacuum_actuator: nozzle.pressure_sensor for nozzle in cfg.nozzles
        }
        self._pressure: dict[str, float] = {
            sensor: cfg.sim.vacuum_off_kpa for sensor in cfg.sensors
        }
        self._pressure_target: dict[str, float] = dict(self._pressure)
        self._pressure_changed_at: dict[str, float] = {sensor: 0.0 for sensor in cfg.sensors}
        self._speedup = cfg.sim.speedup
        self._fail_next: ErrorCode | None = None
        self._home_failure = False
        self._vacuum_failure = False
        self._estop_at = 0.0

    def connect(self) -> str:
        self._check_injected()
        self._connected = True
        return "SIM: MS PnP Studio simulator"

    def disconnect(self) -> None:
        self._connected = False

    def is_connected(self) -> bool:
        return self._connected

    def home(self) -> None:
        self._check_injected()
        self._require_connected()
        if self._home_failure:
            self._home_failure = False
            raise PnpError(ErrorCode.HOMING_FAILED, "injected homing failure")
        with self._lock:
            now = time.perf_counter()
            self._sync_position(now)
            duration = 0.0
            for axis in self._cfg.axes:
                distance = abs(axis.home_mm - self._position[axis.name])
                duration = max(
                    duration,
                    self._motion_duration(distance, axis.max_feedrate_mm_s, axis.max_accel_mm_s2),
                )
            duration /= max(self._speedup, 1e-9)
        started = time.perf_counter()
        time.sleep(duration)
        if self._estop_at > started:
            return
        with self._lock:
            for axis in self._cfg.axes:
                self._position[axis.name] = axis.home_mm
            self._motion_start_pos = dict(self._position)
            self._motion_target = dict(self._position)
            self._motion_start = self._motion_end = time.perf_counter()

    def move(self, targets: dict[str, float], feedrate_mm_s: float) -> None:
        self._check_injected()
        self._require_connected()
        if feedrate_mm_s <= 0:
            raise PnpError(ErrorCode.INTERNAL, "feedrate must be positive")
        with self._lock:
            now = time.perf_counter()
            self._sync_position(now)
            distance = 0.0
            accel = 0.0
            for name, target in targets.items():
                axis = self._axis(name)
                if target < axis.soft_min_mm or target > axis.soft_max_mm:
                    raise PnpError(ErrorCode.SOFT_LIMIT, f"{name}={target:.3f}")
                delta = abs(target - self._position[name])
                if delta > distance:
                    distance = delta
                    accel = axis.max_accel_mm_s2
            duration = self._motion_duration(distance, feedrate_mm_s, accel)
            duration /= max(self._speedup, 1e-9)
            self._motion_start_pos = dict(self._position)
            self._motion_target = {**self._position, **targets}
            self._motion_start = now
            self._motion_end = now + duration

    def wait_motion_done(self, timeout_s: float) -> None:
        self._check_injected()
        self._require_connected()
        remaining = self._motion_end - time.perf_counter()
        if remaining <= 0:
            return
        if remaining > timeout_s:
            time.sleep(timeout_s)
            raise PnpError(ErrorCode.COMMAND_TIMEOUT, f"motion needs {remaining:.3f}s")
        time.sleep(remaining)

    def get_position(self) -> dict[str, float]:
        self._check_injected()
        self._require_connected()
        with self._lock:
            self._sync_position(time.perf_counter())
            return dict(self._position)

    def set_actuator(self, name: str, on: bool) -> None:
        self._check_injected()
        self._require_connected()
        if name not in self._actuators:
            raise PnpError(ErrorCode.INTERNAL, f"unknown actuator {name!r}")
        with self._lock:
            now = time.perf_counter()
            self._actuators[name] = on
            sensor = self._vacuum_sensor.get(name)
            if sensor is not None:
                self._pressure[sensor] = self._pressure_value(sensor, now)
                self._pressure_target[sensor] = (
                    self._cfg.sim.vacuum_on_kpa if on else self._cfg.sim.vacuum_off_kpa
                )
                self._pressure_changed_at[sensor] = now

    def read_sensor(self, name: str) -> float:
        self._check_injected()
        self._require_connected()
        if name not in self._cfg.sensors:
            raise PnpError(ErrorCode.INTERNAL, f"unknown sensor {name!r}")
        with self._lock:
            if self._vacuum_failure and self._vacuum_is_on(name):
                self._vacuum_failure = False
                raise PnpError(ErrorCode.VACUUM_NOT_REACHED, name)
            return self._pressure_value(name, time.perf_counter())

    def emergency_stop(self) -> None:
        with self._lock:
            now = time.perf_counter()
            self._sync_position(now)
            self._motion_start_pos = dict(self._position)
            self._motion_target = dict(self._position)
            self._motion_start = self._motion_end = now
            self._estop_at = now

    def set_speedup(self, value: float) -> None:
        """Change the simulation speed factor for future motions."""
        if value <= 0:
            raise PnpError(ErrorCode.INTERNAL, "speedup must be positive")
        self._speedup = value

    def inject_disconnect(self) -> None:
        """Make the next command fail with E102."""
        self._fail_next = ErrorCode.CONNECTION_LOST

    def inject_timeout(self) -> None:
        """Make the next command fail with E103."""
        self._fail_next = ErrorCode.COMMAND_TIMEOUT

    def inject_home_failure(self) -> None:
        """Make the next home() fail with E203."""
        self._home_failure = True

    def inject_vacuum_failure(self) -> None:
        """Make the next pressure read with the vacuum on fail with E301."""
        self._vacuum_failure = True

    def _sync_position(self, now: float) -> None:
        if now >= self._motion_end:
            self._position = dict(self._motion_target)
            return
        span = self._motion_end - self._motion_start
        if span <= 0.0:
            return
        frac = (now - self._motion_start) / span
        eased = frac * frac * (3.0 - 2.0 * frac)
        for name, target in self._motion_target.items():
            start = self._motion_start_pos[name]
            self._position[name] = start + (target - start) * eased

    def _pressure_value(self, sensor: str, now: float) -> float:
        start = self._pressure[sensor]
        target = self._pressure_target[sensor]
        ramp = self._cfg.sim.vacuum_ramp_s
        if ramp <= 0.0:
            return target
        frac = min((now - self._pressure_changed_at[sensor]) / ramp, 1.0)
        return start + (target - start) * frac

    def _vacuum_is_on(self, sensor: str) -> bool:
        for nozzle in self._cfg.nozzles:
            if nozzle.pressure_sensor == sensor:
                return self._actuators.get(nozzle.vacuum_actuator, False)
        return False

    @staticmethod
    def _motion_duration(distance: float, feedrate: float, accel: float) -> float:
        if distance <= 0.0 or feedrate <= 0.0:
            return 0.0
        accel = max(accel, 1e-6)
        if distance >= feedrate * feedrate / accel:
            return distance / feedrate + feedrate / accel
        return 2.0 * math.sqrt(distance / accel)

    def _axis(self, name: str) -> AxisConfig:
        try:
            return self._cfg.axis(name)
        except KeyError as exc:
            raise PnpError(ErrorCode.INTERNAL, f"unknown axis {name!r}") from exc

    def _require_connected(self) -> None:
        if not self._connected:
            raise PnpError(ErrorCode.CONNECTION_LOST, "simulator is not connected")

    def _check_injected(self) -> None:
        if self._fail_next is not None:
            code = self._fail_next
            self._fail_next = None
            raise PnpError(code, "injected fault")
