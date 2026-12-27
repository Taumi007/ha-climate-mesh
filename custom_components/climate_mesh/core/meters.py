"""Energy counters of the substation per day (heating and warm water).

A district heating substation often counts its heat on two registers: one
while it heats the rooms, one while it charges the warm water (the Danfoss
ECL switches the meter's tariff). ``count`` books what each counter rose
since its last reading on the local day; a counter that falls (replaced,
reset) starts again from its new value. ``totals`` sums a period.

Pure functions; the state is a dict kept in the learning store.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

KEEP_DAYS = 400
# A rise larger than this in one reading (kWh) is a meter swap, not heat.
MAX_STEP = 200.0


def new_state() -> dict[str, Any]:
    return {"last": {}, "days": {}}


def count(state: dict[str, Any], day: str, readings: Mapping[str, float | None]) -> bool:
    """Book the counters' rise on ``day``; True when anything changed."""
    last = state.setdefault("last", {})
    days = state.setdefault("days", {})
    changed = False
    for name, value in readings.items():
        if value is None:
            continue
        before = last.get(name)
        last[name] = value
        if before is None or value == before:
            changed |= before is None
            continue
        changed = True
        rise = value - before
        if rise <= 0 or rise > MAX_STEP:
            continue
        book = days.setdefault(day, {})
        book[name] = round(book.get(name, 0.0) + rise, 3)
    if len(days) > KEEP_DAYS:
        for old in sorted(days)[: len(days) - KEEP_DAYS]:
            del days[old]
    return changed


def totals(state: Mapping[str, Any], start: date, end: date) -> dict[str, float]:
    """kWh per counter from ``start`` up to and including ``end``."""
    out: dict[str, float] = {}
    for day, book in (state.get("days") or {}).items():
        if start <= date.fromisoformat(day) <= end:
            for name, kwh in book.items():
                out[name] = out.get(name, 0.0) + kwh
    return {k: round(v, 1) for k, v in out.items()}


def hot_water_share(t: Mapping[str, float]) -> float | None:
    """Warm water's share (%) of the counted heat."""
    hw, heat = t.get("hot_water"), t.get("heating")
    if hw is None or heat is None or hw + heat <= 0:
        return None
    return round(hw / (hw + heat) * 100.0, 1)
