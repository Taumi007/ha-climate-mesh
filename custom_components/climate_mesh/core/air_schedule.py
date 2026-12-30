"""Time blocks for ventilation, humidity and purifiers in weekly plans.

A weekly plan (``schedules.py``) can carry up to four tracks: the temperature
switch points (``points``) and blocks for ``ventilation``, ``humidity`` and
``purifier``. A plan may set only some tracks. A room can belong to several
plans; per track the most specific plan wins (the one with the fewest rooms,
so a room's own plan beats the plan of all bathrooms), ties by name.

A block runs from ``start`` to ``end`` on its weekdays (an end at or before
the start runs into the next day). Within a track, outside every block the
device is off; demand (humidity, radon, presence, poor air, a timer) may still
switch fans and purifiers on, unless the plan or block forbids it. Radon and a
timer always may.

Ventilation block fields: ``direction`` (exhaust, supply, both), ``level``
(0–100 %, 0 = locked off), ``run``/``every`` (an interval in minutes),
``demand`` (bool), ``preset``, ``oscillate`` (bool), ``air_direction``
(forward, reverse). Humidity: ``target`` (%). Purifier: ``mode`` (auto,
level, night), ``level`` (%), ``preset``, ``oscillate``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .week import format_minute, parse_minute

TRACKS: tuple[str, ...] = ("ventilation", "humidity", "purifier", "pressure")
DIRECTIONS: tuple[str, ...] = ("exhaust", "supply", "both")
AIR_DIRECTIONS: tuple[str, ...] = ("forward", "reverse")
PURIFIER_MODES: tuple[str, ...] = ("auto", "level", "night")
MIN_TARGET, MAX_TARGET = 30, 70
# Pressure targets (Pa, negative: below the reference). Beyond ±30 Pa doors
# get hard to open and a stove would draw smoke into the house.
MAX_PRESSURE = 30.0
PRESSURE_REFS: tuple[str, ...] = ("house", "outside")
MAX_BLOCKS = 48
DAY = 1440


@dataclass(slots=True, frozen=True)
class Block:
    start: int  # minutes after midnight
    end: int
    days: frozenset[int]
    data: Mapping[str, Any] = field(default_factory=dict)

    @property
    def label(self) -> str:
        return f"{format_minute(self.start)}–{format_minute(self.end)}"


def clean_block(track: str, raw: Mapping[str, Any]) -> dict[str, Any]:
    """A stored block from user input; raises ValueError when unusable."""
    start = parse_minute(raw["start"])
    end = parse_minute(raw["end"])
    if start == end and not raw.get("all_day"):
        raise ValueError("a block needs a start and an end")
    days = sorted({int(d) for d in raw.get("days", range(7)) if 0 <= int(d) < 7})
    if not days:
        raise ValueError("a block needs at least one weekday")
    out: dict[str, Any] = {"start": format_minute(start), "end": format_minute(end), "days": days}
    if track == "ventilation":
        direction = str(raw.get("direction") or "both")
        if direction not in DIRECTIONS:
            raise ValueError(f"unknown direction {direction}")
        out["direction"] = direction
        out["level"] = _percent(raw.get("level", 100))
        run, every = raw.get("run"), raw.get("every")
        if run and every:
            run, every = int(run), int(every)
            if not 0 < run <= every <= DAY:
                raise ValueError("an interval runs 1 … every minutes")
            out["run"], out["every"] = run, every
        out["demand"] = bool(raw.get("demand", True))
        if raw.get("preset"):
            out["preset"] = str(raw["preset"])
        if raw.get("oscillate") is not None:
            out["oscillate"] = bool(raw["oscillate"])
        if raw.get("air_direction"):
            if raw["air_direction"] not in AIR_DIRECTIONS:
                raise ValueError(f"unknown air direction {raw['air_direction']}")
            out["air_direction"] = str(raw["air_direction"])
    elif track == "humidity":
        target = int(raw.get("target", 50))
        if not MIN_TARGET <= target <= MAX_TARGET:
            raise ValueError(f"humidity {target} % outside {MIN_TARGET}–{MAX_TARGET} %")
        out["target"] = target
    elif track == "purifier":
        mode = str(raw.get("mode") or "auto")
        if mode not in PURIFIER_MODES:
            raise ValueError(f"unknown purifier mode {mode}")
        out["mode"] = mode
        if mode == "level":
            out["level"] = _percent(raw.get("level", 40))
        out["demand"] = bool(raw.get("demand", True))
        if raw.get("preset"):
            out["preset"] = str(raw["preset"])
        if raw.get("oscillate") is not None:
            out["oscillate"] = bool(raw["oscillate"])
    elif track == "pressure":
        target = round(float(raw.get("target", -5)), 1)
        if not -MAX_PRESSURE <= target <= MAX_PRESSURE or target == 0:
            raise ValueError(f"pressure target {target} Pa outside ±{MAX_PRESSURE:.0f} Pa")
        ref = str(raw.get("ref") or "house")
        if ref not in PRESSURE_REFS:
            raise ValueError(f"unknown reference {ref}")
        out["target"], out["ref"] = target, ref
    else:
        raise ValueError(f"unknown track {track}")
    return out


def _percent(value: Any) -> int:
    pct = int(round(float(value)))
    if not 0 <= pct <= 100:
        raise ValueError(f"{pct} % outside 0–100 %")
    return pct


def blocks_from(raw: Iterable[Mapping[str, Any]]) -> list[Block]:
    out = []
    for item in raw:
        try:
            start, end = parse_minute(item["start"]), parse_minute(item["end"])
            days = frozenset(int(d) for d in item.get("days", range(7)) if 0 <= int(d) < 7)
        except (KeyError, TypeError, ValueError):
            continue
        if days:
            out.append(Block(start, end, days, item))
    return out


def active_block(blocks: Iterable[Block], local: datetime) -> tuple[Block, int] | None:
    """The block in force at ``local`` and the minutes since it started.

    A block whose end is at or before its start runs past midnight; it belongs
    to the weekday it starts on. Of overlapping blocks the later start wins.
    """
    minute = local.hour * 60 + local.minute
    today, yesterday = local.weekday(), (local.weekday() - 1) % 7
    best: tuple[Block, int] | None = None
    for b in blocks:
        length = (b.end - b.start) % DAY or DAY
        for day, since in ((today, minute - b.start), (yesterday, minute + DAY - b.start)):
            if day in b.days and 0 <= since < length and (best is None or since < best[1]):
                best = (b, since)
    return best


def plan_for(plans: Iterable[Mapping[str, Any]], room_id: str, track: str) -> Mapping | None:
    """The enabled plan that sets ``track`` for the room (most specific first)."""
    key = "points" if track == "temperature" else track
    found = [
        p
        for p in plans
        if p.get("enabled", True)
        and room_id in p.get("rooms", [])
        and (p.get(key) if track == "temperature" else p.get(key) is not None)
    ]
    found.sort(key=lambda p: (len(p.get("rooms", [])), str(p.get("name", ""))))
    return found[0] if found else None


@dataclass(slots=True, frozen=True)
class TrackState:
    """What a track asks for now: the plan, the block in force (or none)."""

    plan: str
    block: Mapping[str, Any] | None = None
    since: int = 0  # min since the block started
    until: str | None = None  # end of the block, HH:MM
    demand: bool = True  # demand may switch the device on outside the block


def track_state(plan: Mapping[str, Any], track: str, local: datetime) -> TrackState:
    found = active_block(blocks_from(plan.get(track) or []), local)
    demand = bool(plan.get(f"{track}_demand", True))
    if found is None:
        return TrackState(str(plan.get("name", "")), None, 0, None, demand)
    block, since = found
    return TrackState(
        str(plan.get("name", "")),
        block.data,
        since,
        format_minute(block.end),
        bool(block.data.get("demand", demand)),
    )


# --- Ventilation ---------------------------------------------------------------


@dataclass(slots=True, frozen=True)
class ScheduledFans:
    exhaust: bool
    supply: bool
    percentage: int | None = None
    preset: str | None = None
    oscillate: bool | None = None
    air_direction: str | None = None
    reason: str = ""


def scheduled_fans(
    state: TrackState,
    *,
    demand_on: bool,
    demand_reason: str,
    demand_purposes: tuple[str, ...],
    window_open: bool,
    has_supply: bool,
    supply_missing: tuple[str, ...] = (),
) -> ScheduledFans:
    """Fans under a ventilation track: the block, plus demand where allowed.

    ``demand_*`` is what the room's demand checks (``ventilation.plan_fan``,
    without its interval) found. A room with supply fans never exhausts
    alone (radon), so an exhaust-only block runs the supply fans too.
    """
    where = f"schedule {state.plan}"
    block = state.block
    forced = any(p in ("radon", "timer") for p in demand_purposes)
    level = int(block.get("level", 100)) if block else 0
    allowed = forced or (state.demand and not (block is not None and level == 0))
    if demand_on and allowed:
        pct = level if block and level > 0 else None
        reason = f"{demand_reason} ({where} allows demand)"
        return _fans(True, True, pct, block, reason, has_supply, supply_missing)
    if block is None:
        tail = f"; {demand_reason}" if demand_on else ""
        return ScheduledFans(False, False, reason=f"{where}: no block now, off{tail}")
    if level == 0:
        return ScheduledFans(False, False, reason=f"{where}: off until {state.until}")
    if window_open:
        return ScheduledFans(False, False, reason=f"{where}: window open")
    run, every = block.get("run"), block.get("every")
    if run and every:
        into = state.since % int(every)
        if into >= int(run):
            left = int(every) - into
            return ScheduledFans(False, False, reason=f"{where}: interval, next run in {left} min")
        note = f", interval {run} of {every} min"
    else:
        note = ""
    direction = str(block.get("direction", "both"))
    exhaust = direction in ("exhaust", "both")
    supply = direction in ("supply", "both")
    what = {"exhaust": "exhaust", "supply": "supply", "both": "exhaust and supply"}[direction]
    reason = f"{where}: {what} {level} % until {state.until}{note}"
    return _fans(exhaust, supply, level, block, reason, has_supply, supply_missing)


def _fans(
    exhaust: bool,
    supply: bool,
    pct: int | None,
    block: Mapping[str, Any] | None,
    reason: str,
    has_supply: bool,
    supply_missing: tuple[str, ...],
) -> ScheduledFans:
    if exhaust and has_supply:
        if supply_missing:
            names = ", ".join(supply_missing)
            return ScheduledFans(
                False, False, reason=f"supply fan {names} unavailable: never exhaust alone"
            )
        if not supply:
            supply = True
            reason += "; supply runs too: never exhaust alone"
    block = block or {}
    return ScheduledFans(
        exhaust,
        supply,
        pct,
        block.get("preset"),
        block.get("oscillate"),
        block.get("air_direction"),
        reason,
    )


def fan_extras(attrs: Mapping[str, Any], cmd: ScheduledFans, on: bool) -> dict[str, Any]:
    """Speed, preset, oscillation and direction a fan entity supports."""
    if not on:
        return {}
    out: dict[str, Any] = {}
    presets = attrs.get("preset_modes") or ()
    if cmd.preset and cmd.preset in presets:
        out["preset_mode"] = cmd.preset
    elif cmd.percentage is not None and "percentage" in attrs:
        out["percentage"] = cmd.percentage
    if cmd.oscillate is not None and "oscillating" in attrs:
        out["oscillating"] = cmd.oscillate
    if cmd.air_direction and "direction" in attrs:
        out["direction"] = cmd.air_direction
    return out


# --- Purifier ------------------------------------------------------------------


@dataclass(slots=True, frozen=True)
class ScheduledPurifier:
    use_auto: bool  # let the air-quality logic decide (``actuation.plan_purifier``)
    on: bool = False
    percentage: int | None = None
    preset: str | None = None
    oscillate: bool | None = None
    reason: str = ""


def scheduled_purifier(
    state: TrackState, *, night_percentage: int | None, presets: tuple[str, ...]
) -> ScheduledPurifier:
    where = f"schedule {state.plan}"
    block = state.block
    if block is None:
        if state.demand:
            return ScheduledPurifier(True, reason=f"{where}: no block, runs on poor air")
        return ScheduledPurifier(False, reason=f"{where}: no block now, off")
    mode = str(block.get("mode", "auto"))
    osc = block.get("oscillate")
    preset = block.get("preset") if block.get("preset") in presets else None
    if mode == "auto":
        return ScheduledPurifier(True, oscillate=osc, reason=f"{where}: auto until {state.until}")
    if mode == "night":
        night = next((p for p in presets if p.lower() in ("sleep", "night")), None)
        return ScheduledPurifier(
            False,
            True,
            None if night else (night_percentage or 20),
            preset or night,
            osc,
            f"{where}: night until {state.until}",
        )
    pct = int(block.get("level", 40))
    if pct == 0:
        return ScheduledPurifier(False, reason=f"{where}: off until {state.until}")
    return ScheduledPurifier(
        False, True, None if preset else pct, preset, osc, f"{where}: {pct} % until {state.until}"
    )
