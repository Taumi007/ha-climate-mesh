"""Learned air exchange per connection: two doors of one simulated room."""

import math
import random

import pytest

from custom_components.climate_mesh.core import coupling as cpl
from custom_components.climate_mesh.core import rc_model as rc

STEP = 60.0


def test_each_door_learns_its_own_exchange() -> None:
    """Door "a" (40 W/K) open on even nights, door "b" (120 W/K) on odd ones."""
    rng = random.Random(5)
    state = rc.new(ua_prior=40.0, area=15.0, now=0.0)
    learned = {"a": cpl.new(), "b": cpl.new()}
    ua, capacity, h = 50.0, 1.5, {"a": 40.0, "b": 120.0}
    temp, now = 20.0, 0.0
    for night in range(40):
        door = "a" if night % 2 == 0 else "b"
        for minute in range(10 * 60):
            hours = minute / 60
            outdoor = -1.0 + 2 * math.cos(hours / 10 * math.pi) - night % 4
            neighbour = 20.0 + 2.5 * math.sin(hours / 3 * math.pi + night)
            heat = 1200.0 if (minute // 90) % 2 == 0 else 0.0
            flow = ua * (outdoor - temp) + heat + h[door] * (neighbour - temp)
            temp += flow / (capacity * 1000.0) * STEP / 3600
            now += STEP
            drive = neighbour - temp
            x = rc.Inputs(
                round(temp + rng.gauss(0, 0.03), 1),
                outdoor,
                heat,
                open_drive=drive,
                open_edges={door: drive},
            )
            rc.step(state, now, x)
            pair = rc.take_coupling_sample(state)
            if pair is not None and (found := cpl.sample(pair)) is not None:
                cpl.add(learned[found[0]], found[1], now)
        now += 14 * 3600
    a, b = cpl.summary(learned["a"]), cpl.summary(learned["b"])
    assert a["samples"] >= cpl.MIN_SAMPLES and b["samples"] >= cpl.MIN_SAMPLES
    assert a["h"] == pytest.approx(40.0, abs=25.0)
    assert b["h"] == pytest.approx(120.0, rel=0.35)
    assert b["h"] > a["h"] + 40


def test_two_doors_at_once_teach_nothing() -> None:
    pair = {
        "theta": [0.03, 0.7, 0.0, 0.02, 0.06],
        "y": 0.2,
        "drive": -20.0,
        "q": 1000.0,
        "oc": 0.0,
        "edges": {"a": 2.0, "b": -1.5},
    }
    assert cpl.sample(pair) is None
    pair["edges"] = {"a": 2.0, "b": 0.1}
    eid, h = cpl.sample(pair)
    assert eid == "a"
    # r = 0.2 + 0.6 - 0.7 = 0.1 K/h → 0.1 / 2 / 0.7 × 1000 ≈ 71 W/K
    assert h == pytest.approx(71.4, abs=0.5)


def test_summary_before_any_sample() -> None:
    out = cpl.summary(None)
    assert out["status"] == cpl.LEARNING and out["h"] is None and out["samples"] == 0


def test_a_neighbours_split_still_teaches_the_door() -> None:
    """Odd nights a split next door blows in: only the connection learns then."""
    rng = random.Random(7)
    state = rc.new(ua_prior=40.0, area=15.0, now=0.0)
    learned = {"a": cpl.new(), "b": cpl.new()}
    ua, capacity, h = 50.0, 1.5, {"a": 40.0, "b": 120.0}
    temp, now = 20.0, 0.0
    for night in range(40):
        door = "a" if night % 2 == 0 else "b"
        skip = None if door == "a" else "neighbour_split"
        before = state["n"]
        for minute in range(10 * 60):
            hours = minute / 60
            outdoor = -1.0 + 2 * math.cos(hours / 10 * math.pi) - night % 4
            neighbour = 20.0 + 2.5 * math.sin(hours / 3 * math.pi + night)
            heat = 1200.0 if (minute // 90) % 2 == 0 else 0.0
            flow = ua * (outdoor - temp) + heat + h[door] * (neighbour - temp)
            temp += flow / (capacity * 1000.0) * STEP / 3600
            now += STEP
            drive = neighbour - temp
            x = rc.Inputs(
                round(temp + rng.gauss(0, 0.03), 1),
                outdoor,
                heat,
                open_drive=drive,
                open_edges={door: drive},
                skip=skip,
            )
            rc.step(state, now, x)
            pair = rc.take_coupling_sample(state)
            if pair is not None and (found := cpl.sample(pair)) is not None:
                cpl.add(learned[found[0]], found[1], now)
        if skip is not None:
            assert state["n"] == before  # the room model did not learn
        now += 14 * 3600
    b = cpl.summary(learned["b"])
    assert b["samples"] >= cpl.MIN_SAMPLES
    assert b["h"] == pytest.approx(120.0, rel=0.35)
