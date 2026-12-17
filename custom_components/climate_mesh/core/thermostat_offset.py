"""Learned offset of a radiator thermostat against the room sensor.

A thermostatic head (Tado and the like) controls on its own sensor, which
sits at the radiator: it usually reads a little high while the radiator is
hot and may be off by a constant amount on top. The room sensor is what
counts, so the setpoint sent to the head is shifted by the offset

    offset = T_thermostat − T_room   (gliding mean, hours)

and the head then holds the room, not itself, at the target. Heads that
already use the room sensor (an external sensor or a configured offset)
learn an offset of about zero and nothing changes.

The mean is kept twice: over all readings and over those while the valve is
open, because that is when the head regulates. Readings with an open window
or a room temperature that comes from the head itself are skipped. Pure
Python.
"""

from __future__ import annotations

import math
from typing import Any

TAU_H = 12.0  # time constant of the gliding mean
MIN_HOURS = 6.0  # of readings before the offset is used
MAX_STEP_S = 600  # a gap longer than this counts as this long
MAX_DIFF = 5.0  # K: a larger difference is a disturbance (sun on the head, a draught)
DEADBAND = 0.2  # K: smaller offsets are not applied
APPLY_LIMIT = 3.0  # K: never shift the setpoint by more than this
OPEN_VALVE = 0.1  # valve fraction from which the radiator counts as heating

LEARNING, LEARNED = "learning", "learned"


def new(now: float) -> dict[str, Any]:
    return {
        "since": now,
        "last": None,
        "offset": None,
        "hours": 0.0,
        "heating_offset": None,
        "heating_hours": 0.0,
    }


def _glide(old: float | None, value: float, hours: float) -> float:
    if old is None:
        return value
    return old + (1.0 - math.exp(-hours / TAU_H)) * (value - old)


def step(
    state: dict[str, Any],
    now: float,
    thermostat: float | None,
    room: float | None,
    valve: float | None,
    skip: bool = False,
) -> bool:
    """One reading; True when it counted."""
    last, state["last"] = state["last"], now
    if last is None or skip or thermostat is None or room is None:
        return False
    hours = min(max(now - last, 0.0), MAX_STEP_S) / 3600.0
    diff = thermostat - room
    if hours <= 0 or abs(diff) > MAX_DIFF:
        return False
    state["offset"] = _glide(state["offset"], diff, hours)
    state["hours"] += hours
    if valve is not None and valve >= OPEN_VALVE:
        state["heating_offset"] = _glide(state["heating_offset"], diff, hours)
        state["heating_hours"] += hours
    return True


def offset(state: dict[str, Any] | None) -> float | None:
    """The offset to use: the one while heating once it is sure, else overall."""
    if not state:
        return None
    if state["heating_hours"] >= MIN_HOURS and state["heating_offset"] is not None:
        return state["heating_offset"]
    if state["hours"] >= MIN_HOURS:
        return state["offset"]
    return None


def correction(state: dict[str, Any] | None) -> float:
    """K to add to the room setpoint before it goes to the head."""
    value = offset(state)
    if value is None or abs(value) < DEADBAND:
        return 0.0
    return min(max(value, -APPLY_LIMIT), APPLY_LIMIT)


def summary(state: dict[str, Any] | None) -> dict[str, Any]:
    state = state or new(0.0)
    used = offset(state)

    def r(v: float | None) -> float | None:
        return None if v is None else round(v, 2)

    return {
        "status": LEARNED if used is not None else LEARNING,
        "offset": r(used),
        "overall": r(state["offset"]),
        "heating": r(state["heating_offset"]),
        "hours": round(state["hours"], 1),
        "heating_hours": round(state["heating_hours"], 1),
        "correction": round(correction(state), 2),
        "since": state["since"] if state["hours"] > 0 else None,
    }
