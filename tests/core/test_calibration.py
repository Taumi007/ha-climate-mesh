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


def test_cool_down_measures_the_heat_capacity() -> None:
    state = cal.new(20.0, 0.0, settle_h=2, measure_h=6, night_only=False, cool_h=5)
    now, t_in = _run(state, 30)
    assert state["phase"] == cal.DONE
    r = state["result"]
    assert r["h_outside"] == pytest.approx(UA, rel=0.05)
    cool = r["cool_down"]
    assert cool["reason"] is None
    assert cool["drop"] > 1.0
    # A single-node room: the capacity comes out as simulated.
    assert cool["capacity"] == pytest.approx(CAP / 3.6e6, rel=0.1)
    assert cool["tau"] == pytest.approx(CAP / r["ua_raw"] / 3600, rel=0.1)


def test_cool_down_keeps_the_loss_when_a_door_opens() -> None:
    state = cal.new(20.0, 0.0, settle_h=2, measure_h=6, night_only=False, cool_h=5)
    _run(state, 14)
    assert state["phase"] == cal.COOL

    def door(at, x):
        x.door_open = True

    _run(state, 0.5, start=14 * 3600, extra=door)
    assert state["phase"] == cal.DONE
    assert state["result"]["h_outside"] == pytest.approx(UA, rel=0.05)
    assert state["result"]["cool_down"]["reason"] == "too_short"
    assert state["result"]["cool_down"]["ended"] == "door"


def test_cool_down_stops_before_the_room_gets_too_cold() -> None:
    # A light room cools fast: stop at 3 K below the target.
    state = cal.new(20.0, 0.0, settle_h=2, measure_h=6, night_only=False, cool_h=12)
    _run(state, 14)
    assert state["phase"] == cal.COOL
    _run(state, 12, start=14 * 3600, t_in=state["cool"]["inside"])
    assert state["phase"] == cal.DONE
    cool = state["result"]["cool_down"]
    assert cool["ended"] == "drop_limit"
    assert cool["end"] <= 17.0


def test_auto_stop_ends_once_the_result_is_stable() -> None:
    state = cal.new(20.0, 0.0, settle_h=2, measure_h=12, night_only=False, auto_stop=True)
    _run(state, 30)
    assert state["phase"] == cal.DONE
    assert state["reason"] == "stable"
    r = state["result"]
    assert r["stable"] is True
    assert 3 <= r["hours"] < 6  # well before the 12 h
    assert r["h_outside"] == pytest.approx(UA, rel=0.05)


def test_without_auto_stop_the_full_time_is_measured() -> None:
    state = cal.new(20.0, 0.0, settle_h=2, measure_h=8, night_only=False)
    _run(state, 30)
    assert state["result"]["hours"] == pytest.approx(8, abs=0.1)
    assert state["result"]["stable"] is False


def test_a_result_still_moving_is_not_stable() -> None:
    # Walls still taking heat: each hour gives less.
    drifting = [[60.0, 60.0], [55.0, 57.5], [50.0, 55.0], [45.0, 52.5]]
    assert not cal._stable(drifting)
    steady = [[51.0, 50.5], [49.0, 50.0], [50.5, 50.2]]
    assert cal._stable(steady)
    noisy = [[30.0, 50.0], [70.0, 50.0], [50.0, 50.0]]  # one hour far off
    assert not cal._stable(noisy)


def test_unsettled_hours_drop_out_of_the_result() -> None:
    # No settling: the first hours the walls still take heat. The heater
    # gives 40 % more than the loss at first, fading over three hours.
    state = cal.new(20.0, 0.0, settle_h=0, measure_h=12, night_only=False, auto_stop=True)
    now, t_in = _run(state, 8)  # heating up
    assert state["phase"] == cal.MEASURE
    start = now

    def walls(at, x):
        extra = 0.4 * max(0.0, 1 - (at - start) / (3 * 3600))
        x.heater_power = (UA * 20 + H_NEIGHBOUR * 5) * (1 + extra)

    _run(state, 12, start=now, t_in=t_in, extra=walls)
    r = state["result"]
    assert state["reason"] == "stable"
    # Only the hours that agree count, not the unsettled ones before.
    assert r["hours"] < state["sums_all"]["seconds"] / 3600 - 1
    assert r["h_outside"] == pytest.approx(UA, rel=0.06)
