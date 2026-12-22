"""Is anyone home? From the people's phones (Home Assistant companion app).

* Someone home: the house is occupied.
* Everyone gone for ``leave_after`` minutes: the house is away, every room is
  held at its *away* preset.
* While away, someone within ``return_km`` of home who comes closer (by at
  least ``APPROACH_KM`` since the last reading) ends it early: the rooms heat
  up while they are on their way. The return lasts until they are home, or
  ``RETURN_HOLD`` hours if they turn around and stay out.
* Nobody with a known state: not away (no data is no reason to cool the house).

Pure functions: the caller keeps ``state`` (a dict) between calls.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

DEFAULT_LEAVE_AFTER = 15.0  # min everyone must be gone
DEFAULT_RETURN_KM = 10.0  # km from home where a return starts
APPROACH_KM = 0.3  # km closer than the last reading
RETURN_HOLD = 1.0  # h a return lasts without arriving
EARTH_KM = 6371.0


@dataclass(frozen=True)
class Person:
    name: str
    home: bool | None  # None: unknown
    distance: float | None = None  # km from home, when the phone gives a position


@dataclass(frozen=True)
class Presence:
    away: bool
    reason: str
    home: tuple[str, ...] = ()
    returning: str | None = None


def new_state() -> dict:
    return {"gone_since": None, "away": False, "last": {}, "returning": None, "since": None}


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance (haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_KM * math.asin(min(1.0, math.sqrt(a)))


def step(
    state: dict,
    now: float,
    people: list[Person],
    *,
    leave_after: float = DEFAULT_LEAVE_AFTER,
    return_km: float = DEFAULT_RETURN_KM,
) -> Presence:
    """Feed the people's current state; ``now`` in seconds."""
    known = [p for p in people if p.home is not None]
    home = tuple(p.name for p in known if p.home)
    last: dict = state.setdefault("last", {})
    if not known:
        _reset(state)
        return Presence(False, "nobody's whereabouts known")
    if home:
        _reset(state)
        for p in people:
            last.pop(p.name, None)
        return Presence(False, f"{', '.join(home)} at home", home)
    if state.get("gone_since") is None:
        state["gone_since"] = now
    gone_min = (now - state["gone_since"]) / 60.0
    if not state.get("away"):
        if gone_min < leave_after:
            return Presence(False, f"everyone gone for {gone_min:.0f} of {leave_after:.0f} min")
        state["away"] = True
        state["since"] = now
    # Away: is someone on the way back?
    returning = state.get("returning")
    if returning and now - returning["at"] > RETURN_HOLD * 3600.0:
        returning = state["returning"] = None
    for p in people:
        if p.distance is None:
            continue
        before = last.get(p.name)
        last[p.name] = p.distance
        if (
            return_km > 0
            and p.distance <= return_km
            and before is not None
            and before - p.distance >= APPROACH_KM
        ):
            returning = state["returning"] = {"name": p.name, "at": now, "km": p.distance}
    if returning:
        return Presence(
            False,
            f"{returning['name']} on the way home ({returning['km']:.1f} km)",
            returning=returning["name"],
        )
    return Presence(True, f"everyone away for {gone_min:.0f} min")


def _reset(state: dict) -> None:
    state["gone_since"] = None
    state["away"] = False
    state["returning"] = None
    state["since"] = None
