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

Return temperature: a thermostatic valve throttles its radiator until it
gives just the room's demand, so with the flow temperature fixed every
radiator has its own return (``own_return``): a large radiator cools the
water far down, a small one hardly. Their mass flows mix to the return the
circuit would have if every valve throttled exactly (``ideal_return``). A
measured return clearly above it means water passes without giving its
heat: an overflow valve or bypass, a pump set too high, a radiator without
a working valve, hydraulic balancing missing. District heating wants the
return low (it pays for the spread); the room that pushes the mix up most
is the *return driver*, its radiator the one to enlarge. A lower flow
temperature does not lower the ideal return: every valve opens further and
more water cools less. It pays off through a system's bypasses and the
losses of the pipes, not through the radiators.

Heat through the inner walls from warmer neighbours (``neighbours``, W, as
the heat-load calculation has the walls) is taken off the demand; a colder
neighbour adds to it. Heat from splits, heaters or fuel heaters
(``other_heat``, W, averaged like the valve; the hub spreads a split's
surplus over the open connections, core/heat_share.py) comes off too: the radiator
need not give it now. The balancing at design does not take it off, there
the radiator must manage alone.

The valve a room shows is its mean over the last hours (a thermostat opens
and closes); against the valve the demand needs, each room gets a ``note``:

* ``warm``: the room is at or above its setpoint, the valve is rightly shut
  or throttled whatever the demand says;
* ``head_warm``: the room is below its setpoint but the valve is shut, and
  the thermostat head reads its own temperature at or above the setpoint
  (and clearly above the room, or the room clearly below the setpoint):
  the head sits in the radiator's warmth and closes too early (thermostat
  offset);
* ``closed``: below the setpoint with the valve shut, the head not known to
  read high (a valve stuck, a head set lower by hand, a schedule of its own).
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
WATER_HEAT = 4186.0  # J/(kg K)
WARM_MARGIN = 0.2  # K below the setpoint that still count as "reached"
COLD_MARGIN = 0.5  # K below the setpoint from which a shut valve is a fault
SHUT_VALVE = 0.05  # valve fraction below which it counts as shut
HEAD_MARGIN = 0.2  # K below the setpoint the head may read and still close
HEAD_HIGH = 1.0  # K the head reads above the room: it sits in the radiator's warmth
RETURN_HIGH = 5.0  # K the measured return may lie above the ideal one
RETURN_LOW = -5.0  # K below it: the model misses heat (another source)
MIN_DROP = 2.0  # K a fully open radiator still cools the water (caps its flow)
CURVE_OUTDOOR = (-15.0, -10.0, -5.0, 0.0, 5.0, 10.0, 15.0)

OK, TIGHT, SHORT = "ok", "tight", "short"
NOTE_WARM, NOTE_HEAD_WARM, NOTE_CLOSED = "warm", "head_warm", "closed"
TOO_LOW, RIGHT, TOO_HIGH, UNKNOWN = "too_low", "ok", "too_high", "unknown"


@dataclass(slots=True, frozen=True)
class RoomInput:
    """One room with a rated radiator and a known heat loss."""

    room_id: str
    radiator: Radiator
    ua: float  # W/K to outside
    setpoint: float  # °C
    gains: float = 0.0  # W
    valve: float | None = None  # 0..1, mean over the last hours (else now)
    design_setpoint: float | None = None  # °C at design, default the setpoint
    neighbours: float = 0.0  # W through inner walls from the neighbours now
    temperature: float | None = None  # °C in the room now
    valve_now: float | None = None  # 0..1 at this moment
    thermostat: float | None = None  # °C the radiator's head reads
    # W the room gets meanwhile from other sources (split, heater, fuel
    # heater): the radiator need not give it now. Not at design: on the
    # coldest day the radiator must manage alone (the split may be off,
    # defrosting or short of power), so the balancing ignores it.
    other_heat: float = 0.0

    def demand(self, outdoor: float, design: bool = False, alone: bool = False) -> float:
        """Heat the radiator must give; ``alone``: without the splits' help."""
        inside = self.design_setpoint if design and self.design_setpoint else self.setpoint
        if design:
            return max(self.ua * (inside - outdoor), 0.0)
        other = 0.0 if alone else self.other_heat
        return max(self.ua * (inside - outdoor) - self.gains - self.neighbours - other, 0.0)

    def note(self) -> str | None:
        """Why the valve may differ from the demand (see the module docstring)."""
        t = self.temperature
        if t is None:
            return None
        if t >= self.setpoint - WARM_MARGIN:
            return NOTE_WARM
        valve = self.valve_now if self.valve_now is not None else self.valve
        if valve is None or valve >= SHUT_VALVE:
            return None
        head = self.thermostat
        cold = t <= self.setpoint - COLD_MARGIN
        if (
            head is not None
            and head >= self.setpoint - HEAD_MARGIN
            and (cold or head - t >= HEAD_HIGH)
        ):
            return NOTE_HEAD_WARM
        if cold:
            return NOTE_CLOSED
        return None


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


