"""Weekly plans: which switch point applies when."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from custom_components.climate_mesh.core.week import (
    last_switch,
    next_switch,
    parse_minute,
    points_from,
)

VIENNA = ZoneInfo("Europe/Vienna")
POINTS = points_from(
    [
        {"time": "06:00", "days": [0, 1, 2, 3, 4], "preset": "comfort"},
        {"time": "08:00", "days": [5, 6], "preset": "comfort"},
        {"time": "22:00", "days": list(range(7)), "preset": "sleep"},
        {"time": "bogus", "days": [0], "preset": "eco"},
    ]
)


def at(day: int, hour: int, minute: int = 0) -> datetime:
    # 2026-12-14 is a Monday
    return datetime(2026, 12, 14 + day, hour, minute, tzinfo=VIENNA)


def test_invalid_points_are_dropped() -> None:
    assert len(POINTS) == 3


def test_last_switch() -> None:
    assert last_switch(POINTS, at(0, 7)).preset == "comfort"
    assert last_switch(POINTS, at(0, 7)).at == at(0, 6)
    assert last_switch(POINTS, at(0, 5)).preset == "sleep"  # Sunday 22:00
    assert last_switch(POINTS, at(0, 5)).at == at(-1, 22)
    assert last_switch(POINTS, at(5, 7)).at == at(4, 22)  # Saturday: no 06:00
    assert last_switch(POINTS, at(0, 6)).key == "2026-12-14T06:00"


def test_next_switch() -> None:
    assert next_switch(POINTS, at(0, 7)).at == at(0, 22)
    assert next_switch(POINTS, at(4, 23)).at == at(5, 8)


def test_empty_plan() -> None:
    assert last_switch([], at(0, 7)) is None
    assert next_switch([], at(0, 7)) is None


@pytest.mark.parametrize("value", ["24:00", "6", "a:b", "12:60"])
def test_parse_minute_rejects(value: str) -> None:
    with pytest.raises(ValueError):
        parse_minute(value)
