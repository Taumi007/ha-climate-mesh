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
# The loss estimate is often off for a room (heat from neighbours, a radiator
# bigger than rated). A lasting integral is moved into a learned scale of the
# feed-forward over this time, so the right basic opening stays learned.
FF_LEARN_S = 6 * 3600.0
FF_SCALE_MIN, FF_SCALE_MAX = 0.1, 1.5


@dataclass(slots=True, frozen=True)
class ValvePlan:
    position: int | None  # % to command; None: send nothing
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
    hold: str | None = None,
    open_fully: str | None = None,
) -> ValvePlan:
    """Valve position for this cycle.

    ``blocked``: a reason to close (window open, cooling, master off …).
    ``hold``: a reason to keep the last position and send nothing (pump off).
    ``open_fully``: a reason to open fully (pump off, set to open).
    ``learn``: only a valve that is really commanded lets the integral grow.
    """
    if blocked is None and (hold is not None or open_fully is not None):
        # Nothing flows: the controller learns nothing, its integral stays.
        hpid.hold(state, now=now, temperature=temperature)
        if open_fully is not None:
            pos, _ = _sparing(state, now, 100)
            return ValvePlan(pos, f"open: {open_fully}")
        last = state.get("sent")
        kept = "" if last is None else f" at {last} %"
        return ValvePlan(None, f"holds the valve{kept}: {hold}")
    if blocked is not None or temperature is None:
        hpid.hold(state, now=now, temperature=temperature)
        pos, _ = _sparing(state, now, 0)
        return ValvePlan(pos, f"closed: {blocked or 'room temperature unknown'}")
    raw = feed_forward(loss, full)
    scale = float(state.get("ff_scale", 1.0))
    ff = hpid.clamp(raw * scale)
    gains = hpid.Gains(kp, ti_h * 3600.0, 0.0)
    last_t = state["pid"].get("t")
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
    dt = 0.0 if last_t is None else now - last_t
    if learn and raw > 0.05 and 0 < dt <= hpid.MAX_GAP:
        # Shift part of the integral into the scale; the sum stays the same.
        i = float(state["pid"].get("i", 0.0))
        moved = i * min(dt / FF_LEARN_S, 1.0)
        new = min(max(scale + moved / raw, FF_SCALE_MIN), FF_SCALE_MAX)
        moved = (new - scale) * raw
        state["ff_scale"] = new
        state["pid"]["i"] = i - moved
    share = hpid.clamp(pid + ff)
    wanted = round(share * 100)
    if wanted < MIN_OPEN:
        wanted = 0
    pos, note = _sparing(state, now, wanted)
    scale = float(state.get("ff_scale", 1.0))
    learned = f", learned ×{scale:.2f}" if abs(scale - 1.0) >= 0.01 else ""
    reason = (
        f"valve {wanted} % (loss {ff:.0%}{learned} + PI {pid:+.0%}), "
        f"{setpoint - temperature:+.1f} K to {setpoint:g} °C{note}"
    )
    return ValvePlan(pos, reason)
