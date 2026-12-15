"""Shared pytest configuration and fixtures."""
from __future__ import annotations

import os
import random

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pnp_simlab.model.components import (
    CameraBottom,
    CameraTop,
    FeederRail,
    Fiducial,
    Gantry,
    Head,
    NozzleTip,
    PcbTable,
    Safety,
    TapeFeeder,
    VacuumPump,
    WorkArea,
)
from pnp_simlab.model.layout import Layout


@pytest.fixture()
def base_layout() -> Layout:
    """A small but complete and valid SimLab layout."""
    return Layout(
        name="test",
        seed=7,
        components=[
            WorkArea(id="area", size_x_mm=500.0, size_y_mm=500.0),
            Gantry(id="gantry", travel_x_mm=400.0, travel_y_mm=400.0),
            Head(id="head", nozzle_count=2),
            NozzleTip(id="tip1", tip_type="503", location="head", nozzle_index=0),
            NozzleTip(id="tip2", tip_type="503", location="head", nozzle_index=1),
            CameraTop(id="cam_top"),
            CameraBottom(id="cam_bottom", x_mm=355.0, y_mm=50.0),
            FeederRail(id="rail", x_mm=30.0, y_mm=340.0, slot_count=20),
            TapeFeeder(id="f1", x_mm=40.0, y_mm=340.0, slot=0, rail_id="rail"),
            PcbTable(
                id="table",
                x_mm=100.0,
                y_mm=100.0,
                fiducials=[Fiducial(x_mm=10.0, y_mm=10.0), Fiducial(x_mm=190.0, y_mm=140.0)],
            ),
            VacuumPump(id="pump"),
            Safety(id="safety"),
        ],
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """``PNP_TEST_SHUFFLE=<seed>`` runs the tests in a random order (order-independence check)."""
    seed = os.environ.get("PNP_TEST_SHUFFLE")
    if seed:
        random.Random(seed).shuffle(items)
