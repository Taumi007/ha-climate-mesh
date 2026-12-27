"""Heating curve of the district-heating controller (ECL310) and summer mode.

The controller sets the flow temperature from the outdoor temperature along
its heating curve. ClimateMesh does not assume the controller's formula; it
learns it. For a curve of slope ``s`` and a wanted room temperature ``r`` the
controller's flow target ``f`` at outdoor ``o`` is written as

    f = r + s · k(o) · (r − o)

and the gain ``k`` is learned per 5-K band of outdoor temperature from the
controller's own flow target (a Danfoss curve is slightly bent, so ``k``
differs a little between bands).

The hydraulic check (core/hydraulics.py) gives the flow each outdoor
temperature needs so the rooms hold their setpoints, without the rooms whose
radiator is undersized or holds the house up (those need other heat). The
slope that fits that curve best (least squares over −15 … +10 °C) is the
suggestion. It is offered only when it differs by a full step (0.1) and has
held for a day, so a cold night or a warm afternoon does not move it.

Summer mode: when the outdoor temperature smoothed over a day stays above the
heating limit and no room needs heat, the heating circuit can go to frost
protection; warm water is a separate circuit and keeps running. Below the
limit minus 2 K (or when a room needs heat) it goes back to the schedule, but
only if ClimateMesh switched it off: a manual frost protection is left alone.

Pure functions; the hub writes to the controller only when the user turned
on the automatic option for it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

BAND = 5.0  # K, width of the outdoor bands of the learned gain
MIN_SPREAD = 5.0  # K, room − outdoor below which the gain is not learned
GAIN_SAMPLES = 50  # moving-average length of the gain
MIN_SAMPLES = 10  # samples before the learned gain counts
FIT_OUTDOOR = (-15.0, 10.0)  # outdoor range the slope is fitted over
STEP = 0.1  # smallest slope change on the controller
SLOPE_MIN, SLOPE_MAX = 0.2, 3.0
HOLD = 24 * 3600.0  # s a suggestion must hold before it is offered
AUTO_EVERY = 24 * 3600.0  # s between two automatic steps

DEFAULT_SUMMER_LIMIT = 16.0  # °C, day-smoothed outdoor temperature
SUMMER_HYSTERESIS = 2.0  # K
SUMMER_PRESET = "frost_protection"
WINTER_PRESET = "scheduled"


def new_state() -> dict[str, Any]:
    return {"gains": {}, "suggested": None, "since": None, "auto_at": None, "summer_by_us": False}


def _band(outdoor: float) -> str:
    return str(int(math.floor(outdoor / BAND) * BAND))


def learn_gain(
    state: dict[str, Any],
    *,
    outdoor: float | None,
    flow_target: float | None,
    room: float | None,
    slope: float | None,
) -> float | None:
    """Add one reading of the controller; returns the gain it implies."""
    if None in (outdoor, flow_target, room, slope) or slope <= 0:
        return None
    spread = room - outdoor
    if spread < MIN_SPREAD or flow_target <= room:
        return None
    k = (flow_target - room) / (slope * spread)
    if not 0.2 <= k <= 5.0:  # limited target (max/min flow) or nonsense
        return None
    gains = state.setdefault("gains", {})
    mean, n = gains.get(_band(outdoor), (k, 0))
    n = min(n + 1, GAIN_SAMPLES)
    mean += (k - mean) / n
    gains[_band(outdoor)] = [round(mean, 4), n]
    return k


def gain(state: dict[str, Any], outdoor: float) -> float | None:
    """Learned gain at this outdoor temperature (nearest learned band)."""
    usable = {float(b): v[0] for b, v in (state.get("gains") or {}).items() if v[1] >= MIN_SAMPLES}
    if not usable:
        return None
    key = float(_band(outdoor))
    if key in usable:
        return usable[key]
    return usable[min(usable, key=lambda b: abs(b - key))]


def controller_flow(
    state: dict[str, Any], slope: float, room: float, outdoor: float
) -> float | None:
    """Flow target the controller would set with this slope."""
    k = gain(state, outdoor)
    if k is None:
        return None
    return room + slope * k * max(room - outdoor, 0.0)


# Outdoor temperatures of a Danfoss ECL curve's points Y1..Y6.
ECL_POINTS: tuple[float, ...] = (-30.0, -15.0, -5.0, 0.0, 5.0, 15.0)


def curve_points(
    state: dict[str, Any], slope: float, room: float, outdoor: tuple[float, ...] = ECL_POINTS
) -> list[float]:
    """Flow temperatures of a slope at the controller's curve points.

    The learned gain of the nearest band stands in outside the learned
    ones; with none learned yet the plain curve (gain 1) is used.
    """
    return [round(room + slope * (gain(state, o) or 1.0) * max(room - o, 0.0), 1) for o in outdoor]


def design_slope(design_flow: float, room: float, design_outdoor: float) -> float | None:
    """The slope of a curve given by its flow at the design outdoor temperature."""
    if room - design_outdoor < MIN_SPREAD:
        return None
    return round((design_flow - room) / (room - design_outdoor), 2)


def fit_slope(
    state: dict[str, Any], room: float, curve: list[dict[str, Any]]
) -> tuple[float | None, list[dict[str, Any]]]:
    """Slope whose controller curve fits the needed curve best."""
    num = den = 0.0
    used = []
    for p in curve:
        out, need = p.get("outdoor"), p.get("served")
        if out is None or need is None or not FIT_OUTDOOR[0] <= out <= FIT_OUTDOOR[1]:
            continue
        k = gain(state, out)
        if k is None:
            continue
        x = k * max(room - out, 0.0)
        num += x * (need - room)
        den += x * x
        used.append({"outdoor": out, "need": need, "k": k})
    if den <= 0 or len(used) < 2:
        return None, used
    slope = min(max(num / den, SLOPE_MIN), SLOPE_MAX)
    return round(round(slope / STEP) * STEP, 1), used


@dataclass(slots=True, frozen=True)
class CurveAdvice:
    current: float | None
    suggested: float | None  # offered (held for a day), else None
    candidate: float | None  # what fits now
    reason: str
    points: tuple[dict[str, Any], ...] = ()
    auto_step: float | None = None  # slope to write now (automatic mode)


def advise(
    state: dict[str, Any],
    *,
    now: float,
    slope: float | None,
    room: float | None,
    curve: list[dict[str, Any]] | None,
    auto: bool = False,
) -> CurveAdvice:
    """Suggestion for the controller's slope (see the module docstring)."""
    if slope is None or room is None:
        return CurveAdvice(slope, None, None, "controller curve unknown")
    candidate, used = fit_slope(state, room, curve or [])
    points = tuple(
        {
            "outdoor": u["outdoor"],
            "need": round(u["need"], 1),
            "now": round(room + slope * u["k"] * max(room - u["outdoor"], 0.0), 1),
            "suggested": round(room + candidate * u["k"] * max(room - u["outdoor"], 0.0), 1)
            if candidate is not None
            else None,
        }
        for u in used
    )
    if candidate is None:
        state["suggested"] = state["since"] = None
        if not any(v[1] >= MIN_SAMPLES for v in (state.get("gains") or {}).values()):
            return CurveAdvice(slope, None, None, "learning the controller's curve", points)
        return CurveAdvice(slope, None, None, "no needed curve from the rooms yet", points)
    if abs(candidate - slope) < STEP - 1e-6:
        state["suggested"] = state["since"] = None
        return CurveAdvice(slope, None, candidate, f"slope {slope:.1f} fits the rooms", points)
    # Same direction as before: keep the start of the hold.
    prev = state.get("suggested")
    if prev is None or (prev - slope) * (candidate - slope) <= 0:
        state["since"] = now
    state["suggested"] = candidate
    since = state.get("since")
    held = now - (now if since is None else since)
    direction = "higher" if candidate > slope else "lower"
    if held < HOLD:
        left = (HOLD - held) / 3600
        return CurveAdvice(
            slope,
            None,
            candidate,
            f"slope {candidate:.1f} would fit ({direction}); checking for another {left:.0f} h",
            points,
        )
    reason = f"slope {slope:.1f} → {candidate:.1f} ({direction}) fits the rooms"
    step = None
    if auto and (state.get("auto_at") is None or now - state["auto_at"] >= AUTO_EVERY):
        step = round(slope + (STEP if candidate > slope else -STEP), 1)
        reason += f"; automatic: one step to {step:.1f}"
    return CurveAdvice(slope, candidate, candidate, reason, points, step)


