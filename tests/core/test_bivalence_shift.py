"""Bivalence points and the parallel shift of the heating curve."""

from __future__ import annotations

from custom_components.climate_mesh.core import bivalence as biv
from custom_components.climate_mesh.core import heating_curve as hc
from custom_components.climate_mesh.core.heat_pump import HeatPumpModel


def test_cost_point_where_cop_equals_price_ratio() -> None:
    model = HeatPumpModel(carnot_efficiency=0.35)
    b = biv.bivalence(model, setpoint=21.0, electricity_price=0.30, district_price=0.13)
    assert b.cost is not None
    assert abs(model.cop_heating(21.0, b.cost) - 0.30 / 0.13) < 0.01
    # Cheap electricity: the split is cheaper at any outdoor temperature.
    cheap = biv.bivalence(model, setpoint=21.0, electricity_price=0.1, district_price=0.13)
    assert cheap.cost_side == "always"
    dear = biv.bivalence(model, setpoint=21.0, electricity_price=2.0, district_price=0.13)
    assert dear.cost_side == "never" and dear.point is None


def test_capacity_and_limit_raise_the_point() -> None:
    model = HeatPumpModel(carnot_efficiency=0.45)
    b = biv.bivalence(
        model,
        setpoint=21.0,
        electricity_price=0.1,
        district_price=0.13,
        ua=200.0,
        capacity=3000.0,
        limit=-7.0,
    )
    assert b.capacity == 21.0 - 3000.0 / 200.0  # +6 °C
    assert b.point == b.capacity


def _room(valve, temp=21.0, setpoint=21.0, **kw):
    return {"valve": valve, "temperature": temp, "setpoint": setpoint, "note": None, **kw}


def test_shift_lowers_when_every_valve_throttles() -> None:
    state = hc.new_shift_state()
    rooms = {"a": _room(30), "b": _room(20), "small": _room(100, 19.0, undersized=True)}
    a = hc.plan_shift(state, now=0, comfort=22.0, active=22.0, rooms=rooms, auto=True)
    assert a.direction == -1 and a.target is None  # must hold first
    assert a.left_out == ("small",)  # the undersized radiator does not count
    a = hc.plan_shift(state, now=3 * 3600, comfort=22.0, active=22.0, rooms=rooms, auto=True)
    assert a.target == 21.5
    # Next step only after 6 h, and our own value is not taken as a new base.
    a = hc.plan_shift(state, now=4 * 3600, comfort=21.5, active=21.5, rooms=rooms, auto=True)
    assert a.target is None and a.base == 22.0
    a = hc.plan_shift(state, now=10 * 3600, comfort=21.5, active=21.5, rooms=rooms, auto=True)
    assert a.target == 21.0


def test_shift_raises_for_a_cold_room_and_ignores_undersized() -> None:
    state = hc.new_shift_state()
    # Only the undersized room is cold: nothing to raise for.
    rooms = {"a": _room(60), "small": _room(100, 19.0, undersized=True)}
    a = hc.plan_shift(state, now=0, comfort=22.0, active=22.0, rooms=rooms)
    assert a.direction == 0
    rooms["b"] = _room(95, 20.0)
    a = hc.plan_shift(state, now=0, comfort=22.0, active=22.0, rooms=rooms)
    assert a.direction == 1 and a.lead == "b"
    a = hc.plan_shift(state, now=4 * 3600, comfort=22.0, active=22.0, rooms=rooms)
    assert a.target is None and "suggestion" in a.reason  # not automatic


def test_shift_holds_in_setback_and_respects_the_limit() -> None:
    state = hc.new_shift_state()
    rooms = {"a": _room(10), "b": _room(15)}
    a = hc.plan_shift(state, now=0, comfort=22.0, active=18.0, rooms=rooms, auto=True)
    assert a.direction == 0 and "setback" in a.reason
    state = {"base": 22.0, "written": 19.0, "dir": 0, "since": None, "at": None}
    a = hc.plan_shift(state, now=0, comfort=19.0, active=19.0, rooms=rooms, auto=True)
    assert a.direction == 0 and "limit" in a.reason
    # Set by hand: a new base.
    a = hc.plan_shift(state, now=0, comfort=21.0, active=21.0, rooms=rooms, auto=True)
    assert a.base == 21.0
