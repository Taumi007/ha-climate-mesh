"""Weekly plans: switch points that pick a preset for a group of rooms.

A plan is a list of switch points. Each point has a time of day, the weekdays
it applies to (0 = Monday) and a preset. From one point to the next the rooms
of the plan keep that preset; a preset chosen by hand in between holds until
the next point.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

DAYS = 7
MINUTES_PER_DAY = 24 * 60


@dataclass(slots=True, frozen=True)
class SwitchPoint:
    minute: int  # minutes after midnight
    days: frozenset[int]
    preset: str


@dataclass(slots=True, frozen=True)
class Switch:
    """One occurrence of a switch point."""

    at: datetime
    preset: str

    @property
    def key(self) -> str:
        return self.at.strftime("%Y-%m-%dT%H:%M")


def parse_minute(value: str) -> int:
    """'06:30' or '06:30:00' -> 390; raises ValueError for anything else."""
    parts = str(value).split(":")
    if len(parts) not in (2, 3):
        raise ValueError(f"not a time: {value}")
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour < 24 and 0 <= minute < 60):
        raise ValueError(f"not a time: {value}")
    return hour * 60 + minute


def format_minute(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def points_from(raw: Iterable[Mapping[str, Any]]) -> list[SwitchPoint]:
    """Switch points from stored data, sorted by time; invalid ones dropped."""
    points = []
    for item in raw:
        try:
            minute = parse_minute(item["time"])
            days = frozenset(int(d) for d in item.get("days", range(DAYS)) if 0 <= int(d) < DAYS)
            preset = str(item["preset"])
        except (KeyError, TypeError, ValueError):
            continue
        if days and preset:
            points.append(SwitchPoint(minute, days, preset))
    return sorted(points, key=lambda p: p.minute)


def _occurrences(points: list[SwitchPoint], day: datetime) -> list[Switch]:
    """Switches on the calendar day of ``day`` (a local, aware datetime)."""
    midnight = day.replace(hour=0, minute=0, second=0, microsecond=0)
    weekday = midnight.weekday()
    return [
        Switch(midnight + timedelta(minutes=p.minute), p.preset)
        for p in points
        if weekday in p.days
    ]


def last_switch(points: list[SwitchPoint], now: datetime) -> Switch | None:
    """The most recent switch at or before ``now`` within the past week."""
    for back in range(DAYS + 1):
        day = now - timedelta(days=back)
        past = [s for s in _occurrences(points, day) if s.at <= now]
        if past:
            return past[-1]
    return None


def next_switch(points: list[SwitchPoint], now: datetime) -> Switch | None:
    """The next switch after ``now`` within the coming week."""
    for ahead in range(DAYS + 1):
        day = now + timedelta(days=ahead)
        future = [s for s in _occurrences(points, day) if s.at > now]
        if future:
            return future[0]
    return None
