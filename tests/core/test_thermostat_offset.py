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
