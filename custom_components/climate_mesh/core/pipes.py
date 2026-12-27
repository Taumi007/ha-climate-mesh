"""Heat given off by the heating pipes.

A pipe run lies in a room (its heat warms that room) or in a space that is no
ClimateMesh room (boiler room, cellar), whose temperature is a fixed value or
a sensor. It belongs to a circuit that gives the water temperature:

* ``heating``: the radiator circuit, flow and return sensors of the hub;
* ``primary``: the district network side of the substation, always hot;
* ``master``: the secondary side between the heat exchanger and the pumps
  of the heating circuits and the boiler; water moves while either runs;
* ``dhw``: hot water or its circulation (the boiler's temperature).

Each run has a flow line, a return line or both. Every line loses
``k * length * (water - ambient)`` W, ``k`` from the outer diameter and the
insulation (``loss_per_metre``).

Whether the water moves decides its temperature. A branch that feeds some
rooms carries water only while one of their radiators takes some; with all
their valves shut it stands and cools towards the surroundings with the time
constant of the water and steel in it (``time_constant``, about half an hour
for a bare DN20 pipe). So a shut branch counts only the heat still stored in
it, not the flow temperature for ever. A main line (feeds nothing) moves
while the circuit pump runs and any radiator is open; ``always`` marks a run
that never stands (a bypass, an overflow valve, the primary side, a
circulation pump).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

CIRCUITS = ("heating", "primary", "master", "dhw")
LINES = ("both", "supply", "return")
INSULATION = {"none": 1.0, "thin": 0.4, "good": 0.22}
# Heat transfer of a bare pipe in still air (convection and radiation at
# 20-50 K above the room): about 10 W/(m²·K) of outer surface.
SURFACE_H = 10.0
WATER_HEAT = 4186.0  # J/(kg·K)
STEEL_SHARE = 0.3  # the pipe's own heat capacity, as a share of its water's
MAX_PIPES = 60
DHW_SPREAD = 5.0  # K, circulation return below the boiler when not measured
OPEN_VALVE = 3.0  # % of a fed radiator's valve that moves the water


class PipeError(ValueError):
    """Invalid pipe data."""


def loss_per_metre(diameter_mm: float, insulation: str = "none") -> float:
    """W per metre and kelvin of a line with this outer diameter."""
    return math.pi * diameter_mm / 1000.0 * SURFACE_H * INSULATION.get(insulation, 1.0)


def time_constant(diameter_mm: float, insulation: str = "none") -> float:
    """Seconds standing water in the line takes to lose 63 % of its excess heat."""
    inner = 0.8 * diameter_mm / 1000.0
    water = math.pi / 4 * inner**2 * 1000.0  # kg per metre
    return water * WATER_HEAT * (1 + STEEL_SHARE) / loss_per_metre(diameter_mm, insulation)


def _num(value: Any, lo: float, hi: float, what: str, default: float | None = None) -> float:
    if value in (None, "") and default is not None:
        return default
    try:
        v = float(value)
    except (TypeError, ValueError) as err:
        raise PipeError(what) from err
    if not lo <= v <= hi:
        raise PipeError(what)
    return v


def parse(value: Any) -> list[dict[str, Any]]:
    """Validated pipe runs of the house."""
    if value in (None, ""):
        return []
    if not isinstance(value, list) or len(value) > MAX_PIPES:
        raise PipeError("pipes")
    out: list[dict[str, Any]] = []
    for i, p in enumerate(value):
        if not isinstance(p, Mapping):
            raise PipeError(f"pipe {i}")
        pid = str(p.get("id") or "").strip()
        if not pid or len(pid) > 40 or any(o["id"] == pid for o in out):
            raise PipeError(f"id of pipe {i}")
        circuit = p.get("circuit") or "heating"
        lines = p.get("lines") or "both"
        insulation = p.get("insulation") or "none"
        if circuit not in CIRCUITS or lines not in LINES or insulation not in INSULATION:
            raise PipeError(f"pipe {pid}")
        run: dict[str, Any] = {
            "id": pid,
            "name": str(p.get("name") or "")[:60],
            "room": str(p.get("room") or ""),
            "circuit": circuit,
            "lines": lines,
            "length": _num(p.get("length"), 0.1, 500, f"length of {pid}"),
            "diameter": _num(p.get("diameter"), 6, 160, f"diameter of {pid}", 26.9),
            "insulation": insulation,
            "always": bool(p.get("always", circuit == "primary")),
        }
        feeds = p.get("feeds") or []
        if not isinstance(feeds, list) or len(feeds) > 40:
            raise PipeError(f"rooms fed by {pid}")
        run["feeds"] = [str(f) for f in feeds if f]
        if not run["room"]:
            run["ambient"] = _num(p.get("ambient"), -20, 40, f"surroundings of {pid}", 15.0)
        for key in ("ambient_entity", "supply_entity", "return_entity"):
            if isinstance(p.get(key), str) and p[key].strip():
                run[key] = p[key].strip()
        out.append(run)
    return out


@dataclass(frozen=True)
class Line:
    """One line now: water temperature, heat it gives off and why."""

    pipe: str
    which: str  # supply | return
    water: float | None
    heat: float
    moving: bool


def water_temperature(
    previous: float | None,
    source: float | None,
    ambient: float,
    moving: bool,
    dt: float,
    tau: float,
) -> float | None:
    """The line's water: the source's while it moves, cooling while it stands."""
    if moving:
        return source
    start = previous if previous is not None else ambient
    if source is not None:
        start = min(start, max(source, ambient))  # never warmer than it was fed
    return ambient + (start - ambient) * math.exp(-max(dt, 0.0) / tau)


def moving(run: Mapping[str, Any], *, pump_on: bool | None, open_rooms: Iterable[str]) -> bool:
    """Whether water flows through the run."""
    if run["always"]:
        return True
    if run["circuit"] == "master":
        return pump_on is not False
    if run["circuit"] != "heating":
        return False
    if pump_on is False:
        return False
    open_rooms = set(open_rooms)
    if run["feeds"]:
        return bool(open_rooms & set(run["feeds"]))
    return bool(open_rooms)  # a main line: any radiator open somewhere


def step(
    run: Mapping[str, Any],
    state: dict[str, float | None],
    *,
    supply: float | None,
    ret: float | None,
    ambient: float | None,
    is_moving: bool,
    dt: float,
) -> list[Line]:
    """The run's lines after ``dt`` seconds; ``state`` keeps each line's water."""
    if ambient is None:
        return []
    k = loss_per_metre(run["diameter"], run["insulation"])
    tau = time_constant(run["diameter"], run["insulation"])
    if ret is None and supply is not None and run["circuit"] == "dhw":
        ret = supply - DHW_SPREAD
    out = []
    for which, source in (("supply", supply), ("return", ret)):
        if run["lines"] not in ("both", which):
            continue
        water = water_temperature(state.get(which), source, ambient, is_moving, dt, tau)
        state[which] = water
        heat = 0.0 if water is None else max(k * run["length"] * (water - ambient), 0.0)
        out.append(
            Line(
                run["id"],
                which,
                None if water is None else round(water, 1),
                round(heat, 1),
                is_moving,
            )
        )
    return out


def reason(run: Mapping[str, Any], is_moving: bool, open_fed: Iterable[str]) -> str:
    """Why the water in the run moves or stands."""
    if run["always"]:
        return "always flowing"
    if is_moving:
        fed = sorted(open_fed)
        return f"water flows ({', '.join(fed)} open)" if fed else "water flows (circuit running)"
    if run["circuit"] != "heating":
        return "standing"
    return "standing: every radiator it feeds is shut, the water cools down"
