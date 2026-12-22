"""Turn a room decision into concrete device settings.

Pure functions: given the room state, the decision and the device
capabilities, return what each device *should* look like. Comparing with
the actual device state, rate limiting and manual overrides are handled by
the executor in the integration.

Split unit
    * mode heat or cool when it is the chosen source; it keeps running at
      the setpoint after the demand ended (an inverter modulates down,
      which is more efficient than cycling) until the room is clearly past
      the setpoint or another source takes over
    * the setpoint sent to the split is the room setpoint plus a slowly
      learnt trim. The split's own temperature reading is never used: it
      sits at the ceiling and is typically 3–4 K off, so the trim has to
      absorb that offset
    * the fan speed follows the distance to the setpoint, is quiet during
      quiet hours and one step higher while PV is exported
    * dry mode when the room is too humid, there is no heat demand and it
      is not cold outside, now and over the last day (a sunny winter noon
      can pass the threshold for an hour while the house still needs heat)

Radiator (thermostatic valve)
    * the room setpoint when district heating is the source
    * a backup setpoint some kelvin lower while the split heats, so the
      radiator steps in when the split cannot keep up
    * off with an open window or while cooling

Electric heater (fan heater, infrared panel)
    * the expensive extra: only when the room is clearly behind its
      setpoint (a raised setpoint, e.g. for a shower) or the preset is boost
    * runs until the setpoint is reached, then off
    * off with an open window, while cooling or when not allowed (away)

Humidifier and air purifier follow the hygrostat and air quality.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .dispatch import Source
from .hvac_mode import Demand

# --- Split --------------------------------------------------------------------

FAN_LADDER = ("quiet", "low", "medium", "high")
HOLD_BAND = 1.0  # K past the setpoint before a holding split switches off
BACKUP_OFFSET = 2.0  # K below setpoint for the radiator while the split heats
ASSIST_MAX_OVER = 2.0  # K a split's own room may get past its setpoint to help others
ASSIST_PUSH = 1.0  # K above (below) its own setpoint while helping
DRY_MIN_OUTDOOR = 12.0  # °C; below this dry mode would cool the room too much


@dataclass(slots=True, frozen=True)
class SplitCapabilities:
    hvac_modes: tuple[str, ...] = ("off", "heat", "cool", "dry", "fan_only")
    fan_modes: tuple[str, ...] = ()
    min_temp: float = 16.0
    max_temp: float = 31.0
    step: float = 1.0


@dataclass(slots=True, frozen=True)
class SplitCommand:
    hvac_mode: str
    temperature: float | None = None
    fan_mode: str | None = None
    reason: str = ""
    assist: bool = False  # running for neighbouring rooms


def fan_mode(
    error: float,
    *,
    quiet_hours: bool,
    pv_export: bool,
    available: tuple[str, ...],
) -> str | None:
    """Fan speed for a split that is ``error`` kelvin away from its target.

    ``error`` is positive when the room still needs heat (heating) or
    cooling (cooling). Returns None when the unit offers no fan modes.
    """
    ladder = [m for m in FAN_LADDER if m in available]
    if not ladder:
        return "auto" if "auto" in available else None
    if quiet_hours:
        return ladder[0]
    if error >= 2.0:
        level = 3
    elif error >= 1.0:
        level = 2
    elif error >= 0.3:
        level = 1
    else:
        level = 0 if "quiet" in ladder else 1
    if pv_export:
        level += 1
    # Map the level onto what the unit offers (which may miss some steps).
    wanted = FAN_LADDER[min(level, len(FAN_LADDER) - 1)]
    if wanted in ladder:
        return wanted
    below = [m for m in ladder if FAN_LADDER.index(m) <= FAN_LADDER.index(wanted)]
    return below[-1] if below else ladder[0]


def _round_to(value: float, caps: SplitCapabilities) -> float:
    step = caps.step or 1.0
    value = round(value / step) * step
    return min(max(value, caps.min_temp), caps.max_temp)


@dataclass(slots=True)
class SplitInputs:
    demand: Demand
    source: Source
    room: float | None
    outdoor: float | None
    heat_setpoint: float
    cool_setpoint: float
    trim: float
    window_open: bool
    quiet_hours: bool
    pv_export: bool  # PV is exported: the split may run harder
    dehumidify: bool
    previous_mode: str | None  # what the executor last commanded
    blocked: str | None = None  # e.g. a window open in a room it reaches
    # Neighbouring rooms this split serves: (room name, demand, error in K)
    assists: tuple[tuple[str, Demand, float], ...] = ()
    outdoor_slow: float | None = None  # outdoor smoothed over about a day


def _warm_enough_to_dry(inp: SplitInputs) -> bool:
    if inp.outdoor is None:
        return False
    coldest = inp.outdoor if inp.outdoor_slow is None else min(inp.outdoor, inp.outdoor_slow)
    return coldest >= DRY_MIN_OUTDOOR


def plan_split(inp: SplitInputs, caps: SplitCapabilities) -> SplitCommand:
    if inp.window_open:
        return SplitCommand("off", reason="window open")
    if inp.blocked:
        return SplitCommand("off", reason=inp.blocked)
    if inp.room is None:
        return SplitCommand("off", reason="room temperature unknown")
    pv_export = inp.pv_export

    def run(mode: str, setpoint: float, error: float, reason: str) -> SplitCommand:
        target = _round_to(setpoint + inp.trim, caps)
        fan = fan_mode(
            error, quiet_hours=inp.quiet_hours, pv_export=pv_export, available=caps.fan_modes
        )
        if pv_export and not inp.quiet_hours:
            reason += ", PV export: runs harder"
        if inp.quiet_hours:
            reason += ", quiet hours"
        return SplitCommand(mode, target, fan, reason)

    if inp.source is Source.HEAT_PUMP and inp.demand is Demand.HEAT and "heat" in caps.hvac_modes:
        return run("heat", inp.heat_setpoint, inp.heat_setpoint - inp.room, "heating")
    if inp.source is Source.HEAT_PUMP and inp.demand is Demand.COOL and "cool" in caps.hvac_modes:
        return run("cool", inp.cool_setpoint, inp.room - inp.cool_setpoint, "cooling")

    # Serve neighbouring rooms through open doors.
    for demand, mode, sign in ((Demand.HEAT, "heat", 1.0), (Demand.COOL, "cool", -1.0)):
        helped = [(name, err) for name, d, err in inp.assists if d is demand]
        if not helped or mode not in caps.hvac_modes or inp.demand not in (Demand.IDLE, demand):
            continue
        own_sp = inp.heat_setpoint if demand is Demand.HEAT else inp.cool_setpoint
        if sign * (inp.room - own_sp) >= ASSIST_MAX_OVER:
            continue  # its own room would get too warm (cold)
        names = ", ".join(name for name, _ in helped)
        cmd = run(
            mode,
            own_sp + sign * ASSIST_PUSH,
            max(err for _, err in helped),
            f"{'heating' if demand is Demand.HEAT else 'cooling'} {names}",
        )
        return SplitCommand(cmd.hvac_mode, cmd.temperature, cmd.fan_mode, cmd.reason, True)

    # Keep an inverter running gently instead of cycling it.
    if inp.demand is Demand.IDLE and inp.source is Source.NONE:
        if inp.previous_mode == "heat" and inp.room < inp.heat_setpoint + HOLD_BAND:
            return run("heat", inp.heat_setpoint, 0.0, "holding the setpoint")
        if inp.previous_mode == "cool" and inp.room > inp.cool_setpoint - HOLD_BAND:
            return run("cool", inp.cool_setpoint, 0.0, "holding the setpoint")
        if inp.dehumidify and "dry" in caps.hvac_modes and _warm_enough_to_dry(inp):
            fan = fan_mode(
                0.0, quiet_hours=inp.quiet_hours, pv_export=False, available=caps.fan_modes
            )
            return SplitCommand("dry", _round_to(inp.cool_setpoint, caps), fan, "too humid: drying")

    if inp.source is Source.RADIATOR:
        return SplitCommand("off", reason="district heating is cheaper")
    if inp.demand is Demand.IDLE:
        return SplitCommand("off", reason="no demand")
    return SplitCommand("off", reason="not selected")


def update_trim(
    trim: float,
    *,
    setpoint: float,
    room: float,
    minutes: float,
    gain: float = 0.03,
    limit: float = 6.0,
) -> float:
    """Integrate the split's setpoint trim (K) while it runs.

    0.03 K per kelvin and minute: one kelvin of persistent error shifts the
    split's setpoint by 1.8 K per hour. The limit leaves room for the
    3–4 K by which the split's own sensor is usually off.
    """
    trim += gain * (setpoint - room) * minutes
    return min(max(trim, -limit), limit)


# --- Radiator -----------------------------------------------------------------


@dataclass(slots=True, frozen=True)
class RadiatorCommand:
    hvac_mode: str
    temperature: float | None = None
    reason: str = ""


def plan_radiator(
    *,
    demand: Demand,
    source: Source,
    master_off: bool,
    window_open: bool,
    heat_setpoint: float,
    split_heating: bool,
    min_temp: float = 5.0,
    max_temp: float = 25.0,
    offset: float = 0.0,
    assist_short: str | None = None,
) -> RadiatorCommand:
    """``offset``: the thermostat's learned reading against the room sensor.

    ``assist_short`` (a reason): a neighbour's split heats this room but is
    not enough (``core/assist.py``); the radiator heats to the full setpoint.
    """
    if master_off:
        return RadiatorCommand("off", reason="master thermostat off")
    if window_open:
        return RadiatorCommand("off", reason="window open")
    if demand is Demand.COOL:
        return RadiatorCommand("off", reason="cooling")

    def clamp(value: float) -> float:
        return min(max(round((value + offset) * 2) / 2, min_temp), max_temp)

    note = f" (thermostat reads {offset:+.1f} K against the room)" if offset else ""
    if assist_short:
        return RadiatorCommand("heat", clamp(heat_setpoint), f"{assist_short}{note}")
    if split_heating:
        return RadiatorCommand(
            "heat",
            clamp(heat_setpoint - BACKUP_OFFSET),
            f"backup {BACKUP_OFFSET:.0f} K below setpoint while the split heats{note}",
        )
    if source is Source.RADIATOR:
        return RadiatorCommand(
            "heat", clamp(heat_setpoint), f"district heating is the source{note}"
        )
    return RadiatorCommand("heat", clamp(heat_setpoint), f"standing by at the setpoint{note}")


# --- Electric heater ----------------------------------------------------------

HEATER_BOOST_MIN = 0.3  # K behind the setpoint that is worth a boost


@dataclass(slots=True, frozen=True)
class HeaterCommand:
    on: bool
    reason: str = ""


def plan_heater(
    *,
    room: float | None,
    heat_setpoint: float,
    demand: Demand,
    boost: bool,
    running: bool,
    start_below: float,
    window_open: bool = False,
    master_off: bool = False,
    allowed: bool = True,
    sun_hold: str | None = None,
) -> HeaterCommand:
    """On while the room is clearly behind its setpoint, off once it is reached.

    ``sun_hold`` (a reason) keeps it off while the sun closes the gap,
    except for a boost.
    """
    if master_off:
        return HeaterCommand(False, "master thermostat off")
    if window_open:
        return HeaterCommand(False, "window open")
    if not allowed:
        return HeaterCommand(False, "not allowed now")
    if demand is Demand.COOL:
        return HeaterCommand(False, "cooling")
    if room is None:
        return HeaterCommand(False, "room temperature unknown")
    behind = heat_setpoint - room
    if behind <= 0:
        return HeaterCommand(False, f"setpoint {heat_setpoint:g} °C reached")
    if sun_hold and not boost:
        return HeaterCommand(False, f"waiting for the sun: {sun_hold}")
    if running:
        return HeaterCommand(True, f"heating up to {heat_setpoint:g} °C, {behind:.1f} K to go")
    if boost and behind >= HEATER_BOOST_MIN:
        return HeaterCommand(True, f"boost: {behind:.1f} K below {heat_setpoint:g} °C")
    if behind >= start_below:
        return HeaterCommand(
            True,
            f"{behind:.1f} K below {heat_setpoint:g} °C, more than the other heating "
            "can catch up quickly",
        )
    return HeaterCommand(False, f"{behind:.1f} K below the setpoint: the other heating is enough")


# --- Humidifier ---------------------------------------------------------------


@dataclass(slots=True, frozen=True)
class HumidifierCommand:
    on: bool
    humidity: int | None = None
    mode: str | None = None
    reason: str = ""


def plan_humidifier(
    *,
    enabled: bool,
    humidity: float | None,
    target: float,
    max_humidity: float | None,
    window_open: bool,
    quiet_hours: bool,
    currently_on: bool,
    modes: tuple[str, ...] = (),
    min_humidity: int = 30,
    max_humidity_device: int = 80,
    water_low: bool = False,
) -> HumidifierCommand:
    if not enabled:
        return HumidifierCommand(False, reason="hygrostat off")
    if water_low:
        return HumidifierCommand(False, reason="water tank empty")
    if window_open:
        return HumidifierCommand(False, reason="window open")
    if humidity is None:
        return HumidifierCommand(False, reason="humidity unknown")
    effective = target
    reason = f"target {target:.0f} %"
    if max_humidity is not None and max_humidity < target:
        effective = max_humidity
        reason = f"target {effective:.0f} % (limited to keep walls dry)"
    setpoint = int(min(max(round(effective), min_humidity), max_humidity_device))
    mode = None
    if quiet_hours and "sleep" in modes:
        mode = "sleep"
    elif "auto" in modes:
        mode = "auto"
    # Hysteresis: start 2 % below the target, stop when it is reached.
    if humidity < effective - 2 or (currently_on and humidity < effective):
        return HumidifierCommand(True, setpoint, mode, f"humidifying, {reason}")
    return HumidifierCommand(False, reason=f"humid enough, {reason}")


# --- Air purifier -------------------------------------------------------------


@dataclass(slots=True, frozen=True)
class PurifierCommand:
    on: bool
    percentage: int | None = None
    preset: str | None = None
    reason: str = ""


@dataclass(slots=True)
class PurifierInputs:
    levels: dict[str, int] = field(default_factory=dict)  # pollutant -> level 0..3
    quiet_hours: bool = False
    currently_on: bool = False
    presets: tuple[str, ...] = ()
    night_max_percentage: int | None = None  # speed limit during quiet hours
    # The humidifier runs (its droplets read as PM2.5): filter, but not harder
    # than the night limit, whatever the pollutant.
    droplets: bool = False
    # Outdoor PM2.5 in µg/m³: dusty outside air gets in through leaks,
    # doors and fans, so the purifier filters ahead of the room sensor.
    outdoor_pm25: float | None = None


# Outdoor PM2.5 (µg/m³) from which the purifier runs ahead (WHO interim
# target 2), and below which it may stop again.
OUTDOOR_PM25_START = 25.0
OUTDOOR_PM25_STOP = 15.0
OUTDOOR_PERCENTAGE = 20  # low, quiet speed for filtering ahead

FILTERABLE = ("pm25", "voc")


def plan_purifier(inp: PurifierInputs) -> PurifierCommand:
    worst = max((inp.levels.get(p, 0) for p in FILTERABLE), default=0)
    names = [p for p in FILTERABLE if inp.levels.get(p, 0) == worst and worst > 0]
    if worst == 0:
        out = inp.outdoor_pm25
        if out is not None and (
            out > OUTDOOR_PM25_START or (inp.currently_on and out > OUTDOOR_PM25_STOP)
        ):
            pct = OUTDOOR_PERCENTAGE
            if inp.night_max_percentage is not None:
                pct = min(pct, inp.night_max_percentage)
            return PurifierCommand(
                True,
                percentage=pct,
                reason=f"outdoor PM2.5 {out:.0f} µg/m³: filtering ahead ({pct} %)",
            )
        if inp.currently_on and any(p in inp.levels for p in FILTERABLE):
            return PurifierCommand(False, reason="air clean again")
        return PurifierCommand(False, reason="air clean")
    what = ", ".join(n.upper().replace("PM25", "PM2.5") for n in names)
    if inp.droplets and inp.night_max_percentage is not None:
        # While the humidifier runs the purifier stays throttled.
        pct = inp.night_max_percentage
        return PurifierCommand(
            True, percentage=pct, reason=f"{what} raised, humidifier running (max {pct} %)"
        )
    if inp.quiet_hours:
        pct = 20 if worst < 3 else 40
        if inp.night_max_percentage is not None:
            pct = min(pct, inp.night_max_percentage)
        return PurifierCommand(
            True, percentage=pct, reason=f"{what} raised, quiet hours (max {pct} %)"
        )
    if worst >= 2:
        return PurifierCommand(True, percentage=70, reason=f"{what} poor")
    auto = next((p for p in inp.presets if p.lower() == "auto"), None)
    if auto:
        return PurifierCommand(True, preset=auto, reason=f"{what} raised")
    return PurifierCommand(True, percentage=40, reason=f"{what} raised")
