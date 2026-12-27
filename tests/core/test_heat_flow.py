"""Sankey of the heat."""

from __future__ import annotations

from custom_components.climate_mesh.core import heat_flow as hf


def _links(out):
    return {(lk["source"], lk["target"]): lk["value"] for lk in out["links"]}


def test_meter_splits_into_radiators_pipes_and_the_unexplained_rest() -> None:
    rooms = [
        hf.RoomFlow("a", "Wohnzimmer", radiator=800, pipe=100, loss=900),
        hf.RoomFlow("b", "Gang", radiator=200, loss=400),
    ]
    out = _links(hf.build(rooms, meter=2000, pipes_elsewhere=300, min_share=0))
    assert out[("src:district", "via:radiator")] == 1000
    assert out[("src:district", "via:pipe")] == 400
    assert out[("src:district", "via:unexplained")] == 600
    assert out[("via:pipe", "sink:pipes_lost")] == 300
    assert out[("room:a", "sink:outside")] == 900
    assert out[("src:unmeasured", "room:b")] == 200  # 400 lost, 200 came in


def test_split_heat_follows_the_open_door_with_its_mix() -> None:
    own = {"a": {"split": 2000, "radiator": 0}, "b": {"radiator": 300}}
    per = hf.shared(own, [("a", "b", 500)])
    assert per["a"]["split"] == 1500 and per["b"]["split"] == 500
    assert per["b"]["radiator"] == 300


def test_split_takes_air_and_electricity_and_small_rooms_are_grouped() -> None:
    rooms = [
        hf.RoomFlow("a", "Gang", split=3000, loss=2500),
        hf.RoomFlow("b", "Klo", radiator=50, loss=60),
        hf.RoomFlow("c", "Abstell", radiator=40, loss=50),
    ]
    out = hf.build(rooms, meter=None, split_electric=900)
    links = _links(out)
    assert links[("src:electric", "via:split")] == 900
    assert links[("src:air", "via:split")] == 2100
    assert links[("room:a", "sink:storage")] == 500
    assert out["other_rooms"] == ["Abstell", "Klo"]
    assert ("via:radiator", "room:other") in links
