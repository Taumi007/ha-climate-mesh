"""Heat shared between rooms: zones and redistribution of surplus."""

import pytest

from custom_components.climate_mesh.core.graph import Edge, EdgeKind, RoomGraph
from custom_components.climate_mesh.core.heat_share import share_heat


def _graph(bath_door_open: bool = True) -> RoomGraph:
    # Gang EG -- door -- Bad EG ; Gang EG -- passage -- Wohnzimmer ;
    # Gang EG -- stairs -- Gang OG ; Kammer has no open connection.
    return RoomGraph(
        rooms={"gang_eg", "bad_eg", "wohnen", "gang_og", "kammer"},
        edges=[
            Edge("gang_eg", "bad_eg", EdgeKind.DOOR, bath_door_open),
            Edge("gang_eg", "wohnen", EdgeKind.PASSAGE, True),
            Edge("gang_eg", "gang_og", EdgeKind.STAIRS, True),
            Edge("wohnen", "kammer", EdgeKind.DOOR, False),
        ],
        levels={"gang_eg": 0, "bad_eg": 0, "wohnen": 0, "gang_og": 1, "kammer": 0},
    )


def test_zones_follow_open_connections() -> None:
    result = share_heat(
        _graph(bath_door_open=False),
        {"gang_eg": 3000, "kammer": 400},
        {"gang_eg": 500, "bad_eg": 300, "wohnen": 900, "gang_og": 400, "kammer": 350},
    )
    zones = {tuple(z.rooms): z for z in result.zones}
    hall = zones[("gang_eg", "gang_og", "wohnen")]
    assert hall.supply == 3000
    assert hall.demand == 1800
    assert zones[("bad_eg",)].demand == 300
    assert zones[("kammer",)].supply == 400


def test_surplus_fills_deficits_and_keeps_total() -> None:
    supply = {"gang_eg": 3000}
    demand = {"gang_eg": 500, "bad_eg": 300, "wohnen": 900, "gang_og": 400, "kammer": 350}
    result = share_heat(_graph(), supply, demand)
    rooms = result.rooms
    # Enough surplus: every reachable deficit is covered exactly.
    for rid in ("bad_eg", "wohnen", "gang_og"):
        assert rooms[rid].net == pytest.approx(demand[rid])
    assert rooms["gang_eg"].given == pytest.approx(1600)
    assert rooms["gang_eg"].net == pytest.approx(1400)
    # The closed room gets nothing.
    assert rooms["kammer"].received == 0
    assert sum(r.net for r in rooms.values()) == pytest.approx(3000)


def test_scarce_surplus_goes_by_deficit_and_reach() -> None:
    supply = {"gang_eg": 800}
    demand = {"gang_eg": 400, "bad_eg": 300, "wohnen": 300, "gang_og": 0, "kammer": 0}
    rooms = share_heat(_graph(), supply, demand).rooms
    # 400 W surplus; equal deficits, passage (0.7) beats door (0.5).
    assert rooms["wohnen"].received > rooms["bad_eg"].received
    assert rooms["wohnen"].received + rooms["bad_eg"].received == pytest.approx(400)
    assert rooms["gang_eg"].net == pytest.approx(400)


def test_unknown_demand_neither_gives_nor_receives() -> None:
    result = share_heat(_graph(), {"gang_eg": 3000, "wohnen": 0}, {"gang_eg": 500, "bad_eg": 300})
    assert result.rooms["wohnen"].received == 0
    assert result.rooms["bad_eg"].received == pytest.approx(300)
    hall = next(z for z in result.zones if "gang_eg" in z.rooms)
    assert hall.demand is None
    assert hall.missing == ["gang_og", "wohnen"]


def test_cooling_split_takes_heat_from_neighbours() -> None:
    # Summer: the hall split cools (negative supply), the living room has gains.
    supply = {"gang_eg": -1500}
    demand = {"gang_eg": -200, "bad_eg": 0, "wohnen": -800, "gang_og": 0, "kammer": 0}
    rooms = share_heat(_graph(), supply, demand).rooms
    assert rooms["wohnen"].given == pytest.approx(800)
    assert rooms["gang_eg"].received == pytest.approx(800)
    assert rooms["wohnen"].net == pytest.approx(-800)


def test_dict_output() -> None:
    out = share_heat(_graph(), {"gang_eg": 2000}, {"gang_eg": 500, "wohnen": 700}).as_dict()
    assert out["rooms"]["wohnen"]["net"] == 700
    assert {"from": "gang_eg", "to": "wohnen", "power": 700} in out["flows"]
    assert any(z["balance"] is None for z in out["zones"])
