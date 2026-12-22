"""Sun in the control: wait for the sun, count it in a preheat."""

from custom_components.climate_mesh.core import preheat as ph
from custom_components.climate_mesh.core import sun_control as sunc
from custom_components.climate_mesh.core.actuation import plan_heater
from custom_components.climate_mesh.core.dispatch import DispatchSettings, Source, dispatch
from custom_components.climate_mesh.core.hvac_mode import Demand


def test_mean_ahead_weights_by_time():
    series = [(0.0, 100.0), (3600.0, 300.0)]
    assert sunc.mean_ahead(series, 1800.0, 5400.0) == 200.0
    assert sunc.mean_ahead(series, 0.0, 3600.0) == 100.0
    # Not covered by the forecast: no figure.
    assert sunc.mean_ahead(series, 3600.0, 4 * 3600.0) is None
    assert sunc.mean_ahead([], 0.0, 3600.0) is None


def test_hold_when_the_sun_closes_the_gap():
    h = sunc.hold(behind=0.5, sun_now=900, sun_ahead=800, loss=300, capacity=1.0)
    # 500 W surplus into 1 kWh/K: 0.5 K/h, so 0.5 K in an hour.
    assert h.active and h.minutes == 60
    assert "sun 800 W" in h.reason


def test_no_hold_when_too_far_behind_or_too_little_sun():
    assert not sunc.hold(behind=1.5, sun_now=900, sun_ahead=900, loss=100, capacity=1.0).active
    assert not sunc.hold(behind=0.5, sun_now=300, sun_ahead=900, loss=300, capacity=1.0).active
    # Clouds coming: the forecast decides as well.
    assert not sunc.hold(behind=0.5, sun_now=900, sun_ahead=200, loss=300, capacity=1.0).active
    assert not sunc.hold(behind=0.5, sun_now=900, sun_ahead=None, loss=300, capacity=1.0).active
    # Would take longer than the horizon.
    assert not sunc.hold(behind=0.9, sun_now=500, sun_ahead=500, loss=300, capacity=1.0).active
    assert not sunc.hold(behind=0.0, sun_now=900, sun_ahead=900, loss=0, capacity=1.0).active


def test_hold_without_capacity_only_for_a_small_gap():
    assert sunc.hold(behind=0.2, sun_now=900, sun_ahead=900, loss=300, capacity=None).active
    assert not sunc.hold(behind=0.5, sun_now=900, sun_ahead=900, loss=300, capacity=None).active


def test_sun_rate():
    assert sunc.sun_rate(1300, 300, 2.0) == 0.5
    assert sunc.sun_rate(200, 300, 2.0) == 0.0
    assert sunc.sun_rate(1300, 300, None) == 0.0


def test_dispatch_keeps_the_splits_off_while_waiting_for_the_sun():
    common = {
        "window_open": False,
        "heat_pump_cost": 0.06,
        "heat_pump_cop": 3.5,
        "settings": DispatchSettings(),
    }
    out = dispatch(
        Demand.HEAT,
        radiator_cost=None,
        radiator_available=False,
        sun_hold="sun 800 W covers the loss",
        **common,
    )
    assert out.source is Source.NONE
    assert out.reason.startswith("waiting for the sun")
    out = dispatch(Demand.HEAT, radiator_cost=0.13, radiator_available=True, sun_hold="x", **common)
    assert out.source is Source.RADIATOR
    # Cooling is not affected.
    out = dispatch(
        Demand.COOL, radiator_cost=None, radiator_available=False, sun_hold="x", **common
    )
    assert out.source is Source.HEAT_PUMP


def test_heater_waits_for_the_sun_but_not_in_a_boost():
    kw = {
        "room": 20.0,
        "heat_setpoint": 21.0,
        "demand": Demand.HEAT,
        "running": False,
        "start_below": 0.5,
        "sun_hold": "sun covers it",
    }
    assert not plan_heater(boost=False, **kw).on
    assert plan_heater(boost=True, **kw).on


def test_preheat_starts_later_with_sun():
    state = ph.new_state()
    kw = {
        "now": 0.0,
        "at": 2 * 3600.0,
        "target": 21.0,
        "current_target": 18.0,
        "temperature": 18.0,
        "outdoor": 0.0,
    }
    plain = ph.advise(state, **kw)
    sunny = ph.advise(state, **kw, extra_rate=1.0)
    assert plain.start and not sunny.start
    assert sunny.lead < plain.lead
    assert "sun" in sunny.reason
