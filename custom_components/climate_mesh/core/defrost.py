"""Defrost detection of a split from its electric power.

Below about 7 °C outside the outdoor coil of an air-to-air heat pump frosts
over. The unit then reverses its cycle for a few minutes and melts the ice
with heat from the room. On the power meter (a Shelly plug on the split) it
looks the same on every unit we measured:

    ~1300 W ─┐  ~1 min  ┌─ 500–700 W ─┐  ~1 min  ┌─ ramps up again
             └── <100 W ┘   2–4 min   └── ~5 W ─┘

Two short stops (the four-way valve switches over and back) a few minutes
apart, with the compressor running in between at about half its power. A
thermostat stop is one long stop; a short heating cycle between two stops runs
longer and at full power; so only the pair with a short, moderate middle and a
quick restart counts. Doubtful cases are left out rather than counted.

During the defrost the split gives no heat to the room (it takes some), so the
estimated thermal power is zero then. Over time the share of running time spent
on defrosting, per outdoor temperature band, lowers the estimated COP: for that
share no heat comes, and the energy drawn then is mostly lost.

Pure functions on plain dicts so the state can be stored as JSON.
"""

from __future__ import annotations

import math
from typing import Any

RUN_MIN = 300.0  # W: the compressor runs
WARMUP = 600.0  # s of running before a stop can start a defrost
DIP_FRACTION = 0.35  # a stop: power below this share of the running power
DIP_MAX = 240.0  # s a valve switch-over may last
MID_MAX = 300.0  # s the reversed cycle may run between the stops
MID_PEAK = 0.85  # ... below this share of the running power
MAX_OUTDOOR = 7.0  # °C: no frost above
BASELINE_TAU = 600.0  # s, running power average
MAX_STEP = 120.0  # s: longer gaps are not integrated
BAND = 2.0  # K per outdoor temperature band
KEEP_EVENTS = 60
KEEP_DAYS = 14
FACTOR_MIN_EVENTS = 3
FACTOR_MIN_RUN_H = 2.0
FACTOR_FLOOR = 0.6

OFF, RUN, DIP1, DEFROST, DIP2 = "off", "run", "dip1", "defrost", "dip2"


def new_machine() -> dict[str, Any]:
    return {
        "phase": OFF,
        "since": None,
        "run_since": None,
        "baseline": None,
        "start": None,
        "last_t": None,
        "last_p": None,
        "wh": 0.0,
        "outdoor": None,
        "peak": 0.0,
    }


def new_stats() -> dict[str, Any]:
    return {"bands": {}, "events": []}


def band_of(outdoor: float) -> str:
    return str(int(math.floor(outdoor / BAND) * BAND))


def _band(stats: dict[str, Any], outdoor: float) -> dict[str, float]:
    return stats["bands"].setdefault(
        band_of(outdoor), {"run_s": 0.0, "count": 0, "dur_s": 0.0, "el_wh": 0.0, "defrost_wh": 0.0}
    )


def defrosting(m: dict[str, Any]) -> bool:
    """Whether the split is (very likely) defrosting now: between the stops."""
    return m["phase"] in (DEFROST, DIP2)


