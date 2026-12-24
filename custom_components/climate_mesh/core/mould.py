"""Mould and condensation risk of every cold surface of a room.

The room's envelope (core/heat_load.py) knows each element's U value and
what lies behind it. The inner surface of an element sits at

    T_si = T_i - U * R_si * (T_i - T_behind)

i.e. at the temperature factor ``f = 1 - U * R_si`` between the room and
whatever is behind the element. DIN 4108-2 checks mould with R_si = 0.25
m²K/W (a wall behind furniture, still air) and asks for f >= 0.70; windows
are checked for condensation with R_si = 0.13. Doors count as windows here:
a door leaf (glazed, wood or metal) does not grow mould behind furniture,
only condensation on it matters.

Two exterior walls that meet in a corner, or an exterior wall under a cold
roof or ceiling, cool the edge between them from two sides: the edge drops
about half as much again as the flat wall (``EDGE_FACTOR``), the usual
estimate for a homogeneous 90° corner. The plan says where walls are: an
element with a ``side`` (N/E/S/W) is on that side of the room.

The water in the room air is the same everywhere, so the relative humidity
at a surface follows from the room's absolute humidity and the surface
temperature. Mould can germinate above 80 % at the surface (DIN 4108-2 /
ISO 13788), at 100 % water condenses.

Pure Python: estimates for a thermal bridge are rough, so the result is
labelled an estimate wherever it is shown.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from . import psychro
from .heat_load import calculate

RSI_MOULD = 0.25  # m²K/W, DIN 4108-2 mould check
RSI_WINDOW = 0.13  # m²K/W, glass and frame
F_MIN = 0.70  # DIN 4108-2: the least temperature factor an element may have
EDGE_FACTOR = 1.5  # a corner or edge drops this much more than the flat wall
WATCH = 70.0  # % at the surface: worth keeping an eye on
RISK = psychro.MOULD_SURFACE_RH_LIMIT  # 80 %: mould can grow
CONDENSATION = 100.0

OK, WATCH_LEVEL, RISK_LEVEL, WET = "ok", "watch", "risk", "condensation"
_ORDER = {OK: 0, WATCH_LEVEL: 1, RISK_LEVEL: 2, WET: 3}
_COLD = ("outside", "ground", "unheated")
_NEIGHBOURS = {("N", "E"), ("E", "S"), ("S", "W"), ("W", "N")}
_TOP = ("roof", "ceiling")


@dataclass(slots=True, frozen=True)
class Surface:
    id: str
    name: str
    kind: str
    side: str | None
    edge: bool  # a corner or an edge, not the flat surface
    factor: float  # f, between the room and what is behind the element
    behind: float  # °C behind the element
    temperature: float  # °C at the surface
    humidity: float  # % at the surface, capped at 100
    level: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind,
            "side": self.side,
            "edge": self.edge,
            "factor": round(self.factor, 2),
            "temperature": round(self.temperature, 1),
            "humidity": round(self.humidity),
            "level": self.level,
            "weak": self.factor < F_MIN,
        }


GLAZING = ("window", "door")  # checked for condensation only


def _level(humidity: float, window: bool) -> str:
    if humidity >= CONDENSATION:
        return WET
    if window:  # glass does not grow mould; only condensation counts
        return OK
    if humidity >= RISK:
        return RISK_LEVEL
    if humidity >= WATCH:
        return WATCH_LEVEL
    return OK


def _surface(
    sid: str,
    name: str,
    kind: str,
    side: str | None,
    edge: bool,
    factor: float,
    behind: float,
    inside: float,
    abs_humidity: float,
) -> Surface:
    temp = inside - (1.0 - factor) * (inside - behind)
    rh = min(psychro.relative_humidity_at(temp, abs_humidity), 100.0)
    return Surface(
        sid, name, kind, side, edge, factor, behind, temp, rh, _level(rh, kind in GLAZING)
    )


def assess(
    room: Mapping[str, Any],
    house: Mapping[str, Any],
    inside: float,
    humidity: float,
    outdoor: float,
    room_temps: Mapping[str, float | None],
) -> dict[str, Any] | None:
    """Every cold surface of ``room`` at the given conditions, worst first.

    None when the room has no element colder behind than the room. The
    result's ``factor`` is the smallest temperature factor relative to the
    outdoor temperature, so the room-wide helpers of core/psychro.py can use
    it as their ``f_rsi``.
    """
    calc = calculate(room, house, inside, outdoor, room_temps)
    sides = {el["id"]: el.get("side") for el in room["elements"]}
    abs_h = psychro.absolute_humidity(inside, humidity)
    surfaces: list[Surface] = []
    cold_walls: dict[str, tuple[float, float]] = {}  # side -> (U, behind)
    top: tuple[float, float] | None = None
    for el in calc.elements:
        if el.temperature >= inside - 0.5 or el.area <= 0:
            continue
        window = el.kind in GLAZING
        factor = 1.0 - el.u * (RSI_WINDOW if window else RSI_MOULD)
        side = sides.get(el.id)
        surfaces.append(
            _surface(el.id, el.name, el.kind, side, False, factor, el.temperature, inside, abs_h)
        )
        # Behind a cupboard against the wall: still air, colder surface.
        for i, piece in enumerate(el.covered):
            if piece["rsi"] > RSI_MOULD:
                f_behind = 1.0 - piece["u"] * piece["rsi"]
                surfaces.append(
                    _surface(
                        f"{el.id}_behind{i}",
                        piece.get("name") or "",
                        f"behind_{piece['type']}",
                        side,
                        False,
                        f_behind,
                        el.temperature,
                        inside,
                        abs_h,
                    )
                )
        if el.adjacent in _COLD and el.kind == "wall" and side:
            prev = cold_walls.get(side)
            if prev is None or el.u > prev[0]:
                cold_walls[side] = (el.u, el.temperature)
        if el.adjacent in _COLD and el.kind in _TOP and (top is None or el.u > top[0]):
            top = (el.u, el.temperature)

    # Corners between two cold walls, and the edge of a cold wall under a
    # cold roof or ceiling: the higher U of the two, a 1.5 times larger drop.
    for a, b in sorted(_NEIGHBOURS):
        if a in cold_walls and b in cold_walls:
            u, behind = max(cold_walls[a], cold_walls[b])
            factor = 1.0 - EDGE_FACTOR * u * RSI_MOULD
            surfaces.append(
                _surface(f"corner_{a}{b}", "", "corner", a + b, True, factor, behind, inside, abs_h)
            )
    if top is not None:
        for side, (u_wall, behind) in sorted(cold_walls.items()):
            u = max(u_wall, top[0])
            factor = 1.0 - EDGE_FACTOR * u * RSI_MOULD
            surfaces.append(
                _surface(f"edge_{side}", "", "edge", side, True, factor, behind, inside, abs_h)
            )

    if not surfaces:
        return None
    surfaces.sort(key=lambda s: (_ORDER[s.level], s.humidity), reverse=True)
    worst = surfaces[0]
    walls = [s for s in surfaces if s.kind not in GLAZING]
    worst_wall = max(walls, key=lambda s: s.humidity) if walls else None
    # Temperature factor relative to outdoors of the coldest wall surface.
    span = inside - outdoor
    factor = None
    if worst_wall is not None and span > 0.5:
        factor = 1.0 - (inside - worst_wall.temperature) / span
    return {
        "level": worst.level,
        "worst": worst.as_dict(),
        "wall_humidity": round(worst_wall.humidity, 1) if worst_wall else None,
        "factor": round(factor, 3) if factor is not None else None,
        "weak": sorted({s.id for s in surfaces if s.factor < F_MIN and s.kind not in GLAZING}),
        "surfaces": [s.as_dict() for s in surfaces],
    }


def reason(result: Mapping[str, Any] | None) -> str:
    """Why the room is (not) at risk, for the binary sensor's attribute."""
    if not result:
        return "no cold surface in the room's envelope"
    w = result["worst"]
    where = w["name"] or w["kind"].replace("_", " ") + (f" {w['side']}" if w.get("side") else "")
    text = f"{where}: {w['temperature']} °C at the surface, {w['humidity']} % there"
    return {
        OK: f"no risk; coldest spot {text}",
        WATCH_LEVEL: f"keep an eye on it; {text}",
        RISK_LEVEL: f"mould can grow; {text}",
        WET: f"water condenses; {text}",
    }[result["level"]]
