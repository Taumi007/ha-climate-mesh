"""Heat demand of the coming hours from an hourly forecast."""

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.climate_mesh.core import forecast as fc

NOW = datetime(2026, 12, 17, 12, 20, tzinfo=UTC)


def _entries(n=30, start=-2):
    base = NOW.replace(minute=0)
    return [
        {"datetime": (base + timedelta(hours=start + i)).isoformat(), "temperature": -2.0 + i % 5}
        for i in range(n)
    ]


def test_parse_keeps_the_current_hour_and_the_next_day() -> None:
    hours = fc.parse(_entries(), NOW)
    assert len(hours) == fc.HORIZON
    assert hours[0].time == NOW.replace(minute=0)  # 12:00 is still current at 12:20
    bad = [{"datetime": "nonsense", "temperature": 1}, {"temperature": 3}]
    assert fc.parse(bad + _entries(3, start=0), NOW)[0].outdoor == -2.0


def test_demand_per_room_and_house() -> None:
    hours = [fc.Hour(NOW + timedelta(hours=i), t) for i, t in enumerate([0.0, -5.0, 25.0])]
    rooms = [fc.RoomLoad("a", ua=50.0, setpoint=20.0, gains=100.0), fc.RoomLoad("b", 20.0, 18.0)]
    out = fc.demand(hours, rooms)
    # a: 900, 1150, 0 (warm: never negative) · b: 360, 460, 0
    assert [x["power"] for x in out["hours"]] == [1260, 1610, 0]
    assert out["rooms"] == {"a": pytest.approx(2.05), "b": pytest.approx(0.82)}
    assert out["total_kwh"] == pytest.approx(2.9, abs=0.05)
    assert out["peak_w"] == 1610
    assert (out["min_outdoor"], out["max_outdoor"]) == (-5.0, 25.0)


def test_no_forecast() -> None:
    out = fc.demand([], [fc.RoomLoad("a", 50.0, 20.0)])
    assert out["hours"] == [] and out["peak_w"] is None and out["total_kwh"] == 0
