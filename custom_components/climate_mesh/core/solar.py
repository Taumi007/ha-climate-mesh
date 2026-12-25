"""Sun through the windows: position, irradiance on the façades, gains.

Two ways to the sun's heat in a room:

* **Measured light.** A room's illuminance sensor sees the daylight that
  comes in, whatever the window, curtain or shutter. The room model
  (``core/rc_model.py``) learns how many watts a kilolux of daylight is
  worth in that room (``daylight_klx`` is its input). Lamps give a few
  hundred lux, so that much is taken off, and nothing counts after sunset.
* **Calculated.** For the forecast (and rooms without a sensor) the gain
  of every window to outside with a known side (N/E/S/W on the plan):

      Q = A · (1 − frame) · g · I_façade · shade

  with the irradiance on a vertical façade from the sun's position and the
  global irradiance (measured by a weather station, or clear sky reduced
  by the forecast cloud cover). Global irradiance is split into beam and
  diffuse after Erbs et al. (1982); the façade gets the beam at its angle
  of incidence, half the diffuse sky and some light reflected off the
  ground.

Windows with removable insulation behind the shutter (mineral wool in the
winter) let no sun in while it is in place; ``seasonal_house`` takes it out
of the U value when it is out for the summer.

The learned watts per kilolux and the calculated window gain meet in the
``sun_ratio``: how much of the calculated gain really arrives, learned on
sunny half-hours, so the forecast for a room follows what its sensor saw.

Pure Python.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

SOLAR_CONSTANT = 1367.0  # W/m²
ARTIFICIAL_LUX = 300.0  # lx lamps give at a sensor; daylight is what is above
FRAME = 0.3  # share of a window's area that is frame
G_DEFAULT = 0.7  # total solar energy transmittance of old double glazing
ALBEDO = 0.2
SIDE_AZIMUTH = {"N": 0.0, "E": 90.0, "S": 180.0, "W": 270.0}
INSULATION = ("mineral_wool", "eps", "xps", "wood_fibre")
SHADE_CLOSED = 0.2  # share of the gain a closed shutter or awning lets through
RATIO_MIN_W = 100.0  # W of calculated gain before a ratio sample counts
RATIO_WEIGHT = 0.05
RATIO_RANGE = (0.05, 3.0)


def daylight_klx(lux: float | None, sun_up: bool) -> float:
    """Daylight at the room's sensor in kilolux (0 at night or without a sensor)."""
    if lux is None or not sun_up:
        return 0.0
    return max(lux - ARTIFICIAL_LUX, 0.0) / 1000.0


# --- Sun position -------------------------------------------------------------


def position(when: datetime, latitude: float, longitude: float) -> tuple[float, float]:
    """Elevation and azimuth of the sun in degrees (azimuth from north, clockwise).

    NOAA's simplified formulas: good to a few tenths of a degree.
    """
    t = when.astimezone(UTC)
    day = t.timetuple().tm_yday
    hour = t.hour + t.minute / 60.0 + t.second / 3600.0
    g = 2.0 * math.pi / 365.0 * (day - 1 + (hour - 12.0) / 24.0)
    eqtime = 229.18 * (
        0.000075
        + 0.001868 * math.cos(g)
        - 0.032077 * math.sin(g)
        - 0.014615 * math.cos(2 * g)
        - 0.040849 * math.sin(2 * g)
    )
    decl = (
        0.006918
        - 0.399912 * math.cos(g)
        + 0.070257 * math.sin(g)
        - 0.006758 * math.cos(2 * g)
        + 0.000907 * math.sin(2 * g)
        - 0.002697 * math.cos(3 * g)
        + 0.00148 * math.sin(3 * g)
    )
    true_time = hour * 60.0 + eqtime + 4.0 * longitude  # minutes
    ha = math.radians(true_time / 4.0 - 180.0)
    lat = math.radians(latitude)
    cos_zen = math.sin(lat) * math.sin(decl) + math.cos(lat) * math.cos(decl) * math.cos(ha)
    zen = math.acos(max(-1.0, min(1.0, cos_zen)))
    elevation = 90.0 - math.degrees(zen)
    az = math.degrees(
        math.atan2(
            math.sin(ha),
            math.cos(ha) * math.sin(lat) - math.tan(decl) * math.cos(lat),
        )
    )
    return elevation, (az + 180.0) % 360.0


# --- Irradiance ---------------------------------------------------------------


def clear_sky(elevation: float) -> float:
    """Global horizontal irradiance under a clear sky (Haurwitz), W/m²."""
    if elevation <= 0:
        return 0.0
    s = math.sin(math.radians(elevation))
    return 1098.0 * s * math.exp(-0.057 / s)


def cloudy(elevation: float, cloud: float | None) -> float:
    """Global horizontal irradiance at a cloud cover in % (Kasten & Czeplak)."""
    c = min(max((cloud if cloud is not None else 50.0) / 100.0, 0.0), 1.0)
    return clear_sky(elevation) * (1.0 - 0.75 * c**3.4)


