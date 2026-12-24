"""Mould and condensation risk per surface."""

from __future__ import annotations

import pytest

from custom_components.climate_mesh.core import mould, psychro
from custom_components.climate_mesh.core.heat_load import TEMPLATES, parse_house, parse_room


def _house():
    constructions = [{"id": key, "name": key, **tpl} for key, tpl in TEMPLATES.items()]
    return parse_house({"constructions": constructions, "bridge": 0.0})


def _room(house, *elements):
    return parse_room({"area": 12, "height": 2.5, "elements": list(elements)}, house)


WALL_N = {"id": "n", "construction": "ext_wall_brick_wwb", "width": 4, "side": "N"}
WALL_E = {"id": "e", "construction": "ext_wall_brick_wwb", "width": 3, "side": "E"}
WINDOW = {"id": "w", "construction": "window_wood_1960", "width": 1, "height": 1.2, "within": "n"}


def test_flat_wall_surface_from_its_u_value() -> None:
    house = _house()
    room = _room(house, WALL_N)
    out = mould.assess(room, house, 20.0, 50.0, 0.0, {})
    wall = next(s for s in out["surfaces"] if s["id"] == "n")
    u = next(e for e in room["elements"] if e["id"] == "n")
    from custom_components.climate_mesh.core.heat_load import calculate

    u_val = calculate(room, house, 20, 0, {}).elements[0].u
    factor = 1 - u_val * mould.RSI_MOULD
    assert wall["factor"] == pytest.approx(factor, abs=0.01)
    assert wall["temperature"] == pytest.approx(20 * factor, abs=0.06)
    expected_rh = psychro.relative_humidity_at(20 * factor, psychro.absolute_humidity(20, 50))
    assert wall["humidity"] == round(expected_rh)
    assert u["side"] == "N"


def test_corner_is_colder_than_both_walls() -> None:
    house = _house()
    room = _room(house, WALL_N, WALL_E)
    out = mould.assess(room, house, 20.0, 60.0, -10.0, {})
    surfaces = {s["id"]: s for s in out["surfaces"]}
    corner = surfaces["corner_NE"]
    assert corner["edge"] is True
    assert corner["temperature"] < surfaces["n"]["temperature"]
    assert corner["humidity"] > surfaces["n"]["humidity"]
    # The worst spot is listed first and decides the room.
    assert out["worst"]["id"] == "corner_NE"
    assert out["level"] == out["worst"]["level"]


def test_levels_follow_the_room_humidity() -> None:
    house = _house()
    room = _room(house, WALL_N, WALL_E)
    dry = mould.assess(room, house, 21.0, 35.0, 0.0, {})
    wet = mould.assess(room, house, 21.0, 75.0, -10.0, {})
    assert dry["level"] == mould.OK
    assert wet["level"] in (mould.RISK_LEVEL, mould.WET)
    assert "mould" in mould.reason(wet) or "condenses" in mould.reason(wet)


def test_window_counts_only_for_condensation() -> None:
    house = _house()
    room = _room(house, WALL_N, WINDOW)
    out = mould.assess(room, house, 20.0, 50.0, 0.0, {})
    window = next(s for s in out["surfaces"] if s["id"] == "w")
    # Glass near 80 % does not grow mould; only water on it counts.
    assert 70 < window["humidity"] < 100
    assert window["level"] == mould.OK
    soaked = mould.assess(room, house, 20.0, 80.0, -15.0, {})
    window = next(s for s in soaked["surfaces"] if s["id"] == "w")
    assert window["level"] == mould.WET


def test_door_counts_only_for_condensation() -> None:
    house = _house()
    door = {"id": "d", "construction": "door_wood_old", "width": 1, "height": 2, "within": "n"}
    room = _room(house, WALL_N, door)
    out = mould.assess(room, house, 20.0, 55.0, 0.0, {})
    leaf = next(s for s in out["surfaces"] if s["id"] == "d")
    assert 80 <= leaf["humidity"] < 100
    assert leaf["level"] == mould.OK
    assert "d" not in out["weak"]


def test_factor_feeds_the_room_wide_helpers() -> None:
    house = _house()
    room = _room(house, WALL_N, WALL_E)
    out = mould.assess(room, house, 20.0, 50.0, 0.0, {})
    # Relative to the outdoor temperature the corner is the coldest wall spot.
    t_corner = next(s for s in out["surfaces"] if s["id"] == "corner_NE")["temperature"]
    assert out["factor"] == pytest.approx(t_corner / 20.0, abs=0.01)
    assert out["wall_humidity"] == pytest.approx(
        psychro.surface_relative_humidity(20, 50, 0, out["factor"]), abs=0.6
    )


def test_warm_neighbours_and_no_envelope() -> None:
    house = _house()
    inner = {
        "id": "i",
        "construction": "int_wall_hollow_brick",
        "width": 3,
        "adjacent": "room",
        "room": "other",
        "side": "W",
    }
    room = _room(house, inner)
    assert mould.assess(room, house, 20.0, 50.0, 0.0, {"other": 20.0}) is None
    assert "no cold surface" in mould.reason(None)
    # A cold neighbour (an unheated attic room) makes the wall a cold surface.
    out = mould.assess(room, house, 20.0, 50.0, 0.0, {"other": 8.0})
    assert out is not None and out["surfaces"][0]["id"] == "i"


