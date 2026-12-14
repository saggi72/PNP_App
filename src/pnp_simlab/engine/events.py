"""Chronological simulation event log with CSV and JSON export."""
from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class SimEvent:
    """One timestamped event."""

    sim_time: float
    category: str
    message: str


class EventLog:
    """Event log used by the engine, the servers and the fault manager."""

    def __init__(self) -> None:
        self.events: list[SimEvent] = []

    def add(self, sim_time: float, category: str, message: str) -> SimEvent:
        """Append one event and return it."""
        event = SimEvent(sim_time=sim_time, category=category, message=message)
        self.events.append(event)
        return event

    def clear(self) -> None:
        """Drop every event."""
        self.events.clear()

    def to_csv(self, path: Path) -> None:
        """Write the log as CSV."""
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["sim_time", "category", "message"])
            for event in self.events:
                writer.writerow([f"{event.sim_time:.6f}", event.category, event.message])

    def to_json(self, path: Path) -> None:
        """Write the log as JSON."""
        path.parent.mkdir(parents=True, exist_ok=True)
        data = [asdict(event) for event in self.events]
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
