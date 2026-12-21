import pytest

from custom_components.climate_mesh.core.radiator import (
    Radiator,
    advise_head,
    advise_valve,
    head_level_for,
    head_opening,
    head_setpoint,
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


def test_thermostatic_head_scale() -> None:
    assert head_setpoint(0) == 7.0  # frost mark
    assert head_setpoint(3) == 20.0
    assert head_setpoint(3.5) == 22.0
    assert head_setpoint(9) == 28.0


def test_thermostatic_head_opening() -> None:
    # Level 3 holds 20 °C: fully open 2 K below, closed at the set point
    assert head_opening(3, 17.0) == 1.0
    assert head_opening(3, 18.0) == 1.0
    assert head_opening(3, 19.0) == 0.5
    assert head_opening(3, 20.5) == 0.0
    assert head_opening(0, 15.0) == 0.0  # frost mark in a heated room


def test_head_advice() -> None:
    assert head_level_for(20.0) == 3.0
    assert head_level_for(21.0) == 3.0  # 3.25 rounds to a half step
    assert head_level_for(22.0) == 3.5
    advice = advise_head(22.0, backup=False)
    assert (advice.value, advice.key) == (3.5, "target")
    advice = advise_head(22.0, backup=True)
    assert (advice.value, advice.key) == (3.0, "backup")


def test_valve_advice() -> None:
    assert advise_valve(None, None, 21.0, backup=False) is None
    open_more = advise_valve(30, 19.5, 21.0, backup=False)
    assert (open_more.value, open_more.key) == (60, "open")
    close = advise_valve(80, 22.5, 21.0, backup=False)
    assert (close.value, close.key) == (50, "close")
    keep = advise_valve(40, 21.1, 21.0, backup=False)
    assert (keep.value, keep.key) == (40, "keep")


def test_radiators_on_one_valve_add_up() -> None:
    from custom_components.climate_mesh.core.radiator import Radiator, combined

    both = combined([Radiator(1000, 1.3), Radiator(500, 1.3)])
    assert both is not None and both.nominal_power == 1500 and both.exponent == 1.3
    single = Radiator(1000, 1.3).full_output(55, 45, 20) + Radiator(500, 1.3).full_output(
        55, 45, 20
    )
    assert both.full_output(55, 45, 20) == pytest.approx(single)
    assert combined([]) is None
