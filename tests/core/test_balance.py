"""Heat balance of the house (core/balance.py)."""

from __future__ import annotations

import pytest

from custom_components.climate_mesh.core import balance as bal


def test_meter_splits_heaters_and_loss() -> None:
    rooms = [
        bal.RoomHeat("a", radiator=800, heat_pump=1200, heat_pump_electric=400, loss=1500),
        bal.RoomHeat("b", radiator=600, heater=500, loss=1200),
        bal.RoomHeat("c", loss=None),
    ]
    out = bal.balance(rooms, meter=1600)
    assert out["district"] == {
        "power": 1600,
        "source": "meter",
        "radiators": 1400,
        "pipes": None,
        "unexplained": 200,
    }
    assert out["heat_pump"]["heat"] == 1200 and out["heat_pump"]["cop"] == 3.0
    assert out["heater"]["power"] == 500
    assert out["supply"] == 3300
    assert out["loss"] == 2700
    assert out["balance"] == 600
    assert out["missing"] == ["c"]
    assert "more" in out["reason"]


def test_without_meter_and_with_cooling() -> None:
    rooms = [
        bal.RoomHeat("a", radiator=1000, loss=1000),
        bal.RoomHeat("b", heat_pump=-800, heat_pump_electric=300, loss=500),
    ]
    out = bal.balance(rooms, meter=None)
    assert out["district"]["source"] == "radiators"
    assert out["heat_pump"]["cooling"] == -800
    assert out["balance"] == 1000 - 800 - 1500
    assert "less" in out["reason"]


def test_nothing_known() -> None:
    out = bal.balance([bal.RoomHeat("a")], meter=None)
    assert out["balance"] is None
    assert out["reason"] == "No heat loss calculated yet"


def test_a_switching_thermostat_is_averaged_over_the_hour() -> None:
    history: list = []
    out = None
    # A radiator switching 2000 W on and off every ten minutes, loss 1000 W.
    for minute in range(0, 121):
        power = 2000.0 if (minute // 10) % 2 == 0 else 0.0
        rooms = [bal.RoomHeat("a", radiator=power, loss=1000.0)]
        out = bal.balance(rooms, meter=None, history=history, now=minute * 60.0)
    assert out is not None
    assert out["averaged_min"] == 60
    assert out["supply"] == pytest.approx(1000, abs=40)
    assert out["balance"] == pytest.approx(0, abs=40)
    assert out["now"]["supply"] in (0, 2000)
    # Only the last hour is kept (plus the reading before it).
    assert len(history) <= 62


def test_a_value_unknown_for_a_while_is_averaged_over_the_known_time() -> None:
    history: list = []
    bal.balance([bal.RoomHeat("a", heater=None, loss=500.0)], meter=None, history=history, now=0.0)
    out = bal.balance(
        [bal.RoomHeat("a", heater=800.0, loss=500.0)], meter=None, history=history, now=600.0
    )
    assert out["heater"]["power"] == 800


def test_ventilation_unit_heats_and_cools() -> None:
    rooms = [
        bal.RoomHeat("a", radiator=1000, ventilation=300, loss=1000),
        bal.RoomHeat("b", ventilation=-200, loss=500),
    ]
    out = bal.balance(rooms, meter=None)
    assert out["ventilation"] == {"heat": 300, "cooling": -200, "power": 100}
    assert out["supply"] == 1300
    assert out["balance"] == 1300 - 200 - 1500