def own_return(radiator: Radiator, demand: float, flow: float, room: float) -> float | None:
    """Return temperature of a radiator throttled to give ``demand`` at ``flow``.

    None when nothing is needed or the flow is not above the room; the flow
    temperature itself when even a fully open valve gives too little (the
    water passes nearly uncooled).
    """
    if demand <= 0 or flow <= room + 0.5:
        return None
    hi = flow - 0.01
    if radiator.full_output(flow, hi, room) < demand:
        return flow
    lo = room + 0.01
    for _ in range(60):
        mid = (lo + hi) / 2
        if radiator.full_output(flow, mid, room) < demand:
            lo = mid
        else:
            hi = mid
    return hi


def _mix(rooms: list[RoomInput], flow: float, outdoor: float) -> tuple[dict, float | None, float]:
    """Per room (return, kg/h) and the mixed return and total kg/h."""
    parts: dict[str, tuple[float, float]] = {}
    for r in rooms:
        demand = r.demand(outdoor)
        ret = own_return(r.radiator, demand, flow, r.setpoint)
        if ret is None:
            continue
        drop = max(flow - ret, MIN_DROP)
        parts[r.room_id] = (ret, demand / (WATER_HEAT * drop) * 3600.0)
    total = sum(m for _, m in parts.values())
    mixed = sum(t * m for t, m in parts.values()) / total if total else None
    return parts, mixed, total


def return_check(
    rooms: list[RoomInput],
    *,
    outdoor: float | None,
    flow: float | None,
    ret: float | None,
    power: float | None = None,
    lower_flow: float | None = None,
) -> dict[str, Any] | None:
    """Ideal against measured return, the return driver, and what helps."""
    if outdoor is None or flow is None:
        return None
    parts, ideal, total = _mix(rooms, flow, outdoor)
    if ideal is None:
        return None
    drivers = sorted(
        ((m * (t - ideal), rid) for rid, (t, m) in parts.items() if t > ideal),
        reverse=True,
    )
    excess = sum(v for v, _ in drivers)
    gap = None if ret is None else ret - ideal
    verdict = UNKNOWN
    if gap is not None:
        verdict = TOO_HIGH if gap > RETURN_HIGH else TOO_LOW if gap < RETURN_LOW else RIGHT
    # What the meter says flows: its power over the measured spread.
    meter_flow = None
    if power and ret is not None and flow - ret > 0.5:
        meter_flow = power / (WATER_HEAT * (flow - ret)) * 3600.0
    lower = None
    if lower_flow is not None and lower_flow < flow - 0.5:
        _, low_ret, low_total = _mix(rooms, lower_flow, outdoor)
        if low_ret is not None:
            lower = {"flow": round(lower_flow, 1), "return": round(low_ret, 1)}
    return {
        "verdict": verdict,
        "ideal": round(ideal, 1),
        "measured": _round(ret),
        "gap": _round(gap),
        "ideal_flow_rate": round(total),  # kg/h ≈ l/h
        "meter_flow_rate": round(meter_flow) if meter_flow is not None else None,
        "driver": drivers[0][1] if drivers else None,
        "drivers": [
            {"room": rid, "share": round(v / excess * 100) if excess else 0}
            for v, rid in drivers[:3]
        ],
        "rooms": {
            rid: {"return": round(t, 1), "flow_rate": round(m, 1)} for rid, (t, m) in parts.items()
        },
        "lower": lower,
    }


