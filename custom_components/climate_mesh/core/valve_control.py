"""Direct valve position of a radiator: PI plus feed-forward, sparing writes.

For thermostats that take a valve position from outside (Shelly BLU TRV in
manual mode via Zigbee2MQTT, …). The room sensor, not the valve's own reading,
drives a PI controller; the feed-forward is the room's heat loss over what the
radiator gives fully open at the current water temperatures.

Battery valves pay for every write, so a new position is only sent when it
differs enough from the last one (``STEP``) or a smaller change has stood for
``SETTLE_S``; closing (window, cooling, master off) always goes through.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from . import heater_pid as hpid

DEFAULT_KP = 0.5  # valve share per K below the setpoint
DEFAULT_TI_H = 1.0  # integral time, hours (a radiator answers within the hour)
STEP = 5  # % a new position must differ to be sent at once
SETTLE_S = 1800.0  # a smaller change is sent after this long
MIN_OPEN = 3  # % below this the valve is closed: nothing flows anyway


@dataclass(slots=True, frozen=True)
class ValvePlan:
    position: int  # % to command
    reason: str


def new_state() -> dict[str, Any]:
    return hpid.new_state()


def feed_forward(loss: float | None, full: float | None) -> float:
    """Share of the opening that just covers the loss (0 when unknown)."""
    if not loss or not full or full <= 0:
        return 0.0
    return hpid.clamp(loss / full)


def _sparing(state: dict[str, Any], now: float, wanted: int) -> tuple[int, str]:
    """The position to send now and a note when the last one is kept."""
    last = state.get("sent")
    if last is not None and wanted == last:
        state.pop("drift_t", None)
        return last, ""
    if last is not None and wanted != 0 and abs(wanted - last) < STEP:
        # A small change: send it once the valve has been off target a while.
        drift = state.setdefault("drift_t", now)
        if now - drift < SETTLE_S:
            return last, f"; keeps {last} % (change below {STEP} %, battery)"
    state["sent"], state["sent_t"] = wanted, now
    state.pop("drift_t", None)
    return wanted, ""


def plan(
    state: dict[str, Any],
    *,
    now: float,
    temperature: float | None,
    setpoint: float,
    blocked: str | None,
    loss: float | None,
    full: float | None,
    kp: float = DEFAULT_KP,
    ti_h: float = DEFAULT_TI_H,
    learn: bool = True,
) -> ValvePlan:
    """Valve position for this cycle.

    ``blocked``: a reason to close (window open, cooling, master off …).
    ``learn``: only a valve that is really commanded lets the integral grow.
    """
    if blocked is not None or temperature is None:
        hpid.hold(state, now=now, temperature=temperature)
        pos, _ = _sparing(state, now, 0)
        return ValvePlan(pos, f"closed: {blocked or 'room temperature unknown'}")
    ff = feed_forward(loss, full)
    gains = hpid.Gains(kp, ti_h * 3600.0, 0.0)
    pid = hpid.pid_step(
        state,
        now=now,
        temperature=temperature,
        setpoint=setpoint,
        gains=gains,
        learn=learn,
        low=-1.0,
        bias=ff,
    )
    share = hpid.clamp(pid + ff)
    wanted = round(share * 100)
    if wanted < MIN_OPEN:
        wanted = 0
    pos, note = _sparing(state, now, wanted)
    reason = (
        f"valve {wanted} % (loss {ff:.0%} + PI {pid:+.0%}), "
        f"{setpoint - temperature:+.1f} K to {setpoint:g} °C{note}"
    )
    return ValvePlan(pos, reason)
