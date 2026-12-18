from custom_components.climate_mesh.core import thermostat_offset as tof


def _run(state, start, hours, thermostat, room, valve=0.5, skip=False):
    t = start
    for _ in range(int(hours * 12)):  # every 5 minutes
        t += 300
        tof.step(state, t, thermostat, room, valve, skip=skip)
    return t


def test_offset_is_learned_and_used_after_some_hours():
    state = tof.new(0.0)
    t = _run(state, 0.0, 3, 21.6, 21.1)
    assert tof.summary(state)["status"] == tof.LEARNING
    assert tof.correction(state) == 0.0
    _run(state, t, 4, 21.6, 21.1)
    out = tof.summary(state)
    assert out["status"] == tof.LEARNED
    assert abs(out["offset"] - 0.5) < 0.01
    assert abs(tof.correction(state) - 0.5) < 0.01


def test_heating_readings_win_and_small_offsets_are_ignored():
    state = tof.new(0.0)
    t = _run(state, 0.0, 8, 20.0, 20.0, valve=0.0)  # idle: no difference
    _run(state, t, 8, 21.0, 20.0, valve=0.8)  # hot radiator: reads 1 K high
    out = tof.summary(state)
    assert out["heating"] > 0.9 and out["overall"] < out["heating"]
    assert tof.correction(state) == out["offset"] == out["heating"]

    zero = tof.new(0.0)
    _run(zero, 0.0, 8, 20.1, 20.0)
    assert tof.correction(zero) == 0.0  # a head that already uses the room sensor


def test_disturbances_are_skipped():
    state = tof.new(0.0)
    _run(state, 0.0, 8, 21.0, 20.0, skip=True)  # window open
    _run(state, 10_000.0, 8, 29.0, 20.0)  # sun on the head
    assert tof.summary(state)["hours"] == 0.0
    assert tof.correction(state) == 0.0


def _settled(offset: float, hours: float = 14.0) -> dict:
    state = tof.new(0.0)
    state.update(offset=offset, hours=hours, heating_offset=offset, heating_hours=hours)
    return state


def test_transfer_moves_a_settled_offset_into_the_head():
    plan = tof.plan_transfer(_settled(0.8), tof.new_transfer(-1.0), -1.0, 100_000.0)
    assert plan.value == -1.8
    assert "-1.0 → -1.8" in plan.reason
    # The head adds its setting to its reading: reading low → setting up.
    assert tof.plan_transfer(_settled(-0.7), None, 1.9, 0.0).value == 2.6


def test_transfer_waits_for_enough_hours_and_a_real_offset():
    assert tof.plan_transfer(_settled(0.8, hours=6.0), None, 0.0, 0.0).value is None
    small = tof.plan_transfer(_settled(0.3), None, 0.0, 0.0)
    assert small.value is None and "within" in small.reason
    assert tof.plan_transfer(_settled(0.8), None, None, 0.0).value is None
    recent = {**tof.new_transfer(0.0), "at": 0.0}
    assert tof.plan_transfer(_settled(0.8), recent, 0.0, 3600.0).value is None


def test_transfer_respects_the_limits_of_the_setting():
    assert tof.plan_transfer(_settled(9.0), None, 0.0, 0.0).value == -tof.APPLY_LIMIT
    edge = tof.plan_transfer(_settled(1.0), None, -10.0, 0.0, min_value=-10.0)
    assert edge.value is None and "limit" in edge.reason
    assert tof.plan_transfer(_settled(0.74), None, 0.0, 0.0, step=0.5).value == -0.5


def test_a_transfer_without_effect_is_put_back_and_stopped():
    record = {"value": -1.8, "at": 0.0, "amount": -0.8, "blocked": False}
    plan = tof.plan_transfer(_settled(0.75), record, -1.8, 200_000.0)
    assert plan.blocked and plan.value == -1.0
    blocked = {**record, "blocked": True}
    assert tof.plan_transfer(_settled(0.75), blocked, -1.0, 300_000.0).value is None


def test_a_transfer_with_effect_is_confirmed():
    record = {"value": -1.8, "at": 0.0, "amount": -0.8, "blocked": False}
    plan = tof.plan_transfer(_settled(0.1), record, -1.8, 200_000.0)
    assert plan.value is None and plan.checked and not plan.blocked
    # Overshoot the other way is no sign of a missing effect.
    other = tof.plan_transfer(_settled(-0.6), record, -1.8, 200_000.0)
    assert other.value == -1.2 and not other.blocked
