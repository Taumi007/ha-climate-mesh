"""Faults of the heating, found in what the sensors show.

Room faults:

* ``cold_radiator``: the valve has been open (>= 70 %) for 90 minutes, the
  room is still 0.5 K or more below its setpoint and has not warmed by
  0.2 K, no window was open and the circuit delivers warm water. Typical
  causes: air in the radiator, a stuck valve pin, a closed lockshield.
* ``fast_cooling``: the room lost 1 K or more within 20 minutes although no
  window contact was open and the split was not cooling. An open window
  without a contact, or a door to a cold room.
* ``fallback_sensor``: the main temperature sensor gives nothing; a fallback
  is in use.
* ``no_temperature``: no temperature sensor of the room gives a value.

House faults:

* ``no_heat_supply``: the heating pump runs, it is below 10 °C outside and
  the flow has stayed below 30 °C for 30 minutes.
* ``sensors_swapped``: the return has been warmer than the flow (by 1 K or
  more) for 30 minutes while the pump runs.

Each fault is a dict ``{code, reason, since}``; ``since`` is the time it was
first seen (Unix seconds) and stays while the fault lasts. A fault that ends
is dropped. Pure functions on plain dicts so the state can be stored as JSON;
nothing here sends a notification or switches a device.
"""

from __future__ import annotations

from typing import Any

KEEP = 3 * 3600.0  # s of samples to keep
MIN_STEP = 60.0  # s between samples

VALVE_OPEN = 0.7
COLD_WINDOW = 90 * 60.0
COLD_BELOW = 0.5  # K below the setpoint
COLD_RISE = 0.2  # K the room must at least warm in that time
FLOW_OVER_ROOM = 10.0  # K: the flow must be this much warmer than the room

DROP = 1.0  # K
DROP_WINDOW = 20 * 60.0
DROP_HOLD = 30 * 60.0  # s a fast cooling is still reported after

SUPPLY_OUTDOOR = 10.0
SUPPLY_FLOW = 30.0
HUB_WINDOW = 30 * 60.0
SWAP_MARGIN = 1.0

COLD_RADIATOR = "cold_radiator"
FAST_COOLING = "fast_cooling"
FALLBACK_SENSOR = "fallback_sensor"
NO_TEMPERATURE = "no_temperature"
NO_HEAT_SUPPLY = "no_heat_supply"
SENSORS_SWAPPED = "sensors_swapped"

ROOM_CODES = (COLD_RADIATOR, FAST_COOLING, FALLBACK_SENSOR, NO_TEMPERATURE)
HUB_CODES = (NO_HEAT_SUPPLY, SENSORS_SWAPPED)


def new_state() -> dict[str, Any]:
    return {"samples": [], "since": {}, "drop_at": None}


def record(state: dict[str, Any], t: float, sample: dict[str, Any]) -> None:
    """Keep a sample at most once a minute, for three hours."""
    samples = state["samples"]
    if samples and t - samples[-1]["t"] < MIN_STEP:
        # Keep an open window: it must not get lost between two samples.
        if sample.get("window"):
            samples[-1]["window"] = True
        return
    samples.append({"t": t, **sample})
    while samples and t - samples[0]["t"] > KEEP:
        samples.pop(0)


def _span(samples: list[dict[str, Any]], now: float, window: float) -> list[dict[str, Any]] | None:
    """The samples of the last ``window`` seconds, if they cover all of it."""
    if not samples or now - samples[0]["t"] < window:
        return None
    return [s for s in samples if now - s["t"] <= window + MIN_STEP]


def _stamp(state: dict[str, Any], now: float, found: dict[str, str]) -> list[dict[str, Any]]:
    since = state["since"]
    for code in list(since):
        if code not in found:
            del since[code]
    out = []
    for code, reason in found.items():
        since.setdefault(code, now)
        out.append({"code": code, "reason": reason, "since": since[code]})
    return out


