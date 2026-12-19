"""Heat-loss measurement of a room (co-heating test).

The room's own heater holds a fixed temperature while its other sources are
off. Once the walls have settled, the heat put in is averaged over several
hours: at a steady temperature it equals what the room loses. Divided by
the mean inside–outside difference it gives the room's loss coefficient in
W/K, which the heat-load calculation is checked against.

With ``auto_stop`` the measurement ends early once its result is stable:
every counted hour gives a value of its own, and once the last
``STABLE_BLOCKS`` hours each lie within ``STABLE_BAND`` of their mean, the
result is taken from those hours alone. Walls still taking or giving heat
make the hours drift apart, so the earlier, unsettled hours never count;
that is also why a room already held at the target for hours needs little
settling (only the radiator that heated it must cool down). Small rooms,
where the heater cycles quickly, are done sooner; ``measure_h`` is then the
most it takes.

Optionally a cool-down follows: the heater stays off with the doors shut
and the room is left to cool. After the first hour (air and the heater
body cool fast) the heat the room loses — the measured coefficient times
the difference to outdoors, plus what goes to the neighbours — is summed
up and divided by the temperature drop. That is the room's effective heat
capacity (kWh/K), and with the coefficient its time constant: how fast it
cools down and how early it has to be heated up.

The state is a plain dict so it can be stored and survive a restart; every
call of :func:`step` advances it by the time since the last call. Gaps
longer than ``MAX_GAP`` (a restart) are skipped, not counted.

Pure Python: the coordinator feeds it readings and applies the heater
command only for rooms in active mode.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

HEAT_UP, SETTLE, MEASURE, COOL = "heat_up", "settle", "measure", "cool_down"
DONE, ABORTED = "done", "aborted"
RUNNING = (HEAT_UP, SETTLE, MEASURE, COOL)

BAND = 0.15  # K: heater on below target − BAND, off above target + BAND
MAX_GAP = 600.0  # s: longer gaps between samples are not counted
HEAT_UP_LIMIT = 8 * 3600.0  # the heater cannot reach the target
RESETTLE = 3600.0  # s to wait after a window or door was open
MAX_TOTAL = 48 * 3600.0
MIN_VALID = 3 * 3600.0  # what a result needs at least
MIN_DELTA = 5.0  # K inside–outside: below that the result is meaningless

BLOCK = 3600.0  # s counted at least per block of the stability check
BLOCK_MAX = 2 * 3600.0  # ... and at most, when the heater does not cycle
STABLE_BLOCKS = 3  # blocks the result must have held for
STABLE_BAND = 0.05  # each of them within this of their mean

COOL_SKIP = 3600.0  # s: air and heater body cool fast at first, not counted
COOL_MIN = 1.5 * 3600.0  # s counted at least for a cool-down result
COOL_MIN_DROP = 0.5  # K: a smaller drop is lost in the sensor's resolution
COOL_MAX_DROP = 3.0  # K below the target: stop, the room gets too cold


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


def new(
    target: float,
    now: float,
    settle_h: float,
    measure_h: float,
    night_only: bool,
    cool_h: float = 0.0,
    auto_stop: bool = False,
) -> dict:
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
        "cool_h": cool_h,  # cool-down after the measurement (0: none)
        "cool": None,  # its sums while it runs
        "auto_stop": auto_stop,  # end early once the result is stable
        "block_start": None,  # sums at the start of the current block
        "block_sums": [],  # sums at the start of the last blocks
        "blocks": [],  # [result of the block alone, running result] per block
    }


def _new_cool(inside: float) -> dict:
    return {
        "start": inside,  # °C when the heater went off
        "first": None,  # °C when counting began (after COOL_SKIP)
        "inside": inside,  # °C latest
        "seconds": 0.0,  # counted
        "elapsed": 0.0,  # since the heater went off
        "loss": 0.0,  # J lost to outdoors and neighbours while counted
        "delta_out": 0.0,  # K·s inside − outside while counted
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
    if state["phase"] == COOL:
        return _cool_step(state, now, dt, x)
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
    stable = state.get("auto_stop") and _blocks(state, x.h_rooms, on)
    if stable or state["sums"]["seconds"] >= state["measure_h"] * 3600:
        reason = "stable" if stable else "complete"
        if state.get("cool_h") and (result := evaluate(state, x.h_rooms)) is not None:
            result["stable"] = bool(stable)
            state["result"] = result
            state["phase"], state["phase_since"] = COOL, now
            state["heater_on"] = False
            state["cool"] = _new_cool(x.inside)
            return Command(False, "measurement: heater off, cooling down")
        finish(state, now, reason, x.h_rooms)
        if state.get("result") is not None:
            state["result"]["stable"] = bool(stable)
        return Command(False, "measurement complete")
    return Command(on, "measurement: measuring")


def _copy_sums(s: dict) -> dict:
    return {**s, "neighbours": dict(s["neighbours"])}


def _blocks(state: dict, h_rooms: dict[str, float] | None, on: bool) -> bool:
    """Close a block about every counted hour; True once the result is stable.

    A block ends when the heater switches on again, so it holds whole
    on/off cycles: a cut cycle would bias its value.
    """
    sums = state["sums"]
    start = state.get("block_start")
    switched_on = on and not state.get("block_on", True)
    state["block_on"] = on
    if start is None:
        if switched_on:
            state["block_start"] = _copy_sums(sums)
        return False
    counted = sums["seconds"] - start["seconds"]
    if counted < BLOCK or (not switched_on and counted < BLOCK_MAX):
        return False
    diff = {
        k: sums[k] - start[k]
        for k in ("seconds", "energy", "other", "delta_out", "inside", "outdoor", "estimated")
    }
    diff["neighbours"] = {
        rid: v - start["neighbours"].get(rid, 0.0) for rid, v in sums["neighbours"].items()
    }
    alone = evaluate({"sums": diff}, h_rooms, min_seconds=0.0)
    running = evaluate(state, h_rooms, min_seconds=0.0)
    blocks = state.setdefault("blocks", [])
    blocks.append(
        [
            alone["h_outside"] if alone else None,
            running["h_outside"] if running else None,
        ]
    )
    starts = state.setdefault("block_sums", [])
    starts.append(start)
    del starts[:-STABLE_BLOCKS]
    state["block_start"] = _copy_sums(sums)
    if not _stable(blocks) or sums["seconds"] < MIN_VALID:
        return False
    # The result from the hours that agree; the unsettled ones before drop out.
    first = starts[0]
    state["sums_all"] = state["sums"]
    window = {k: sums[k] - first[k] for k in diff if k != "neighbours"}
    window["neighbours"] = {
        rid: v - first["neighbours"].get(rid, 0.0) for rid, v in sums["neighbours"].items()
    }
    state["sums"] = window
    return True


def _stable(blocks: list) -> bool:
    """The last hours each within ``STABLE_BAND`` of their mean."""
    last = [a for a, _ in blocks[-STABLE_BLOCKS:]]
    if len(last) < STABLE_BLOCKS or any(a is None for a in last):
        return False
    mean = sum(last) / len(last)
    return mean > 0 and all(abs(a - mean) <= STABLE_BAND * mean for a in last)


def _cool_step(state: dict, now: float, dt: float, x: Inputs) -> Command:
    """The heater stays off; sum up what the room loses while it cools."""
    cool = state["cool"]
    state["heater_on"] = False
    stop = None
    if x.window_open:
        stop = "window"
    elif x.door_open:
        stop = "door"
    elif x.occupied:
        stop = "occupied"
    elif state["night_only"] and x.sun_up:
        stop = "sun"
    if stop is not None:
        finish(state, now, stop, x.h_rooms)
        return Command(False, f"cool-down ended: {stop}")
    if x.outdoor is None:
        state["pause"] = "no_outdoor"
        return Command(False, "cool-down: outdoor temperature unknown")
    state["pause"] = None
    cool["elapsed"] += dt
    cool["inside"] = x.inside
    if cool["elapsed"] >= COOL_SKIP:
        if cool["first"] is None:
            cool["first"] = x.inside
        elif dt:
            h_out = state["result"]["h_outside"]
            to_rooms = sum(
                (x.h_rooms or {}).get(rid, 0.0) * (x.inside - t) for rid, t in x.neighbours.items()
            )
            loss = h_out * (x.inside - x.outdoor) + to_rooms - max(x.other_heat, 0.0)
            cool["loss"] += loss * dt
            cool["delta_out"] += (x.inside - x.outdoor) * dt
            cool["seconds"] += dt
    if cool["elapsed"] >= state["cool_h"] * 3600:
        finish(state, now, "complete", x.h_rooms)
        return Command(False, "cool-down complete")
    if x.inside <= state["target"] - COOL_MAX_DROP:
        finish(state, now, "drop_limit", x.h_rooms)
        return Command(False, "cool-down ended: the room got too cold")
    return Command(False, "cool-down: heater off")


def finish(state: dict, now: float, reason: str, h_rooms: dict[str, float] | None = None) -> None:
    """End now: done with a result if enough was measured, else aborted."""
    if state["phase"] == COOL:
        result = state["result"]
        result["cool_down"] = evaluate_cool(state, reason)
        _end(state, DONE, reason, now)
        return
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


def evaluate_cool(state: dict, reason: str = "complete") -> dict[str, Any]:
    """Heat capacity and time constant from the cool-down.

    Without a usable result only ``reason`` (why not) and what was seen.
    """
    cool = state.get("cool") or {}
    sec = cool.get("seconds", 0.0)
    first, last = cool.get("first"), cool.get("inside")
    drop = (first - last) if first is not None and last is not None else 0.0
    out: dict[str, Any] = {
        "hours": round(cool.get("elapsed", 0.0) / 3600, 1),
        "counted": round(sec / 3600, 1),
        "start": cool.get("start"),
        "end": last,
        "drop": round(drop, 2),
        "ended": reason,
    }
    if sec < COOL_MIN:
        return {**out, "reason": "too_short"}
    if drop < COOL_MIN_DROP:
        return {**out, "reason": "too_little_drop"}
    loss = cool["loss"]
    if loss <= 0:
        return {**out, "reason": "gains"}
    capacity = loss / drop  # J/K
    h_out = state["result"]["h_outside"]
    # Time constant against everything the room loses per K inside − outside
    # (as measured: neighbours at their average share).
    h_total = state["result"]["ua_raw"] or h_out
    return {
        **out,
        "reason": None,
        "capacity": round(capacity / 3.6e6, 2),  # kWh/K
        "tau": round(capacity / h_total / 3600, 1) if h_total > 0 else None,  # h
        "loss": round(loss / sec),  # W on average
    }


def progress(state: dict) -> float:
    """0..1 for the panel."""
    phase = state["phase"]
    if phase in (DONE, ABORTED):
        return 1.0
    if phase == COOL:
        cool = state.get("cool") or {}
        return min(cool.get("elapsed", 0.0) / (state["cool_h"] * 3600), 1.0)
    if phase != MEASURE:
        return 0.0
    return min(state["sums"]["seconds"] / (state["measure_h"] * 3600), 1.0)
