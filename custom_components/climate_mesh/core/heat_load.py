"""Room heat load, simplified after EN 12831-1.

Transmission: every element of the room's envelope loses U × A × (θi − θj)
to what lies behind it (outdoors, the ground, an unheated space, a fixed
temperature or another room). Exterior elements get a thermal-bridge
surcharge ΔU. Ventilation: 0.34 Wh/(m³·K) × air changes per hour × volume ×
(θi − θe).

U values come from the house's constructions: either a value the user knows
(a window's Uw) or layers (thickness / λ) plus the surface resistances of
EN ISO 6946. Extra layers on a known value (insulation laid behind a window
shutter) add their resistance to 1/U.

Pure Python: the coordinator feeds it live temperatures, the panel's editor
asks it for previews.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from . import furniture, pipes

AIR_HEAT = 0.34  # Wh/(m³·K): heat capacity of air per hour

KINDS = ("wall", "window", "door", "ceiling", "floor", "roof")
ADJACENT = ("outside", "ground", "unheated", "fixed", "room")
# Inner surface resistance by direction of heat flow (EN ISO 6946), m²K/W.
RSI = {"wall": 0.13, "window": 0.13, "door": 0.13, "ceiling": 0.10, "roof": 0.10, "floor": 0.17}
RSE_OUTSIDE = 0.04

DEFAULT_HOUSE: dict[str, Any] = {
    "design_outdoor": -12.0,  # Norm-Außentemperatur
    "ground": 10.0,  # soil under the house, all year
    "bridge": 0.10,  # thermal-bridge surcharge on exterior elements, W/(m²K)
    "unheated": 0.5,  # temperature factor b of unheated spaces
    "constructions": [],
}
DEFAULT_DESIGN_INSIDE = 20.0
DEFAULT_AIR_CHANGE = 0.5

# Materials: thermal conductivity λ in W/(m·K), or a fixed resistance R
# (air layers). The panel names them; ``custom`` takes the user's λ.
MATERIALS: dict[str, dict[str, float]] = {
    "plaster_inside": {"lambda": 0.70},
    "plaster_outside": {"lambda": 0.87},
    "brick_solid": {"lambda": 0.80},
    "brick_hollow_old": {"lambda": 0.50},
    "brick_insulating": {"lambda": 0.15},
    "wood_wool_board": {"lambda": 0.09},
    "concrete": {"lambda": 2.30},
    "screed": {"lambda": 1.40},
    "fill": {"lambda": 0.25},
    "wood": {"lambda": 0.13},
    "gypsum_board": {"lambda": 0.25},
    "mineral_wool": {"lambda": 0.040},
    "eps": {"lambda": 0.035},
    "xps": {"lambda": 0.035},
    "wood_fibre": {"lambda": 0.045},
    "air_layer": {"r": 0.17},
    # Older and newer masonry and insulation for the templates by decade.
    "natural_stone": {"lambda": 1.70},
    "pumice_block": {"lambda": 0.40},
    "concrete_block": {"lambda": 0.90},
    "brick_porous_1980": {"lambda": 0.25},
    "brick_insulating_1990": {"lambda": 0.20},
    "brick_filled": {"lambda": 0.08},
    "aerated_concrete": {"lambda": 0.12},
    "sand_lime": {"lambda": 0.99},
    "timber_frame_wool": {"lambda": 0.050},
    "pur": {"lambda": 0.025},
    "clay": {"lambda": 0.90},
    "custom": {},
}

# Starting points for the editor; the user adapts thicknesses.
TEMPLATES: dict[str, dict[str, Any]] = {
    "ext_wall_brick_wwb": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "brick_hollow_old", "d": 300},
            {"material": "wood_wool_board", "d": 50},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "int_wall_hollow_brick": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "brick_hollow_old", "d": 120},
            {"material": "plaster_inside", "d": 15},
        ],
    },
    "timber_joist_ceiling": {
        "kind": "ceiling",
        "layers": [
            {"material": "wood", "d": 24},
            {"material": "fill", "d": 80},
            {"material": "wood", "d": 24},
            {"material": "plaster_inside", "d": 20},
        ],
    },
    "window_wood_1960": {"kind": "window", "u": 2.8, "g": 0.75, "layers": []},
    "window_wood_1960_wool": {
        "kind": "window",
        "u": 2.8,
        "g": 0.75,
        "layers": [
            {"material": "air_layer", "d": 30},
            {"material": "mineral_wool", "d": 30},
        ],
    },
    "window_double_glazing": {"kind": "window", "u": 1.3, "g": 0.6, "layers": []},
    "door_wood_old": {"kind": "door", "u": 3.0, "layers": []},
    # Wooden balcony door with coupled sashes, like the windows of the time.
    "balcony_door_wood_1960": {"kind": "door", "u": 2.9, "glazed": True, "g": 0.75, "layers": []},
    # Uninsulated glass blocks, set like a window (DIN 4108-4: about 3.5).
    "glass_block": {"kind": "window", "u": 3.5, "g": 0.5, "layers": []},
    "slab_concrete": {
        "kind": "floor",
        "layers": [
            {"material": "screed", "d": 50},
            {"material": "concrete", "d": 160},
        ],
    },
    # By decade (typical for Austria and Germany; adapt the thicknesses).
    "wall_pre1900_stone": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "natural_stone", "d": 600},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "wall_1900_solid_brick_45": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "brick_solid", "d": 450},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "wall_1950_solid_brick_38": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "brick_solid", "d": 380},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "wall_1950_pumice_30": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "pumice_block", "d": 300},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "wall_1960_hollow_brick_30": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "brick_hollow_old", "d": 300},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "wall_1960_concrete_block_25": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "concrete_block", "d": 250},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "wall_1970_concrete_wwb": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "concrete", "d": 200},
            {"material": "wood_wool_board", "d": 50},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "wall_1970_timber_prefab": {
        "kind": "wall",
        "layers": [
            {"material": "gypsum_board", "d": 13},
            {"material": "timber_frame_wool", "d": 80},
            {"material": "wood", "d": 19},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "wall_1980_porous_brick_38": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "brick_porous_1980", "d": 380},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "wall_1980_brick_eps_6": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "brick_hollow_old", "d": 250},
            {"material": "eps", "d": 60},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "wall_1990_insulating_brick_38": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "brick_insulating_1990", "d": 380},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "wall_2000_aerated_365": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "aerated_concrete", "d": 365},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "wall_2000_brick_eps_12": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "brick_hollow_old", "d": 250},
            {"material": "eps", "d": 120},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "wall_2010_brick_eps_16": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "brick_insulating", "d": 250},
            {"material": "eps", "d": 160},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "wall_2010_sand_lime_eps_20": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "sand_lime", "d": 175},
            {"material": "eps", "d": 200},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "wall_2010_timber_frame_24": {
        "kind": "wall",
        "layers": [
            {"material": "gypsum_board", "d": 13},
            {"material": "timber_frame_wool", "d": 240},
            {"material": "wood_fibre", "d": 60},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "wall_2015_filled_brick_50": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "brick_filled", "d": 500},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "wall_passive_brick_eps_30": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "brick_hollow_old", "d": 250},
            {"material": "eps", "d": 300},
            {"material": "plaster_outside", "d": 20},
        ],
    },
    "wall_basement_concrete": {
        "kind": "wall",
        "layers": [{"material": "plaster_inside", "d": 15}, {"material": "concrete", "d": 300}],
    },
    "wall_basement_concrete_xps": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "concrete", "d": 250},
            {"material": "xps", "d": 120},
        ],
    },
    "int_wall_solid_brick_25": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "brick_solid", "d": 250},
            {"material": "plaster_inside", "d": 15},
        ],
    },
    "int_wall_drywall": {
        "kind": "wall",
        "layers": [
            {"material": "gypsum_board", "d": 25},
            {"material": "mineral_wool", "d": 50},
            {"material": "gypsum_board", "d": 25},
        ],
    },
    "int_wall_timber_clay": {
        "kind": "wall",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "wood", "d": 20},
            {"material": "clay", "d": 120},
            {"material": "plaster_inside", "d": 15},
        ],
    },
    "ceiling_1970_concrete_attic": {
        "kind": "ceiling",
        "layers": [
            {"material": "concrete", "d": 160},
            {"material": "eps", "d": 50},
            {"material": "screed", "d": 40},
        ],
    },
    "ceiling_attic_wool_20": {
        "kind": "ceiling",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "concrete", "d": 160},
            {"material": "mineral_wool", "d": 200},
        ],
    },
    "ceiling_timber_joist_wool": {
        "kind": "ceiling",
        "layers": [
            {"material": "gypsum_board", "d": 13},
            {"material": "timber_frame_wool", "d": 200},
            {"material": "wood", "d": 24},
        ],
    },
    "roof_1960_uninsulated": {
        "kind": "roof",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "wood", "d": 24},
            {"material": "air_layer", "d": 30},
        ],
    },
    "roof_1980_wool_10": {
        "kind": "roof",
        "layers": [
            {"material": "gypsum_board", "d": 13},
            {"material": "timber_frame_wool", "d": 100},
            {"material": "wood", "d": 24},
        ],
    },
    "roof_2000_wool_18": {
        "kind": "roof",
        "layers": [
            {"material": "gypsum_board", "d": 13},
            {"material": "timber_frame_wool", "d": 180},
            {"material": "wood_fibre", "d": 22},
        ],
    },
    "roof_2015_wool_28": {
        "kind": "roof",
        "layers": [
            {"material": "gypsum_board", "d": 13},
            {"material": "timber_frame_wool", "d": 240},
            {"material": "wood_fibre", "d": 60},
        ],
    },
    "roof_flat_1970": {
        "kind": "roof",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "concrete", "d": 180},
            {"material": "eps", "d": 50},
        ],
    },
    "roof_flat_2010": {
        "kind": "roof",
        "layers": [
            {"material": "plaster_inside", "d": 15},
            {"material": "concrete", "d": 200},
            {"material": "pur", "d": 200},
        ],
    },
    "floor_basement_1980_eps_3": {
        "kind": "floor",
        "layers": [
            {"material": "screed", "d": 50},
            {"material": "eps", "d": 30},
            {"material": "concrete", "d": 160},
        ],
    },
    "floor_basement_insulated_10": {
        "kind": "floor",
        "layers": [
            {"material": "screed", "d": 60},
            {"material": "eps", "d": 100},
            {"material": "concrete", "d": 180},
        ],
    },
    "floor_slab_2010_xps": {
        "kind": "floor",
        "layers": [
            {"material": "screed", "d": 60},
            {"material": "eps", "d": 60},
            {"material": "concrete", "d": 250},
            {"material": "xps", "d": 140},
        ],
    },
    "floor_timber_old": {
        "kind": "floor",
        "layers": [
            {"material": "wood", "d": 24},
            {"material": "air_layer", "d": 30},
            {"material": "fill", "d": 100},
        ],
    },
    "window_single_wood": {"kind": "window", "u": 5.0, "g": 0.85, "layers": []},
    "window_box_wood": {"kind": "window", "u": 2.5, "g": 0.75, "layers": []},
    "window_1970_insulating_glass": {"kind": "window", "u": 3.0, "g": 0.76, "layers": []},
    "window_1980_pvc": {"kind": "window", "u": 2.7, "g": 0.75, "layers": []},
    "window_1995_low_e": {"kind": "window", "u": 1.6, "g": 0.63, "layers": []},
    "window_2010_triple": {"kind": "window", "u": 0.9, "g": 0.52, "layers": []},
    "window_passive": {"kind": "window", "u": 0.7, "g": 0.5, "layers": []},
    "roof_window_1985": {"kind": "window", "u": 2.8, "g": 0.7, "layers": []},
    "roof_window_2010": {"kind": "window", "u": 1.3, "g": 0.55, "layers": []},
    "door_1980_entrance": {"kind": "door", "u": 2.5, "glazed": False, "layers": []},
    "door_2000_entrance": {"kind": "door", "u": 1.6, "glazed": False, "layers": []},
    "door_2015_entrance": {"kind": "door", "u": 1.1, "glazed": False, "layers": []},
    "balcony_door_1980_pvc": {"kind": "door", "u": 2.8, "glazed": True, "g": 0.75, "layers": []},
    "balcony_door_2000": {"kind": "door", "u": 1.5, "glazed": True, "g": 0.62, "layers": []},
    "balcony_door_2010_triple": {"kind": "door", "u": 1.0, "glazed": True, "g": 0.52, "layers": []},
    "door_inner_wood": {"kind": "door", "u": 2.0, "glazed": False, "layers": []},
}

MAX_CONSTRUCTIONS = 64
MAX_ELEMENTS = 80
MAX_LAYERS = 12
MAX_FLOORS = 8
MAX_SPACES = 16
MAX_RECTS = 16
MAX_OPENINGS = 12  # windows and doors of a space (no room, so not in the load)
SIDES = ("N", "E", "S", "W")
OPENING_KINDS = ("window", "door")
ROOF_AXES = ("NS", "EW")
# Confirmed plan values: "<rect><side>" a wall edge that stays where it is,
# "<rect>w"/"<rect>d" a measured width (west–east) or depth (north–south).
_FIXED = re.compile(r"^(\d{1,2})([NESWwd])$")
REFS = ("start", "end")  # an opening measured from the west/north or east/south corner
COORD = 100.0  # metres from the plan's origin, either way
_ID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


class HeatLoadError(ValueError):
    """Data the calculation refuses; ``code`` names the problem for the panel."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


