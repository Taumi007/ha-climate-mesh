"""Room heat load after EN 12831 (simplified)."""

from __future__ import annotations

import pytest

from custom_components.climate_mesh.core.heat_load import (
    TEMPLATES,
    HeatLoadError,
    calculate,
    design_load,
    parse_house,
    parse_room,
    u_value,
)


def _house(**extra):
    constructions = [{"id": key, "name": key, **tpl} for key, tpl in TEMPLATES.items()]
    return parse_house({"constructions": constructions, "bridge": 0.0, **extra})


def test_u_value_from_layers_and_surface_resistances() -> None:
    house = _house()
    wall = next(c for c in house["constructions"] if c["id"] == "int_wall_hollow_brick")
    # 0.13 + 0.015/0.7 + 0.12/0.5 + 0.015/0.7 + 0.13 (both sides inside)
    expected = 1 / (0.13 + 2 * 0.015 / 0.7 + 0.24 + 0.13)
    assert u_value(wall, exterior=False) == pytest.approx(expected)
    # Outdoors the outer surface resistance is 0.04
    assert u_value(wall, exterior=True) > u_value(wall, exterior=False)


def test_layers_on_a_known_u_add_their_resistance() -> None:
    house = _house()
    window = next(c for c in house["constructions"] if c["id"] == "window_wood_1960_wool")
    # 1/2.8 + air layer 0.17 + 30 mm mineral wool 0.75
    assert u_value(window) == pytest.approx(1 / (1 / 2.8 + 0.17 + 0.75))


def test_room_loss_by_hand() -> None:
    house = _house(bridge=0.1, unheated=0.5)
    room = parse_room(
        {
            "area": 10,
            "height": 2.5,
            "air_change": 0.5,
            "elements": [
                {
                    "id": "w",
                    "construction": "window_wood_1960",
                    "width": 1,
                    "height": 1.5,
                    "count": 2,
                    "within": "ext",
                },
                {"id": "ext", "construction": "ext_wall_brick_wwb", "area": 10},
                {
                    "id": "roof",
                    "construction": "timber_joist_ceiling",
                    "area": 10,
                    "adjacent": "unheated",
                },
                {
                    "id": "int",
                    "construction": "int_wall_hollow_brick",
                    "area": 8,
                    "adjacent": "room",
                    "room": "bath",
                },
            ],
        },
        house,
    )
    c = {x["id"]: x for x in house["constructions"]}
    result = calculate(room, house, inside=20, outdoor=-10, room_temps={"bath": 24})
    by = {e.id: e for e in result.elements}
    # Net wall area: 10 − 2 windows × 1.5 m²
    assert by["ext"].area == pytest.approx(7.0)
    assert by["w"].loss == pytest.approx((2.8 + 0.1) * 3 * 30)
    # Unheated: θ = 20 − 0.5 × 30 = 5 °C
    assert by["roof"].temperature == pytest.approx(5)
    # Warmer neighbour: heat flows in (negative loss), no bridge surcharge.
    assert by["int"].loss == pytest.approx(u_value(c["int_wall_hollow_brick"], False) * 8 * -4)
    assert result.ventilation == pytest.approx(0.34 * 0.5 * 25 * 30)
    assert result.total == pytest.approx(sum(e.loss for e in result.elements) + result.ventilation)
    assert result.h_rooms["bath"] == pytest.approx(u_value(c["int_wall_hollow_brick"], False) * 8)


def test_design_load_uses_design_temperatures() -> None:
    house = _house(design_outdoor=-12)
    rooms = {
        "a": parse_room(
            {
                "area": 12,
                "height": 2.5,
                "design_temp": 22,
                "elements": [
                    {
                        "id": "x",
                        "construction": "int_wall_hollow_brick",
                        "area": 10,
                        "adjacent": "room",
                        "room": "b",
                    },
                    {
                        "id": "y",
                        "construction": "int_wall_hollow_brick",
                        "area": 5,
                        "adjacent": "room",
                        "room": "attic",
                        "temperature": 5,
                    },
                ],
            },
            house,
        ),
    }
    result = design_load("a", rooms, house, {"a": 20, "b": 18})
    assert result.inside == 22  # own design temperature beats the comfort default
    assert result.outdoor == -12
    by = {e.id: e for e in result.elements}
    assert by["x"].temperature == 18
    assert by["y"].temperature == 5  # the element's own design temperature


