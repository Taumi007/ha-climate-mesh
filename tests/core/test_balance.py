"""Heat balance of the house (core/balance.py)."""

from __future__ import annotations

from custom_components.climate_mesh.core import balance as bal


def test_meter_splits_heaters_and_loss() -> None:
    rooms = [
        bal.RoomHeat("a", radiator=800, heat_pump=1200, heat_pump_electric=400, loss=1500),
        bal.RoomHeat("b", radiator=600, heater=500, loss=1200),
        bal.RoomHeat("c", loss=None),
    ]
    out = bal.balance(rooms, meter=1600)
    assert out["district"] == {"power": 1600, "source": "meter", "radiators": 1400}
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
