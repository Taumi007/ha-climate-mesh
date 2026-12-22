"""Preheat: start the next warmer schedule block early enough.

When the schedule will switch to a warmer preset at ``at``, the room should
already be warm then. The lead time is

    lead = (target − T_room) / rate(outdoor at ``at``) + margin

with ``rate`` the warm-up speed (K/h) learned from earlier warm-ups of the
same room, kept per 5-K outdoor band (a cold day warms slower). Until a
band has been seen the nearest learned band is used, else ``DEFAULT_RATE``.
The lead is capped at the room's maximum (default 3 h).

Learning: after any switch to a warmer target (by the schedule or by a
preheat) the warm-up is watched; reaching the target − 0.2 K gives one
sample ``rise / hours``. An open window, a target change or more than
``MAX_WATCH`` ends it without a sample.

The state is a plain dict (stored with the learning data). Pure Python.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

BAND = 5  # K of outdoor temperature per band
DEFAULT_RATE = 1.0  # K/h before anything was learned
MIN_RATE, MAX_RATE = 0.2, 6.0  # K/h accepted as a sample
SAMPLES = 10  # moving average over about this many warm-ups
MARGIN = 0.25  # h added to every lead
DEFAULT_MAX_LEAD = 3.0  # h
MIN_RISE = 0.5  # K: smaller warm-ups say nothing
MIN_HOURS = 0.25
MAX_WATCH = 8 * 3600.0  # s
REACHED = 0.2  # K below the target counts as reached
WARMER = 0.3  # K: the next block must be at least this much warmer


def new_state() -> dict:
    return {"rates": {}, "samples": {}, "watch": None}


def _band(outdoor: float) -> str:
    return str(int(math.floor(outdoor / BAND) * BAND))


def rate(state: dict, outdoor: float | None) -> tuple[float, bool]:
    """Warm-up rate (K/h) for this outdoor temperature, and whether learned."""
    rates = state.get("rates") or {}
    if not rates:
        return DEFAULT_RATE, False
    if outdoor is None:
        values = list(rates.values())
        return sum(values) / len(values), True
    band = _band(outdoor)
    if band in rates:
        return rates[band], True
    nearest = min(rates, key=lambda b: abs(int(b) - int(band)))
    return rates[nearest], True


@dataclass(slots=True, frozen=True)
class Advice:
    start: bool  # switch to the next block now
    lead: float | None  # h
    rate: float | None  # K/h used
    learned: bool
    reason: str


def advise(
    state: dict,
    *,
    now: float,
    at: float | None,
    target: float | None,
    current_target: float,
    temperature: float | None,
    outdoor: float | None,
    max_lead: float = DEFAULT_MAX_LEAD,
    extra_rate: float = 0.0,
) -> Advice:
    """Whether to start the next block now (``at`` and ``now`` in seconds).

    ``extra_rate`` (K/h) is added to the learned rate: the sun expected
    before the switch (``core/sun_control.py``).
    """
    if at is None or target is None:
        return Advice(False, None, None, False, "no upcoming switch")
    if target < current_target + WARMER:
        return Advice(False, None, None, False, "next block is not warmer")
    if temperature is None:
        return Advice(False, None, None, False, "room temperature unknown")
    r, learned = rate(state, outdoor)
    gap = target - temperature
    if gap <= 0:
        return Advice(False, 0.0, r, learned, "already warm enough")
    src = "learned" if learned else "default"
    if extra_rate > 0:
        r = round(r + extra_rate, 2)
        src += f" + {extra_rate:.1f} K/h sun"
    lead = min(gap / r + MARGIN, max_lead)
    left = (at - now) / 3600.0
    if left <= lead:
        return Advice(
            True,
            round(lead, 2),
            r,
            learned,
            f"preheating: {gap:.1f} K at {r:.1f} K/h ({src}) takes {lead * 60:.0f} min",
        )
    return Advice(
        False,
        round(lead, 2),
        r,
        learned,
        f"start {lead * 60:.0f} min ahead ({gap:.1f} K at {r:.1f} K/h, {src})",
    )


def watch(
    state: dict,
    *,
    now: float,
    target: float,
    temperature: float | None,
    outdoor: float | None,
    window_open: bool,
) -> float | None:
    """Follow a warm-up; returns a newly learned sample (K/h) when it ends."""
    w = state.get("watch")
    if temperature is None:
        return None
    if w is None or abs(w["target"] - target) > 0.05:
        # A new target: watch only if it is a real warm-up.
        state["watch"] = (
            {"start": now, "temp": temperature, "target": target, "outdoor": outdoor}
            if target - temperature >= MIN_RISE and not window_open
            else None
        )
        return None
    if window_open or now - w["start"] > MAX_WATCH:
        state["watch"] = None
        return None
    if temperature < target - REACHED:
        return None
    state["watch"] = None
    hours = (now - w["start"]) / 3600.0
    rise = temperature - w["temp"]
    if hours < MIN_HOURS or rise < MIN_RISE:
        return None
    sample = rise / hours
    if not MIN_RATE <= sample <= MAX_RATE:
        return None
    out = w.get("outdoor")
    if out is None:
        return None
    band = _band(out)
    rates, counts = state.setdefault("rates", {}), state.setdefault("samples", {})
    n = min(counts.get(band, 0) + 1, SAMPLES)
    old = rates.get(band, sample)
    rates[band] = round(old + (sample - old) / n, 3)
    counts[band] = counts.get(band, 0) + 1
    return sample
