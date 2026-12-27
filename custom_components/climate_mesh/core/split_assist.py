"""Flow after the split's help: lower the curve while the splits heat.

While a split (or a heater) heats, the radiators need less: the hydraulic
check (``core/hydraulics.py``) takes that heat off each room's need and
spreads a split's surplus over the open connections, so its required flow
is what the circuit needs with the help. The controller's curve knows
nothing about the split and keeps the flow where it was: the thermostats
throttle and the return stays warm.

This module moves the controller's comfort setpoint down by an extra
``offset`` (K, ≤ 0) on top of whatever the comfort shift
(``heating_curve.plan_shift``) does, and back up when the help is gone.
One K of comfort setpoint moves the flow by about ``1 + slope`` K.

Both ways are slow on purpose:

* down one step at a time, only after the help has lasted ``lower_hold``
  and while the flow is more than a step above the required flow plus a
  margin; at most one step every ``LOWER_EVERY``,
* back up one step at a time once the help has been missing for
  ``raise_hold`` (a defrost lasts minutes: the hub bridges it with the
  heat before it, so it does not count as missing), or right away when a
  room is ``cold`` K below its setpoint or the flow has fallen below the
  required flow; at most one step every ``RAISE_EVERY``.

A room whose setpoint was just raised (a schedule's morning, a hand
change) is short of heat on purpose: for ``HEATUP_GRACE`` after the raise it
is ``warming``, which stops further lowering but does not pull the curve up.
Only if it is still ``cold`` after that does it count.

The offset never goes past ``limit`` K of flow. Nothing moves while the
pump is off or the controller is in a setback period. Without the automatic
option the offset goes back to zero and the plan is only shown.

Pure functions; the hub writes the setpoint.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

MIN_HELP = 300.0  # W of split heat in the house that count as help
MARGIN = 2.5  # K the flow stays above the required flow
LOWER_EVERY = 30 * 60.0  # s between two steps down
RAISE_EVERY = 10 * 60.0  # s between two steps up
DEFAULT_LIMIT = 5.0  # K of flow the offset may take off
DEFAULT_LOWER_HOLD = 45.0  # min the help must last before the first step down
DEFAULT_RAISE_HOLD = 20.0  # min the help must be missing before a step up
DEFAULT_COLD = 0.5  # K below its setpoint at which a room pulls the curve up
DEFAULT_SLOPE = 1.0  # when the controller's slope is unknown
HEATUP_GRACE = 90 * 60.0  # s a room may take to reach a raised setpoint


def new_state() -> dict[str, Any]:
    return {"offset": 0.0, "help_since": None, "gone_since": None, "at": None}


@dataclass(slots=True, frozen=True)
class AssistAdvice:
    offset: float  # K of comfort setpoint to apply now (≤ 0)
    direction: int  # -1 a step down, +1 a step up, 0 held
    reason: str
    flow_offset: float  # about how many K of flow that is
    excess: float | None  # K the flow is above the required flow plus margin
    help: float  # W of split heat counted
    cold_room: str | None = None


def plan(
    state: dict[str, Any],
    *,
    now: float,
    auto: bool,
    help_w: float,
    flow: float | None,
    required: float | None,
    slope: float | None,
    cold: list[tuple[float, str]],
    warming: list[str] | None = None,
    pump_on: bool | None = True,
    setback: bool = False,
    limit: float = DEFAULT_LIMIT,
    lower_hold: float = DEFAULT_LOWER_HOLD,
    raise_hold: float = DEFAULT_RAISE_HOLD,
    step: float = 0.5,
) -> AssistAdvice:
    """The offset to apply now and why (see the module docstring).

    ``cold`` lists (K below setpoint, room) for the rooms at least ``cold``
    K short; ``lower_hold`` and ``raise_hold`` are minutes.
    """
    factor = 1.0 + (slope if slope and slope > 0 else DEFAULT_SLOPE)
    max_steps = max(math.floor(limit / factor / step + 1e-9), 1)
    floor = -max_steps * step
    offset = float(state.get("offset") or 0.0)
    helping = help_w >= MIN_HELP
    if helping:
        state["gone_since"] = None
        if state.get("help_since") is None:
            state["help_since"] = now
    else:
        state["help_since"] = None
        if state.get("gone_since") is None:
            state["gone_since"] = now
    excess = flow - (required + MARGIN) if flow is not None and required is not None else None

    def out(direction: int, reason: str, room: str | None = None) -> AssistAdvice:
        return AssistAdvice(
            round(state["offset"], 2),
            direction,
            reason,
            round(state["offset"] * factor, 1),
            None if excess is None else round(excess, 1),
            round(help_w),
            room,
        )

    def move(direction: int, reason: str, room: str | None = None) -> AssistAdvice:
        state["offset"] = min(max(offset + direction * step, floor), 0.0)
        state["at"] = now
        return out(direction, reason, room)

    if not auto:
        state["offset"] = 0.0
        if excess is not None and helping and excess >= step * factor:
            return out(
                0,
                f"the splits give {help_w:.0f} W; the flow could go about {excess:.0f} K lower "
                "(automatic off)",
            )
        return out(0, "automatic off")
    if pump_on is False:
        return out(0, "heating circuit pump off")
    if setback:
        return out(0, "setback period of the controller: hold")
    since_step = now - state["at"] if state.get("at") is not None else math.inf

    # Up: a cold room, a flow below the need, or help missing for a while.
    if offset < 0:
        if cold:
            gap, room = max(cold)
            if since_step >= RAISE_EVERY:
                return move(+1, f"{room} {gap:.1f} K below its setpoint: one step back up", room)
            return out(0, f"{room} {gap:.1f} K below its setpoint: next step up soon", room)
        if excess is not None and excess < -MARGIN:
            if since_step >= RAISE_EVERY:
                return move(+1, f"flow {-excess - MARGIN:.1f} K below the need: one step back up")
            return out(0, "flow below the need: next step up soon")
        gone = now - state["gone_since"] if state.get("gone_since") is not None else 0.0
        if not helping:
            if gone >= raise_hold * 60 and since_step >= RAISE_EVERY:
                return move(+1, f"no split help for {gone / 60:.0f} min: one step back up")
            left = max(raise_hold * 60 - gone, 0.0) / 60
            return out(0, f"split help missing; back up in {left:.0f} min if it stays away")

    # Down: help that lasts and a flow clearly above the need.
    if not helping:
        return out(0, f"no split help ({help_w:.0f} W)")
    if excess is None:
        return out(0, "flow or required flow unknown")
    if cold:
        gap, room = max(cold)
        return out(0, f"{room} {gap:.1f} K below its setpoint: no lower", room)
    if warming:
        return out(0, f"{', '.join(warming)} heating up to a raised setpoint: no lower")
    if excess < step * factor:
        return out(0, f"the flow fits the need with the help ({excess:+.1f} K over margin)")
    if offset <= floor + 1e-9:
        return out(0, f"at the limit ({floor * factor:.0f} K of flow)")
    held = now - state["help_since"]
    if held < lower_hold * 60:
        left = (lower_hold * 60 - held) / 60
        return out(0, f"split help {help_w:.0f} W; one step down in {left:.0f} min if it lasts")
    if since_step < LOWER_EVERY:
        left = (LOWER_EVERY - since_step) / 60
        return out(0, f"next step down in {left:.0f} min")
    return move(
        -1,
        f"the splits give {help_w:.0f} W and the flow is {excess:.0f} K above the need: "
        "one step down",
    )
