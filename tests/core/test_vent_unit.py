"""Central ventilation unit: supply-air heat, shares, zone plan."""

from __future__ import annotations

import pytest

from custom_components.climate_mesh.core import vent_unit as vu


def test_heat_of_the_supply_air() -> None:
    assert vu.heat(200, 24.0, 21.0) == pytest.approx(204.0)
    assert vu.heat(200, 18.0, 21.0) == pytest.approx(-204.0)  # cools
    assert vu.heat(200, 24.0, 21.0, running=False) == 0.0
    assert vu.heat(None, 24.0, 21.0) is None
    assert vu.heat(200, None, 21.0) is None


def test_electricity_shared_by_airflow() -> None:
    assert vu.shares({"a": 300, "b": 100}, 800) == {"a": 600.0, "b": 200.0}
    assert vu.shares({"a": 0, "b": 0}, 800) == {"a": 400.0, "b": 400.0}
    assert vu.shares({"a": 100}, None) == {}


def _plan(**kw):
    args = {
        "block_preset": None,
        "in_block": False,
        "plan_name": "Plan",
        "idle": vu.IDLE_OFF,
        "current": "fan_only",
        "hvac_modes": ["off", "fan_only", "heat"],
        "preset_modes": ["eco", "comfort"],
    }
    args.update(kw)
    return vu.plan_zone(**args)


def test_zone_follows_the_block_preset() -> None:
    cmd = _plan(in_block=True, block_preset="comfort")
    assert (cmd.state, cmd.preset) == (None, "comfort")
    # Switched on first when off
    cmd = _plan(in_block=True, block_preset="comfort", current="off")
    assert (cmd.state, cmd.preset) == ("fan_only", "comfort")
    # A preset the zone does not have is left out, with a reason
    cmd = _plan(in_block=True, block_preset="boost")
    assert cmd.preset is None and "not offered" in cmd.reason


def test_zone_outside_blocks() -> None:
    assert _plan().state == "off"
    cmd = _plan(idle=vu.IDLE_ECO, current="off")
    assert (cmd.state, cmd.preset) == ("fan_only", "eco")
    cmd = _plan(idle=vu.IDLE_ECO, preset_modes=["comfort"])
    assert cmd.state == "off" and "no eco preset" in cmd.reason
