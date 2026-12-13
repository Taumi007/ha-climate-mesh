from custom_components.climate_mesh.core.air_quality import (
    AirQualityLevel,
    assess,
    ventilation_recommended,
)


def test_no_sensors():
    assert assess() is None


def test_worst_pollutant_wins():
    result = assess(co2=680, pm25=30)
    assert result.level is AirQualityLevel.POOR
    assert result.worst_pollutants == ["pm25"]


def test_ventilation_for_co2_but_not_for_pm25():
    assert ventilation_recommended(assess(co2=1500), window_open=False)
    assert not ventilation_recommended(assess(pm25=80), window_open=False)


def test_no_ventilation_hint_with_open_window_or_dusty_air():
    poor = assess(co2=1500)
    assert not ventilation_recommended(poor, window_open=True)
    assert not ventilation_recommended(poor, window_open=False, outdoor_pm25=60)


def test_radon_levels():
    assert assess(radon=80).level is AirQualityLevel.GOOD
    assert assess(radon=350).level is AirQualityLevel.CRITICAL