@dataclass(slots=True, frozen=True)
class SummerAdvice:
    summer: bool | None  # True: heating circuit off, False: back on, None: leave
    preset: str | None
    reason: str


def plan_summer(
    *,
    outdoor_slow: float | None,
    preset: str | None,
    limit: float = DEFAULT_SUMMER_LIMIT,
    heat_wanted: bool = False,
    by_us: bool = False,
) -> SummerAdvice:
    """Summer (heating circuit in frost protection) or winter."""
    if outdoor_slow is None or preset is None:
        return SummerAdvice(None, None, "outdoor temperature or controller mode unknown")
    in_summer = preset == SUMMER_PRESET
    if in_summer:
        if not by_us:
            return SummerAdvice(None, None, "frost protection set by hand: left alone")
        if heat_wanted:
            return SummerAdvice(False, WINTER_PRESET, "a room needs heat: heating back on")
        if outdoor_slow < limit - SUMMER_HYSTERESIS:
            return SummerAdvice(
                False,
                WINTER_PRESET,
                f"day mean {outdoor_slow:.1f} °C below {limit - SUMMER_HYSTERESIS:.0f} °C: "
                "heating back on",
            )
        return SummerAdvice(None, None, f"summer mode (day mean {outdoor_slow:.1f} °C)")
    if outdoor_slow >= limit and not heat_wanted:
        return SummerAdvice(
            True,
            SUMMER_PRESET,
            f"day mean {outdoor_slow:.1f} °C at or above {limit:.0f} °C: heating circuit can "
            "go to summer mode (warm water keeps running)",
        )
    if outdoor_slow >= limit:
        return SummerAdvice(None, None, "warm outside, but a room still needs heat")
    return SummerAdvice(None, None, f"heating season (day mean {outdoor_slow:.1f} °C)")