# --- Parsing ------------------------------------------------------------------


def _num(value: Any, lo: float, hi: float, what: str, default: float | None = None) -> float:
    if value is None or value == "":
        if default is None:
            raise HeatLoadError("missing", what)
        return default
    try:
        v = float(value)
    except (TypeError, ValueError) as err:
        raise HeatLoadError("not_a_number", what) from err
    if not math.isfinite(v) or not lo <= v <= hi:
        raise HeatLoadError("out_of_range", f"{what} {lo}…{hi}")
    return v


def _opt(value: Any, lo: float, hi: float, what: str) -> float | None:
    if value is None or value == "":
        return None
    return _num(value, lo, hi, what)


def _id(value: Any, what: str) -> str:
    if not isinstance(value, str) or not _ID.match(value):
        raise HeatLoadError("bad_id", what)
    return value


def _name(value: Any) -> str:
    return str(value or "").strip()[:60]


def parse_house(data: Mapping[str, Any] | None) -> dict[str, Any]:
    """Validated house-wide data; missing values get the defaults."""
    data = data or {}
    out = {
        "design_outdoor": _num(
            data.get("design_outdoor"), -40, 10, "design_outdoor", DEFAULT_HOUSE["design_outdoor"]
        ),
        "ground": _num(data.get("ground"), -5, 20, "ground", DEFAULT_HOUSE["ground"]),
        "bridge": _num(data.get("bridge"), 0, 0.5, "bridge", DEFAULT_HOUSE["bridge"]),
        "unheated": _num(data.get("unheated"), 0, 1, "unheated", DEFAULT_HOUSE["unheated"]),
        "constructions": [],
        "floors": _parse_floors(data.get("floors")),
    }
    # The plan's "north" turned from true north, degrees clockwise (sun only).
    if (north := _opt(data.get("north"), -180, 180, "north")) is not None and north:
        out["north"] = north
    # Ground level outside, metres above the lowest floor's floor (3D only).
    if (terrain := _opt(data.get("terrain"), -1, 15, "terrain")) is not None:
        out["terrain"] = terrain
    roof = _parse_roof(data.get("roof"))
    if roof:
        out["roof"] = roof
    try:
        runs = pipes.parse(data.get("pipes"))
    except pipes.PipeError as err:
        raise HeatLoadError("bad_pipe", str(err)) from err
    if runs:
        out["pipes"] = runs
    constructions = data.get("constructions") or []
    if not isinstance(constructions, list) or len(constructions) > MAX_CONSTRUCTIONS:
        raise HeatLoadError("too_many", "constructions")
    seen: set[str] = set()
    for i, c in enumerate(constructions):
        if not isinstance(c, Mapping):
            raise HeatLoadError("invalid", f"construction {i}")
        cid = _id(c.get("id"), f"construction {i}")
        if cid in seen:
            raise HeatLoadError("duplicate_id", cid)
        seen.add(cid)
        kind = c.get("kind")
        if kind not in KINDS:
            raise HeatLoadError("bad_kind", cid)
        layers = c.get("layers") or []
        if not isinstance(layers, list) or len(layers) > MAX_LAYERS:
            raise HeatLoadError("too_many", f"layers of {cid}")
        parsed_layers = [_parse_layer(layer, cid) for layer in layers]
        u = _opt(c.get("u"), 0.05, 10, f"U of {cid}")
        if u is None and not parsed_layers:
            raise HeatLoadError("no_u", cid)
        parsed = {
            "id": cid,
            "name": _name(c.get("name")) or cid,
            "kind": kind,
            "u": u,
            "layers": parsed_layers,
        }
        # Total solar energy transmittance of a window's glazing (core/solar.py).
        # A balcony or patio door can be marked as glazed (sun, 3D glass).
        if kind == "door" and isinstance(c.get("glazed"), bool):
            parsed["glazed"] = c["glazed"]
        glass = kind == "window" or (kind == "door" and c.get("glazed") is not False)
        if glass and (g := _opt(c.get("g"), 0.05, 1, f"g of {cid}")) is not None:
            parsed["g"] = g
        out["constructions"].append(parsed)
    return out


