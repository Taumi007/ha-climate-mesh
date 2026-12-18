"""Fault detection (core/faults.py)."""

from __future__ import annotations

from custom_components.climate_mesh.core import faults


def _run(samples, **kw):
    """Feed one sample a minute; return the faults after the last one."""
    state = faults.new_state()
    out = []
    for i, sample in enumerate(samples):
        t = i * 60.0
        faults.record(state, t, sample)
        out = faults.room_faults(
            state,
            t,
            pump_on=kw.get("pump_on", True),
            flow=kw.get("flow", 55.0),
            main_sensor="sensor.main",
            source=kw.get("source", "sensor.main"),
            has_radiator=True,
        )
    return [f["code"] for f in out], state


def _cold(minutes, temp=19.0, valve=1.0, window=False):
    return [
        {"temp": temp, "setpoint": 21.0, "valve": valve, "window": window, "cooling": False}
    ] * minutes


def test_cold_radiator_after_ninety_minutes():
    codes, _ = _run(_cold(80))
    assert faults.COLD_RADIATOR not in codes
    codes, _ = _run(_cold(95))
    assert faults.COLD_RADIATOR in codes


def test_cold_radiator_not_when_warming_closed_or_window_open():
    warming = [
        {"temp": 18.0 + i * 0.01, "setpoint": 21.0, "valve": 1.0, "window": False}
        for i in range(100)
    ]
    assert faults.COLD_RADIATOR not in _run(warming)[0]
    assert faults.COLD_RADIATOR not in _run(_cold(100, valve=0.4))[0]
    window = _cold(100)
    window[50] = {**window[50], "window": True}
    assert faults.COLD_RADIATOR not in _run(window)[0]


def test_cold_radiator_not_when_the_circuit_is_cold():
    assert faults.COLD_RADIATOR not in _run(_cold(100), flow=25.0)[0]
    assert faults.COLD_RADIATOR not in _run(_cold(100), pump_on=False)[0]


def test_fast_cooling_without_a_window_contact():
    falling = [{"temp": 21.0 - i * 0.06, "setpoint": 21.0, "window": False} for i in range(25)]
    codes, state = _run(falling)
    assert faults.FAST_COOLING in codes
    # Held for a while after, then gone.
    steady = falling + [{"temp": 19.5, "setpoint": 21.0}] * 40
    assert faults.FAST_COOLING not in _run(steady)[0]
    # With the window open it is the window.
    opened = [{**s, "window": True} for s in falling]
    assert faults.FAST_COOLING not in _run(opened)[0]


def test_sensor_faults_and_since():
    codes, _ = _run([{"temp": 20.0}], source="sensor.fallback")
    assert codes == [faults.FALLBACK_SENSOR]
    codes, _ = _run([{"temp": None}], source=None)
    assert codes == [faults.NO_TEMPERATURE]

    state = faults.new_state()
    for t in (0.0, 60.0, 120.0):
        faults.record(state, t, {"temp": 20.0})
        out = faults.room_faults(
            state,
            t,
            pump_on=True,
            flow=None,
            main_sensor="sensor.main",
            source="sensor.b",
            has_radiator=False,
        )
    assert out[0]["since"] == 0.0


def _hub(samples, outdoor=0.0):
    state = faults.new_state()
    out = []
    for i, sample in enumerate(samples):
        t = i * 60.0
        faults.record(state, t, sample)
        out = faults.hub_faults(state, t, pump_on=sample["pump"], outdoor=outdoor)
    return [f["code"] for f in out]


def test_hub_no_heat_supply_and_swapped_sensors():
    cold = [{"pump": True, "flow": 24.0, "ret": 22.0}] * 35
    assert _hub(cold) == [faults.NO_HEAT_SUPPLY]
    assert _hub(cold, outdoor=15.0) == []
    assert _hub([{**s, "pump": False} for s in cold]) == []
    swapped = [{"pump": True, "flow": 38.0, "ret": 50.0}] * 35
    assert _hub(swapped) == [faults.SENSORS_SWAPPED]
    assert _hub(swapped[:20]) == []
    assert _hub([{"pump": True, "flow": 55.0, "ret": 40.0}] * 35) == []
