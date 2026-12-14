"""Layout validation: every issue carries a message and a concrete fix hint."""
from __future__ import annotations

from dataclasses import dataclass

from pnp_simlab.model.components import (
    FEEDER_KINDS,
    FeederRail,
    Gantry,
    Head,
    PcbTable,
    TapeFeeder,
    WorkArea,
)
from pnp_simlab.model.layout import Layout

REQUIRED_KINDS = ("work_area", "gantry", "head", "pcb_table", "vacuum_pump", "safety")


@dataclass(frozen=True)
class ValidationIssue:
    """One layout problem with an operator friendly fix."""

    code: str
    message: str
    fix: str


def validate_layout(layout: Layout) -> list[ValidationIssue]:
    """Run every layout check and return all issues found."""
    issues: list[ValidationIssue] = []
    issues.extend(_check_required(layout))
    issues.extend(_check_unique_ids(layout))
    issues.extend(_check_head(layout))
    issues.extend(_check_reach(layout))
    issues.extend(_check_overlaps(layout))
    issues.extend(_check_slots(layout))
    issues.extend(_check_board(layout))
    return issues


def _check_required(layout: Layout) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for kind in REQUIRED_KINDS:
        count = len(layout.by_kind(kind))
        if count == 0:
            issues.append(
                ValidationIssue(
                    code="missing_component",
                    message=f"Layout is missing a required {kind}",
                    fix=f"Drag one {kind} from the palette onto the work area",
                )
            )
        elif count > 1 and kind in ("work_area", "gantry", "head"):
            issues.append(
                ValidationIssue(
                    code="duplicate_component",
                    message=f"Layout has {count} {kind} components but exactly one is allowed",
                    fix=f"Delete the extra {kind} components, keep only one",
                )
            )
    if not any(layout.by_kind(kind) for kind in FEEDER_KINDS):
        issues.append(
            ValidationIssue(
                code="missing_component",
                message="Layout has no feeder (tape, strip or tray)",
                fix="Drag a tape feeder onto a feeder rail, or add a strip feeder or IC tray",
            )
        )
    return issues


def _check_unique_ids(layout: Layout) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    seen: set[str] = set()
    for component in layout.components:
        if component.id in seen:
            issues.append(
                ValidationIssue(
                    code="duplicate_id",
                    message=f"Component id {component.id!r} is used more than once",
                    fix=f"Rename one of the components with id {component.id!r}",
                )
            )
        seen.add(component.id)
    return issues


def _check_head(layout: Layout) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    head = layout.first("head")
    if not isinstance(head, Head):
        return issues
    if len(head.nozzle_offset_x_mm) != head.nozzle_count:
        issues.append(
            ValidationIssue(
                code="nozzle_offsets",
                message="nozzle_offset_x_mm must have one entry per nozzle",
                fix=f"Provide exactly {head.nozzle_count} X offsets",
            )
        )
    if len(head.nozzle_offset_y_mm) != head.nozzle_count:
        issues.append(
            ValidationIssue(
                code="nozzle_offsets",
                message="nozzle_offset_y_mm must have one entry per nozzle",
                fix=f"Provide exactly {head.nozzle_count} Y offsets",
            )
        )
    return issues


def _reach_rect(layout: Layout) -> tuple[float, float, float, float] | None:
    area = layout.first("work_area")
    gantry = layout.first("gantry")
    head = layout.first("head")
    if not isinstance(area, WorkArea) or not isinstance(gantry, Gantry) or not isinstance(head, Head):
        return None
    if not head.nozzle_offset_x_mm or not head.nozzle_offset_y_mm:
        return None
    x0 = area.origin_x_mm + max(head.nozzle_offset_x_mm)
    x1 = area.origin_x_mm + gantry.travel_x_mm + min(head.nozzle_offset_x_mm)
    y0 = area.origin_y_mm + max(head.nozzle_offset_y_mm)
    y1 = area.origin_y_mm + gantry.travel_y_mm + min(head.nozzle_offset_y_mm)
    return (x0, y0, x1, y1)


