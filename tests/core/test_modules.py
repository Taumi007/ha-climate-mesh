"""Modules: saved choice or derived from the configuration."""

from __future__ import annotations

from custom_components.climate_mesh.core import modules


def test_derive_from_configuration() -> None:
    options = {
        "energy": {"pv_power": "sensor.pv"},
        "district_heating": {"district_heating_power": None},
    }
    rooms = [
        {"radiator": {"nominal_power": 800}},
        {"heat_pump": {"climate": "climate.split"}, "electric_heater": {}},
        {"air": {"ventilation": ["fan.bath"]}, "sensors": {"radon": "sensor.radon"}},
    ]
    assert modules.derive(options, rooms) == ["pv", "split_ac", "radiators", "fans", "radon"]


def test_saved_choice_wins_and_keeps_order() -> None:
    options = {"modules": {"enabled": ["radiators", "district_heating"]}}
    assert modules.effective(options, []) == ["district_heating", "radiators"]


def test_empty_choice_derives() -> None:
    options = {
        "modules": {"enabled": []},
        "district_heating": {"district_heating_power": "sensor.dh"},
    }
    assert modules.effective(options, []) == ["district_heating"]
