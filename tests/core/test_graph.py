"""Room network: reach of a split and draught."""

from custom_components.climate_mesh.core.graph import OUTSIDE, Edge, EdgeKind, RoomGraph


def _graph(door_open: bool = True) -> RoomGraph:
    # Gang EG -- door -- Bad EG ; Gang EG -- passage -- Wohnzimmer ;
    # Gang EG -- stairs -- Gang OG -- door -- Schlafzimmer OG
    return RoomGraph(
        rooms={"gang_eg", "bad_eg", "wohnen", "gang_og", "schlaf_og"},
        edges=[
            Edge("gang_eg", "bad_eg", EdgeKind.DOOR, door_open),
            Edge("gang_eg", "wohnen", EdgeKind.PASSAGE, True),
            Edge("gang_eg", "gang_og", EdgeKind.STAIRS, True),
            Edge("gang_og", "schlaf_og", EdgeKind.DOOR, True),
            Edge("wohnen", OUTSIDE, EdgeKind.DOOR, False),
        ],
        levels={"gang_eg": 0, "bad_eg": 0, "wohnen": 0, "gang_og": 1, "schlaf_og": 1},
    )


def test_reach_heating_rises() -> None:
    reach = _graph().reach("gang_eg", heating=True)
    assert reach["bad_eg"] == 0.5
    assert reach["wohnen"] == 0.7
    assert reach["gang_og"] == 0.6
    assert abs(reach["schlaf_og"] - 0.3) < 1e-9


def test_reach_cooling_sinks() -> None:
    graph = _graph()
    assert graph.reach("gang_eg", heating=False)["gang_og"] == 0.25
    assert graph.reach("gang_og", heating=False)["gang_eg"] == 0.6
    # 0.25 * 0.5 is below the minimum share
    assert "schlaf_og" not in graph.reach("gang_eg", heating=False)


def test_closed_door_blocks() -> None:
    assert "bad_eg" not in _graph(door_open=False).reach("gang_eg", heating=True)


def test_draught_needs_two_openings_in_one_open_part() -> None:
    graph = _graph()
    assert graph.draught({"bad_eg"}) == set()
    assert graph.draught({"bad_eg", "schlaf_og"}) == {
        "gang_eg",
        "bad_eg",
        "wohnen",
        "gang_og",
        "schlaf_og",
    }
    # The bathroom door closed: separate parts, no draught path
    assert _graph(door_open=False).draught({"bad_eg", "schlaf_og"}) == set()


def test_exterior_door_counts_as_opening() -> None:
    graph = _graph()
    graph.edges[-1] = Edge("wohnen", OUTSIDE, EdgeKind.DOOR, True)
    assert "bad_eg" in graph.draught({"bad_eg"})


def test_transfer_override_on_a_door() -> None:
    graph = _graph()
    graph.edges[0] = Edge("gang_eg", "bad_eg", EdgeKind.DOOR, True, transfer=0.2)
    assert graph.reach("gang_eg", heating=True)["bad_eg"] == 0.2


def test_transfer_override_on_stairs_keeps_the_ratio() -> None:
    graph = _graph()
    graph.edges[2] = Edge("gang_eg", "gang_og", EdgeKind.STAIRS, True, transfer=0.8)
    assert abs(graph.reach("gang_eg", heating=True)["gang_og"] - 0.8) < 1e-9
    against = graph.reach("gang_eg", heating=False)["gang_og"]
    assert abs(against - 0.8 * 0.25 / 0.6) < 1e-9


def test_reach_paths_name_the_previous_room() -> None:
    paths = _graph().reach_paths("gang_eg", heating=True)
    assert paths["bad_eg"] == (0.5, "gang_eg")
    assert paths["schlaf_og"][1] == "gang_og"
    assert "gang_eg" not in paths
