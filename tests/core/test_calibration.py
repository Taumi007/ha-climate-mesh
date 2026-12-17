"""Heat-loss measurement (co-heating test) on a simulated room."""

from __future__ import annotations

import pytest

from custom_components.climate_mesh.core import calibration as cal

UA = 50.0  # W/K to outdoors
H_NEIGHBOUR = 10.0  # W/K to a cooler neighbour
CAP = 3.0e6  # J/K
HEATER = 1500.0


def _run(state, hours, *, start=0.0, t_in=17.0, outdoor=0.0, neighbour=15.0, extra=None):
    now, dt = start, 60.0
    end = start + hours * 3600
    while now < end and state["phase"] in cal.RUNNING:
        x = cal.Inputs(
            inside=t_in,
            outdoor=outdoor,
            heater_power=None,
            heater_rated=HEATER,
            neighbours={"n": neighbour},
            h_rooms={"n": H_NEIGHBOUR},
        )
        if extra:
            extra(now, x)
        cmd = cal.step(state, now, x)
        power = HEATER if cmd.heater_on else 0.0
        loss = UA * (t_in - outdoor) + H_NEIGHBOUR * (t_in - neighbour)
        t_in += (power - loss) * dt / CAP
        now += dt
    return now, t_in


def test_measures_the_loss_coefficient() -> None:
    state = cal.new(20.0, 0.0, settle_h=2, measure_h=6, night_only=False)
    _run(state, 20)
    assert state["phase"] == cal.DONE
    r = state["result"]
    assert r["hours"] == pytest.approx(6, abs=0.1)
    # Everything per K outside, neighbour included: (50·20 + 10·5) / 20
    assert r["ua_raw"] == pytest.approx((UA * 20 + H_NEIGHBOUR * 5) / 20, rel=0.05)
    # With the calculated neighbour coupling taken off: the outdoor part only
    assert r["h_outside"] == pytest.approx(UA, rel=0.05)
    assert r["estimated"] is True  # no power sensor


def test_survives_a_restart_gap() -> None:
    state = cal.new(20.0, 0.0, settle_h=1, measure_h=4, night_only=False)
    now, t_in = _run(state, 8)  # heating up takes about 5 h here
    assert state["phase"] == cal.MEASURE
    seconds = state["sums"]["seconds"]
    # Stored state, restarted 20 minutes later: the gap is not counted.
    restored = {**state}
    _run(restored, 0.02, start=now + 1200, t_in=t_in)
    assert restored["sums"]["seconds"] - seconds < 120
    _run(restored, 10, start=now + 1300, t_in=t_in)
    assert restored["phase"] == cal.DONE
    assert restored["result"]["h_outside"] == pytest.approx(UA, rel=0.06)


def test_window_pauses_and_resettles() -> None:
    state = cal.new(20.0, 0.0, settle_h=1, measure_h=4, night_only=False)
    now, t_in = _run(state, 7)
    assert state["phase"] == cal.MEASURE
    before = state["sums"]["seconds"]

    def window(at, x):
        x.window_open = at < now + 600

    now2, _ = _run(state, 1.5, start=now, t_in=t_in, extra=window)
    # Ten minutes open, then an hour to settle: little counted in 1.5 h
    assert state["sums"]["seconds"] - before < 0.6 * 3600


def test_night_only_and_too_short() -> None:
    state = cal.new(20.0, 0.0, settle_h=0, measure_h=6, night_only=True)

    def sunny(at, x):
        x.sun_up = True

    _run(state, 5, extra=sunny)
    assert state["sums"]["seconds"] == 0
    cal.finish(state, 5 * 3600, "stopped")
    assert state["phase"] == cal.ABORTED
    assert state["reason"] == "stopped"


def test_weak_heater_aborts() -> None:
    state = cal.new(40.0, 0.0, settle_h=1, measure_h=4, night_only=False)
    _run(state, 12)
    assert state["phase"] == cal.ABORTED
    assert state["reason"] == "target_not_reached"


def test_someone_in_the_room_pauses_the_measurement() -> None:
    state = cal.new(20.0, 0.0, settle_h=1, measure_h=4, night_only=False)
    now, t_in = _run(state, 7)
    assert state["phase"] == cal.MEASURE
    before = state["sums"]["seconds"]

    def person(at, x):
        x.occupied = True

    _run(state, 1, start=now, t_in=t_in, extra=person)
    assert state["sums"]["seconds"] == before
    assert state["pause"] == "occupied"
