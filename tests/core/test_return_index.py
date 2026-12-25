"""Return temperature figure of the district heating."""

from custom_components.climate_mesh.core import return_index as rix


def _day(state, day, start, flow, ret, power=None, hours=4.0, pump=True):
    t = start
    for _ in range(int(hours * 3600 / 600) + 1):
        rix.record(state, t, day, pump_on=pump, flow=flow, ret=ret, power=power, outdoor=0.0)
        t += 600
    return t


def test_good_fair_and_high_days() -> None:
    state = rix.new_state()
    t = _day(state, "2026-12-20", 0.0, 55.0, 35.0)
    t = _day(state, "2026-12-21", t + 3600, 55.0, 46.0)
    assert rix.summary(state, "2026-12-22")["rating"] == "fair"
    t = _day(state, "2026-12-22", t + 3600, 60.0, 56.0)
    s = rix.summary(state, "2026-12-23")
    assert s["rating"] == "high" and "too fast" in s["reason"]
    assert [h["return"] for h in s["history"]] == [35.0, 46.0, 56.0]
    _day(state, "2026-12-23", t + 3600, 70.0, 58.0)
    s = rix.summary(state, "2026-12-24")
    assert s["rating"] == "high" and "heating curve" in s["reason"]


def test_power_weights_and_pump_off() -> None:
    state = rix.new_state()
    t = _day(state, "d1", 0.0, 50.0, 30.0, power=8000.0, hours=3)
    # Little heat drawn at a warm return: hardly counts.
    t = _day(state, "d1", t, 50.0, 48.0, power=500.0, hours=3)
    # Pump off: nothing counts.
    _day(state, "d1", t, 50.0, 49.5, pump=False, hours=3)
    fig = rix.summary(state, "d2")
    assert fig["weighted"] == "power"
    assert 30.0 < fig["return"] < 32.0


def test_too_short_is_not_judged() -> None:
    state = rix.new_state()
    _day(state, "d1", 0.0, 50.0, 30.0, hours=1)
    assert rix.summary(state, "d2") is None