# --- Parallel shift through the comfort setpoint --------------------------------
#
# The controller has no room sensor; its comfort setpoint only moves the whole
# curve up or down (parallel shift, about the slope's worth of flow per K at
# mild weather, more in the cold). The rooms' own thermostats keep the rooms
# at their setpoints, so the valves tell how much flow the circuit really
# needs: one valve nearly shut everywhere means the water is warmer than any
# room needs (losses in the pipes and through the substation, a high return),
# a room below its setpoint with its valve wide open means it is too cold.
#
# Only rooms whose radiator can do the job count. A radiator that is
# undersized (needs more than the circuit should give at design) or the
# bottleneck of the house is left out completely: following it would keep
# every other room hot; those rooms need other heat (the split). Rooms that
# the split heats right now, an open window, a heat-loss measurement or a
# faulty valve (shut although the room is cold) are left out too.

SHIFT_STEP = 0.5  # K per step, the controller's setpoint step
SHIFT_LIMIT = 3.0  # K the shift may move away from the base comfort setpoint
SHIFT_HOLD = 3 * 3600.0  # s the same direction must hold before a step
SHIFT_EVERY = 6 * 3600.0  # s between two steps (the house is slow)
VALVE_LOW = 40.0  # % mean valve of the most open room: the water is too warm
VALVE_HIGH = 85.0  # % from which a cold room's valve counts as wide open
COLD = 0.5  # K below the setpoint: the room is short of heat
NEAR = 0.3  # K below the setpoint that still allow a lower curve
MIN_ROOMS = 2  # rooms that must count before the curve is lowered


def new_shift_state() -> dict[str, Any]:
    return {"base": None, "written": None, "dir": 0, "since": None, "at": None}


@dataclass(slots=True, frozen=True)
class ShiftAdvice:
    current: float | None  # comfort setpoint now
    base: float | None  # the comfort setpoint the shift is counted from
    direction: int  # +1 raise, -1 lower, 0 hold
    target: float | None  # setpoint to write now (automatic mode), else None
    reason: str
    rooms: tuple[str, ...] = ()  # rooms that counted
    left_out: tuple[str, ...] = ()  # rooms left out (undersized, bottleneck)
    lead: str | None = None  # the room that decided


def _reference(
    rooms: dict[str, dict[str, Any]], exclude: set[str]
) -> tuple[list[tuple[str, dict[str, Any]]], list[str]]:
    used, left_out = [], []
    for rid, e in rooms.items():
        if e.get("undersized") or e.get("bottleneck"):
            left_out.append(rid)
            continue
        if rid in exclude or e.get("valve") is None or e.get("temperature") is None:
            continue
        if e.get("note") in ("head_warm", "closed"):  # the valve says nothing about the flow
            continue
        if e.get("setpoint") is None:
            continue
        used.append((rid, e))
    return used, left_out