def test_edge_under_a_cold_roof() -> None:
    house = _house()
    roof = {"id": "r", "construction": "timber_joist_ceiling", "area": 12, "adjacent": "unheated"}
    room = _room(house, WALL_N, roof)
    out = mould.assess(room, house, 20.0, 55.0, -5.0, {})
    ids = {s["id"] for s in out["surfaces"]}
    assert "edge_N" in ids


def test_furniture_against_an_outer_wall() -> None:
    """A wardrobe on the north wall: the wall loses a little less, but behind
    it the surface is colder; kitchen units cover the floor."""
    from custom_components.climate_mesh.core.heat_load import calculate

    plain = _house()
    floor = {
        "id": "eg",
        "furniture": [
            # Back to the north wall (front faces south), 5 cm off it.
            {"type": "wardrobe", "x": 0.5, "y": 0.05, "w": 2, "d": 0.6, "rot": 0},
            # In the middle of the room: no wall.
            {"type": "table", "x": 1.5, "y": 1.2, "w": 1.6, "d": 0.9},
            {"type": "kitchen_base", "x": 3.4, "y": 1.0, "w": 0.6, "d": 0.6, "rot": 90},
        ],
    }
    house = parse_house({**{k: plain[k] for k in ("constructions", "bridge")}, "floors": [floor]})
    data = {
        "area": 12,
        "height": 2.5,
        "elements": [WALL_N, WALL_E],
        "layout": {"floor": "eg", "rects": [[0, 0, 4, 3]]},
    }
    room = parse_room(data, house)
    bare = parse_room({k: v for k, v in data.items() if k != "layout"}, house)
    with_f = calculate(room, house, 20, -10, {})
    without = calculate(bare, house, 20, -10, {})
    north = next(e for e in with_f.elements if e.id == "n")
    assert [p["type"] for p in north.covered] == ["wardrobe"]
    assert north.covered[0]["area"] == pytest.approx(2 * 2.1)
    assert north.loss < next(e for e in without.elements if e.id == "n").loss
    # The kitchen unit faces west: its back is to the east wall.
    east = next(e for e in with_f.elements if e.id == "e")
    assert [p["type"] for p in east.covered] == ["kitchen_base"]
    assert with_f.floor_covered == pytest.approx(2 * 0.6 + 0.6 * 0.6)

    out = mould.assess(room, house, 20.0, 55.0, -10.0, {})
    flat = next(s for s in out["surfaces"] if s["id"] == "n")
    behind = next(s for s in out["surfaces"] if s["kind"] == "behind_wardrobe")
    assert behind["side"] == "N" and behind["temperature"] < flat["temperature"]
    assert behind["humidity"] > flat["humidity"]


def test_furniture_is_validated() -> None:
    from custom_components.climate_mesh.core.heat_load import HeatLoadError

    plain = _house()
    base = {k: plain[k] for k in ("constructions", "bridge")}
    house = parse_house(
        {**base, "floors": [{"id": "eg", "furniture": [{"type": "sofa", "x": 1, "y": 2}]}]}
    )
    # Missing sizes take the kind's default.
    assert house["floors"][0]["furniture"] == [
        {"type": "sofa", "x": 1.0, "y": 2.0, "w": 2.2, "d": 0.9, "rot": 0}
    ]
    for bad in ({"type": "spaceship", "x": 0, "y": 0}, {"type": "sofa", "x": 0, "y": 0, "rot": 45}):
        with pytest.raises(HeatLoadError):
            parse_house({**base, "floors": [{"id": "eg", "furniture": [bad]}]})


def test_stairs_from_parts_and_corner_pieces() -> None:
    from custom_components.climate_mesh.core import furniture
    from custom_components.climate_mesh.core.heat_load import HeatLoadError

    plain = _house()
    base = {k: plain[k] for k in ("constructions", "bridge")}
    stairs = {
        "type": "stairs",
        "x": 1,
        "y": 1,
        "w": 3,
        "d": 3,
        "parts": [
            {
                "kind": "flight",
                "dir": 0,
                "len": 1.9,
                "width": 1,
                "sx": 0.5,
                "sy": 3,
                "rail": "right",
            },
            {"kind": "landing", "dir": 0, "len": 1, "width": 1, "z": 1.4, "below": "open"},
            {"kind": "flight", "dir": -90, "len": 1.9, "width": 1, "above": "closed"},
        ],
    }
    bench = {"type": "corner_bench", "x": 0, "y": 0, "flip": True}
    house = parse_house({**base, "floors": [{"id": "eg", "furniture": [stairs, bench]}]})
    parts = house["floors"][0]["furniture"][0]["parts"]
    assert [p["dir"] for p in parts] == [0, 0, 270]
    assert parts[1]["z"] == 1.4 and parts[1]["below"] == "open"
    assert parts[0]["rail"] == "right" and parts[2]["above"] == "closed"
    piece = house["floors"][0]["furniture"][1]
    assert piece["flip"] is True
    # Only the two arms of the L stand on the floor.
    assert furniture.footprint(piece) == pytest.approx(1.8 * 0.5 + 0.5 * 0.9)
    for bad in (
        {**stairs, "parts": [{"kind": "ramp", "len": 1, "width": 1}]},
        {**stairs, "parts": [{"kind": "flight", "len": 1, "width": 1, "rail": "middle"}]},
        {**stairs, "parts": [{"kind": "flight", "len": 1, "width": 1, "sx": 1}]},
    ):
        with pytest.raises(HeatLoadError):
            parse_house({**base, "floors": [{"id": "eg", "furniture": [bad]}]})
