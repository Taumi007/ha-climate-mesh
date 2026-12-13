import pytest

from custom_components.climate_mesh.core.radiator import (
    Radiator,
    log_mean_excess,
    share_of_meter,
)


def test_rated_point_gives_nominal_power():
    rad = Radiator(nominal_power=2350)
    assert rad.full_output(75, 65, 20) == pytest.approx(2350)


def test_low_temperature_operation():
    # Today's ECL values: flow 49.1, return 43.1, room 22.6
    rad = Radiator(nominal_power=2350)
    out = rad.full_output(49.1, 43.1, 22.6)
    # (23.4 / 49.8) ** 1.3 ≈ 0.375
    assert out == pytest.approx(2350 * 0.375, rel=0.02)
    assert rad.output(0.72, 49.1, 43.1, 22.6) == pytest.approx(0.72 * out)


def test_no_output_when_water_colder_than_room():
    assert log_mean_excess(20, 18, 21) is None
    assert Radiator(nominal_power=1000).full_output(20, 18, 21) == 0.0


def test_valve_is_clamped():
    rad = Radiator(nominal_power=1000)
    assert rad.weight(1.5) == 1000
    assert rad.weight(-1) == 0


def test_meter_share():
    assert share_of_meter(500, 2000, 4000) == 1000
    assert share_of_meter(0, 2000, 4000) == 0
    assert share_of_meter(500, 0, 4000) == 0
