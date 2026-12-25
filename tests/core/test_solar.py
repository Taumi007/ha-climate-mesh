"""Sun through the windows (core/solar.py) and in the room model."""

from datetime import UTC, datetime

import pytest

from custom_components.climate_mesh.core import forecast as fc
from custom_components.climate_mesh.core import rc_model as rc
from custom_components.climate_mesh.core import solar
from custom_components.climate_mesh.core.heat_load import parse_house, parse_room, u_value

LAT, LON = 47.4, 9.7  # Vorarlberg


def test_sun_position_at_noon_in_winter_and_summer() -> None:
    # Solar noon is near 11:20 UTC at 9.7° E.
    elev, az = solar.position(datetime(2026, 12, 21, 11, 20, tzinfo=UTC), LAT, LON)
    assert elev == pytest.approx(90 - LAT - 23.44, abs=0.6)
    assert az == pytest.approx(180, abs=3)
    elev, _ = solar.position(datetime(2026, 6, 21, 11, 20, tzinfo=UTC), LAT, LON)
    assert elev == pytest.approx(90 - LAT + 23.44, abs=0.6)
    elev, _ = solar.position(datetime(2026, 12, 21, 22, 0, tzinfo=UTC), LAT, LON)
    assert elev < 0


def test_south_facade_gets_the_most_in_winter() -> None:
    f = solar.facades(300.0, 19.0, 180.0)
    assert f["S"] > f["E"] > f["N"] and f["E"] == pytest.approx(f["W"])
    assert solar.facades(0.0, 19.0, 180.0)["S"] == 0
    assert solar.cloudy(19.0, 100) < solar.cloudy(19.0, 0) == pytest.approx(solar.clear_sky(19.0))


HOUSE = {
    "constructions": [
        {"id": "win", "kind": "window", "u": 2.8, "g": 0.75},
        {
            "id": "wool",
            "kind": "window",
            "u": 2.8,
            "layers": [{"material": "air_layer", "d": 30}, {"material": "mineral_wool", "d": 30}],
        },
        {"id": "wall", "kind": "wall", "layers": [{"material": "brick_solid", "d": 300}]},
    ]
}
ROOM = {
    "area": 15,
    "height": 2.5,
    "elements": [
        {"id": "w1", "construction": "wall", "width": 4, "side": "S"},
        {"id": "s", "construction": "win", "width": 2, "height": 1, "within": "w1"},
        {"id": "n", "construction": "wool", "width": 1, "height": 1, "side": "N"},
        {"id": "x", "construction": "win", "width": 1, "height": 1},
    ],
}


def test_windows_insulation_and_north() -> None:
    house = parse_house(HOUSE)
    room = parse_room(ROOM, house)
    wins = {w["id"]: w for w in solar.windows(room, house, insulated=True)}
    assert wins["s"]["glass"] == pytest.approx(2 * 0.7 * 0.75)
    assert wins["n"]["skip"] == "insulated" and wins["x"]["skip"] == "no_side"
    summer = {w["id"]: w for w in solar.windows(room, house, insulated=False)}
    assert summer["n"]["side"] == "N" and summer["n"]["glass"] == pytest.approx(0.7 * 0.7)
    # Out for the summer: the window's U is the bare one.
    out = solar.seasonal_house(house, insulated=False)
    wool = next(c for c in out["constructions"] if c["id"] == "wool")
    assert u_value(wool) == pytest.approx(2.8)
    assert solar.seasonal_house(house, insulated=True) is house
    turned = parse_house({**HOUSE, "north": 90})
    assert solar.windows(room, turned, True)[0]["side"] == "W"


def test_daylight_and_shade() -> None:
    assert solar.daylight_klx(5300, True) == pytest.approx(5.0)
    assert solar.daylight_klx(5300, False) == 0
    assert solar.daylight_klx(200, True) == 0
    assert solar.shade_factor(None) == 1 and solar.shade_factor(0) == solar.SHADE_CLOSED


