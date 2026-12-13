import pytest

from custom_components.climate_mesh.core import psychro


def test_dew_point_reference_values():
    # Reference: 20 °C / 50 % -> 9.3 °C dew point
    assert psychro.dew_point(20.0, 50.0) == pytest.approx(9.3, abs=0.1)
    # Dew point equals temperature at saturation
    assert psychro.dew_point(15.0, 100.0) == pytest.approx(15.0, abs=0.01)


def test_absolute_humidity_reference_value():
    # 20 °C / 50 % ≈ 8.6 g/m³
    assert psychro.absolute_humidity(20.0, 50.0) == pytest.approx(8.6, abs=0.1)


def test_relative_humidity_round_trip():
    ah = psychro.absolute_humidity(22.0, 40.0)
    assert psychro.relative_humidity_at(22.0, ah) == pytest.approx(40.0, abs=0.01)


def test_surface_humidity_higher_when_colder_outside():
    mild = psychro.surface_relative_humidity(21.0, 50.0, 10.0)
    cold = psychro.surface_relative_humidity(21.0, 50.0, -10.0)
    assert 50.0 < mild < cold <= 100.0


def test_max_room_humidity_keeps_wall_at_limit():
    max_rh = psychro.max_room_humidity(21.0, -5.0, 75.0)
    assert psychro.surface_relative_humidity(21.0, max_rh, -5.0) == pytest.approx(75.0, abs=0.01)
