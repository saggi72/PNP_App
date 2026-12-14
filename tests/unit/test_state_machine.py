"""Tests for the machine state machine."""
from __future__ import annotations

import pytest

from pnp_studio.core.errors import ErrorCode, PnpError
from pnp_studio.core.state_machine import MachineState, MachineStateMachine

VALID_TRANSITIONS = [
    (MachineState.DISCONNECTED, MachineState.CONNECTED),
    (MachineState.CONNECTED, MachineState.HOMING),
    (MachineState.CONNECTED, MachineState.DISCONNECTED),
    (MachineState.HOMING, MachineState.IDLE),
    (MachineState.HOMING, MachineState.ERROR),
    (MachineState.IDLE, MachineState.HOMING),
    (MachineState.IDLE, MachineState.RUNNING),
    (MachineState.IDLE, MachineState.DISCONNECTED),
    (MachineState.RUNNING, MachineState.PAUSED),
    (MachineState.RUNNING, MachineState.IDLE),
    (MachineState.PAUSED, MachineState.RUNNING),
    (MachineState.PAUSED, MachineState.IDLE),
]

PATH_TO = {
    MachineState.DISCONNECTED: [],
    MachineState.CONNECTED: [MachineState.CONNECTED],
    MachineState.HOMING: [MachineState.CONNECTED, MachineState.HOMING],
    MachineState.IDLE: [MachineState.CONNECTED, MachineState.HOMING, MachineState.IDLE],
    MachineState.RUNNING: [
        MachineState.CONNECTED,
        MachineState.HOMING,
        MachineState.IDLE,
        MachineState.RUNNING,
    ],
    MachineState.PAUSED: [
        MachineState.CONNECTED,
        MachineState.HOMING,
        MachineState.IDLE,
        MachineState.RUNNING,
        MachineState.PAUSED,
    ],
}


def machine_at(state: MachineState) -> MachineStateMachine:
    machine = MachineStateMachine()
    for step in PATH_TO[state]:
        machine.transition(step)
    return machine


@pytest.mark.parametrize(("start", "target"), VALID_TRANSITIONS)
def test_valid_transitions(start: MachineState, target: MachineState) -> None:
    machine = machine_at(start)
    machine.transition(target)
    assert machine.state is target


@pytest.mark.parametrize(
    ("start", "target"),
    [
        (MachineState.DISCONNECTED, MachineState.HOMING),
        (MachineState.DISCONNECTED, MachineState.IDLE),
        (MachineState.CONNECTED, MachineState.RUNNING),
        (MachineState.HOMING, MachineState.RUNNING),
        (MachineState.IDLE, MachineState.PAUSED),
        (MachineState.RUNNING, MachineState.HOMING),
        (MachineState.PAUSED, MachineState.HOMING),
    ],
)
def test_invalid_transitions_raise_e204(start: MachineState, target: MachineState) -> None:
    machine = machine_at(start)
    with pytest.raises(PnpError) as excinfo:
        machine.transition(target)
    assert excinfo.value.code is ErrorCode.INVALID_STATE
    assert machine.state is start


@pytest.mark.parametrize("latched", [MachineState.ERROR, MachineState.ESTOP])
def test_error_and_estop_are_latched(latched: MachineState) -> None:
    machine = machine_at(MachineState.IDLE)
    machine.transition(latched)
    for target in MachineState:
        if target in (MachineState.ERROR, MachineState.ESTOP):
            continue
        with pytest.raises(PnpError):
            machine.transition(target)
    assert machine.state is latched


def test_any_state_can_go_to_error_or_estop() -> None:
    for target in (MachineState.ERROR, MachineState.ESTOP):
        machine = machine_at(MachineState.RUNNING)
        machine.transition(target)
        assert machine.state is target


def test_same_state_transition_is_valid_and_silent() -> None:
    calls: list[tuple[MachineState, MachineState]] = []
    machine = MachineStateMachine(on_change=lambda old, new: calls.append((old, new)))
    machine.transition(MachineState.DISCONNECTED)
    assert calls == []
    machine.transition(MachineState.CONNECTED)
    machine.transition(MachineState.CONNECTED)
    assert calls == [(MachineState.DISCONNECTED, MachineState.CONNECTED)]


def test_reset_connected_goes_to_connected() -> None:
    machine = machine_at(MachineState.IDLE)
    machine.transition(MachineState.ERROR)
    machine.reset(True)
    assert machine.state is MachineState.CONNECTED


def test_reset_disconnected_goes_to_disconnected() -> None:
    machine = machine_at(MachineState.IDLE)
    machine.transition(MachineState.ESTOP)
    machine.reset(False)
    assert machine.state is MachineState.DISCONNECTED


def test_reset_outside_latched_state_raises() -> None:
    machine = machine_at(MachineState.IDLE)
    with pytest.raises(PnpError):
        machine.reset(True)


def test_on_change_receives_old_and_new() -> None:
    calls: list[tuple[MachineState, MachineState]] = []
    machine = MachineStateMachine(on_change=lambda old, new: calls.append((old, new)))
    machine.transition(MachineState.CONNECTED)
    machine.transition(MachineState.HOMING)
    machine.transition(MachineState.IDLE)
    assert calls == [
        (MachineState.DISCONNECTED, MachineState.CONNECTED),
        (MachineState.CONNECTED, MachineState.HOMING),
        (MachineState.HOMING, MachineState.IDLE),
    ]


@pytest.mark.parametrize(
    ("state", "homed"),
    [
        (MachineState.DISCONNECTED, False),
        (MachineState.CONNECTED, False),
        (MachineState.HOMING, False),
        (MachineState.IDLE, True),
        (MachineState.RUNNING, True),
        (MachineState.PAUSED, True),
    ],
)
def test_is_homed(state: MachineState, homed: bool) -> None:
    assert machine_at(state).is_homed is homed