def _rects(value: Any, what: str) -> list[list[float]]:
    """Rectangles ``[x, y, width, depth]`` in metres (x east, y south)."""
    if not isinstance(value, list) or not 0 < len(value) <= MAX_RECTS:
        raise HeatLoadError("bad_layout", what)
    out = []
    for r in value:
        if not isinstance(r, list | tuple) or len(r) != 4:
            raise HeatLoadError("bad_layout", what)
        x = _num(r[0], -COORD, COORD, what)
        y = _num(r[1], -COORD, COORD, what)
        out.append([x, y, _num(r[2], 0.05, 50, what), _num(r[3], 0.05, 50, what)])
    return out


def _parse_floors(value: Any) -> list[dict[str, Any]]:
    """Floors of the plan: order (bottom first), outer wall thickness and the
    spaces that are no ClimateMesh room (garage, boiler room, stairs)."""
    if value in (None, ""):
        return []
    if not isinstance(value, list) or len(value) > MAX_FLOORS:
        raise HeatLoadError("too_many", "floors")
    out: list[dict[str, Any]] = []
    for i, f in enumerate(value):
        if not isinstance(f, Mapping):
            raise HeatLoadError("invalid", f"floor {i}")
        fid = _id(f.get("id"), f"floor {i}")
        if any(o["id"] == fid for o in out):
            raise HeatLoadError("duplicate_id", fid)
        spaces = f.get("spaces") or []
        if not isinstance(spaces, list) or len(spaces) > MAX_SPACES:
            raise HeatLoadError("too_many", f"spaces of {fid}")
        floor: dict[str, Any] = {
            "id": fid,
            "name": _name(f.get("name")) or fid,
            "wall": _num(f.get("wall"), 0, 1, f"wall of {fid}", 0.3),
            "spaces": [_parse_space(sp, fid) for sp in spaces if isinstance(sp, Mapping)],
        }
        try:
            pieces = furniture.parse(f.get("furniture"), fid)
        except furniture.FurnitureError as err:
            raise HeatLoadError("bad_layout", str(err)) from err
        if pieces:
            floor["furniture"] = pieces
        # A building plan under the editor's drawing (plan_images.py):
        # north-west corner, width in metres, opacity.
        if isinstance(u := f.get("underlay"), Mapping):
            floor["underlay"] = {
                "x": _num(u.get("x"), -COORD, COORD, f"plan image of {fid}", 0),
                "y": _num(u.get("y"), -COORD, COORD, f"plan image of {fid}", 0),
                "w": _num(u.get("w"), 0.5, 500, f"plan image width of {fid}", 20),
                "opacity": _num(u.get("opacity"), 0.05, 1, f"plan image of {fid}", 0.5),
            }
        # Height of the walls in the 3D view when it differs from the rooms'
        # (knee walls under a roof); the rooms' own height otherwise.
        height = _opt(f.get("height"), 0.3, 8, f"height of {fid}")
        if height is not None:
            floor["height"] = height
        out.append(floor)
    return out


