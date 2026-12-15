"""PCB alignment from fiducials: least-squares translation + rotation (+ optional scale).

Design coordinates (from the CAD/job) are mapped to machine coordinates
measured with the top camera or entered by hand. One fiducial gives a pure
translation; two or more give rotation as well, and scale when allowed.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

Point = tuple[float, float]


@dataclass(frozen=True)
class BoardTransform:
    """``machine = scale * R(angle) * design + (tx, ty)``."""

    tx: float = 0.0
    ty: float = 0.0
    angle_deg: float = 0.0
    scale: float = 1.0

    def apply(self, x: float, y: float) -> Point:
        """Machine coordinates of a design point."""
        a = math.radians(self.angle_deg)
        c, s = math.cos(a) * self.scale, math.sin(a) * self.scale
        return (c * x - s * y + self.tx, s * x + c * y + self.ty)

    def rotate(self, rotation_deg: float) -> float:
        """Placement rotation after the board rotation."""
        return rotation_deg + self.angle_deg


@dataclass(frozen=True)
class AlignmentResult:
    """Fitted transform with per-fiducial residuals (mm)."""

    transform: BoardTransform
    residuals: tuple[float, ...]

    @property
    def rms_mm(self) -> float:
        if not self.residuals:
            return 0.0
        return math.sqrt(sum(r * r for r in self.residuals) / len(self.residuals))

    @property
    def max_mm(self) -> float:
        return max(self.residuals, default=0.0)


def fit_transform(
    design: Sequence[Point], measured: Sequence[Point], allow_scale: bool = False
) -> AlignmentResult:
    """Least-squares fit of measured fiducials to design fiducials."""
    if len(design) != len(measured):
        raise ValueError("design and measured fiducial counts differ")
    if not design:
        raise ValueError("at least one fiducial is required")
    n = len(design)
    pcx = sum(p[0] for p in design) / n
    pcy = sum(p[1] for p in design) / n
    qcx = sum(q[0] for q in measured) / n
    qcy = sum(q[1] for q in measured) / n
    if n == 1:
        transform = BoardTransform(qcx - pcx, qcy - pcy)
    else:
        # Complex least squares: w = a * z with z, w centred design/measured points.
        num = complex(0.0, 0.0)
        den = 0.0
        for (px, py), (qx, qy) in zip(design, measured, strict=True):
            z = complex(px - pcx, py - pcy)
            w = complex(qx - qcx, qy - qcy)
            num += z.conjugate() * w
            den += abs(z) ** 2
        if den <= 1e-12:
            raise ValueError("fiducials coincide; cannot find the rotation")
        a = num / den
        scale = abs(a) if allow_scale else 1.0
        if abs(a) <= 1e-12:
            raise ValueError("degenerate fiducial measurement")
        angle = math.atan2(a.imag, a.real)
        rotated = complex(math.cos(angle), math.sin(angle)) * scale * complex(pcx, pcy)
        transform = BoardTransform(
            qcx - rotated.real, qcy - rotated.imag, math.degrees(angle), scale
        )
    residuals = []
    for (px, py), (qx, qy) in zip(design, measured, strict=True):
        mx, my = transform.apply(px, py)
        residuals.append(math.hypot(mx - qx, my - qy))
    return AlignmentResult(transform, tuple(residuals))


def apply_to_steps(
    steps: Sequence[dict[str, float | str]], transform: BoardTransform
) -> list[dict[str, float | str]]:
    """Copy of job steps with targets (and rotation) mapped to machine coordinates."""
    result: list[dict[str, float | str]] = []
    for step in steps:
        x, y = transform.apply(float(step["target_x"]), float(step["target_y"]))
        new = dict(step)
        new["target_x"] = x
        new["target_y"] = y
        if "rotation" in step:
            new["rotation"] = transform.rotate(float(step["rotation"]))
        result.append(new)
    return result
