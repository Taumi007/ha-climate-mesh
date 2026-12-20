"""Exhaust fans, supply/exhaust pairs, radon suction and dehumidifiers.

Pure functions: what the room's fans (on/off only) and a dehumidifier should
do now. The integration runs them only in active mode; in shadow mode the
plan and its reason are shown.

Fans of a room run for one or more *purposes*:

humidity
    The room is humid (relative humidity at the limit, which drops to keep
    cold walls dry) and the outdoor air is drier in absolute terms: the fan
    swaps wet air for dry air. When outdoor air is as wet or wetter, the fan
    would only bring moisture in, so it waits.
presence
    Someone is in the room (toilet: smell), plus an after-run.
air_quality
    CO₂ or VOC poor.
radon
    Radon raised in the room, or in a neighbour whose door to this room is
    open (an exhaust fan pulls air through that door).
interval
    A fixed run every few hours (basic air exchange of a cellar).
cooling
    Free cooling: the room is at its cooling setpoint and the outdoor air
    is at least 3 K cooler, not more humid (1 g/m³ grace) and not dusty. Stops when the difference
    falls below 1.5 K or the room is 1 K below the limit.

A timer (an action, a button or the panel) runs the fans for a while,
whatever else says; only a missing supply fan still keeps them off.

Humidity and air-quality runs cost heat (no heat recovery): they wait while
the room is clearly below its heating setpoint. Presence and radon do not.

A room with supply fans runs them together with its exhaust fans: never
exhaust alone, because the underpressure pulls soil gas (radon) in through
the floor. If a supply fan is unavailable the exhaust stays off.

When the outdoor air is dusty (PM2.5 above 25 µg/m³) the runs that only
exchange air (interval, air quality) wait; humidity and radon still run.

A dehumidifier holds the same humidity limit. While the fan dries the room
with drier outdoor air it waits, unless the room is far too humid.
"""

from __future__ import annotations

from dataclasses import dataclass, field

PURPOSES: tuple[str, ...] = (
    "humidity",
    "presence",
    "air_quality",
    "radon",
    "interval",
    "cooling",
)
DEFAULT_PURPOSES: tuple[str, ...] = ("humidity",)

DEFAULT_HUMIDITY_LIMIT = 60.0  # % relative humidity
MIN_HUMIDITY_LIMIT = 40.0  # the wall limit never drives the fan below this
HUMIDITY_BAND = 5.0  # % below the limit before a running fan stops
ABS_START = 1.0  # g/m³ drier outside to start
ABS_STOP = 0.5  # g/m³ drier outside to keep running
DEFAULT_AFTER_RUN = 10.0  # min after presence
COLD_MARGIN = 1.0  # K below the heating setpoint: no humidity or air-quality run
RADON_START = 200.0  # Bq/m³ (moderate)
RADON_STOP = 100.0  # Bq/m³ (good)
DEHUMIDIFY_OVERRIDE = 10.0  # % above the limit: the dehumidifier helps the fan
DEFAULT_INTERVAL = 2.0  # h between interval runs
DEFAULT_INTERVAL_RUN = 15.0  # min per interval run
DEFAULT_TIMER = 15.0  # min of a timer run
COOL_START = 3.0  # K cooler outside to start free cooling
COOL_STOP = 1.5  # K cooler outside to keep it running
COOL_BAND = 1.0  # K below the limit before it stops
COOL_WETTER = 1.0  # g/m³ more water outside is still fine
OUTDOOR_PM25_POOR = 25.0  # µg/m³: above this (WHO interim target) outdoor air counts as dusty


@dataclass(slots=True, frozen=True)
class FanCommand:
    on: bool
    reason: str = ""
    purposes: tuple[str, ...] = ()


@dataclass(slots=True)
class FanInputs:
    purposes: frozenset[str] = frozenset(DEFAULT_PURPOSES)
    now: float = 0.0  # s
    currently_on: bool = False
    window_open: bool = False
    # Humidity
    humidity: float | None = None  # % relative, room
    abs_inside: float | None = None  # g/m³
    abs_outside: float | None = None  # g/m³
    humidity_limit: float = DEFAULT_HUMIDITY_LIMIT  # effective (walls included)
    # Also run whenever the room holds this much more water than outdoor air
    # (g/m³), whatever the relative humidity (a drying room).
    abs_start: float | None = None
    # Heat: room clearly below its heating setpoint
    too_cold: bool = False
    # Presence
    occupied: bool | None = None
    last_occupied: float | None = None  # s, last time someone was seen
    after_run: float = DEFAULT_AFTER_RUN  # min
    # Air quality: worst CO₂/VOC level 0..3
    air_level: int | None = None
    # Radon in Bq/m³; ``radon_from`` names the neighbour it was read in
    radon: float | None = None
    radon_from: str | None = None
    # Supply fans of a pair that cannot run (names)
    supply_missing: tuple[str, ...] = field(default_factory=tuple)
    # Timer: runs until this time (s)
    timer_until: float | None = None
    # Interval: seconds since local midnight, hours between runs, minutes per run
    local_seconds: float | None = None
    interval: float = DEFAULT_INTERVAL
    interval_run: float = DEFAULT_INTERVAL_RUN
    # Outdoor PM2.5 in µg/m³: a dusty outside skips the runs that only
    # exchange air (interval, air quality); humidity and radon still run.
    outdoor_pm25: float | None = None
    # Free cooling: room and outdoor temperature, the temperature above which
    # the room should be cooled
    temperature: float | None = None
    outdoor_temperature: float | None = None
    cool_limit: float | None = None