def test_room_model_learns_the_sun_from_the_light_sensor() -> None:
    state = rc.new(50.0, 20.0, 0.0)
    ua, cap, person_w, sun_w = 50.0, 1.2, 0.0, 120.0  # sun: W per klx
    t, temp = 0.0, 20.0
    for step in range(4000):
        hour = (step * 300 / 3600.0) % 24
        lux = max(0.0, 20000.0 * (1 - abs(hour - 12) / 5)) if 7 < hour < 17 else 0.0
        heat = 600.0 if hour < 6 else 0.0
        klx = solar.daylight_klx(lux, 7 < hour < 17)
        x = rc.Inputs(inside=temp, outdoor=0.0, heat=heat, daylight=klx)
        rc.step(state, t, x)
        q = heat + sun_w * klx * 1000 / 1000 + person_w - ua * (temp - 0.0)
        temp += q / 1000.0 / cap * (300 / 3600.0)
        t += 300
    out = rc.summary(state)
    assert out["sun"] == pytest.approx(sun_w, rel=0.25)
    assert out["ua"] == pytest.approx(ua, rel=0.2)


def test_old_learner_gets_the_sun_term() -> None:
    state = rc.new(50.0, 20.0, 0.0)
    state["theta"] = state["theta"][:5]
    state["P"] = [row[:5] for row in state["P"][:5]]
    state["p0"] = state["p0"][:5]
    assert rc.upgrade(state)
    assert len(state["theta"]) == rc.PARAMS and len(state["P"][5]) == rc.PARAMS


def test_forecast_takes_off_the_sun() -> None:
    now = datetime(2026, 12, 21, 10, tzinfo=UTC)
    hours = [fc.Hour(now, 0.0), fc.Hour(now, 0.0)]
    out = fc.demand(hours, [fc.RoomLoad("r", 50.0, 20.0, 0.0, [300.0, 2000.0])])
    assert [h["power"] for h in out["hours"]] == [700, 0]
    assert [h["sun"] for h in out["hours"]] == [300, 1000]
    assert out["sun_kwh"] == 1.3


def test_glazed_doors_let_the_sun_in() -> None:
    doors = [
        {"id": "bt", "name": "Balkontür", "kind": "door", "u": 1.6, "g": 0.6},
        {"id": "hd", "name": "Haustür", "kind": "door", "u": 1.8},
        {"id": "gd", "name": "Eingang", "kind": "door", "u": 1.8, "glazed": True},
        {"id": "nd", "name": "Glasbaustein", "kind": "door", "u": 2, "glazed": False},
    ]
    house = parse_house({**HOUSE, "constructions": HOUSE["constructions"] + doors, "terrain": 2.4})
    assert house["terrain"] == 2.4
    room = parse_room(
        {
            "area": 10,
            "height": 2.5,
            "elements": [
                {"id": "w", "construction": "wall", "width": 4, "side": "S"},
                *(
                    {"id": d["id"], "construction": d["id"], "width": 1, "height": 2, "within": "w"}
                    for d in doors
                ),
            ],
        },
        house,
    )
    wins = {w["id"]: w for w in solar.windows(room, house, insulated=False)}
    # The name tells unless the construction says otherwise; g is kept for glass.
    assert set(wins) == {"bt", "gd"}
    assert wins["bt"]["glass"] == pytest.approx(2 * 0.7 * 0.6)
    assert wins["gd"]["glass"] == pytest.approx(2 * 0.7 * 0.7)


def test_curtains_take_their_share() -> None:
    from custom_components.climate_mesh.core.solar import curtain_factor

    assert curtain_factor(None, None) == 1.0
    assert curtain_factor("sheer", None) == 0.75
    assert curtain_factor("dark", False) == 1.0
    assert curtain_factor("dark", True) == 0.3
    assert curtain_factor("light", True) == 0.5
