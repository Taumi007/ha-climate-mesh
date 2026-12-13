from custom_components.climate_mesh.core.heat_pump import HeatPumpModel, thermal_power


def test_cop_falls_with_outdoor_temperature():
    model = HeatPumpModel()
    mild = model.cop_heating(21, 10)
    cold = model.cop_heating(21, -10)
    assert model.cop_min <= cold < mild <= model.cop_max
    # Plausible range for an inverter split
    assert 3.0 < mild < 5.5
    assert 2.0 < cold < 3.5


def test_standby_power_gives_no_heat():
    assert thermal_power(5.8, 3.5) == 0.0
    assert thermal_power(600, 3.0) == 1800
