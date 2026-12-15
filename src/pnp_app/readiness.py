"""Pre-run checklist: pure logic deciding whether a job may start (no Qt)."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

CONNECTED_STATES = frozenset({"CONNECTED", "HOMING", "IDLE", "RUNNING", "PAUSED"})
HOMED_STATES = frozenset({"IDLE", "RUNNING", "PAUSED"})

STEP_KEYS = ("connect", "home", "feeders", "calibration", "job", "ready")
STEP_TITLES = {
    "connect": "Kết nối",
    "home": "Home",
    "feeders": "Kiểm tra feeder",
    "calibration": "Hiệu chuẩn",
    "job": "Nạp job",
    "ready": "Sẵn sàng chạy",
}


@dataclass(frozen=True)
class FeederStock:
    """What a feeder holds; ``remaining`` is None when unknown (world not built)."""

    feeder_id: str
    remaining: int | None
    jammed: bool = False


@dataclass(frozen=True)
class ReadinessInputs:
    """Snapshot of everything the checklist looks at."""

    machine_state: str = "DISCONNECTED"
    feeders: tuple[FeederStock, ...] = ()
    calibrated: bool = False
    job_feeders: tuple[str, ...] = ()  # one entry per job row
    unknown_packages: tuple[str, ...] = ()
    invalid_rows: int = 0


@dataclass(frozen=True)
class StepResult:
    """Outcome of one checklist step."""

    key: str
    ok: bool
    detail: str

    @property
    def title(self) -> str:
        return STEP_TITLES[self.key]


@dataclass
class Readiness:
    """All step results; ``ready`` when every step passed."""

    steps: list[StepResult] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return all(step.ok for step in self.steps)

    def step(self, key: str) -> StepResult:
        """The result of one step by key."""
        for step in self.steps:
            if step.key == key:
                return step
        raise KeyError(key)

    def blocking(self) -> list[StepResult]:
        """Steps that are not done yet, in order (``ready`` excluded)."""
        return [step for step in self.steps if not step.ok and step.key != "ready"]


def _feeder_check(inputs: ReadinessInputs) -> StepResult:
    stock = {feeder.feeder_id: feeder for feeder in inputs.feeders}
    needed = Counter(fid for fid in inputs.job_feeders)
    problems: list[str] = []
    for feeder_id, count in sorted(needed.items()):
        feeder = stock.get(feeder_id)
        if feeder is None:
            problems.append(f"không có feeder '{feeder_id or '?'}'")
        elif feeder.jammed:
            problems.append(f"{feeder_id} bị kẹt")
        elif feeder.remaining is not None and feeder.remaining < count:
            problems.append(f"{feeder_id} còn {feeder.remaining}/{count}")
    if problems:
        return StepResult("feeders", False, "; ".join(problems))
    if not needed:
        return StepResult("feeders", bool(stock), f"{len(stock)} feeder" if stock else "Chưa có feeder")
    return StepResult("feeders", True, f"Đủ linh kiện cho {sum(needed.values())} placement")


def evaluate(inputs: ReadinessInputs) -> Readiness:
    """Check every step; later steps do not depend on earlier ones."""
    state = inputs.machine_state
    connected = state in CONNECTED_STATES
    homed = state in HOMED_STATES
    steps = [
        StepResult("connect", connected, "Đã kết nối" if connected else "Chưa kết nối"),
        StepResult("home", homed, "Đã home" if homed else "Chưa home"),
        _feeder_check(inputs),
        StepResult(
            "calibration",
            inputs.calibrated,
            "Đã có số liệu hiệu chuẩn" if inputs.calibrated else "Chưa hiệu chuẩn",
        ),
    ]
    rows = len(inputs.job_feeders)
    if rows == 0:
        job = StepResult("job", False, "Job chưa có dòng nào")
    elif inputs.unknown_packages:
        job = StepResult("job", False, "Package lạ: " + ", ".join(inputs.unknown_packages))
    elif inputs.invalid_rows:
        job = StepResult("job", False, f"{inputs.invalid_rows} dòng sai định dạng")
    else:
        job = StepResult("job", True, f"{rows} dòng")
    steps.append(job)
    ready = all(step.ok for step in steps)
    steps.append(
        StepResult("ready", ready, "Có thể bấm Bắt đầu" if ready else "Còn bước chưa xong")
    )
    return Readiness(steps)


def is_calibrated(values: Mapping[str, object] | None) -> bool:
    """True when stored calibration data has at least one numeric value."""
    if not values:
        return False
    for value in values.values():
        if isinstance(value, bool):
            continue
        if isinstance(value, int | float):
            return True
    return False


def feeder_ids(rows: Iterable[Mapping[str, object]]) -> tuple[str, ...]:
    """Feeder id of each job step."""
    return tuple(str(row.get("feeder_id", "")) for row in rows)
