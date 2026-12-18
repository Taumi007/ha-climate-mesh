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
or a room temperature that comes from the head itself are skipped.

Where the head has its own temperature-offset setting (a number entity, e.g.
the Tado offset), a large and settled offset is moved into the head instead
(``plan_transfer``): the head then reads the room temperature itself, its own
display and app agree with the room, and learning starts over from about
zero. Executed for rooms in active mode only. Pure Python.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

TAU_H = 12.0  # time constant of the gliding mean
MIN_HOURS = 6.0  # of readings before the offset is used
MAX_STEP_S = 600  # a gap longer than this counts as this long
MAX_DIFF = 5.0  # K: a larger difference is a disturbance (sun on the head, a draught)
DEADBAND = 0.2  # K: smaller offsets are not applied
APPLY_LIMIT = 3.0  # K: never shift the setpoint by more than this
OPEN_VALVE = 0.1  # valve fraction from which the radiator counts as heating

# Moving the offset into the head's own setting
TRANSFER_MIN = 0.5  # K: smaller offsets stay a setpoint correction
TRANSFER_HOURS = 12.0  # hours of readings while heating before a transfer
TRANSFER_EVERY_S = 86400  # at most one transfer a day
SETTLE_S = 1800  # readings right after a change of the head's offset are skipped
NO_EFFECT = 0.7  # this share of the last transfer still there: the setting has no effect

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


# --- Moving the offset into the head ------------------------------------------


@dataclass(slots=True, frozen=True)
class OffsetTransfer:
    """``value``: new setting of the head's offset entity, None = leave it."""

    value: float | None
    reason: str
    blocked: bool = False  # the setting showed no effect: stop for good
    checked: bool = False  # the last transfer showed its effect: forget its amount


def new_transfer(value: float | None) -> dict[str, Any]:
    """What is known about the head's offset setting."""
    return {"value": value, "at": None, "amount": None, "blocked": False}


def _round(value: float, step: float) -> float:
    step = step if step and step > 0 else 0.1
    return round(round(value / step) * step, 3)


def plan_transfer(
    state: dict[str, Any] | None,
    record: dict[str, Any] | None,
    current: float | None,
    now: float,
    *,
    min_value: float = -10.0,
    max_value: float = 10.0,
    step: float = 0.1,
) -> OffsetTransfer:
    """Whether to move the learned offset into the head's own offset setting.

    ``current`` is the setting now (the head adds it to its reading), so the
    new setting is ``current − offset``. Only the offset while heating counts,
    and only once it rests on ``TRANSFER_HOURS`` of readings.
    """
    if current is None:
        return OffsetTransfer(None, "offset setting of the thermostat unavailable")
    if record and record.get("blocked"):
        return OffsetTransfer(
            None, "the last change of the thermostat's offset had no effect; not repeated"
        )
    hours = state["heating_hours"] if state else 0.0
    learned = state["heating_offset"] if state else None
    if learned is None or hours < TRANSFER_HOURS:
        return OffsetTransfer(
            None, f"learning the offset while heating ({hours:.1f} of {TRANSFER_HOURS:.0f} h)"
        )
    amount_before = record.get("amount") if record else None
    if (
        amount_before
        and learned * amount_before < 0  # still off the same way as before the change
        and abs(learned) >= NO_EFFECT * abs(amount_before)
    ):
        # The head regulates on a reading this entity may not show: put the
        # setting back rather than correct twice.
        back = _round(min(max(current - amount_before, min_value), max_value), step)
        return OffsetTransfer(
            back,
            f"thermostat still reads {learned:+.1f} K after its offset was changed by "
            f"{amount_before:+.1f} K: the setting shows no effect, put back to {back:+.1f} K "
            "and not changed again",
            blocked=True,
        )
    checked = bool(amount_before)
    if abs(learned) < TRANSFER_MIN:
        return OffsetTransfer(
            None,
            f"thermostat reads {learned:+.1f} K against the room, within ±{TRANSFER_MIN} K",
            checked=checked,
        )
    at = record.get("at") if record else None
    if at is not None and now - at < TRANSFER_EVERY_S:
        return OffsetTransfer(None, "offset changed less than a day ago", checked=checked)
    shift = min(max(learned, -APPLY_LIMIT), APPLY_LIMIT)
    target = _round(min(max(current - shift, min_value), max_value), step)
    if abs(target - current) < step / 2:
        return OffsetTransfer(
            None, f"offset setting at its limit ({current:+.1f} K)", checked=checked
        )
    return OffsetTransfer(
        target,
        f"thermostat reads {learned:+.1f} K against the room: "
        f"its offset {current:+.1f} → {target:+.1f} K",
    )
