"""Central heat pump, buffer tank and solar thermal (phase 13)."""

import pytest

from custom_components.climate_mesh.core import buffer_tank as buf
from custom_components.climate_mesh.core import central_heat_pump as chp
from custom_components.climate_mesh.core import solar_thermal as sol


def test_cop_from_flow_and_source() -> None:
    # 35 °C flow from 0 °C air: Carnot 8.8, × 0.42, × 0.9 in the frost band ≈ 3.3
    out = chp.step(chp.new_state(), chp.AIR, chp.Reading(flow=35.0, outdoor=0.0))
    assert out["cop"] == pytest.approx(0.42 * 308.15 / 35 * 0.9, rel=0.01)
    hot = chp.step(chp.new_state(), chp.AIR, chp.Reading(flow=55.0, outdoor=10.0))
    assert hot["cop"] < out["cop"] + 0.5
    brine = chp.step(chp.new_state(), chp.BRINE, chp.Reading(flow=35.0, outdoor=-10.0))
    assert brine["source"] == chp.BRINE_DEFAULT and brine["cop"] > 4.5
    assert chp.heat_price(0.30, 3.0) == pytest.approx(0.10)


def test_measured_cop_teaches_the_quality() -> None:
    state = chp.new_state()
    r = chp.Reading(flow=35.0, outdoor=10.0, electric=1000.0, thermal=4000.0)
    for _ in range(400):
        out = chp.step(state, chp.AIR, r)
    assert out["cop"] == 4.0
    # Learned η reproduces the measured COP in the model.
    assert out["cop_model"] == pytest.approx(4.0, rel=0.05)
    assert out["eta_learned"]


def test_lock_and_hot_water_explain_themselves() -> None:
    locked = chp.step(chp.new_state(), chp.AIR, chp.Reading(flow=35, outdoor=0, locked=True))
    assert locked["status"] == "locked" and "lock" in locked["reason"]
    dhw = chp.step(chp.new_state(), chp.AIR, chp.Reading(flow=50, outdoor=0, hot_water=True))
    assert dhw["status"] == "hot_water"


def test_buffer_charge_from_layers() -> None:
    out = buf.charge([60.0, 45.0, 30.0], volume_l=500, t_min=30.0, t_max=60.0)
    assert out["charge"] == pytest.approx(0.5)
    assert out["energy_kwh"] == pytest.approx(500 * 4.186 / 3600 * 15, rel=0.01)
    assert buf.charge([], 500, 30, 60) is None


def test_pv_surplus_into_the_buffer_with_a_hold() -> None:
    state: dict = {}
    plan = buf.plan_pv_charge(state, now=0, export=2000, threshold=500, charge_share=0.4)
    assert plan.boost
    # A cloud a minute later: held.
    plan = buf.plan_pv_charge(state, now=60, export=0, threshold=500, charge_share=0.4)
    assert plan.boost
    plan = buf.plan_pv_charge(state, now=1000, export=0, threshold=500, charge_share=0.4)
    assert not plan.boost
    plan = buf.plan_pv_charge(state, now=3000, export=3000, threshold=500, charge_share=0.97)
    assert not plan.boost and plan.reason == "buffer full"


def test_solar_yield_and_priority() -> None:
    measured = sol.power(
        pump_on=True,
        collector=60,
        tank=40,
        outdoor=5,
        radiation=None,
        area=None,
        flow_lmin=5,
        return_temp=40,
    )
    assert measured == pytest.approx(5 * 4186 / 60 * 20)
    modelled = sol.power(pump_on=True, collector=50, tank=40, outdoor=10, radiation=800, area=6)
    assert modelled == pytest.approx(6 * (0.78 * 800 - 3.5 * 40 - 0.015 * 1600))
    assert sol.power(pump_on=False, collector=50, tank=40, outdoor=10, radiation=800, area=6) == 0
    state: dict = {}
    sol.integrate(state, 0, 1000, "d")
    assert sol.integrate(state, 600, 1000, "d") == pytest.approx(1000 * 600 / 3.6e6, abs=0.01)
    first, _ = sol.priority(collector=60, tank=40, needed=45, watts=1000)
    assert first
    first, why = sol.priority(collector=30, tank=35, needed=45, watts=0)
    assert not first and why