def _check_reach(layout: Layout) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    rect = _reach_rect(layout)
    if rect is None:
        return issues
    x0, y0, x1, y1 = rect
    for component in layout.components:
        bounds = component.bounds()
        if bounds is None or component.kind == "work_area":
            continue
        bx0, by0, bx1, by1 = bounds
        if bx0 < x0 or by0 < y0 or bx1 > x1 or by1 > y1:
            issues.append(
                ValidationIssue(
                    code="unreachable",
                    message=(
                        f"Component {component.id!r} ({component.kind}) is outside the "
                        f"reach of every nozzle: allowed X {x0:.1f}..{x1:.1f}, "
                        f"Y {y0:.1f}..{y1:.1f} mm"
                    ),
                    fix=(
                        f"Move {component.id!r} inside the reach rectangle, or increase "
                        "the gantry travel in the gantry properties"
                    ),
                )
            )
    return issues


def _check_overlaps(layout: Layout) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    placed = [
        component
        for component in layout.components
        if component.bounds() is not None
        and component.kind not in ("work_area", "tape_feeder")
    ]
    for index, first in enumerate(placed):
        for second in placed[index + 1 :]:
            if _overlap(first.bounds(), second.bounds()):
                issues.append(
                    ValidationIssue(
                        code="overlap",
                        message=f"Components {first.id!r} and {second.id!r} overlap on the table",
                        fix=f"Move {second.id!r} or {first.id!r} so their footprints do not touch",
                    )
                )
    return issues


def _overlap(
    first: tuple[float, float, float, float] | None,
    second: tuple[float, float, float, float] | None,
) -> bool:
    if first is None or second is None:
        return False
    ax0, ay0, ax1, ay1 = first
    bx0, by0, bx1, by1 = second
    return ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1


def _check_slots(layout: Layout) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    rails = {rail.id: rail for rail in layout.by_kind("feeder_rail") if isinstance(rail, FeederRail)}
    used: set[tuple[str, int]] = set()
    for feeder in layout.by_kind("tape_feeder"):
        if not isinstance(feeder, TapeFeeder):
            continue
        rail = rails.get(feeder.rail_id)
        if rail is None:
            issues.append(
                ValidationIssue(
                    code="unknown_rail",
                    message=f"Tape feeder {feeder.id!r} references unknown rail {feeder.rail_id!r}",
                    fix="Set rail_id to the id of an existing feeder rail",
                )
            )
            continue
        if feeder.slot >= rail.slot_count:
            issues.append(
                ValidationIssue(
                    code="slot_out_of_range",
                    message=(
                        f"Tape feeder {feeder.id!r} uses slot {feeder.slot} but rail "
                        f"{rail.id!r} has only {rail.slot_count} slots"
                    ),
                    fix=f"Choose a slot between 0 and {rail.slot_count - 1}",
                )
            )
        key = (feeder.rail_id, feeder.slot)
        if key in used:
            issues.append(
                ValidationIssue(
                    code="duplicate_slot",
                    message=f"Slot {feeder.slot} on rail {feeder.rail_id!r} is used by two feeders",
                    fix=f"Move tape feeder {feeder.id!r} to a free slot",
                )
            )
        used.add(key)
    return issues


def _check_board(layout: Layout) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    table = layout.first("pcb_table")
    if not isinstance(table, PcbTable):
        return issues
    if not 2 <= len(table.fiducials) <= 3:
        issues.append(
            ValidationIssue(
                code="fiducials",
                message=f"Board has {len(table.fiducials)} fiducials but needs 2 or 3",
                fix="Add fiducial marks in the PCB table properties",
            )
        )
    for placement in table.placements:
        if not (0.0 <= placement.x_mm <= table.board_width_mm):
            issues.append(
                ValidationIssue(
                    code="placement_outside_board",
                    message=f"Placement {placement.ref!r} X is outside the board",
                    fix=f"Set X between 0 and {table.board_width_mm} mm",
                )
            )
        if not (0.0 <= placement.y_mm <= table.board_height_mm):
            issues.append(
                ValidationIssue(
                    code="placement_outside_board",
                    message=f"Placement {placement.ref!r} Y is outside the board",
                    fix=f"Set Y between 0 and {table.board_height_mm} mm",
                )
            )
    return issues
