"""Furniture and fittings on the plan, and what they do to the heat.

The plan editor places furniture per floor (``house.floors[].furniture``):
``{"type", "x", "y", "w", "d", "rot", "h"?}`` with x/y the north-west corner,
w west–east and d north–south in metres, ``rot`` the side its front faces
(0 south, 90 west, 180 north, 270 east: the back is against the opposite
wall). Mostly for orientation; three things matter for the heat:

* A cupboard or a kitchen unit against an outer wall keeps the room air
  from that part of the wall: the still air behind it adds to the inner
  surface resistance. DIN 4108-2 / DIN EN ISO 13788 use R_si = 0.25 m²K/W
  for ordinary furniture, 0.5 behind a free-standing cupboard and 1.0
  behind a built-in one. The wall loses a little less there, but its inner
  surface is colder: the mould check gets a surface "behind" the piece.
* Closed furniture standing on the floor (cupboards, kitchen units, a bath)
  covers floor heating: that part of the floor hardly gives off heat.
* Nothing here is guessed from the furniture alone: it only counts where the
  plan puts a piece inside a room and within ``TOUCH`` of a wall the room's
  heat load has on that side.

Pure Python.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(slots=True, frozen=True)
class Kind:
    w: float  # default width (along its back), m
    d: float  # default depth, m
    h: float  # height, m
    rsi: float = 0.0  # inner surface resistance behind it, m²K/W (0: none)
    cover: float = 0.0  # share of its footprint that covers the floor
    z: float = 0.0  # height above the floor (wall units)
    arm: float = 0.0  # L-shaped (corner) pieces: depth of both arms, m


# Sizes are typical ones; the editor lets each piece be resized.
KINDS: dict[str, Kind] = {
    "stairs": Kind(1.0, 2.8, 0.0),
    "wardrobe": Kind(1.5, 0.6, 2.1, rsi=0.5, cover=1.0),
    "built_in": Kind(1.5, 0.6, 2.4, rsi=1.0, cover=1.0),
    "shelf": Kind(0.9, 0.35, 1.8, rsi=0.25),
    "sideboard": Kind(1.6, 0.45, 0.8, rsi=0.5, cover=1.0),
    "kitchen_base": Kind(0.6, 0.6, 0.9, rsi=0.5, cover=1.0),
    "kitchen_wall": Kind(0.6, 0.35, 0.7, rsi=0.25, z=1.45),
    "kitchen_tall": Kind(0.6, 0.6, 2.1, rsi=1.0, cover=1.0),
    "fridge": Kind(0.6, 0.65, 1.8, rsi=0.5, cover=1.0),
    "stove": Kind(0.6, 0.6, 0.9, rsi=0.5, cover=1.0),
    "sink": Kind(1.2, 0.6, 0.9, rsi=0.5, cover=1.0),
    "table": Kind(1.6, 0.9, 0.75),
    "chair": Kind(0.45, 0.45, 0.9),
    "desk": Kind(1.4, 0.7, 0.75),
    "sofa": Kind(2.2, 0.9, 0.85, rsi=0.25, cover=0.3),
    "armchair": Kind(0.85, 0.85, 0.85),
    "bed": Kind(1.8, 2.0, 0.5, rsi=0.25, cover=0.5),
    "bath": Kind(0.75, 1.7, 0.6, cover=1.0),
    "shower": Kind(0.9, 0.9, 0.05, cover=1.0),
    "wc": Kind(0.4, 0.6, 0.4),
    "basin": Kind(0.6, 0.45, 0.85),
    "washer": Kind(0.6, 0.6, 0.85, rsi=0.5, cover=1.0),
    # Corner pieces: an L along the back and one side (``flip``: the right
    # side instead of the left one, seen from the front).
    "corner_bench": Kind(1.8, 1.4, 0.85, rsi=0.25, cover=0.6, arm=0.5),
    "kitchen_corner": Kind(1.1, 1.1, 0.9, rsi=0.5, cover=1.0, arm=0.6),
    "kitchen_wall_corner": Kind(0.7, 0.7, 0.7, rsi=0.25, z=1.45, arm=0.35),
    "dishwasher": Kind(0.6, 0.6, 0.9, rsi=0.5, cover=1.0),
    "oven_tall": Kind(0.6, 0.6, 2.1, rsi=1.0, cover=1.0),
    "dresser": Kind(0.9, 0.5, 1.0, rsi=0.5, cover=1.0),
    "nightstand": Kind(0.45, 0.4, 0.55),
    "tv_board": Kind(1.8, 0.42, 0.5, rsi=0.25, cover=1.0),
    "tv": Kind(1.25, 0.08, 0.72, z=0.6),
    "coffee_table": Kind(1.1, 0.6, 0.45),
    "bench": Kind(1.6, 0.4, 0.45),
    "piano": Kind(1.5, 0.6, 1.25, rsi=0.5, cover=1.0),
    "plant": Kind(0.5, 0.5, 1.2),
    "rug": Kind(2.0, 1.4, 0.01, cover=0.2),
    "stove_wood": Kind(0.55, 0.5, 1.1),
    "dryer": Kind(0.6, 0.65, 0.85, rsi=0.5, cover=1.0),
    "boiler": Kind(0.45, 0.4, 0.8, z=1.1),
    "workbench": Kind(1.8, 0.7, 0.9, rsi=0.25),
    "car": Kind(1.85, 4.5, 1.5),
}
TOUCH = 0.15  # m: a piece this close to a wall stands against it
RSI_PLAIN = 0.13  # m²K/W, inner surface resistance of a free wall
COORD = 200.0
MAX_FURNITURE = 300
ROTATIONS = (0, 90, 180, 270)
# The side of the room the back of a piece faces, by its front.
_BACK = {0: "N", 90: "E", 180: "S", 270: "W"}


class FurnitureError(ValueError):
    """Bad furniture data (``what`` names the piece)."""


def _num(value: Any, lo: float, hi: float, what: str, default: float | None = None) -> float:
    if value in (None, "") and default is not None:
        return default
    try:
        v = float(value)
    except (TypeError, ValueError) as err:
        raise FurnitureError(what) from err
    if not lo <= v <= hi:
        raise FurnitureError(what)
    return v


def parse(value: Any, fid: str) -> list[dict[str, Any]]:
    """A floor's furniture, validated."""
    if value in (None, ""):
        return []
    if not isinstance(value, list) or len(value) > MAX_FURNITURE:
        raise FurnitureError(f"furniture of {fid}")
    out = []
    for i, f in enumerate(value):
        what = f"furniture {i} of {fid}"
        if not isinstance(f, Mapping) or f.get("type") not in KINDS:
            raise FurnitureError(what)
        kind = KINDS[f["type"]]
        rot = f.get("rot", 0)
        if rot not in ROTATIONS:
            raise FurnitureError(what)
        piece: dict[str, Any] = {
            "type": f["type"],
            "x": round(_num(f.get("x"), -COORD, COORD, what), 3),
            "y": round(_num(f.get("y"), -COORD, COORD, what), 3),
            "w": round(_num(f.get("w"), 0.1, 20, what, kind.w), 3),
            "d": round(_num(f.get("d"), 0.1, 20, what, kind.d), 3),
            "rot": rot,
        }
        if f.get("h") not in (None, ""):
            piece["h"] = round(_num(f["h"], 0.02, 5, what), 3)
        if f["type"] == "stairs" and f.get("parts") not in (None, []):
            piece["parts"] = _parse_parts(f["parts"], what)
        if kind.arm and f.get("flip") is True:
            piece["flip"] = True
        if isinstance(f.get("name"), str) and f["name"].strip():
            piece["name"] = f["name"].strip()[:40]
        out.append(piece)
    return out


