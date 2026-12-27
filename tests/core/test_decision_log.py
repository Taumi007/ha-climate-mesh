"""The decision log."""

from __future__ import annotations

from custom_components.climate_mesh.core import decision_log as dl


def test_plan_changes_are_logged_once_and_the_first_sight_only_remembered() -> None:
    log = dl.DecisionLog()
    on = {"state": "heat", "temperature": 21.0, "fan_mode": None}
    assert log.track("r|split", on, 0.0, room="r", area="split") is None
    assert log.track("r|split", dict(on), 60.0, room="r", area="split") is None
    off = {"state": "off", "temperature": None}
    e = log.track("r|split", off, 120.0, room="r", area="split", reason="warm enough")
    assert e["action"] == "off" and e["old"] == {"state": "heat", "temperature": 21.0}
    assert e["new"] == {"state": "off"} and e["reason"] == "warm enough"
    assert len(log.entries) == 1


def test_query_filters_by_room_area_mode_and_text() -> None:
    log = dl.DecisionLog()
    log.add(10.0, room="a", room_name="Bad", area="split", mode="shadow", reason="cold")
    log.add(20.0, room="b", room_name="Gang", area="radiator", mode="active", reason="valve")
    log.add(30.0, area="heating_curve", mode="active", reason="curve down")
    assert [e["room"] for e in log.query()] == [None, "b", "a"]
    assert [e["area"] for e in log.query(room="house")] == ["heating_curve"]
    assert [e["room"] for e in log.query(room="a")] == ["a"]
    assert len(log.query(areas=["split", "radiator"])) == 2
    assert len(log.query(modes=["active"])) == 2
    assert [e["room"] for e in log.query(text="VALVE")] == ["b"]
    assert [e["at"] for e in log.query(since=15.0)] == [30.0, 20.0]
    facets = log.facets()
    assert facets["areas"] == ["heating_curve", "radiator", "split"]
    assert facets["rooms"] == [{"id": "a", "name": "Bad"}, {"id": "b", "name": "Gang"}]


def test_old_entries_go_and_the_log_survives_storage() -> None:
    log = dl.DecisionLog()
    log.add(0.0, area="split")
    log.add(dl.MAX_AGE + 10.0, area="radiator")
    assert [e["area"] for e in log.entries] == ["radiator"]
    log.track("x|split", {"state": "off"}, dl.MAX_AGE + 20.0)
    copy = dl.DecisionLog.from_dict(log.as_dict())
    assert copy.last == {"x|split": {"state": "off"}}
    assert copy.add(dl.MAX_AGE + 30.0)["id"] == 3
    assert (
        dl.area_of("fan:fan.bath") == "ventilation" and dl.area_of("radiator_offset") == "radiator"
    )