def _cold_radiator(
    samples: list[dict[str, Any]], now: float, *, pump_on: bool | None, flow: float | None
) -> str | None:
    span = _span(samples, now, COLD_WINDOW)
    if not span or pump_on is False:
        return None
    for s in span:
        if s.get("window") or s.get("temp") is None or s.get("setpoint") is None:
            return None
        if s.get("valve") is None or s["valve"] < VALVE_OPEN:
            return None
        if s["temp"] > s["setpoint"] - COLD_BELOW:
            return None
    last = span[-1]
    if flow is not None and flow < last["temp"] + FLOW_OVER_ROOM:
        return None  # the circuit itself is cold: that is a house fault
    rise = last["temp"] - span[0]["temp"]
    if rise >= COLD_RISE:
        return None
    gap = last["setpoint"] - last["temp"]
    minutes = round((now - span[0]["t"]) / 60)
    return (
        f"Valve open {round(min(s['valve'] for s in span) * 100)} % or more for {minutes} min, "
        f"room still {gap:.1f} K below its setpoint and not warming ({rise:+.1f} K): "
        "radiator stays cold (air in it, stuck valve pin or closed lockshield?)"
    )


def _fast_cooling(state: dict[str, Any], now: float) -> str | None:
    span = [s for s in state["samples"] if now - s["t"] <= DROP_WINDOW + MIN_STEP]
    temps = [s for s in span if s.get("temp") is not None]
    if (
        len(temps) >= 2
        and not any(s.get("window") or s.get("cooling") for s in span)
        and temps[-1]["t"] - temps[0]["t"] >= DROP_WINDOW / 2
    ):
        top = max(s["temp"] for s in temps)
        drop = top - temps[-1]["temp"]
        if drop >= DROP:
            state["drop_at"] = now
            state["drop"] = round(drop, 1)
    at = state.get("drop_at")
    if at is None or now - at > DROP_HOLD:
        state["drop_at"] = None
        return None
    return (
        f"Room cooled by {state.get('drop', DROP):.1f} K within {round(DROP_WINDOW / 60)} min "
        "without an open window contact: a window open without a contact, "
        "or a door to a cold room?"
    )


def room_faults(
    state: dict[str, Any],
    now: float,
    *,
    pump_on: bool | None,
    flow: float | None,
    main_sensor: str | None,
    source: str | None,
    has_radiator: bool,
) -> list[dict[str, Any]]:
    """The faults of one room now; call after ``record``."""
    found: dict[str, str] = {}
    samples = state["samples"]
    if source is None and main_sensor:
        found[NO_TEMPERATURE] = "No temperature sensor of the room gives a value"
    elif main_sensor and source != main_sensor:
        found[FALLBACK_SENSOR] = f"Main temperature sensor gives nothing; using {source}"
    if has_radiator and (reason := _cold_radiator(samples, now, pump_on=pump_on, flow=flow)):
        found[COLD_RADIATOR] = reason
    if reason := _fast_cooling(state, now):
        found[FAST_COOLING] = reason
    return _stamp(state, now, found)


def hub_faults(
    state: dict[str, Any],
    now: float,
    *,
    pump_on: bool | None,
    outdoor: float | None,
) -> list[dict[str, Any]]:
    """Faults of the radiator circuit; samples carry ``pump``, ``flow``, ``ret``."""
    found: dict[str, str] = {}
    span = _span(state["samples"], now, HUB_WINDOW)
    if span and pump_on and all(s.get("pump") for s in span):
        flows = [s.get("flow") for s in span]
        rets = [s.get("ret") for s in span]
        if (
            outdoor is not None
            and outdoor < SUPPLY_OUTDOOR
            and all(f is not None and f < SUPPLY_FLOW for f in flows)
        ):
            found[NO_HEAT_SUPPLY] = (
                f"Pump running, {outdoor:.0f} °C outside, but the flow has stayed below "
                f"{SUPPLY_FLOW:.0f} °C for {round(HUB_WINDOW / 60)} min "
                f"(now {flows[-1]:.1f} °C): no heat from the supply?"
            )
        if all(
            f is not None and r is not None and r >= f + SWAP_MARGIN
            for f, r in zip(flows, rets, strict=True)
        ):
            found[SENSORS_SWAPPED] = (
                f"Return ({rets[-1]:.1f} °C) warmer than the flow ({flows[-1]:.1f} °C) "
                f"for {round(HUB_WINDOW / 60)} min: flow and return sensors swapped?"
            )
    return _stamp(state, now, found)


def reason(faults: list[dict[str, Any]] | None) -> str:
    if not faults:
        return "No fault found"
    return "; ".join(f["reason"] for f in faults)
