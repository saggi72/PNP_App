"""Options of a job run: dry run, step mode, restart row, vacuum check, per-package motion."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RunOptions:
    """How the job runner places parts.

    ``dry_run`` moves without switching the vacuum; ``step_mode`` pauses after
    every placement; ``start_row`` (0-based) skips earlier rows. With
    ``vacuum_check`` the pressure is read after picking: above
    ``vacuum_threshold_kpa`` (not enough suction) the pick is retried up to
    ``pick_retries`` times, then the part goes to ``reject_position`` and the
    placement fails. ``package_speed`` scales the moves per package (0..1) and
    ``rotate`` turns the nozzle to the row's rotation before placing.
    """

    dry_run: bool = False
    step_mode: bool = False
    start_row: int = 0
    vacuum_check: bool = False
    vacuum_threshold_kpa: float = -30.0
    pick_retries: int = 2
    reject_position: dict[str, float] = field(default_factory=dict)
    rotate: bool = True
    package_speed: dict[str, float] = field(default_factory=dict)

    def speed_for(self, package: str) -> float:
        """Speed factor of a package, clamped to (0, 1]."""
        value = self.package_speed.get(package, 1.0)
        return min(max(value, 0.05), 1.0)

    def vacuum_ok(self, pressure_kpa: float) -> bool:
        """True when the measured pressure shows a part on the nozzle."""
        return pressure_kpa <= self.vacuum_threshold_kpa


class FeederEmptyError(RuntimeError):
    """The feeder of a placement has no parts left."""

    def __init__(self, feeder_id: str) -> None:
        super().__init__(
            f"Feeder {feeder_id} hết băng/linh kiện — nạp băng rồi chọn Thử lại, hoặc Bỏ qua"
        )
        self.feeder_id = feeder_id


class PickError(RuntimeError):
    """The part could not be picked after every retry."""
