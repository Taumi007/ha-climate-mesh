"""Blinds, shutters and awnings as a solar actuator.

The sun through a window is the biggest free heat source in spring and
autumn and the biggest unwanted one in summer. Per room:

shade
    The room is warm (1 K below its cooling setpoint or warmer; while shaded
    2 K below) or a hot day is coming (forecast maximum 26 °C or more and the
    room above its heating setpoint + 1 K), and the sun is strong (global
    radiation 250 W/m² or more, while shaded 150). Blinds go to the shade
    position, awnings out.
open
    The room is cool (below its heating setpoint + 0.5 K), the sun shines
    (150 W/m²) and it is not a warm day outside (below 18 °C): blinds open,
    awnings in, so the sun heats the room.
leave
    Otherwise nothing is sent: privacy, night and daylight stay with the
    user or their own automations.

Awnings come in when the wind reaches 30 km/h, whatever else says.

Pure Python: the integration passes plain values and executes the command
only for rooms in active mode.
"""

from __future__ import annotations

from dataclasses import dataclass

SHADE, OPEN, LEAVE = "shade", "open", "leave"

SUN_STRONG = 250.0  # W/m² to start shading
SUN_KEEP = 150.0  # W/m² to keep shading
SUN_GAIN = 150.0  # W/m² that is worth letting in
WARM_MARGIN = 1.0  # K below the cooling setpoint: shade
WARM_KEEP = 2.0  # K below it while shaded
HOT_DAY = 26.0  # °C forecast maximum
HOT_DAY_ABOVE_HEAT = 1.0  # K above the heating setpoint
COOL_MARGIN = 0.5  # K above the heating setpoint: still wants sun
MILD_OUTSIDE = 18.0  # °C: warmer than this the sun is not let in on purpose
WIND_MAX = 30.0  # km/h: awnings in
DEFAULT_SHADE_POSITION = 20  # % open while shading (0 = closed)


@dataclass(slots=True, frozen=True)
class ShadeInputs:
    temperature: float | None
    heat_setpoint: float
    cool_setpoint: float
    radiation: float | None  # W/m²
    outdoor: float | None
    forecast_max: float | None = None  # °C over the next hours
    shading: bool = False  # currently shaded by us
    wind: float | None = None  # km/h


@dataclass(slots=True, frozen=True)
class ShadeCommand:
    mode: str  # shade, open or leave
    reason: str
    wind: bool = False  # awnings must come in


def plan_shading(inp: ShadeInputs) -> ShadeCommand:
    windy = inp.wind is not None and inp.wind >= WIND_MAX
    cmd = _plan(inp)
    if windy:
        return ShadeCommand(cmd.mode, f"{cmd.reason}; wind {inp.wind:.0f} km/h: awnings in", True)
    return cmd


def _plan(inp: ShadeInputs) -> ShadeCommand:
    if inp.temperature is None:
        return ShadeCommand(LEAVE, "room temperature unknown")
    if inp.radiation is None:
        return ShadeCommand(LEAVE, "solar radiation unknown")
    t = inp.temperature
    sun = inp.radiation
    warm_at = inp.cool_setpoint - (WARM_KEEP if inp.shading else WARM_MARGIN)
    hot_day = (
        inp.forecast_max is not None
        and inp.forecast_max >= HOT_DAY
        and t >= inp.heat_setpoint + HOT_DAY_ABOVE_HEAT
    )
    strong = sun >= (SUN_KEEP if inp.shading else SUN_STRONG)
    if (t >= warm_at or hot_day) and strong:
        why = (
            f"{t:.1f} °C in the room"
            if t >= warm_at
            else f"hot day ahead ({inp.forecast_max:.0f} °C)"
        )
        return ShadeCommand(SHADE, f"shading: {why}, sun {sun:.0f} W/m²")
    mild = inp.outdoor is not None and inp.outdoor >= MILD_OUTSIDE
    if t < inp.heat_setpoint + COOL_MARGIN and sun >= SUN_GAIN and not mild:
        return ShadeCommand(OPEN, f"letting the sun in: {t:.1f} °C, sun {sun:.0f} W/m²")
    if sun < SUN_GAIN:
        return ShadeCommand(LEAVE, "little sun")
    return ShadeCommand(LEAVE, f"{t:.1f} °C, neither too warm nor too cool")


def blind_position(cmd: ShadeCommand, shade_position: int) -> int | None:
    """Position for a blind or shutter (100 = open), None to leave it."""
    if cmd.mode == SHADE:
        return shade_position
    if cmd.mode == OPEN:
        return 100
    return None


def awning_position(cmd: ShadeCommand) -> int | None:
    """Position for an awning (100 = out), None to leave it."""
    if cmd.wind:
        return 0
    if cmd.mode == SHADE:
        return 100
    if cmd.mode == OPEN:
        return 0
    return None
