"""Underfloor and ceiling heating as two systems (core/floor_heating.py)."""

from custom_components.climate_mesh.core import floor_heating as fh
from custom_components.climate_mesh.core.modules import effective


def test_old_sections_move_to_the_two_systems() -> None:
    old = {
        "name": "Bad",
        "floor_heating": {"kind": "floor", "surface": 6},
        "floor_heating_2": {"kind": "ceiling", "surface": 5},
    }
    new = fh.split_sections(old)
    assert new == {
        "name": "Bad",
        "floor_heating": {"surface": 6},
        "ceiling_heating": {"surface": 5},
    }
    # One circuit marked as a ceiling becomes the ceiling heating alone.
    only = fh.split_sections({"floor_heating": {"kind": "ceiling", "surface": 9}})
    assert only == {"floor_heating": {}, "ceiling_heating": {"surface": 9}}
    # Saved after the split: nothing to move.
    assert fh.split_sections(new) is None
    assert fh.split_sections({"floor_heating": {"surface": 6}}) is None


def test_each_system_tunes_on_its_own() -> None:
    floor = fh.tuning(fh.FLOOR, {})
    ceiling = fh.tuning(fh.CEILING, {})
    assert floor == ceiling  # alike to start with
    tuned = fh.tuning(fh.CEILING, {"kp": 0.4, "integral_time": 3})
    assert (tuned.kp, tuned.ti_h) == (0.4, 3.0)
    assert fh.tuning(fh.FLOOR, {"kp": None}) == floor


def test_the_old_module_choice_becomes_the_systems_in_use() -> None:
    options = {"modules": {"enabled": ["radiators", "surface_heating"]}}
    rooms = [{"floor_heating": {"surface": 6}}, {"ceiling_heating": {"surface": 5}}]
    assert effective(options, rooms) == ["radiators", "floor_heating", "ceiling_heating"]
    assert effective(options, []) == ["radiators", "floor_heating"]