def step(
    m: dict[str, Any],
    stats: dict[str, Any],
    now: float,
    power: float | None,
    heating: bool,
    outdoor: float | None,
) -> dict[str, Any] | None:
    """Feed one reading. Returns the defrost that just ended, if any."""
    last_t, last_p = m["last_t"], m["last_p"]
    m["last_t"], m["last_p"] = now, power
    if power is None or not heating:
        m.update(phase=OFF, since=None, run_since=None, start=None)
        return None
    dt = 0.0 if last_t is None or last_p is None else min(max(now - last_t, 0.0), MAX_STEP)
    phase = m["phase"]

    # Bookkeeping: running time and energy per outdoor band.
    if outdoor is not None and dt > 0 and phase != OFF:
        band = _band(stats, outdoor)
        band["run_s"] += dt
        band["el_wh"] += last_p * dt / 3600
        if phase in (DIP1, DEFROST, DIP2):
            m["wh"] += last_p * dt / 3600

    base = m["baseline"]
    low = base is not None and power < DIP_FRACTION * base
    event = None

    if phase == OFF:
        if power >= RUN_MIN:
            m.update(phase=RUN, run_since=now, baseline=power)
    elif phase == RUN:
        if low:
            warm = now - m["run_since"] >= WARMUP
            if warm and outdoor is not None and outdoor <= MAX_OUTDOOR:
                m.update(phase=DIP1, since=now, start=now, wh=0.0, outdoor=outdoor)
            else:
                m.update(phase=OFF, run_since=None)
        elif dt > 0:
            a = 1 - math.exp(-dt / BASELINE_TAU)
            m["baseline"] = base + a * (power - base)
    elif phase == DIP1:
        if not low:
            if now - m["since"] <= DIP_MAX:
                m.update(phase=DEFROST, since=now, peak=power)
            else:  # a long stop: the thermostat, not a defrost
                m.update(phase=RUN, run_since=now, baseline=max(power, RUN_MIN))
        elif now - m["since"] > DIP_MAX:
            m.update(phase=OFF, run_since=None)
    elif phase == DEFROST:
        m["peak"] = max(m["peak"], power)
        if low:
            m.update(phase=DIP2, since=now)
        elif now - m["since"] > MID_MAX or m["peak"] > MID_PEAK * base:
            m.update(phase=RUN, run_since=m["start"])  # heating again: a short cycle
    elif phase == DIP2:
        if not low:
            if now - m["since"] <= DIP_MAX:
                event = _record(stats, m, now)
            m.update(phase=RUN, run_since=now)
        elif now - m["since"] > DIP_MAX:  # stopped for good: the thermostat
            m.update(phase=OFF, run_since=None)
    return event


def _record(stats: dict[str, Any], m: dict[str, Any], end: float) -> dict[str, Any]:
    duration = end - m["start"]
    event = {
        "start": m["start"],
        "duration": round(duration),
        "outdoor": m["outdoor"],
        "energy_wh": round(m["wh"], 1),
    }
    if m["outdoor"] is not None:
        band = _band(stats, m["outdoor"])
        band["count"] += 1
        band["dur_s"] += duration
        band["defrost_wh"] += m["wh"]
    events = [e for e in stats["events"] if e["start"] > end - KEEP_DAYS * 86400]
    events.append(event)
    stats["events"] = events[-KEEP_EVENTS:]
    return event


def cop_factor(stats: dict[str, Any] | None, outdoor: float | None) -> float:
    """Share of the running time that gives heat at this outdoor temperature.

    1.0 until the band has seen enough defrosts.
    """
    if not stats or outdoor is None:
        return 1.0
    band = stats["bands"].get(band_of(outdoor))
    if not band or band["count"] < FACTOR_MIN_EVENTS or band["run_s"] < FACTOR_MIN_RUN_H * 3600:
        return 1.0
    return max(1.0 - band["dur_s"] / band["run_s"], FACTOR_FLOOR)


def summary(stats: dict[str, Any] | None, now: float) -> dict[str, Any]:
    """What the panel and the sensor show."""
    stats = stats or new_stats()
    events = stats["events"]
    day = [e for e in events if e["start"] >= now - 86400]
    recent = events[-20:]
    bands = []
    for key, b in sorted(stats["bands"].items(), key=lambda kv: float(kv[0])):
        if b["run_s"] < 600:
            continue
        lo = float(key)
        run_h = b["run_s"] / 3600
        bands.append(
            {
                "from": lo,
                "to": lo + BAND,
                "run_h": round(run_h, 1),
                "count": b["count"],
                "per_hour": round(b["count"] / run_h, 2) if run_h else None,
                "interval_min": round(b["run_s"] / b["count"] / 60) if b["count"] else None,
                "duration_s": round(b["dur_s"] / b["count"]) if b["count"] else None,
                "time_share": round(b["dur_s"] / b["run_s"] * 100, 1),
                "energy_share": (
                    round(b["defrost_wh"] / b["el_wh"] * 100, 1) if b["el_wh"] > 0 else None
                ),
            }
        )
    total_run = sum(b["run_s"] for b in stats["bands"].values())
    total_dur = sum(b["dur_s"] for b in stats["bands"].values())
    return {
        "count_24h": len(day),
        "count": sum(b["count"] for b in stats["bands"].values()),
        "last": events[-1]["start"] if events else None,
        "mean_duration_s": round(sum(e["duration"] for e in recent) / len(recent))
        if recent
        else None,
        "time_share": round(total_dur / total_run * 100, 1) if total_run else None,
        "bands": bands,
        "events": events[-10:][::-1],
    }