def _parse_space(sp: Mapping[str, Any], fid: str) -> dict[str, Any]:
    """A part of the floor that is no room: drawn, never calculated."""
    out: dict[str, Any] = {
        "name": _name(sp.get("name")),
        "rects": _rects(sp.get("rects"), f"space of {fid}"),
    }
    height = _opt(sp.get("height"), 0.3, 8, f"space height of {fid}")
    if height is not None:
        out["height"] = height
    openings = sp.get("openings") or []
    if not isinstance(openings, list) or len(openings) > MAX_OPENINGS:
        raise HeatLoadError("too_many", f"openings of a space of {fid}")
    parsed = []
    for o in openings:
        if not isinstance(o, Mapping) or o.get("kind") not in OPENING_KINDS:
            raise HeatLoadError("bad_layout", f"opening of a space of {fid}")
        if o.get("side") not in SIDES:
            raise HeatLoadError("bad_side", f"opening of a space of {fid}")
        op: dict[str, Any] = {
            "kind": o["kind"],
            "side": o["side"],
            "width": _num(o.get("width"), 0.1, 20, f"opening width in {fid}"),
            "height": _num(o.get("height"), 0.1, 8, f"opening height in {fid}"),
        }
        at = _opt(o.get("at"), 0, 50, f"opening position in {fid}")
        if at is not None:
            op["at"] = at
        _opening_pin(o, op, f"opening of a space of {fid}")
        parsed.append(op)
    if parsed:
        out["openings"] = parsed
    if fixed := _fixed(sp.get("fixed"), out["rects"], f"space of {fid}"):
        out["fixed"] = fixed
    return out


