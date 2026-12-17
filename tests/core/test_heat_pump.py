import pytest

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


def test_scop_sets_the_starting_efficiency():
    model = HeatPumpModel()
    assert model.with_scop(None) is model
    assert model.with_scop(4.0).carnot_efficiency == pytest.approx(0.49, abs=0.01)
    # A better unit gives a higher COP at every outdoor temperature.
    assert model.with_scop(5.0).cop_heating(20, -7) > model.with_scop(4.0).cop_heating(20, -7)
    # Nonsense stays in a plausible range.
    assert model.with_scop(20).carnot_efficiency == 0.7
