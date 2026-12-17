"""Hydraulic check: needed flow temperature and radiator sizes."""

import math

import pytest

from custom_components.climate_mesh.core import hydraulics as hyd
from custom_components.climate_mesh.core.radiator import Radiator


def test_needed_flow_inverts_en442():
    rad = Radiator(1000)
    flow = hyd.needed_flow(rad, 400, 20, 10)
    assert 45 < flow < 55
    assert rad.full_output(flow, flow - 10, 20) == pytest.approx(400, rel=1e-6)
    assert hyd.needed_flow(rad, 0, 20, 10) is None
    assert hyd.needed_flow(rad, 50_000, 20, 10) == math.inf


def _rooms():
    # Same loss, the small radiator needs the hotter flow.
    return [
        hyd.RoomInput("big", Radiator(2000), 20, 20, valve=0.3),
        hyd.RoomInput("small", Radiator(800), 20, 20, valve=0.9),
    ]


def test_verdict_follows_the_index_room():
    rooms = _rooms()
    base = hyd.check(rooms, outdoor=0, flow=None, ret=None, design_outdoor=-12)
    need = base["required_flow"]
    assert base["index_room"] == "small"
    assert base["verdict"] == hyd.UNKNOWN

    low = hyd.check(rooms, outdoor=0, flow=need - 5, ret=need - 15, design_outdoor=-12)
    assert low["verdict"] == hyd.TOO_LOW
    assert low["rooms"]["small"]["status"] == hyd.SHORT
    assert low["rooms"]["big"]["status"] == hyd.OK

    ok = hyd.check(rooms, outdoor=0, flow=need + 1, ret=need - 9, design_outdoor=-12)
    assert ok["verdict"] == hyd.RIGHT
    assert ok["rooms"]["small"]["status"] == hyd.TIGHT

    high = hyd.check(rooms, outdoor=0, flow=need + 15, ret=need + 5, design_outdoor=-12)
    assert high["verdict"] == hyd.TOO_HIGH
    assert high["difference"] == pytest.approx(15, abs=0.2)


def test_small_radiator_is_the_bottleneck_and_too_small_at_design():
    out = hyd.check(_rooms(), outdoor=5, flow=50, ret=40, design_outdoor=-12)
    assert out["bottleneck"] == "small"
    assert out["bottleneck_gain"] > 5
    small = out["rooms"]["small"]
    assert small["demand_design"] == 640
    assert 60 < small["flow_design"] < hyd.MAX_FLOW
    assert out["undersized"] == []

    tiny = [*_rooms(), hyd.RoomInput("tiny", Radiator(500), 20, 20)]
    out = hyd.check(tiny, outdoor=5, flow=50, ret=40, design_outdoor=-12)
    assert out["undersized"] == ["tiny"]
    assert out["rooms"]["tiny"]["output_at_max"] < 640


def test_heating_curve_rises_as_it_gets_colder():
    out = hyd.check(_rooms(), outdoor=5, flow=None, ret=None, design_outdoor=-12)
    flows = [p["flow"] for p in out["curve"] if p["flow"] is not None]
    assert flows == sorted(flows, reverse=True)
    assert [p["outdoor"] for p in out["curve"]][0] == -15
    assert -12 in [p["outdoor"] for p in out["curve"]]


def test_gains_lower_the_need_now_but_not_at_design():
    plain = hyd.RoomInput("r", Radiator(1000), 20, 20)
    warm = hyd.RoomInput("r", Radiator(1000), 20, 20, gains=100)
    assert warm.demand(0) == plain.demand(0) - 100
    assert warm.demand(-12, design=True) == plain.demand(-12, design=True)