def _parse_roof(value: Any) -> dict[str, Any] | None:
    """Gable roof over the top floor, for the 3D view only: the ridge runs
    along ``axis`` at ``ridge`` (x for NS, y for EW) ``top`` metres above the
    top floor; ``rect`` is the covered area, the plan's extent when absent."""
    if value in (None, ""):
        return None
    if not isinstance(value, Mapping) or value.get("axis") not in ROOF_AXES:
        raise HeatLoadError("bad_layout", "roof")
    out: dict[str, Any] = {
        "axis": value["axis"],
        "ridge": _num(value.get("ridge"), -COORD, COORD, "roof ridge"),
        "top": _num(value.get("top"), 0.3, 20, "roof top"),
        "pitch": _num(value.get("pitch"), 0, 75, "roof pitch"),
        "overhang": _num(value.get("overhang"), 0, 3, "roof overhang", 0.5),
    }
    if value.get("rect") not in (None, ""):
        rects = _rects([value.get("rect")], "roof")
        out["rect"] = rects[0]
    return out


def _fixed(value: Any, rects: list[list[float]], what: str) -> list[str]:
    if value in (None, ""):
        return []
    if not isinstance(value, list):
        raise HeatLoadError("bad_layout", what)
    out = set()
    for v in value:
        m = _FIXED.match(v) if isinstance(v, str) else None
        if not m or int(m.group(1)) >= len(rects):
            raise HeatLoadError("bad_layout", what)
        out.add(v)
    return sorted(out)