def setpoint_value(
    target: float, *, min_value: float, max_value: float, step: float | None
) -> float:
    """``target`` clamped to the controller's range and rounded to its step."""
    value = min(max(target, min_value), max_value)
    if step and step > 0:
        value = min_value + round((value - min_value) / step) * step
        value = min(max(value, min_value), max_value)
    return round(value, 2)


def plan_shift(
    state: dict[str, Any],
    *,
    now: float,
    comfort: float | None,
    active: float | None,
    rooms: dict[str, dict[str, Any]] | None,
    exclude: set[str] | None = None,
    auto: bool = False,
    pump_on: bool | None = True,
    min_value: float = 10.0,
    max_value: float = 30.0,
    step: float = SHIFT_STEP,
) -> ShiftAdvice:
    """Raise, lower or hold the comfort setpoint (see the comment above).

    ``active`` is the setpoint the controller works with now: in a setback
    period it is lower than ``comfort`` and the valves say nothing about the
    comfort curve.
    """
    if comfort is None:
        return ShiftAdvice(None, None, 0, None, "comfort setpoint of the controller unknown")
    written = state.get("written")
    if state.get("base") is None or (written is not None and abs(comfort - written) > 0.05):
        # First sight, or set by hand since our last step: that is the new base.
        state.update(base=comfort, written=None, dir=0, since=None)
    base = state["base"]
    used, left_out = _reference(rooms or {}, exclude or set())

    def advice(direction: int, reason: str, lead: str | None = None, target=None) -> ShiftAdvice:
        return ShiftAdvice(
            comfort,
            base,
            direction,
            target,
            reason,
            tuple(r for r, _ in used),
            tuple(left_out),
            lead,
        )

    if pump_on is False:
        state.update(dir=0, since=None)
        return advice(0, "heating circuit pump off")
    if active is not None and abs(active - comfort) > 0.05:
        return advice(0, "setback period: the curve is lowered on purpose")
    if not used:
        state.update(dir=0, since=None)
        return advice(0, "no room whose valve tells the flow it needs")

    cold = [
        (e["setpoint"] - e["temperature"], rid)
        for rid, e in used
        if e["temperature"] < e["setpoint"] - COLD and e["valve"] >= VALVE_HIGH
    ]
    widest = max(used, key=lambda x: x[1]["valve"])
    short = [rid for rid, e in used if e["temperature"] < e["setpoint"] - NEAR]
    if cold:
        gap, lead = max(cold)
        direction = 1
        why = f"{lead} {gap:.1f} K below its setpoint with the valve open"
    elif widest[1]["valve"] < VALVE_LOW and not short and len(used) >= MIN_ROOMS:
        lead = widest[0]
        direction = -1
        why = (
            f"the most open valve ({lead}) is at {widest[1]['valve']:.0f} %: "
            "the water is warmer than the rooms need"
        )
    else:
        state.update(dir=0, since=None)
        return advice(
            0, f"the valves fit the flow (most open {widest[1]['valve']:.0f} %, {widest[0]})"
        )

    target = comfort + direction * step
    if direction > 0 and target > base + SHIFT_LIMIT + 1e-6:
        return advice(0, f"{why}; shift at its limit (+{SHIFT_LIMIT:g} K)", lead)
    if direction < 0 and target < base - SHIFT_LIMIT - 1e-6:
        return advice(0, f"{why}; shift at its limit (−{SHIFT_LIMIT:g} K)", lead)
    target = min(max(target, min_value), max_value)
    if state.get("dir") != direction or state.get("since") is None:
        state.update(dir=direction, since=now)
    held = now - state["since"]
    word = "raise" if direction > 0 else "lower"
    if held < SHIFT_HOLD:
        left = (SHIFT_HOLD - held) / 3600
        return advice(
            direction,
            f"{why}; {word} the comfort setpoint to {target:g} °C if it holds another {left:.1f} h",
            lead,
        )
    at = state.get("at")
    if at is not None and now - at < SHIFT_EVERY:
        left = (SHIFT_EVERY - (now - at)) / 3600
        return advice(direction, f"{why}; next step in {left:.1f} h", lead)
    reason = f"{why}: comfort setpoint {comfort:g} → {target:g} °C (shift {target - base:+g} K)"
    if not auto:
        return advice(direction, reason + " (suggestion)", lead)
    state.update(written=target, at=now, since=now)
    return advice(direction, reason, lead, target)
