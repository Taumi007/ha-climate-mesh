"""Hydraulic check: is the flow temperature right, which radiator is too small?

For every room with a rated radiator the heat it must give is taken from the
room's heat loss coefficient (learned, or calculated from the envelope):

    demand(T_out) = UA * (setpoint - T_out) - gains

Turning EN 442 round gives the flow temperature at which the radiator, fully
open, gives exactly that demand (``needed_flow``); the return is the flow
minus the circuit's spread. Over all rooms:

* the room that needs the highest flow temperature sets the circuit (the
  *index room*); every other room then throttles its valve;
* the measured flow temperature against that need says whether the flow is
  too low (the index room cannot reach its setpoint even fully open), right,
  or too high (every valve throttles; the flow could be lower);
* at the design outdoor temperature a radiator that would need more than
  ``MAX_FLOW`` is too small; one that needs clearly more than the rest is the
  bottleneck that keeps the whole circuit hot;
* the need at several outdoor temperatures is a heating curve.

The check assumes each radiator heats its room alone: a split or heater that
helps makes the real need smaller.
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from typing import Any

from .radiator import Radiator

DEFAULT_SPREAD = 10.0  # K between flow and return when not measured
MIN_SPREAD, MAX_SPREAD = 3.0, 25.0
MAX_FLOW = 70.0  # °C, the most a district heating circuit should need
FLOW_CEILING = 110.0  # search limit
TOO_LOW_MARGIN = 2.0  # K the flow may lie below the need
TOO_HIGH_MARGIN = 5.0  # K the flow may lie above the need
BOTTLENECK_GAP = 5.0  # K above the next room that make a room the bottleneck
TIGHT_VALVE = 0.8  # a radiator that needs more than this is at its limit
SHORT_VALVE = 1.05  # ... and more than this it cannot give (5 % model tolerance)
CURVE_OUTDOOR = (-15.0, -10.0, -5.0, 0.0, 5.0, 10.0, 15.0)

OK, TIGHT, SHORT = "ok", "tight", "short"
TOO_LOW, RIGHT, TOO_HIGH, UNKNOWN = "too_low", "ok", "too_high", "unknown"


@dataclass(slots=True, frozen=True)
class RoomInput:
    """One room with a rated radiator and a known heat loss."""

    room_id: str
    radiator: Radiator
    ua: float  # W/K to outside
    setpoint: float  # °C
    gains: float = 0.0  # W
    valve: float | None = None  # 0..1, measured now
    design_setpoint: float | None = None  # °C at design, default the setpoint

    def demand(self, outdoor: float, design: bool = False) -> float:
        inside = self.design_setpoint if design and self.design_setpoint else self.setpoint
        return max(self.ua * (inside - outdoor) - (0.0 if design else self.gains), 0.0)


def spread_of(flow: float | None, ret: float | None) -> float:
    """The circuit's flow-return spread in K, measured if plausible."""
    if flow is None or ret is None:
        return DEFAULT_SPREAD
    return min(max(flow - ret, MIN_SPREAD), MAX_SPREAD)


def needed_flow(radiator: Radiator, demand: float, room: float, spread: float) -> float | None:
    """Flow temperature at which the fully open radiator gives ``demand``.

    None when nothing is needed; ``math.inf`` when even ``FLOW_CEILING`` is not
    enough.
    """
    if demand <= 0:
        return None

    def output(flow: float) -> float:
        return radiator.full_output(flow, flow - spread, room)

    lo, hi = room + spread + 0.01, FLOW_CEILING
    if output(hi) < demand:
        return math.inf
    for _ in range(60):
        mid = (lo + hi) / 2
        if output(mid) < demand:
            lo = mid
        else:
            hi = mid
    return hi


def _round(value: float | None, digits: int = 1) -> float | None:
    if value is None or math.isinf(value):
        return None
    return round(value, digits)