def _opening_pin(o: Mapping[str, Any], out: dict[str, Any], what: str) -> None:
    """Where an opening was measured from and whether that is confirmed."""
    if o.get("ref") not in (None, ""):
        if o["ref"] not in REFS:
            raise HeatLoadError("bad_layout", what)
        out["ref"] = o["ref"]
    if o.get("fixed"):
        out["fixed"] = True


def _parse_layout(value: Any) -> dict[str, Any] | None:
    """Where the room lies on the plan; a floor that is gone hides it."""
    if value in (None, ""):
        return None
    if not isinstance(value, Mapping):
        raise HeatLoadError("bad_layout", "layout")
    out = {
        "floor": _id(value.get("floor"), "layout floor"),
        "rects": _rects(value.get("rects"), "layout"),
    }
    if fixed := _fixed(value.get("fixed"), out["rects"], "layout"):
        out["fixed"] = fixed
    return out


def _parse_layer(layer: Any, cid: str) -> dict[str, Any]:
    if not isinstance(layer, Mapping):
        raise HeatLoadError("invalid", f"layer of {cid}")
    material = layer.get("material")
    if material not in MATERIALS:
        raise HeatLoadError("bad_material", f"{cid}: {material}")
    d = _num(layer.get("d"), 1, 2000, f"thickness in {cid}")
    out: dict[str, Any] = {"material": material, "d": d}
    lam = _opt(layer.get("lambda"), 0.01, 5, f"λ in {cid}")
    if material == "custom" and lam is None:
        raise HeatLoadError("missing", f"λ in {cid}")
    if lam is not None and lam != MATERIALS[material].get("lambda"):
        out["lambda"] = lam
    return out


def parse_room(data: Mapping[str, Any] | None, house: Mapping[str, Any]) -> dict[str, Any]:
    """Validated heat-load data of one room."""
    data = data or {}
    kinds = {c["id"]: c["kind"] for c in house["constructions"]}
    constructions = set(kinds)
    out: dict[str, Any] = {
        "design_temp": _opt(data.get("design_temp"), 5, 30, "design_temp"),
        "area": _num(data.get("area"), 0.5, 500, "area"),
        "height": _num(data.get("height"), 1.5, 10, "height"),
        "air_change": _num(data.get("air_change"), 0, 5, "air_change", DEFAULT_AIR_CHANGE),
        "elements": [],
    }
    if (layout := _parse_layout(data.get("layout"))) is not None:
        out["layout"] = layout
    elements = data.get("elements") or []
    if not isinstance(elements, list) or len(elements) > MAX_ELEMENTS:
        raise HeatLoadError("too_many", "elements")
    ids: set[str] = set()
    for i, e in enumerate(elements):
        if not isinstance(e, Mapping):
            raise HeatLoadError("invalid", f"element {i}")
        eid = _id(e.get("id"), f"element {i}")
        if eid in ids:
            raise HeatLoadError("duplicate_id", eid)
        ids.add(eid)
        construction = e.get("construction")
        if construction not in constructions:
            raise HeatLoadError("unknown_construction", eid)
        adjacent = e.get("adjacent", "outside")
        if adjacent not in ADJACENT:
            raise HeatLoadError("bad_adjacent", eid)
        el: dict[str, Any] = {
            "id": eid,
            "name": _name(e.get("name")),
            "construction": construction,
            "adjacent": adjacent,
            "count": int(_num(e.get("count"), 1, 50, f"count of {eid}", 1)),
        }
        area = _opt(e.get("area"), 0.01, 500, f"area of {eid}")
        width = _opt(e.get("width"), 0.05, 50, f"width of {eid}")
        height = _opt(e.get("height"), 0.05, 20, f"height of {eid}")
        # A wall without a height reaches from floor to ceiling.
        wall_height = height is None and kinds[construction] == "wall"
        if area is None and (width is None or (height is None and not wall_height)):
            raise HeatLoadError("no_area", eid)
        if area is None:
            el["width"] = width
            if height is not None:
                el["height"] = height
        else:
            el["area"] = area
        if adjacent == "room":
            el["room"] = str(e.get("room") or "")
            if not el["room"]:
                raise HeatLoadError("no_room", eid)
            # Design temperature of that side, e.g. a cold attic room.
            if e.get("temperature") not in (None, ""):
                el["temperature"] = _num(e.get("temperature"), -30, 40, f"temperature of {eid}")
        if adjacent == "fixed":
            el["temperature"] = _num(e.get("temperature"), -30, 40, f"temperature of {eid}")
        if adjacent == "unheated" and e.get("factor") not in (None, ""):
            el["factor"] = _num(e.get("factor"), 0, 1, f"factor of {eid}")
        if e.get("within"):
            el["within"] = str(e["within"])
        # Position on the plan: the wall's side and the centre along it, in
        # metres from the room's west (north) edge.
        if e.get("side") not in (None, ""):
            if e["side"] not in SIDES:
                raise HeatLoadError("bad_side", eid)
            el["side"] = e["side"]
        if (at := _opt(e.get("at"), 0, 50, f"position of {eid}")) is not None:
            el["at"] = at
        _opening_pin(e, el, eid)
        out["elements"].append(el)
    for el in out["elements"]:
        if "within" in el and (el["within"] not in ids or el["within"] == el["id"]):
            raise HeatLoadError("bad_within", el["id"])
    return out