@pytest.mark.parametrize(
    ("data", "code"),
    [
        ({"height": 2.5}, "missing"),
        (
            {
                "area": 10,
                "height": 2.5,
                "elements": [{"id": "x", "construction": "nope", "area": 1}],
            },
            "unknown_construction",
        ),
        (
            {"area": 10, "height": 2.5, "elements": [{"id": "x", "construction": "door_wood_old"}]},
            "no_area",
        ),
        (
            {
                "area": 10,
                "height": 2.5,
                "elements": [
                    {"id": "x", "construction": "door_wood_old", "area": 2, "within": "x"}
                ],
            },
            "bad_within",
        ),
    ],
)
def test_room_validation(data, code) -> None:
    with pytest.raises(HeatLoadError) as err:
        parse_room(data, _house())
    assert err.value.code == code


def test_house_needs_u_or_layers() -> None:
    with pytest.raises(HeatLoadError) as err:
        parse_house({"constructions": [{"id": "a", "kind": "wall", "layers": []}]})
    assert err.value.code == "no_u"


def test_wall_without_height_is_room_high() -> None:
    house = _house()
    room = parse_room(
        {
            "area": 12,
            "height": 2.6,
            "elements": [
                {"id": "w", "construction": "ext_wall_brick_wwb", "width": 5},
                {
                    "id": "d",
                    "construction": "balcony_door_wood_1960",
                    "width": 0.9,
                    "height": 2.1,
                    "within": "w",
                },
                {"id": "g", "construction": "glass_block", "area": 1, "within": "w"},
            ],
        },
        house,
    )
    by = {e.id: e for e in calculate(room, house, 20, 0, {}).elements}
    assert by["w"].area == pytest.approx(5 * 2.6 - 0.9 * 2.1 - 1)
    # A window still needs both dimensions.
    with pytest.raises(HeatLoadError):
        parse_room(
            {
                "area": 1,
                "height": 2.5,
                "elements": [{"id": "x", "construction": "window_wood_1960", "width": 1}],
            },
            house,
        )


def test_layout_round_trip() -> None:
    house = parse_house(
        {
            "floors": [
                {
                    "id": "EG",
                    "name": "Ground",
                    "wall": 0.34,
                    "spaces": [{"name": "Garage", "rects": [[-7, 4, 4.5, 5.75]]}],
                }
            ]
        }
    )
    assert house["floors"][0]["spaces"][0]["rects"] == [[-7.0, 4.0, 4.5, 5.75]]
    room = parse_room(
        {
            "area": 16,
            "height": 2.5,
            "layout": {"floor": "EG", "rects": [[0, 0, 4, 4]]},
            "elements": [
                {"id": "w", "construction": "ext_wall_brick_wwb", "width": 4, "side": "S"},
                {
                    "id": "f",
                    "construction": "window_double_glazing",
                    "width": 1,
                    "height": 1,
                    "within": "w",
                    "at": 2,
                },
            ],
        },
        _house(),
    )
    assert room["layout"] == {"floor": "EG", "rects": [[0.0, 0.0, 4.0, 4.0]]}
    assert room["elements"][0]["side"] == "S"
    assert room["elements"][1]["at"] == 2.0
    # Without layout data nothing is added.
    assert "layout" not in parse_room({"area": 10, "height": 2.5}, _house())
    assert parse_house(None)["floors"] == []


@pytest.mark.parametrize(
    ("data", "code"),
    [
        ({"layout": {"floor": "EG", "rects": []}}, "bad_layout"),
        ({"layout": {"floor": "EG", "rects": [[0, 0, 1]]}}, "bad_layout"),
        ({"layout": {"floor": "EG", "rects": [[0, 0, 0, 1]]}}, "out_of_range"),
        (
            {
                "elements": [
                    {"id": "w", "construction": "ext_wall_brick_wwb", "width": 1, "side": "X"}
                ]
            },
            "bad_side",
        ),
    ],
)
def test_layout_validation(data, code) -> None:
    with pytest.raises(HeatLoadError) as err:
        parse_room({"area": 10, "height": 2.5, **data}, _house())
    assert err.value.code == code