MAX_PARTS = 12
PART_KINDS = ("flight", "landing")
RAILS = ("none", "left", "right", "both")
OPEN_CLOSED = ("open", "closed")


def _parse_parts(value: Any, what: str) -> list[dict[str, Any]]:
    """The flights and landings of a staircase (see frontend/furniture.js):
    direction up in degrees, length and width in m, a landing's height, a
    shift to the side, an own start (relative to the piece), its railing and
    whether it is open or closed below and above."""
    if not isinstance(value, list) or len(value) > MAX_PARTS:
        raise FurnitureError(what)
    out = []
    for j, s in enumerate(value):
        w = f"{what}, part {j}"
        if not isinstance(s, Mapping) or s.get("kind") not in PART_KINDS:
            raise FurnitureError(w)
        part: dict[str, Any] = {
            "kind": s["kind"],
            "dir": round(_num(s.get("dir"), -360, 360, w, 0.0) % 360, 1),
            "len": round(_num(s.get("len"), 0.2, 12, w), 3),
            "width": round(_num(s.get("width"), 0.4, 6, w), 3),
        }
        for key, lo, hi in (
            ("z", 0.0, 8.0),
            ("side", -6.0, 6.0),
            ("sx", -COORD, COORD),
            ("sy", -COORD, COORD),
        ):
            if s.get(key) not in (None, ""):
                part[key] = round(_num(s[key], lo, hi, w), 3)
        if ("sx" in part) != ("sy" in part):
            raise FurnitureError(w)
        if part["kind"] == "flight":
            part.pop("z", None)
        for key, allowed, default in (
            ("rail", RAILS, "none"),
            ("below", OPEN_CLOSED, "closed"),
            ("above", OPEN_CLOSED, "open"),
        ):
            v = s.get(key, default)
            if v not in allowed:
                raise FurnitureError(w)
            part[key] = v
        out.append(part)
    return out