# --- U values -----------------------------------------------------------------


def layer_resistance(layer: Mapping[str, Any]) -> float:
    material = MATERIALS.get(layer["material"], {})
    if "r" in material and "lambda" not in layer:
        return material["r"]
    lam = layer.get("lambda", material.get("lambda"))
    return (layer["d"] / 1000.0) / lam if lam else 0.0


def u_value(construction: Mapping[str, Any], exterior: bool = True) -> float:
    """U in W/(m²K). ``exterior``: the far side is outdoors (or the ground)."""
    layers = sum(layer_resistance(layer) for layer in construction.get("layers", []))
    if construction.get("u"):
        return 1.0 / (1.0 / construction["u"] + layers)
    rsi = RSI.get(construction.get("kind", "wall"), 0.13)
    rse = RSE_OUTSIDE if exterior else rsi
    return 1.0 / (rsi + layers + rse)


# --- Calculation --------------------------------------------------------------


@dataclass(slots=True)
class ElementResult:
    id: str
    name: str
    construction: str
    kind: str
    adjacent: str
    area: float  # net, after the openings inside it
    u: float  # incl. thermal-bridge surcharge
    temperature: float  # behind the element
    loss: float  # W
    # Furniture against it: {type, name, area, rsi, u} (core/furniture.py).
    covered: list[dict[str, Any]] = field(default_factory=list)


@dataclass(slots=True)
class HeatLoadResult:
    inside: float
    outdoor: float
    volume: float
    transmission: float  # W
    ventilation: float  # W
    elements: list[ElementResult] = field(default_factory=list)
    # Coefficients for comparing with a measurement, W/K:
    h_outside: float = 0.0  # to the outdoor temperature: outside, b × unheated
    h_ventilation: float = 0.0
    h_rooms: dict[str, float] = field(default_factory=dict)  # per neighbour room
    h_other: float = 0.0  # ground and fixed temperatures
    floor_covered: float = 0.0  # m² of floor under closed furniture

    @property
    def total(self) -> float:
        return self.transmission + self.ventilation

    def as_dict(self) -> dict[str, Any]:
        return {
            "inside": round(self.inside, 1),
            "outdoor": round(self.outdoor, 1),
            "volume": round(self.volume, 1),
            "total": round(self.total),
            "transmission": round(self.transmission),
            "ventilation": round(self.ventilation),
            "h_outside": round(self.h_outside, 2),
            "h_ventilation": round(self.h_ventilation, 2),
            "h_rooms": {k: round(v, 2) for k, v in self.h_rooms.items()},
            "h_other": round(self.h_other, 2),
            "floor_covered": self.floor_covered,
            "elements": [
                {
                    "id": e.id,
                    "name": e.name,
                    "construction": e.construction,
                    "kind": e.kind,
                    "adjacent": e.adjacent,
                    "area": round(e.area, 2),
                    "u": round(e.u, 3),
                    "temperature": round(e.temperature, 1),
                    "loss": round(e.loss),
                    **({"covered": e.covered} if e.covered else {}),
                }
                for e in self.elements
            ],
        }