def free_cooling(
    *,
    temperature: float | None,
    outdoor: float | None,
    limit: float | None,
    abs_inside: float | None,
    abs_outside: float | None,
    outdoor_pm25: float | None,
    running: bool = False,
) -> tuple[bool, str]:
    """Whether outdoor air cools the room now, with the reason."""
    if temperature is None or outdoor is None or limit is None:
        return False, ""
    warm = temperature >= limit or (running and temperature > limit - COOL_BAND)
    if not warm:
        return False, ""
    diff = temperature - outdoor
    if diff < (COOL_STOP if running else COOL_START):
        return False, f"warm ({temperature:.1f} °C) but outdoor air only {diff:.1f} K cooler"
    wetter = (abs_outside - abs_inside) if abs_inside is not None and abs_outside is not None else 0
    if wetter > COOL_WETTER:
        return False, (
            f"warm ({temperature:.1f} °C), outdoor air {diff:.1f} K cooler but "
            f"{wetter:.1f} g/m³ more humid"
        )
    if outdoor_pm25 is not None and outdoor_pm25 > OUTDOOR_PM25_POOR:
        return False, f"warm but outdoor PM2.5 {outdoor_pm25:.0f} µg/m³"
    return True, f"free cooling: {temperature:.1f} °C inside, outdoor air {diff:.1f} K cooler"


def _cooling(inp: FanInputs) -> tuple[bool, str]:
    return free_cooling(
        temperature=inp.temperature,
        outdoor=inp.outdoor_temperature,
        limit=inp.cool_limit,
        abs_inside=inp.abs_inside,
        abs_outside=inp.abs_outside,
        outdoor_pm25=inp.outdoor_pm25,
        running=inp.currently_on,
    )


def effective_limit(limit: float, wall_limit: float | None) -> float:
    """The humidity limit, lower when cold walls need it, never below 40 %."""
    if wall_limit is not None and wall_limit < limit:
        return max(wall_limit, MIN_HUMIDITY_LIMIT)
    return limit


def _humidity(inp: FanInputs) -> tuple[bool, str]:
    if inp.abs_start is not None and inp.abs_inside is not None and inp.abs_outside is not None:
        diff = inp.abs_inside - inp.abs_outside
        stop = inp.abs_start - ABS_STOP
        if diff >= inp.abs_start or (inp.currently_on and diff > stop):
            if inp.too_cold:
                return False, f"{diff:.1f} g/m³ more water than outside but the room is too cold"
            return True, f"{diff:.1f} g/m³ more water than outdoor air (from {inp.abs_start:g})"
    if inp.humidity is None:
        return False, "humidity unknown"
    limit = inp.humidity_limit
    wet = inp.humidity >= limit or (inp.currently_on and inp.humidity > limit - HUMIDITY_BAND)
    if not wet:
        return False, ""
    if inp.abs_inside is None or inp.abs_outside is None:
        return False, f"humidity {inp.humidity:.0f} % but outdoor humidity unknown"
    diff = inp.abs_inside - inp.abs_outside
    drier = diff >= ABS_START or (inp.currently_on and diff >= ABS_STOP)
    if not drier:
        return False, (
            f"humidity {inp.humidity:.0f} % (limit {limit:.0f} %) but outdoor air "
            f"not drier ({diff:+.1f} g/m³)"
        )
    if inp.too_cold:
        return False, f"humidity {inp.humidity:.0f} % but the room is too cold to air"
    return True, (
        f"humidity {inp.humidity:.0f} % (limit {limit:.0f} %), outdoor air {diff:.1f} g/m³ drier"
    )


def _presence(inp: FanInputs) -> tuple[bool, str]:
    if inp.occupied:
        return True, "someone in the room"
    if inp.last_occupied is not None:
        left = inp.after_run * 60 - (inp.now - inp.last_occupied)
        if left > 0:
            return True, f"after-run, {max(left / 60, 1):.0f} min left"
    return False, ""


