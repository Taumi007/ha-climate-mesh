"""Tests for the controller heating curve and summer mode."""

from __future__ import annotations

from custom_components.climate_mesh.core import heating_curve as hc


def _learned(k: float = 1.5, slope: float = 0.8, room: float = 22.0) -> dict:
    state = hc.new_state()
    for out in range(-15, 16):
        for _ in range(hc.MIN_SAMPLES):
            flow = room + slope * k * (room - out)
            hc.learn_gain(state, outdoor=float(out), flow_target=flow, room=room, slope=slope)
    return state


def _curve(slope: float, k: float = 1.5, room: float = 22.0) -> list[dict]:
    return [
        {"outdoor": o, "flow": None, "served": room + slope * k * (room - o)}
        for o in (-15.0, -10.0, -5.0, 0.0, 5.0, 10.0, 15.0)
    ]


def test_learns_the_controller_gain() -> None:
    state = _learned(k=1.5)
    assert abs(hc.gain(state, 3.9) - 1.5) < 1e-6
    assert abs(hc.controller_flow(state, 0.8, 22.0, 3.9) - (22 + 0.8 * 1.5 * 18.1)) < 1e-6
    # Too warm outside (room − outdoor < 5 K) or a limited target: not learned
    fresh = hc.new_state()
    assert hc.learn_gain(fresh, outdoor=19.0, flow_target=30, room=22, slope=0.8) is None
    assert hc.learn_gain(fresh, outdoor=0.0, flow_target=21, room=22, slope=0.8) is None
    assert hc.gain(fresh, 0.0) is None


def test_fits_the_needed_curve_and_waits_a_day() -> None:
    state = _learned()
    first = hc.advise(state, now=0.0, slope=0.8, room=22.0, curve=_curve(1.0))
    assert first.candidate == 1.0 and first.suggested is None and "checking" in first.reason
    later = hc.advise(state, now=hc.HOLD + 1, slope=0.8, room=22.0, curve=_curve(1.0))
    assert later.suggested == 1.0 and "higher" in later.reason
    assert later.auto_step is None  # automatic off
    pts = {p["outdoor"]: p for p in later.points}
    assert pts[-10.0]["need"] == pts[-10.0]["suggested"]


def test_matching_curve_and_direction_change_reset_the_hold() -> None:
    state = _learned()
    ok = hc.advise(state, now=0.0, slope=0.8, room=22.0, curve=_curve(0.8))
    assert ok.suggested is None and "fits" in ok.reason and state["since"] is None
    hc.advise(state, now=0.0, slope=0.8, room=22.0, curve=_curve(1.0))
    flip = hc.advise(state, now=hc.HOLD + 1, slope=0.8, room=22.0, curve=_curve(0.6))
    assert flip.suggested is None and flip.candidate == 0.6  # lower now: hold starts over


def test_automatic_steps_once_a_day() -> None:
    state = _learned()
    hc.advise(state, now=0.0, slope=0.8, room=22.0, curve=_curve(1.2), auto=True)
    step = hc.advise(state, now=hc.HOLD + 1, slope=0.8, room=22.0, curve=_curve(1.2), auto=True)
    assert step.auto_step == 0.9
    state["auto_at"] = hc.HOLD + 1
    again = hc.advise(state, now=hc.HOLD + 100, slope=0.9, room=22.0, curve=_curve(1.2), auto=True)
    assert again.suggested == 1.2 and again.auto_step is None


def test_unknown_inputs() -> None:
    assert hc.advise(hc.new_state(), now=0, slope=None, room=22, curve=[]).candidate is None
    learning = hc.advise(hc.new_state(), now=0, slope=0.8, room=22, curve=_curve(1.0))
    assert "learning" in learning.reason


def test_summer_mode() -> None:
    on = hc.plan_summer(outdoor_slow=17.0, preset="scheduled", limit=16)
    assert on.summer is True and on.preset == "frost_protection"
    assert hc.plan_summer(outdoor_slow=17.0, preset="scheduled", heat_wanted=True).summer is None
    assert hc.plan_summer(outdoor_slow=12.0, preset="scheduled").summer is None
    # Back on only below limit − 2 K, and only if ClimateMesh switched it off
    stay = hc.plan_summer(outdoor_slow=15.0, preset="frost_protection", limit=16, by_us=True)
    assert stay.summer is None
    off = hc.plan_summer(outdoor_slow=13.5, preset="frost_protection", limit=16, by_us=True)
    assert off.summer is False and off.preset == "scheduled"
    hand = hc.plan_summer(outdoor_slow=5.0, preset="frost_protection", by_us=False)
    assert hand.summer is None and "by hand" in hand.reason
    cold_room = hc.plan_summer(
        outdoor_slow=18.0, preset="frost_protection", by_us=True, heat_wanted=True
    )
    assert cold_room.summer is False


def test_setpoint_value_clamps_and_rounds_to_the_step() -> None:
    assert hc.setpoint_value(18.3, min_value=10, max_value=30, step=0.5) == 18.5
    assert hc.setpoint_value(8, min_value=10, max_value=30, step=0.5) == 10
    assert hc.setpoint_value(18.37, min_value=10, max_value=30, step=None) == 18.37