def gross_area(el: Mapping[str, Any], room_height: float) -> float:
    """Area before the openings inside it; a wall without height is room high."""
    one = el["area"] if "area" in el else el["width"] * el.get("height", room_height)
    return one * el.get("count", 1)


def calculate(
    room: Mapping[str, Any],
    house: Mapping[str, Any],
    inside: float,
    outdoor: float,
    room_temps: Mapping[str, float | None],
    design: bool = False,
) -> HeatLoadResult:
    """Heat loss of ``room`` at ``inside`` / ``outdoor`` (°C).

    ``room_temps``: temperatures of the neighbour rooms the elements name;
    a neighbour without one counts as being at ``inside`` (no flow). With
    ``design`` an element's own design temperature of its neighbour wins.
    """
    constructions = {c["id"]: c for c in house["constructions"]}
    openings: dict[str, float] = {}
    for el in room["elements"]:
        if "within" in el:
            openings[el["within"]] = openings.get(el["within"], 0.0) + gross_area(
                el, room["height"]
            )
    volume = room["area"] * room["height"]
    h_vent = AIR_HEAT * room["air_change"] * volume
    result = HeatLoadResult(
        inside=inside,
        outdoor=outdoor,
        volume=volume,
        transmission=0.0,
        ventilation=h_vent * (inside - outdoor),
        h_ventilation=h_vent,
        floor_covered=furniture.floor_cover(room, house),
    )
    # Furniture against walls that are colder behind (core/furniture.py).
    walls = {
        el["id"]: (side, max(0.0, gross_area(el, room["height"]) - openings.get(el["id"], 0.0)))
        for el in room["elements"]
        if constructions[el["construction"]]["kind"] == "wall"
        and el["adjacent"] in ("outside", "ground", "unheated")
        and (side := el.get("side"))
    }
    covers = furniture.covers(room, house, walls) if walls else {}
    for el in room["elements"]:
        c = constructions[el["construction"]]
        adjacent = el["adjacent"]
        exterior = adjacent in ("outside", "ground")
        u = u_value(c, exterior=exterior)
        bridge = house["bridge"] if adjacent in ("outside", "ground", "unheated") else 0.0
        area = max(0.0, gross_area(el, room["height"]) - openings.get(el["id"], 0.0))
        covered = []
        if (pieces := covers.get(el["id"])) and area > 0:
            # Behind furniture the wall loses less: blend into one U.
            covered = [
                {**p, "u": round(furniture.covered_u(u, p["rsi"]) + bridge, 3)} for p in pieces
            ]
            free = area - sum(p["area"] for p in pieces)
            u = (
                free * u + sum(p["area"] * furniture.covered_u(u, p["rsi"]) for p in pieces)
            ) / area
        u += bridge
        if adjacent == "outside":
            temp = outdoor
            result.h_outside += u * area
        elif adjacent == "unheated":
            b = el.get("factor", house["unheated"])
            temp = inside - b * (inside - outdoor)
            result.h_outside += u * area * b
        elif adjacent == "ground":
            temp = house["ground"]
            result.h_other += u * area
        elif adjacent == "fixed":
            temp = el["temperature"]
            result.h_other += u * area
        else:
            other = room_temps.get(el["room"])
            if design and "temperature" in el:
                other = el["temperature"]
            temp = inside if other is None else other
            result.h_rooms[el["room"]] = result.h_rooms.get(el["room"], 0.0) + u * area
        loss = u * area * (inside - temp)
        result.transmission += loss
        result.elements.append(
            ElementResult(
                id=el["id"],
                name=el["name"],
                construction=c["id"],
                kind=c["kind"],
                adjacent=adjacent,
                area=area,
                u=u,
                temperature=temp,
                loss=loss,
                covered=covered,
            )
        )
    return result


def design_temps(rooms: Mapping[str, Mapping[str, Any]], default: Mapping[str, float]) -> dict:
    """Design inside temperature of every room: its own or ``default[room]``."""
    temps = dict(default)
    for room_id, data in rooms.items():
        if data.get("design_temp") is not None:
            temps[room_id] = data["design_temp"]
    return temps


def design_load(
    room_id: str,
    rooms: Mapping[str, Mapping[str, Any]],
    house: Mapping[str, Any],
    default_inside: Mapping[str, float],
) -> HeatLoadResult:
    """Heat load at the design outdoor temperature, neighbours at theirs."""
    temps = design_temps(rooms, default_inside)
    inside = temps.get(room_id, DEFAULT_DESIGN_INSIDE)
    return calculate(rooms[room_id], house, inside, house["design_outdoor"], temps, design=True)