def check(
    rooms: list[RoomInput],
    *,
    outdoor: float | None,
    flow: float | None,
    ret: float | None,
    design_outdoor: float,
) -> dict[str, Any]:
    """The hydraulic check of one heating circuit (see the module docstring)."""
    spread = spread_of(flow, ret)
    out_rooms: dict[str, dict[str, Any]] = {}
    for r in rooms:
        design_demand = r.demand(design_outdoor, design=True)
        design_inside = r.design_setpoint or r.setpoint
        design_need = needed_flow(r.radiator, design_demand, design_inside, spread)
        entry: dict[str, Any] = {
            "demand_design": round(design_demand),
            "flow_design": _round(design_need),
            "undersized": design_need is not None and design_need > MAX_FLOW,
            "output_at_max": round(
                r.radiator.full_output(MAX_FLOW, MAX_FLOW - spread, design_inside)
            ),
            "valve": _round(r.valve * 100 if r.valve is not None else None, 0),
            "demand": None,
            "flow_needed": None,
            "full_output": None,
            "valve_needed": None,
            "status": None,
        }
        if outdoor is not None:
            demand = r.demand(outdoor)
            need = needed_flow(r.radiator, demand, r.setpoint, spread)
            entry["demand"] = round(demand)
            entry["flow_needed"] = _round(need)
            entry["_need"] = need
            if flow is not None and ret is not None:
                full = r.radiator.full_output(flow, ret, r.setpoint)
                entry["full_output"] = round(full)
                if demand <= 0:
                    entry["valve_needed"] = 0.0
                    entry["status"] = OK
                elif full <= 0:
                    entry["status"] = SHORT
                else:
                    share = demand / full
                    entry["valve_needed"] = round(min(share, 9.99) * 100)
                    entry["status"] = (
                        SHORT if share > SHORT_VALVE else TIGHT if share > TIGHT_VALVE else OK
                    )
        entry["_design"] = design_need
        out_rooms[r.room_id] = entry

    # Index room now and at design; the bottleneck radiator.
    def ranked(key: str) -> list[tuple[float, str]]:
        return sorted(
            ((e[key], rid) for rid, e in out_rooms.items() if e.get(key) is not None),
            reverse=True,
        )

    now_rank = ranked("_need")
    design_rank = ranked("_design")
    required = now_rank[0][0] if now_rank else None
    index_room = now_rank[0][1] if now_rank else None
    bottleneck = None
    gain = None
    if len(design_rank) >= 2:
        (first, rid), (second, _) = design_rank[0], design_rank[1]
        if first - second >= BOTTLENECK_GAP:
            bottleneck = rid
            gain = None if math.isinf(first) else round(first - second, 1)
    for rid, e in out_rooms.items():
        e["index"] = rid == index_room
        e["bottleneck"] = rid == bottleneck
        e.pop("_need", None)
        e.pop("_design", None)

    verdict = UNKNOWN
    if flow is not None and required is not None and not math.isinf(required):
        if flow < required - TOO_LOW_MARGIN:
            verdict = TOO_LOW
        elif flow > required + TOO_HIGH_MARGIN:
            verdict = TOO_HIGH
        else:
            verdict = RIGHT
    elif flow is not None and required is not None:
        verdict = TOO_LOW

    curve = []
    for t_out in sorted({*CURVE_OUTDOOR, design_outdoor}):
        needs = [needed_flow(r.radiator, r.demand(t_out), r.setpoint, spread) for r in rooms]
        needs = [n for n in needs if n is not None]
        curve.append({"outdoor": t_out, "flow": _round(max(needs)) if needs else None})

    design_needs = [v for v, _ in design_rank if not math.isinf(v)]
    return {
        "verdict": verdict,
        "flow": _round(flow),
        "return": _round(ret),
        "spread": round(spread, 1),
        "outdoor": _round(outdoor),
        "required_flow": _round(required),
        "difference": _round(flow - required)
        if flow is not None and required not in (None, math.inf)
        else None,
        "index_room": index_room,
        "bottleneck": bottleneck,
        "bottleneck_gain": gain,
        "design_outdoor": design_outdoor,
        "design_flow": _round(design_rank[0][0]) if design_rank else None,
        "design_flow_median": _round(statistics.median(design_needs)) if design_needs else None,
        "max_flow": MAX_FLOW,
        "undersized": [rid for rid, e in out_rooms.items() if e["undersized"]],
        "curve": curve,
        "rooms": out_rooms,
    }