def facades(ghi: float | None, elevation: float, azimuth: float) -> dict[str, float]:
    """Irradiance on the four vertical façades, W/m²."""
    if not ghi or ghi <= 0 or elevation <= 0:
        return dict.fromkeys(SIDE_AZIMUTH, 0.0)
    s = math.sin(math.radians(elevation))
    kt = min(ghi / (SOLAR_CONSTANT * s), 1.0)
    if kt <= 0.22:
        kd = 1.0 - 0.09 * kt
    elif kt <= 0.8:
        kd = 0.9511 - 0.1604 * kt + 4.388 * kt**2 - 16.638 * kt**3 + 12.336 * kt**4
    else:
        kd = 0.165
    diffuse = ghi * kd
    beam_normal = (ghi - diffuse) / max(s, 0.05)
    out = {}
    for side, az in SIDE_AZIMUTH.items():
        cos_i = math.cos(math.radians(elevation)) * math.cos(math.radians(azimuth - az))
        out[side] = beam_normal * max(cos_i, 0.0) + diffuse * 0.5 + ghi * ALBEDO * 0.5
    return out


# --- Windows ------------------------------------------------------------------


def removable(construction: Mapping[str, Any]) -> bool:
    """A window with insulation behind it that comes out for the summer."""
    return construction.get("kind") == "window" and any(
        layer.get("material") in INSULATION for layer in construction.get("layers") or ()
    )


def seasonal_house(house: Mapping[str, Any], insulated: bool) -> Mapping[str, Any]:
    """The house as it is now: removable window insulation taken out when not in."""
    if insulated or not any(removable(c) for c in house.get("constructions") or ()):
        return house
    constructions = [
        {**c, "layers": []} if removable(c) and c.get("u") else c for c in house["constructions"]
    ]
    return {**house, "constructions": constructions}


def side(element_side: str, north: float) -> str:
    """The real side of a wall when the plan's north is turned by ``north`` degrees."""
    az = (SIDE_AZIMUTH[element_side] + north) % 360.0
    return min(SIDE_AZIMUTH, key=lambda k: abs((SIDE_AZIMUTH[k] - az + 180.0) % 360.0 - 180.0))


GLAZED_NAME = re.compile(
    r"balkon|terrass|glas|hebe|schiebe|patio|balcony|glass|sliding|french", re.I
)


def glazed(construction: Mapping[str, Any]) -> bool:
    """A door that is mostly glass (balcony or patio door): it lets the sun in
    like a window. Set on the construction; without it the name tells."""
    if construction.get("kind") != "door":
        return False
    if (flag := construction.get("glazed")) is not None:
        return bool(flag)
    return bool(GLAZED_NAME.search(str(construction.get("name") or "")))


def windows(room: Mapping[str, Any], house: Mapping[str, Any], insulated: bool) -> list[dict]:
    """The room's sunlit windows: real side, glass area × g, or why none."""
    constructions = {c["id"]: c for c in house.get("constructions") or ()}
    north = float(house.get("north") or 0.0)
    elements = room.get("elements") or ()
    walls = {el["id"]: el for el in elements}
    out = []
    for el in elements:
        c = constructions.get(el.get("construction"))
        if c is None or el.get("adjacent") != "outside":
            continue
        if c.get("kind") != "window" and not glazed(c):
            continue
        # A window in a wall faces where the wall does (as on the plan).
        plan_side = el.get("side") or (walls.get(el.get("within")) or {}).get("side")
        if not plan_side:
            out.append({"id": el["id"], "name": el.get("name", ""), "skip": "no_side"})
            continue
        if insulated and removable(c):
            out.append({"id": el["id"], "name": el.get("name", ""), "skip": "insulated"})
            continue
        one = el["area"] if "area" in el else el.get("width", 0.0) * el.get("height", 0.0)
        area = one * el.get("count", 1)
        g = c.get("g") or G_DEFAULT
        out.append(
            {
                "id": el["id"],
                "name": el.get("name", ""),
                "side": side(plan_side, north),
                "glass": round(area * (1.0 - FRAME) * g, 3),
            }
        )
    return out


def gain(wins: list[dict], irradiance: Mapping[str, float], shade: float = 1.0) -> float:
    """Heat the sun brings in through the windows, W."""
    total = sum(w["glass"] * irradiance.get(w["side"], 0.0) for w in wins if "glass" in w)
    return total * shade


# What curtains let through: sheer ones always hang, the others only count
# while drawn (an entity says so; without one they count as open).
CURTAINS = {"sheer": 0.75, "light": 0.5, "dark": 0.3}


def curtain_factor(kind: str | None, drawn: bool | None) -> float:
    """Share of the sun the curtains let in (1: none or open)."""
    f = CURTAINS.get(kind or "")
    if f is None:
        return 1.0
    if kind == "sheer" or drawn:
        return f
    return 1.0


def shade_factor(openness: float | None) -> float:
    """What shutters or awnings let through: 1 open, ``SHADE_CLOSED`` closed."""
    if openness is None:
        return 1.0
    o = min(max(openness, 0.0), 1.0)
    return SHADE_CLOSED + (1.0 - SHADE_CLOSED) * o


def learn_ratio(state: dict, measured: float, calculated: float) -> float | None:
    """Learn how much of the calculated gain arrives (from the light sensor)."""
    if calculated >= RATIO_MIN_W and measured >= 0:
        sample = min(max(measured / calculated, RATIO_RANGE[0]), RATIO_RANGE[1])
        old = state.get("ratio")
        state["ratio"] = sample if old is None else old + RATIO_WEIGHT * (sample - old)
        state["samples"] = state.get("samples", 0) + 1
    return state.get("ratio")