def test_space_openings_and_roof() -> None:
    house = parse_house(
        {
            "floors": [
                {
                    "id": "DG",
                    "wall": 0.3,
                    "height": 1.5,
                    "spaces": [
                        {
                            "name": "Store",
                            "rects": [[0, 0, 2, 2]],
                            "height": 2.0,
                            "openings": [
                                {
                                    "kind": "window",
                                    "side": "N",
                                    "width": 0.5,
                                    "height": 0.8,
                                    "at": 1.5,
                                }
                            ],
                        },
                        {"name": "Stairs", "rects": [[2, 0, 1, 2]]},
                    ],
                }
            ],
            "roof": {"axis": "NS", "ridge": 1.5, "top": 3, "pitch": 30, "rect": [-1, -1, 5, 4]},
        }
    )
    floor = house["floors"][0]
    assert floor["height"] == 1.5
    assert floor["spaces"][0]["openings"] == [
        {"kind": "window", "side": "N", "width": 0.5, "height": 0.8, "at": 1.5}
    ]
    assert floor["spaces"][0]["height"] == 2.0
    assert "openings" not in floor["spaces"][1]
    assert house["roof"] == {
        "axis": "NS",
        "ridge": 1.5,
        "top": 3.0,
        "pitch": 30.0,
        "overhang": 0.5,
        "rect": [-1.0, -1.0, 5.0, 4.0],
    }
    assert "roof" not in parse_house({})


@pytest.mark.parametrize(
    ("data", "code"),
    [
        ({"roof": {"axis": "X", "ridge": 1, "top": 2, "pitch": 25}}, "bad_layout"),
        ({"roof": {"axis": "NS", "ridge": 1, "top": 2, "pitch": 80}}, "out_of_range"),
        (
            {
                "floors": [
                    {
                        "id": "A",
                        "spaces": [
                            {
                                "rects": [[0, 0, 1, 1]],
                                "openings": [
                                    {"kind": "hatch", "side": "N", "width": 1, "height": 1}
                                ],
                            }
                        ],
                    }
                ]
            },
            "bad_layout",
        ),
        (
            {
                "floors": [
                    {
                        "id": "A",
                        "spaces": [
                            {
                                "rects": [[0, 0, 1, 1]],
                                "openings": [
                                    {"kind": "door", "side": "Q", "width": 1, "height": 2}
                                ],
                            }
                        ],
                    }
                ]
            },
            "bad_side",
        ),
    ],
)
def test_space_and_roof_validation(data, code) -> None:
    with pytest.raises(HeatLoadError) as err:
        parse_house(data)
    assert err.value.code == code


def test_confirmed_plan_values() -> None:
    room = parse_room(
        {
            "area": 12,
            "height": 2.5,
            "layout": {"floor": "EG", "rects": [[0, 0, 4, 3]], "fixed": ["0w", "0E", "0w"]},
            "elements": [
                {"id": "w", "construction": "ext_wall_brick_wwb", "width": 4, "side": "S"},
                {
                    "id": "f",
                    "construction": "window_double_glazing",
                    "width": 1,
                    "height": 1,
                    "within": "w",
                    "at": 2,
                    "ref": "end",
                    "fixed": True,
                },
            ],
        },
        _house(),
    )
    assert room["layout"]["fixed"] == ["0E", "0w"]
    assert room["elements"][1]["ref"] == "end"
    assert room["elements"][1]["fixed"] is True
    assert "fixed" not in room["elements"][0]
    for bad in (["1w"], ["0x"], "0w"):
        with pytest.raises(HeatLoadError):
            parse_room(
                {
                    "area": 1,
                    "height": 2,
                    "layout": {"floor": "EG", "rects": [[0, 0, 1, 1]], "fixed": bad},
                },
                _house(),
            )
