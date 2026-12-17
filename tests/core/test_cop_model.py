"""Learned split efficiency: recovers η of a simulated split from the room model."""

import math
import random

import pytest

from custom_components.climate_mesh.core import cop_model
from custom_components.climate_mesh.core import rc_model as rc
from custom_components.climate_mesh.core.heat_pump import HeatPumpModel

STEP = 60.0


def _night(state, cop_state, rng, *, night, now, temp, split, true_eta, ua, capacity):
    """One night: radiator cycling, or the split cycling (2 h on, 2 h off)."""
    assumed = HeatPumpModel()
    for minute in range(10 * 60):
        hours = minute / 60
        outdoor = -2.0 + 3 * math.cos(hours / 10 * math.pi) - night % 3
        on = (minute // 120) % 2 == 0
        electric = 700.0 if split and on else 0.0
        ideal_cop = assumed.carnot_heating(temp, outdoor)
        real = electric * true_eta * ideal_cop
        radiator = 1500.0 if not split and on else 0.0
        temp += (ua * (outdoor - temp) + real + radiator + 80.0) / (capacity * 1000.0) / 60
        now += STEP
        thermal = electric * assumed.cop_heating(temp, outdoor)
        x = rc.Inputs(
            round(temp + rng.gauss(0, 0.03), 1),
            outdoor,
            radiator + thermal,
            split_electric=electric,
            split_heat=thermal,
            split_ideal=electric * ideal_cop,
        )
        rc.step(state, now, x)
        if (sample := rc.take_cop_sample(state)) is not None:
            cop_model.add(cop_state, sample)
    return now + 14 * 3600, temp


def test_learns_split_efficiency_once_the_room_is_known() -> None:
    rng = random.Random(5)
    ua, capacity, true_eta = 55.0, 1.6, 0.33
    state = rc.new(ua_prior=45.0, area=20.0, now=0.0)
    cop_state = cop_model.new(0.0)
    now, temp = 0.0, 21.0
    # Radiator nights teach the room; split nights teach nothing until then.
    for night in range(14):
        now, temp = _night(
            state,
            cop_state,
            rng,
            night=night,
            now=now,
            temp=temp,
            split=False,
            true_eta=true_eta,
            ua=ua,
            capacity=capacity,
        )
    assert rc.summary(state)["status"] == rc.LEARNED
    samples_before = state["n"]
    for night in range(14, 24):
        now, temp = _night(
            state,
            cop_state,
            rng,
            night=night,
            now=now,
            temp=temp,
            split=True,
            true_eta=true_eta,
            ua=ua,
            capacity=capacity,
        )
    out = cop_model.summary(cop_state)
    assert out["samples"] >= cop_model.MIN_SAMPLES
    assert out["status"] == cop_model.LEARNED
    assert out["efficiency"] == pytest.approx(true_eta, rel=0.2)
    # Split half-hours went to the COP learner only; off half-hours still teach.
    assert state["n"] > samples_before
    assert cop_model.efficiency(cop_state) == out["efficiency"]


def test_split_feeds_the_room_model_while_it_is_unsure() -> None:
    state = rc.new(ua_prior=40.0, area=15.0, now=0.0)
    now = 0.0
    for i in range(300):
        now += STEP
        x = rc.Inputs(
            20.0 - i * 0.002,
            0.0,
            1200.0,
            split_electric=400.0,
            split_heat=1200.0,
            split_ideal=400.0 * 7,
        )
        rc.step(state, now, x)
        assert rc.take_cop_sample(state) is None
    assert state["n"] > 0


def test_summary_and_outliers() -> None:
    model = HeatPumpModel()
    state = cop_model.new(0.0)
    out = cop_model.summary(state)
    assert out["status"] == cop_model.LEARNING and out["efficiency"] is None
    assert not cop_model.add(
        state, {"heat": 9000.0, "electric": 500.0, "ideal": 3500.0, "hours": 0.5, "outdoor": 0.0}
    )
    rng = random.Random(2)
    for i in range(30):
        outdoor = -5.0 + i % 10
        ideal = 500.0 * model.carnot_heating(21.0, outdoor)
        heat = ideal * 0.4 * (1 + rng.gauss(0, 0.1))
        assert cop_model.add(
            state,
            {"heat": heat, "electric": 500.0, "ideal": ideal, "hours": 0.5, "outdoor": outdoor},
        )

    def cop_at(eta, room, outdoor):
        return model.with_efficiency(eta).cop_heating(room, outdoor)

    out = cop_model.summary(state, cop_at)
    assert out["status"] == cop_model.LEARNED
    assert out["efficiency"] == pytest.approx(0.4, rel=0.1)
    points = {p["outdoor"]: p["cop"] for p in out["points"]}
    assert points[7.0] > points[2.0] > points[-7.0]
    assert [b["outdoor"] for b in out["bands"]] == sorted(b["outdoor"] for b in out["bands"])
    assert out["cop"] == pytest.approx(out["heat_kwh"] / out["electric_kwh"], rel=0.05)
