"""Lowering the curve while the splits help (core/split_assist.py)."""

from custom_components.climate_mesh.core import split_assist as sa

MIN = 60.0


def _plan(state, now, **kw):
    args = {
        "auto": True,
        "help_w": 1500.0,
        "flow": 48.0,
        "required": 36.0,
        "slope": 0.8,
        "cold": [],
    }
    args.update(kw)
    return sa.plan(state, now=now, **args)


def test_down_only_after_lasting_help_then_slowly() -> None:
    state = sa.new_state()
    assert _plan(state, 0).direction == 0  # help just started
    assert _plan(state, 44 * MIN).direction == 0
    first = _plan(state, 45 * MIN)
    assert first.direction == -1 and first.offset == -0.5
    assert first.flow_offset == -0.9  # 0.5 K comfort × (1 + 0.8)
    assert _plan(state, 60 * MIN).direction == 0  # 30 min between steps
    assert _plan(state, 75 * MIN).offset == -1.0
    # Limit 5 K of flow: at most floor(5 / 1.8 / 0.5) = 5 steps of 0.5 K.
    t = 75 * MIN
    for _ in range(10):
        t += 30 * MIN
        last = _plan(state, t)
    assert last.offset == -2.5 and "limit" in last.reason


def test_defrost_minutes_do_not_raise_but_lasting_loss_does() -> None:
    state = sa.new_state()
    state.update(offset=-1.5, at=0.0)
    # The hub bridges a defrost; a real stop counts only after raise_hold.
    assert _plan(state, 100 * MIN, help_w=0).direction == 0
    assert _plan(state, 115 * MIN, help_w=0).direction == 0
    up = _plan(state, 120 * MIN, help_w=0)
    assert up.direction == 1 and up.offset == -1.0
    assert _plan(state, 125 * MIN, help_w=0).direction == 0  # 10 min between steps up
    assert _plan(state, 130 * MIN, help_w=0).offset == -0.5


def test_cold_room_raises_at_once_and_blocks_lowering() -> None:
    state = sa.new_state()
    state.update(offset=-1.0, at=0.0, help_since=0.0)
    up = _plan(state, 20 * MIN, cold=[(0.7, "Elternschlafzimmer")])
    assert up.direction == 1 and up.cold_room == "Elternschlafzimmer"
    state = sa.new_state()
    _plan(state, 0, cold=[(0.6, "Bad")])
    assert _plan(state, 90 * MIN, cold=[(0.6, "Bad")]).direction == 0


def test_off_holds_setback_and_resets() -> None:
    state = sa.new_state()
    state.update(offset=-1.0)
    off = _plan(state, 0, auto=False)
    assert off.offset == 0.0 and "could go" in off.reason
    state.update(offset=-1.0, at=None)
    assert _plan(state, 0, setback=True).offset == -1.0
    assert _plan(state, 0, pump_on=False).direction == 0
    # Flow already near the need: nothing to take off.
    assert _plan(sa.new_state(), 3 * 3600, required=46.0).direction == 0


def test_raised_setpoint_holds_but_does_not_raise() -> None:
    state = sa.new_state()
    state.update(offset=-1.0, at=0.0, help_since=0.0)
    held = _plan(state, 120 * MIN, warming=["Wohnzimmer"])
    assert held.direction == 0 and held.offset == -1.0
    assert "heating up" in held.reason