def _dusty_outside(inp: FanInputs) -> str:
    """Reason text when the outdoor air is too dusty to bring in."""
    if inp.outdoor_pm25 is not None and inp.outdoor_pm25 > OUTDOOR_PM25_POOR:
        return f"outdoor PM2.5 {inp.outdoor_pm25:.0f} µg/m³"
    return ""


def _air_quality(inp: FanInputs) -> tuple[bool, str]:
    if inp.air_level is None:
        return False, ""
    if inp.air_level >= 2 or (inp.currently_on and inp.air_level >= 1):
        if inp.too_cold:
            return False, "air quality poor but the room is too cold to air"
        if dust := _dusty_outside(inp):
            return False, f"air quality poor but {dust}: not airing"
        return True, "air quality poor"
    return False, ""


def _radon(inp: FanInputs) -> tuple[bool, str]:
    if inp.radon is None:
        return False, ""
    where = f" in {inp.radon_from} (door open)" if inp.radon_from else ""
    if inp.radon >= RADON_START or (inp.currently_on and inp.radon > RADON_STOP):
        return True, f"radon {inp.radon:.0f} Bq/m³{where}"
    return False, ""


def _interval(inp: FanInputs) -> tuple[bool, str]:
    if inp.local_seconds is None or inp.interval <= 0:
        return False, ""
    period = inp.interval * 3600
    into = inp.local_seconds % period
    if into < inp.interval_run * 60:
        if dust := _dusty_outside(inp):
            return False, f"interval run skipped, {dust}"
        left = inp.interval_run * 60 - into
        return True, f"interval run, {max(left / 60, 1):.0f} min left"
    return False, ""


_CHECKS = {
    "radon": _radon,
    "presence": _presence,
    "humidity": _humidity,
    "air_quality": _air_quality,
    "interval": _interval,
    "cooling": _cooling,
}


def plan_fan(inp: FanInputs) -> FanCommand:
    """On or off for the room's exhaust (and supply) fans."""
    if inp.timer_until is not None and inp.now < inp.timer_until:
        if inp.supply_missing:
            names = ", ".join(inp.supply_missing)
            return FanCommand(False, f"supply fan {names} unavailable: never exhaust alone")
        left = (inp.timer_until - inp.now) / 60
        return FanCommand(True, f"timer, {max(left, 1):.0f} min left", ("timer",))
    if inp.window_open:
        return FanCommand(False, "window open")
    wants: list[str] = []
    reasons: list[str] = []
    notes: list[str] = []
    for purpose in PURPOSES:
        if purpose not in inp.purposes:
            continue
        on, text = _CHECKS[purpose](inp)
        if on:
            wants.append(purpose)
            reasons.append(text)
        elif text:
            notes.append(text)
    if not wants:
        return FanCommand(False, "; ".join(notes) or "nothing to air")
    if inp.supply_missing:
        names = ", ".join(inp.supply_missing)
        return FanCommand(False, f"supply fan {names} unavailable: never exhaust alone")
    return FanCommand(True, "; ".join(reasons), tuple(wants))


def plan_radon_suction(*, radon: float | None) -> FanCommand:
    """Radon suction under the floor runs all the time."""
    if radon is None:
        return FanCommand(True, "radon suction runs continuously", ("radon",))
    return FanCommand(True, f"radon suction runs continuously ({radon:.0f} Bq/m³)", ("radon",))


@dataclass(slots=True, frozen=True)
class DehumidifierCommand:
    on: bool
    humidity: int | None = None
    reason: str = ""


def plan_dehumidifier(
    *,
    enabled: bool,
    humidity: float | None,
    limit: float,
    window_open: bool,
    currently_on: bool,
    fan_drying: bool = False,
    min_humidity: int = 30,
    max_humidity_device: int = 80,
) -> DehumidifierCommand:
    """Keep the room below the humidity limit (mould)."""
    if not enabled:
        return DehumidifierCommand(False, reason="hygrostat off")
    if window_open:
        return DehumidifierCommand(False, reason="window open")
    if humidity is None:
        return DehumidifierCommand(False, reason="humidity unknown")
    stop = limit - HUMIDITY_BAND
    setpoint = int(min(max(round(stop), min_humidity), max_humidity_device))
    wet = humidity >= limit or (currently_on and humidity > stop)
    if not wet:
        return DehumidifierCommand(
            False, reason=f"dry enough ({humidity:.0f} %, limit {limit:.0f} %)"
        )
    if fan_drying and humidity < limit + DEHUMIDIFY_OVERRIDE:
        return DehumidifierCommand(False, reason="the fan dries the room with drier outdoor air")
    return DehumidifierCommand(
        True, setpoint, f"dehumidifying ({humidity:.0f} %, limit {limit:.0f} %)"
    )
