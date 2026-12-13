from custom_components.climate_mesh.core.hvac_mode import (
    Demand,
    ModeInputs,
    decide,
)


def _inputs(room, outdoor, heat=21.0, cool=25.0):
    return ModeInputs(room=room, outdoor=outdoor, heat_setpoint=heat, cool_setpoint=cool)


def test_cold_inside_and_outside_heats():
    assert decide(_inputs(19.0, -5.0)).demand is Demand.HEAT


def test_too_warm_inside_but_cold_outside_is_idle():
    decision = decide(_inputs(26.0, 5.0))
    assert decision.demand is Demand.IDLE
    assert "cooler" in decision.reason


def test_too_warm_inside_and_outside_cools():
    assert decide(_inputs(27.0, 30.0)).demand is Demand.COOL


def test_comfort_band_is_idle():
    assert decide(_inputs(22.5, 0.0)).demand is Demand.IDLE


def test_hysteresis_keeps_heating_until_setpoint():
    # 20.9 is inside the band, but we were heating: continue
    assert decide(_inputs(20.9, 0.0), previous=Demand.HEAT).demand is Demand.HEAT
    # Past setpoint + hysteresis: stop
    assert decide(_inputs(21.4, 0.0), previous=Demand.HEAT).demand is Demand.IDLE
