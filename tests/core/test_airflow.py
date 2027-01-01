"""Air volume flows, the leakage network and the pressure balance."""

from __future__ import annotations

import pytest

from custom_components.climate_mesh.core import airflow as af


def test_anemometer_calculator() -> None:
    # Ø 100 mm duct, 3 m/s on average: 0.00785 m² × 3 × 3600
    assert af.anemometer([2.8, 3.2], diameter=100) == pytest.approx(84.8, abs=0.1)
    assert af.anemometer([1.0], width=200, height=100) == pytest.approx(72.0)
    assert af.anemometer([], diameter=100) is None


def test_device_flows() -> None:
    assert af.device_flow({"source": "fixed", "flow": 90}, on=True) == (90.0, "fixed")
    assert af.device_flow({"source": "fixed", "flow": 90}, on=False)[0] == 0.0
    curve = {"source": "power", "flow": 300, "points": [[50, 200], [150, 500]]}
    assert af.device_flow(curve, on=True, power=100)[0] == pytest.approx(350)
    assert af.device_flow(curve, on=True, power=25)[0] == pytest.approx(100)
    assert af.device_flow(curve, on=True)[0] == 300  # no reading: the fixed value
    assert af.device_flow({"source": "sensor", "sensor": "s"}, on=None, sensor=180)[0] == 180


def test_clean_device_refuses_incomplete_entries() -> None:
    with pytest.raises(ValueError):
        af.clean_device({"source": "power", "power": "sensor.p"})
    with pytest.raises(ValueError):
        af.clean_device({"source": "fixed"})
    dev = af.clean_device({"source": "fixed", "flow": 400, "room": "k", "direction": "exhaust"})
    assert dev == {"source": "fixed", "flow": 400.0, "room": "k", "direction": "exhaust"}


def test_a_hood_pulls_the_house_into_underpressure() -> None:
    envelope = af.envelope_k(3.0, 200)
    links = [
        af.Link("kitchen", "outside", envelope, af.N_ENVELOPE),
        af.Link("hall", "outside", envelope, af.N_ENVELOPE),
        af.Link("kitchen", "hall", af.opening_k(af.AREA_DOOR_OPEN), af.N_OPENING),
    ]
    p = af.solve(["kitchen", "hall"], {"kitchen": -400.0}, links)
    # 400 m³/h through 2 × 47 m³/h·Pa^-0.65: about 9 Pa below outside
    assert p["kitchen"] == pytest.approx(-9.2, abs=0.3)
    assert abs(p["kitchen"] - p["hall"]) < 0.2  # an open door evens it out
    closed = [*links[:2], af.Link("kitchen", "hall", af.opening_k(af.AREA_DOOR_GAP), 0.5)]
    p = af.solve(["kitchen", "hall"], {"kitchen": -400.0}, closed)
    assert p["kitchen"] < p["hall"] - 5  # a closed door: the kitchen alone
    flows = af.link_flows(p, closed)
    assert {k: flows[0][k] for k in ("from", "to")} == {"from": "outside", "to": "kitchen"}


def test_barometers_are_zeroed_while_calm() -> None:
    z = af.Zeroing()
    baro = {"a": 951.20, "b": 950.90}
    assert not af.zero(z, 0, True, baro, 950.0, {})
    assert af.zero(z, 31 * 60, True, baro, 950.0, {})
    assert af.measured(z, baro, 950.0) == {"a": pytest.approx(0.0), "b": pytest.approx(0.0)}
    # The hood runs: both read 0.08 hPa lower, outside unchanged
    now = {"a": 951.12, "b": 950.82}
    assert af.measured(z, now, 950.0)["a"] == pytest.approx(-8.0)
    assert not af.zero(z, 32 * 60, False, now, 950.0, {})


def test_leakage_is_learned_from_a_measurement() -> None:
    est = af.envelope_k(3.0, 400)
    learned = af.learn_leakage(None, est, -400.0, -5.0)
    assert learned == pytest.approx(400 / 5**0.65)
    assert af.learn_leakage(None, est, -400.0, -1.0) is None  # too small to tell


def test_balance_switches_supply_fans_then_the_unit() -> None:
    plan = af.plan_balance(
        net=-450.0,
        helpers=[("fan.a", 100.0), ("fan.b", 120.0)],
        threshold=50,
        was_active=False,
        unit_base=200.0,
        unit_max=350.0,
    )
    assert plan.active and plan.fans == ("fan.a", "fan.b")
    assert plan.unit_setpoint == 350.0
    assert "80 m³/h still missing" in plan.reason
    # Hysteresis
    assert af.plan_balance(net=-40, helpers=[], threshold=50, was_active=True).active
    assert not af.plan_balance(net=-20, helpers=[], threshold=50, was_active=True).active


def test_no_negative_zero_and_pressure_dead_band():
    plan = af.plan_balance(net=0.0, helpers=[], threshold=50, was_active=False)
    assert "-0" not in plan.reason
    assert af.pressure_goal(-10, holding=False) == -10
    assert af.pressure_goal(-10, holding=True) == -11  # 10 % of the target
    assert af.pressure_goal(-2, holding=True) == -2.5  # at least 0.5 Pa
    assert af.pressure_goal(3, holding=True) == 3.5
