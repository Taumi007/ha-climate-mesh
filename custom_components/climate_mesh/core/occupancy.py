"""Is someone in the room? From a presence sensor or the CO₂ curve.

A person gives off about 80–100 W of heat (more when active) and ~20 l of
CO₂ per hour. In a closed room that heat looks like a smaller heat loss, so
the learned room model and the heat-loss measurement have to know about it.

* A presence sensor (motion, mmWave) decides when there is one.
* Otherwise CO₂: rising clearly, or well above outdoor air and not falling
  fast, means someone breathes in the room. An empty room's CO₂ falls back
  towards outdoor air (~420 ppm) as the air is exchanged.

The CO₂ slope is smoothed (exponential, about a quarter of an hour) because
the sensors step in 5–10 ppm and report irregularly. Pure Python.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

OUTDOOR_CO2 = 420.0  # ppm
SLOPE_TAU = 900.0  # s: smoothing of the slope
RISING = 25.0  # ppm/h: someone breathes
HIGH_ABOVE = 250.0  # ppm above outdoor air: occupied unless it falls fast
FALLING = -40.0  # ppm/h: airing out, nobody adding
MAX_GAP = 1800.0  # s between readings; longer starts over


@dataclass(slots=True, frozen=True)
class Occupancy:
    occupied: bool | None  # None: unknown (no signal)
    source: str | None  # "presence", "co2"
    slope: float | None = None  # ppm/h, smoothed


def new() -> dict:
    return {"t": None, "co2": None, "slope": None}


def step(state: dict, now: float, co2: float | None, presence: bool | None) -> Occupancy:
    """Feed one reading; the presence sensor wins when there is one."""
    slope = _slope(state, now, co2)
    if presence is not None:
        return Occupancy(presence, "presence", slope)
    if co2 is None or slope is None:
        return Occupancy(None, None, slope)
    occupied = slope >= RISING or (co2 >= OUTDOOR_CO2 + HIGH_ABOVE and slope > FALLING)
    return Occupancy(occupied, "co2", slope)


def _slope(state: dict, now: float, co2: float | None) -> float | None:
    if co2 is None:
        return state["slope"]
    last_t, last = state["t"], state["co2"]
    if last_t is not None and now <= last_t:
        return state["slope"]
    state["t"], state["co2"] = now, co2
    if last_t is None or now - last_t > MAX_GAP:
        state["slope"] = None
        return None
    dt = now - last_t
    raw = (co2 - last) / dt * 3600.0
    prev = state["slope"]
    if prev is None:
        state["slope"] = raw
    else:
        k = 1.0 - math.exp(-dt / SLOPE_TAU)
        state["slope"] = prev + k * (raw - prev)
    return state["slope"]
