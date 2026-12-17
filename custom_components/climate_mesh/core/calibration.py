"""Heat-loss measurement of a room (co-heating test).

The room's own heater holds a fixed temperature while its other sources are
off. Once the walls have settled, the heat put in is averaged over several
hours: at a steady temperature it equals what the room loses. Divided by
the mean inside–outside difference it gives the room's loss coefficient in
W/K, which the heat-load calculation is checked against.

The state is a plain dict so it can be stored and survive a restart; every
call of :func:`step` advances it by the time since the last call. Gaps
longer than ``MAX_GAP`` (a restart) are skipped, not counted.

Pure Python: the coordinator feeds it readings and applies the heater
command only for rooms in active mode.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

HEAT_UP, SETTLE, MEASURE, DONE, ABORTED = "heat_up", "settle", "measure", "done", "aborted"
RUNNING = (HEAT_UP, SETTLE, MEASURE)

BAND = 0.15  # K: heater on below target − BAND, off above target + BAND
MAX_GAP = 600.0  # s: longer gaps between samples are not counted
HEAT_UP_LIMIT = 8 * 3600.0  # the heater cannot reach the target
RESETTLE = 3600.0  # s to wait after a window or door was open
MAX_TOTAL = 48 * 3600.0
MIN_VALID = 3 * 3600.0  # what a result needs at least
MIN_DELTA = 5.0  # K inside–outside: below that the result is meaningless


@dataclass(slots=True)
class Inputs:
    inside: float | None
    outdoor: float | None
    heater_power: float | None  # W, measured; None: estimated from the rating
    heater_rated: float | None
    other_heat: float = 0.0  # W from the room's other sources and neighbours
    neighbours: dict[str, float] = field(default_factory=dict)  # room id -> °C
    window_open: bool = False
    door_open: bool = False
    sun_up: bool = False
    occupied: bool = False  # someone in the room: their heat would count as the heater's
    heater_available: bool = True
    # Calculated W/K to each neighbour room (heat-load editor), for the result.
    h_rooms: dict[str, float] = field(default_factory=dict)


@dataclass(slots=True)
class Command:
    heater_on: bool
    reason: str


def new(target: float, now: float, settle_h: float, measure_h: float, night_only: bool) -> dict:
    return {
        "phase": HEAT_UP,
        "target": target,
        "started": now,
        "phase_since": now,
        "settle_h": settle_h,
        "measure_h": measure_h,
        "night_only": night_only,
        "last": None,  # time of the last sample
        "heater_on": True,
        "hold_until": None,  # waiting after a disturbance
        "pause": None,  # why the current sample does not count
        "sums": {
            "seconds": 0.0,
            "energy": 0.0,  # J from the heater
            "other": 0.0,  # J from other sources
            "delta_out": 0.0,  # K·s inside − outside
            "inside": 0.0,  # K·s
            "outdoor": 0.0,
            "neighbours": {},  # room id -> K·s inside − neighbour
            "estimated": 0.0,  # s with the heater power estimated
        },
        "reason": None,  # why it ended
    }


def _heater(state: dict, inside: float) -> bool:
    on = state["heater_on"]
    if inside < state["target"] - BAND:
        on = True
    elif inside > state["target"] + BAND:
        on = False
    state["heater_on"] = on
    return on


def _end(state: dict, phase: str, reason: str, now: float) -> None:
    state["phase"] = phase
    state["reason"] = reason
    state["phase_since"] = now
    state["heater_on"] = False


def step(state: dict, now: float, x: Inputs) -> Command:
    """Advance the measurement to ``now`` and say what the heater should do."""
    if state["phase"] not in RUNNING:
        return Command(False, f"measurement {state['phase']}")
    last, state["last"] = state["last"], now
    dt = 0.0 if last is None or now - last > MAX_GAP or now < last else now - last

    if now - state["started"] > MAX_TOTAL:
        finish(state, now, "time_limit", x.h_rooms)
        return Command(False, "measurement: time limit")
    if x.inside is None:
        state["pause"] = "no_temperature"
        return Command(False, "measurement: room temperature unknown")
    if not x.heater_available:
        _end(state, ABORTED, "heater_unavailable", now)
        return Command(False, "measurement aborted: heater unavailable")

    on = _heater(state, x.inside)
    phase = state["phase"]
    if phase == HEAT_UP:
        state["pause"] = None
        if x.inside >= state["target"] - 0.1:
            state["phase"], state["phase_since"] = SETTLE, now
        elif now - state["phase_since"] > HEAT_UP_LIMIT:
            _end(state, ABORTED, "target_not_reached", now)
            return Command(False, "measurement aborted: target not reached")
        return Command(on, f"measurement: heating up to {state['target']:.1f} °C")

    if x.window_open or x.door_open:
        state["hold_until"] = now + RESETTLE
        state["pause"] = "window" if x.window_open else "door"
        return Command(on, "measurement paused: opening")
    if state["hold_until"] and now < state["hold_until"]:
        state["pause"] = "resettle"
        return Command(on, "measurement: settling after an opening")
    state["hold_until"] = None

    if phase == SETTLE:
        state["pause"] = None
        if now - state["phase_since"] >= state["settle_h"] * 3600:
            state["phase"], state["phase_since"] = MEASURE, now
        return Command(on, "measurement: walls settling")

    # MEASURE
    if x.outdoor is None:
        state["pause"] = "no_outdoor"
        return Command(on, "measurement: outdoor temperature unknown")
    if state["night_only"] and x.sun_up:
        state["pause"] = "sun"
        return Command(on, "measurement: waiting for the night (no sun)")
    if x.occupied:
        state["pause"] = "occupied"
        return Command(on, "measurement paused: someone in the room")
    state["pause"] = None
    if dt:
        s = state["sums"]
        power = x.heater_power
        if power is None:
            power = (x.heater_rated or 0.0) if on else 0.0
            s["estimated"] += dt
        s["seconds"] += dt
        s["energy"] += power * dt
        s["other"] += max(x.other_heat, 0.0) * dt
        s["delta_out"] += (x.inside - x.outdoor) * dt
        s["inside"] += x.inside * dt
        s["outdoor"] += x.outdoor * dt
        for rid, temp in x.neighbours.items():
            s["neighbours"][rid] = s["neighbours"].get(rid, 0.0) + (x.inside - temp) * dt
    if state["sums"]["seconds"] >= state["measure_h"] * 3600:
        finish(state, now, "complete", x.h_rooms)
        return Command(False, "measurement complete")
    return Command(on, "measurement: measuring")


def finish(state: dict, now: float, reason: str, h_rooms: dict[str, float] | None = None) -> None:
    """End now: done with a result if enough was measured, else aborted."""
    result = evaluate(state, h_rooms)
    if result is None:
        _end(state, ABORTED, "too_short" if reason == "complete" else reason, now)
        return
    _end(state, DONE, reason, now)
    state["result"] = result


def evaluate(
    state: dict,
    h_rooms: dict[str, float] | None = None,
    min_seconds: float = MIN_VALID,
) -> dict[str, Any] | None:
    """Averages and the measured coefficient; None without enough data.

    ``h_rooms``: calculated W/K to each neighbour room. Their share of the
    heat is taken off before dividing by the outdoor difference.
    """
    s = state["sums"]
    sec = s["seconds"]
    if sec < min_seconds:
        return None
    delta = s["delta_out"] / sec
    if delta < MIN_DELTA:
        return None
    heater = s["energy"] / sec
    other = s["other"] / sec
    total = heater + other
    neighbours = {rid: v / sec for rid, v in s["neighbours"].items()}
    to_rooms = sum((h_rooms or {}).get(rid, 0.0) * d for rid, d in neighbours.items())
    return {
        "hours": round(sec / 3600, 1),
        "heater": round(heater),
        "other": round(other),
        "power": round(total),
        "inside": round(s["inside"] / sec, 1),
        "outdoor": round(s["outdoor"] / sec, 1),
        "delta": round(delta, 1),
        "neighbours": {rid: round(d, 1) for rid, d in neighbours.items()},
        # Everything the room loses per K inside − outside (incl. neighbours)
        "ua_raw": round(total / delta, 1),
        # Only what goes outdoors: neighbours' share taken off
        "h_outside": round((total - to_rooms) / delta, 1),
        "estimated": s["estimated"] / sec > 0.2,
    }


def progress(state: dict) -> float:
    """0..1 for the panel."""
    phase = state["phase"]
    if phase in (DONE, ABORTED):
        return 1.0
    if phase != MEASURE:
        return 0.0
    return min(state["sums"]["seconds"] / (state["measure_h"] * 3600), 1.0)
