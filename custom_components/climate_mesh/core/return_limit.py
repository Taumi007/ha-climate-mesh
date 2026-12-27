"""How often the substation's return limit held the flow back.

A district heating controller closes its valve when the primary return
gets warmer than the utility allows (the return limit). Often active means
the house gives too little heat back: valves too far open, a pump too
fast, radiators off balance. ``record`` counts the heating time and the
time the limit was active over a sliding day; ``share`` is that share.

Pure functions; the state is a dict kept in the learning store.
"""

from __future__ import annotations

from typing import Any

WINDOW = 24 * 3600.0
MAX_STEP = 900.0  # longer gaps (restart) are not counted


def new_state() -> dict[str, Any]:
    return {"t": None, "slots": []}


def record(state: dict[str, Any], now: float, *, heating: bool, active: bool | None) -> None:
    """Count the time since the last call (heating time, limited time)."""
    last = state.get("t")
    state["t"] = now
    if last is None or now <= last or active is None:
        return
    dt = min(now - last, MAX_STEP)
    slots = state.setdefault("slots", [])
    hour = int(now // 3600)
    if not slots or slots[-1][0] != hour:
        slots.append([hour, 0.0, 0.0])
    if heating or active:
        slots[-1][1] += dt
    if active:
        slots[-1][2] += dt
    oldest = int((now - WINDOW) // 3600)
    while slots and slots[0][0] <= oldest:
        slots.pop(0)


def share(state: dict[str, Any], *, min_hours: float = 2.0) -> float | None:
    """Share (%) of the heating time with the limit active, the last day."""
    slots = state.get("slots") or []
    heating = sum(s[1] for s in slots)
    if heating < min_hours * 3600.0:
        return None
    return round(sum(s[2] for s in slots) / heating * 100.0, 1)
