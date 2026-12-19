"""Learned RC model: recovers UA and C of a simulated room."""

import math
import random

import pytest

from custom_components.climate_mesh.core import rc_model as rc

STEP = 60.0  # s between readings


def _simulate(state: dict, *, ua: float, capacity: float, gains: float, nights: int, seed: int = 1):
    """Nights with the heating on and off; noisy sensor with 0.1 K steps."""
    rng = random.Random(seed)
    temp, now = 21.0, 0.0
    learned = 0
    for night in range(nights):
        for minute in range(10 * 60):
            hours = minute / 60
            outdoor = -2.0 + 3 * math.cos(hours / 10 * math.pi) - night % 3
            heat = 1500.0 if (minute // 120) % 2 == 0 else 0.0  # 2 h on, 2 h off
            # Exact dynamics, Euler with 1 min steps.
            dtemp = (ua * (outdoor - temp) + heat + gains) / (capacity * 1000.0)  # K/h
            temp += dtemp * STEP / 3600
            reading = round(temp + rng.gauss(0, 0.03), 1)
            now += STEP
            learned += rc.step(state, now, rc.Inputs(reading, outdoor, heat))
        now += 14 * 3600  # the day does not count
        rc.step(state, now, rc.Inputs(21.0, 5.0, 0.0, skip="sun"))
    return learned


def test_learns_ua_and_capacity() -> None:
    state = rc.new(ua_prior=40.0, area=15.0, now=0.0)  # prior: UA 40, C 0.9
    learned = _simulate(state, ua=60.0, capacity=2.0, gains=100.0, nights=14)
    out = rc.summary(state)
    assert learned > 200
    assert out["status"] == rc.LEARNED
    assert out["ua"] == pytest.approx(60.0, rel=0.15)
    assert out["capacity"] == pytest.approx(2.0, rel=0.2)
    assert out["tau"] == pytest.approx(2000 / 60, rel=0.25)
    assert out["gains"] == pytest.approx(100.0, abs=60)


def test_prior_holds_until_data_arrive() -> None:
    state = rc.new(ua_prior=45.0, area=20.0, now=0.0)
    out = rc.summary(state)
    assert out["status"] == rc.LEARNING
    assert out["ua"] == pytest.approx(45.0)
    assert out["capacity"] == pytest.approx(1.2)
    assert out["samples"] == 0


def test_unclean_moments_break_the_chain() -> None:
    state = rc.new(ua_prior=None, area=None, now=0.0)
    assert state["prior"]["ua"] == rc.DEFAULT_UA
    now = 0.0
    for _ in range(100):
        now += STEP
        rc.step(state, now, rc.Inputs(20.0, 0.0, 500.0))
    assert state["prev"] is not None
    rc.step(state, now + STEP, rc.Inputs(20.0, 0.0, 500.0, skip="window"))
    assert state["prev"] is None and state["acc"] is None
    assert rc.summary(state)["skip"] == "window"
    # A gap (restart) breaks it as well.
    rc.step(state, now + 2 * STEP, rc.Inputs(20.0, 0.0, 500.0))
    rc.step(state, now + 2 * STEP + rc.MAX_GAP + 1, rc.Inputs(20.0, 0.0, 500.0))
    assert state["acc"] is None
    # Unknown heat or temperature never counts.
    rc.step(state, now + 3 * STEP + rc.MAX_GAP, rc.Inputs(20.0, 0.0, None))
    assert state["skip"] == "no_heat"


def test_small_drive_teaches_nothing() -> None:
    state = rc.new(ua_prior=40.0, area=15.0, now=0.0)
    now = 0.0
    for _ in range(600):
        now += STEP
        rc.step(state, now, rc.Inputs(20.0, 19.0, 100.0))
    assert state["n"] == 0


def test_learns_exchange_through_an_open_door() -> None:
    """Neighbour behind an open door, warmer some hours, colder others."""
    rng = random.Random(3)
    state = rc.new(ua_prior=40.0, area=15.0, now=0.0)
    ua, capacity, h_open = 50.0, 1.5, 40.0
    temp, now = 20.0, 0.0
    for night in range(21):
        for minute in range(10 * 60):
            hours = minute / 60
            outdoor = -1.0 + 2 * math.cos(hours / 10 * math.pi) - night % 4
            neighbour = 20.0 + 2.5 * math.sin(hours / 3 * math.pi + night)
            heat = 1200.0 if (minute // 90) % 2 == 0 else 0.0
            flow = ua * (outdoor - temp) + heat + h_open * (neighbour - temp)
            temp += flow / (capacity * 1000.0) * STEP / 3600
            now += STEP
            x = rc.Inputs(
                round(temp + rng.gauss(0, 0.03), 1), outdoor, heat, open_drive=neighbour - temp
            )
            rc.step(state, now, x)
        now += 14 * 3600
    out = rc.summary(state)
    assert out["status"] == rc.LEARNED
    assert out["ua"] == pytest.approx(ua, rel=0.15)
    assert out["capacity"] == pytest.approx(capacity, rel=0.2)
    assert out["open"] == pytest.approx(h_open, rel=0.25)


def test_learns_the_heat_of_a_person() -> None:
    """Someone sleeps in the room on some nights: UA stays right, person ~90 W."""
    rng = random.Random(7)
    state = rc.new(ua_prior=40.0, area=14.0, now=0.0)
    ua, capacity, person = 45.0, 1.4, 90.0
    temp, now = 20.0, 0.0
    for night in range(21):
        for minute in range(10 * 60):
            hours = minute / 60
            outdoor = -1.0 + 2 * math.cos(hours / 10 * math.pi) - night % 4
            heat = 900.0 if (minute // 90) % 2 == 0 else 0.0
            there = 1.0 if night % 2 == 0 and 60 <= minute < 540 else 0.0
            flow = ua * (outdoor - temp) + heat + person * there
            temp += flow / (capacity * 1000.0) * STEP / 3600
            now += STEP
            x = rc.Inputs(round(temp + rng.gauss(0, 0.03), 1), outdoor, heat, occupied=there)
            rc.step(state, now, x)
        now += 14 * 3600
    out = rc.summary(state)
    assert out["status"] == rc.LEARNED
    assert out["ua"] == pytest.approx(ua, rel=0.15)
    assert out["person"] == pytest.approx(person, abs=45)
    assert out["occupied_h"] > 40


def test_upgrade_keeps_what_a_four_parameter_model_learned() -> None:
    state = rc.new(ua_prior=40.0, area=15.0, now=0.0)
    state["theta"] = state["theta"][:4]
    state["P"] = [row[:4] for row in state["P"][:4]]
    state["theta"][0] *= 1.3  # "learned" something
    state["n"] = 30
    state.pop("occupied_h")
    learned_a = state["theta"][0]
    assert rc.upgrade(state)
    assert len(state["theta"]) == rc.PARAMS and len(state["P"]) == rc.PARAMS
    assert all(len(row) == rc.PARAMS for row in state["P"])
    assert state["theta"][0] == learned_a and state["n"] == 30
    assert rc.summary(state)["person"] == pytest.approx(rc.PERSON_PRIOR, rel=0.01)
    rc.step(state, 100.0, rc.Inputs(20.0, 0.0, 0.0))  # steps fine afterwards


def test_daylight_skip_allows_dull_days() -> None:
    now = 100_000.0
    assert rc.daylight_skip(False, None, None, now) is None  # night
    assert rc.daylight_skip(True, None, None, now) == "day"  # no sensor
    assert rc.daylight_skip(True, 120.0, None, now) == "sun"
    # Dull now, but the sun was out half an hour ago: walls still give it back.
    assert rc.daylight_skip(True, 20.0, now - 1800, now) == "sun"
    assert rc.daylight_skip(True, 20.0, now - 2 * rc.DULL_AFTER, now) is None


def _held(state: dict, *, ua: float, capacity: float, nights: int, seed: int = 3) -> None:
    """A thermostat holds 20.7 °C; the radiator heat is a rough valve estimate."""
    rng = random.Random(seed)
    temp, now = 20.7, 0.0
    for night in range(nights):
        bias = 1 + rng.uniform(-0.3, 0.3)
        for minute in range(10 * 60):
            outdoor = 1.0 + 1.5 * math.cos(minute / 600 * math.pi) - night % 2
            heat = max(0.0, min(1500.0, ua * (20.7 - outdoor) + 800 * (20.7 - temp)))
            temp += (ua * (outdoor - temp) + heat + 40) / (capacity * 1000) * STEP / 3600
            estimate = heat * bias * (1 + rng.gauss(0, 0.35))
            now += STEP
            rc.step(state, now, rc.Inputs(round(temp + rng.gauss(0, 0.03), 1), outdoor, estimate))
        now += 14 * 3600
        rc.step(state, now, rc.Inputs(21.0, 5.0, 0.0, skip="sun"))


def test_a_held_temperature_does_not_drift_off() -> None:
    # Live in a kitchen: UA ran off to 1900 W/K and C to 79 kWh/K.
    state = rc.new(ua_prior=30.8, area=12.0, now=0.0)
    _held(state, ua=30.0, capacity=1.5, nights=30)
    out = rc.summary(state)
    assert 30.8 / rc.UA_RANGE <= out["ua"] <= 30.8 * rc.UA_RANGE
    assert out["ua"] == pytest.approx(30.0, rel=0.5)
    assert out["capacity"] <= 0.72 * rc.CAPACITY_RANGE + 0.01
    assert out["gains"] <= rc.GAINS_RANGE[1]
    assert out["status"] == rc.LEARNING  # C cannot be told from a held temperature


def test_a_saved_learner_that_drifted_off_starts_over() -> None:
    state = rc.new(ua_prior=30.8, area=12.0, now=0.0)
    del state["p0"]  # saved before the bounds
    state["theta"][1] = state["theta"][1] / 100  # C 100 × the prior
    state["n"] = 53
    assert rc.upgrade(state) is False
    plausible = rc.new(ua_prior=30.8, area=12.0, now=0.0)
    del plausible["p0"]
    assert rc.upgrade(plausible) is True
    assert plausible["p0"]
