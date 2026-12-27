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


def test_own_return_throttles_to_the_demand():
    rad = Radiator(1000)
    ret = hyd.own_return(rad, 400, 55, 20)
    assert 20 < ret < 55
    assert rad.full_output(55, ret, 20) == pytest.approx(400, rel=1e-4)
    # A bigger radiator cools the water further for the same demand.
    assert hyd.own_return(Radiator(2000), 400, 55, 20) < ret
    assert hyd.own_return(rad, 0, 55, 20) is None
    assert hyd.own_return(rad, 50_000, 55, 20) == 55


def test_return_check_ideal_driver_and_lower_flow():
    rooms = _rooms()
    out = hyd.return_check(rooms, outdoor=0, flow=60, ret=None)
    big, small = out["rooms"]["big"], out["rooms"]["small"]
    assert small["return"] > big["return"]
    assert small["flow_rate"] > big["flow_rate"]
    assert big["return"] < out["ideal"] < small["return"]
    assert out["driver"] == "small"
    assert out["drivers"][0]["share"] == 100
    assert out["verdict"] == hyd.UNKNOWN

    high = hyd.return_check(rooms, outdoor=0, flow=60, ret=out["ideal"] + 8, power=1000)
    assert high["verdict"] == hyd.TOO_HIGH
    assert high["meter_flow_rate"] == round(1000 / (4186 * (60 - high["measured"])) * 3600)
    ok = hyd.return_check(rooms, outdoor=0, flow=60, ret=out["ideal"] + 1)
    assert ok["verdict"] == hyd.RIGHT

    # Lower flow: valves open further, more water cools less.
    lower = hyd.return_check(rooms, outdoor=0, flow=60, ret=None, lower_flow=56)
    assert lower["lower"]["return"] > out["ideal"]
    assert hyd.return_check(rooms, outdoor=None, flow=60, ret=None) is None


def test_check_carries_the_return_check():
    rooms = _rooms()
    base = hyd.check(rooms, outdoor=0, flow=None, ret=None, design_outdoor=-12)
    assert base["return_check"] is None
    need = base["required_flow"]
    out = hyd.check(rooms, outdoor=0, flow=need + 10, ret=need, design_outdoor=-12, power=900)
    rc = out["return_check"]
    assert rc["lower"]["flow"] == pytest.approx(need + hyd.TOO_LOW_MARGIN, abs=0.1)
    assert rc["meter_flow_rate"] is not None


def test_neighbour_heat_lowers_the_demand():
    alone = hyd.RoomInput("klo", Radiator(600), 10, 21)
    helped = hyd.RoomInput("klo", Radiator(600), 10, 21, neighbours=80)
    assert alone.demand(1) == pytest.approx(200)
    assert helped.demand(1) == pytest.approx(120)
    # The design (norm) demand stays the envelope's own.
    assert helped.demand(-12, design=True) == alone.demand(-12, design=True)


def test_notes_explain_a_shut_valve():
    def room(t, valve, head=None):
        return hyd.RoomInput(
            "r", Radiator(800), 20, 19, temperature=t, valve=valve, valve_now=valve, thermostat=head
        )

    assert room(19.0, 0.0).note() == hyd.NOTE_WARM  # reached: rightly shut
    assert room(18.4, 0.0, head=19.3).note() == hyd.NOTE_HEAD_WARM  # head reads high
    assert room(18.4, 0.0, head=18.3).note() == hyd.NOTE_CLOSED  # shut, head not high
    assert room(18.4, 0.6, head=19.3).note() is None  # open: heating
    # Only a little below the setpoint, but the head reads far above the room
    assert room(18.7, 0.0, head=21.4).note() == hyd.NOTE_HEAD_WARM
    assert room(18.7, 0.0, head=18.9).note() is None  # just short of it, head agrees
    out = hyd.check([room(18.4, 0.0, head=19.3)], outdoor=0, flow=45, ret=38, design_outdoor=-12)
    r = out["rooms"]["r"]
    assert r["note"] == hyd.NOTE_HEAD_WARM
    assert r["thermostat"] == 19.3 and r["temperature"] == 18.4


def test_balance_gives_each_radiator_its_flow_rate():
    rooms = [
        hyd.RoomInput("big", Radiator(2000), 20, 20),
        hyd.RoomInput("mid", Radiator(1500), 20, 20),
        hyd.RoomInput("tiny", Radiator(500), 20, 20),
    ]
    out = hyd.check(rooms, outdoor=5, flow=50, ret=40, design_outdoor=-12)
    bal = out["balance"]
    assert bal["flow"] <= hyd.MAX_FLOW
    big, mid, tiny = (bal["rooms"][k] for k in ("big", "mid", "tiny"))
    # The tiny radiator cannot give its demand: its valve stays open.
    assert tiny["open"] and tiny["share"] == 100 and tiny["flow_rate"] is None
    # Same demand: the big radiator cools the water further, so it needs less of it.
    assert big["flow_rate"] < mid["flow_rate"]
    assert mid["share"] == 100 and big["share"] < 100
    assert big["return"] < mid["return"]
    # Q = m c ΔT: 640 W over the drop.
    drop = bal["flow"] - big["return"]
    assert big["flow_rate"] == pytest.approx(640 / (4186 * drop) * 3600, abs=1)
    assert bal["total"] == pytest.approx(big["flow_rate"] + mid["flow_rate"], abs=1)


def test_balance_without_a_flow_is_none():
    assert hyd.balance(_rooms(), flow=None, outdoor=-12) is None


def test_split_heat_lowers_the_need_now_not_at_design() -> None:
    alone = hyd.RoomInput("r", Radiator(1500), 40, 21)
    helped = hyd.RoomInput("r", Radiator(1500), 40, 21, other_heat=400)
    assert alone.demand(0) - helped.demand(0) == pytest.approx(400)
    assert helped.demand(-12, design=True) == alone.demand(-12, design=True)
    out = hyd.check([helped], outdoor=0, flow=50, ret=40, design_outdoor=-12)
    assert out["rooms"]["r"]["other_heat"] == 400
    assert out["rooms"]["r"]["demand"] == round(40 * 21 - 400)


def test_curve_points_are_for_the_radiators_alone() -> None:
    alone = hyd.check(
        [hyd.RoomInput("r", Radiator(1500), 40, 21)], outdoor=0, flow=50, ret=40, design_outdoor=-12
    )
    helped = hyd.check(
        [hyd.RoomInput("r", Radiator(1500), 40, 21, other_heat=500)],
        outdoor=0,
        flow=50,
        ret=40,
        design_outdoor=-12,
    )
    assert helped["curve"] == alone["curve"]
    assert helped["required_flow"] < alone["required_flow"]