def _inside(p: Mapping[str, Any], q: list[float]) -> bool:
    cx, cy = p["x"] + p["w"] / 2, p["y"] + p["d"] / 2
    return q[0] <= cx <= q[0] + q[2] and q[1] <= cy <= q[1] + q[3]


def _height(p: Mapping[str, Any]) -> float:
    return p.get("h", KINDS[p["type"]].h)


def in_room(room: Mapping[str, Any], house: Mapping[str, Any]) -> list[tuple[dict, list[float]]]:
    """The pieces standing in the room, each with the rectangle it is in."""
    layout = room.get("layout") or {}
    rects = layout.get("rects") or []
    if not rects:
        return []
    floor = next((f for f in house.get("floors") or () if f["id"] == layout.get("floor")), None)
    out = []
    for p in (floor or {}).get("furniture") or ():
        q = next((q for q in rects if _inside(p, q)), None)
        if q is not None:
            out.append((p, q))
    return out


def against(room: Mapping[str, Any], house: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Pieces with their back against a wall of the room: side, covered area
    (length along the wall × height) and the surface resistance behind it."""
    out = []
    for p, q in in_room(room, house):
        kind = KINDS[p["type"]]
        if kind.rsi <= 0 or _height(p) <= 0:
            continue
        side = _BACK[p["rot"]]
        gap = {
            "N": p["y"] - q[1],
            "S": q[1] + q[3] - (p["y"] + p["d"]),
            "W": p["x"] - q[0],
            "E": q[0] + q[2] - (p["x"] + p["w"]),
        }[side]
        if gap > TOUCH:
            continue
        length = p["w"] if side in ("N", "S") else p["d"]
        out.append(
            {
                "type": p["type"],
                "name": p.get("name", ""),
                "side": side,
                "area": length * _height(p),
                "rsi": kind.rsi,
            }
        )
    return out


def floor_cover(room: Mapping[str, Any], house: Mapping[str, Any]) -> float:
    """m² of the room's floor under closed furniture."""
    return round(sum(footprint(p) * KINDS[p["type"]].cover for p, _ in in_room(room, house)), 2)


def footprint(p: Mapping[str, Any]) -> float:
    """m² a piece stands on; an L-shaped one only its two arms."""
    arm = KINDS[p["type"]].arm
    if not arm:
        return p["w"] * p["d"]
    length, depth = (p["w"], p["d"]) if p["rot"] % 180 == 0 else (p["d"], p["w"])
    a = min(arm, length, depth)
    return length * a + a * max(0.0, depth - a)


def covered_u(u: float, rsi: float) -> float:
    """U of a wall behind furniture: the still air adds ``rsi`` - 0.13."""
    return 1.0 / (1.0 / u + max(0.0, rsi - RSI_PLAIN))


def covers(
    room: Mapping[str, Any], house: Mapping[str, Any], walls: Mapping[str, tuple[str, float]]
) -> dict[str, list[dict[str, Any]]]:
    """The pieces in front of each wall element: ``walls`` maps an element id
    to (side, net area) for the walls that are colder behind; a piece goes to
    the largest wall on its side, its area capped at what is left of it."""
    out: dict[str, list[dict[str, Any]]] = {}
    left = {eid: area for eid, (_, area) in walls.items()}
    for piece in against(room, house):
        on = [eid for eid, (side, _) in walls.items() if side == piece["side"]]
        if not on:
            continue
        eid = max(on, key=lambda e: left[e])
        area = min(piece["area"], left[eid])
        if area <= 0.01:
            continue
        left[eid] -= area
        out.setdefault(eid, []).append({**piece, "area": round(area, 2)})
    return out