def balance(rooms: list[RoomInput], *, flow: float | None, outdoor: float) -> dict[str, Any] | None:
    """Hydraulic balancing: the water each radiator should get at design.

    With the circuit at ``flow`` (the flow temperature the served rooms need
    at the design outdoor temperature), each radiator throttled to give just
    its design demand cools the water to its own return; its demand over
    that drop is the flow rate it should get (l/h), the value a valve's
    presetting is set to. ``share`` is the rate against the largest one: a
    valve with a presetting scale is set to about that share of its range
    (the largest fully open). A radiator that cannot give its demand even
    fully open gets ``open``: its presetting stays fully open.
    """
    if flow is None:
        return None
    rates: dict[str, dict[str, Any]] = {}
    for r in rooms:
        demand = r.demand(outdoor, design=True)
        inside = r.design_setpoint or r.setpoint
        ret = own_return(r.radiator, demand, flow, inside)
        if ret is None:
            continue
        short = ret >= flow
        drop = max(flow - ret, MIN_DROP)
        litres = demand / (WATER_HEAT * drop) * 3600.0  # kg/h ≈ l/h
        rates[r.room_id] = {"flow_rate": litres, "return": ret, "open": short}
    if not rates:
        return None
    # The share against the largest radiator that can still be throttled (one
    # that cannot give its demand would take any water it gets).
    top = max((v["flow_rate"] for v in rates.values() if not v["open"]), default=0.0)
    # A radiator too small takes whatever a fully open valve lets through:
    # no figure for it, and none in the pump's total.
    total = sum(v["flow_rate"] for v in rates.values() if not v["open"])
    return {
        "flow": round(flow, 1),
        "outdoor": outdoor,
        "total": round(total),
        "rooms": {
            rid: {
                "flow_rate": None if v["open"] else round(v["flow_rate"]),
                "share": 100 if v["open"] or not top else round(v["flow_rate"] / top * 100),
                "return": round(v["return"], 1),
                "open": v["open"],
            }
            for rid, v in rates.items()
        },
    }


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
    power: float | None = None,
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
            "valve_now": _round(r.valve_now * 100 if r.valve_now is not None else None, 0),
            "neighbours": round(r.neighbours),
            "other_heat": round(r.other_heat),
            "temperature": _round(r.temperature),
            "setpoint": _round(r.setpoint),
            "thermostat": _round(r.thermostat),
            "note": r.note(),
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
    # Without the rooms whose radiator cannot do it at any flow (undersized)
    # or holds the whole house up (bottleneck): those need other heat, and a
    # controller curve for them would overheat every other room.
    left_out = {rid for rid, e in out_rooms.items() if e["undersized"] or e["bottleneck"]}
    for t_out in sorted({*CURVE_OUTDOOR, design_outdoor}):
        needs, served = [], []
        for r in rooms:
            # The controller's curve is for the radiators alone: the splits'
            # help now says nothing about another outdoor temperature (the
            # split assist, core/split_assist.py, lowers it while they help).
            n = needed_flow(r.radiator, r.demand(t_out, alone=True), r.setpoint, spread)
            if n is None:
                continue
            needs.append(n)
            if r.room_id not in left_out:
                served.append(n)
        curve.append(
            {
                "outdoor": t_out,
                "flow": _round(max(needs)) if needs else None,
                "served": _round(min(max(served), MAX_FLOW)) if served else None,
            }
        )

    design_needs = [v for v, _ in design_rank if not math.isinf(v)]
    design_served = next((p["served"] for p in curve if p["outdoor"] == design_outdoor), None)
    return {
        "balance": balance(rooms, flow=design_served, outdoor=design_outdoor),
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
        # The flow the index room needs (plus the margin) lowers the return.
        "return_check": return_check(
            rooms,
            outdoor=outdoor,
            flow=flow,
            ret=ret,
            power=power,
            lower_flow=required + TOO_LOW_MARGIN
            if required is not None and not math.isinf(required)
            else None,
        ),
    }
