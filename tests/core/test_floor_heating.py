"""Surface heating: EN 1264 output, screed lag, dew point guard."""

import pytest

from custom_components.climate_mesh.core import floor_heating as fh


def test_output_follows_en1264_and_the_surface_limit() -> None:
    tiles = fh.Circuit(fh.FLOOR, area=20.0, covering="tiles")
    carpet = fh.Circuit(fh.FLOOR, area=20.0, covering="carpet")
    # 35/30 °C at 20 °C room: ΔT_H ≈ 12.3 K, q = 7 × 12.3^1.1 ≈ 111 W/m², above the
    # 29 °C surface limit (≈ 100 W/m²): capped.
    q_max = fh.max_heat_flux(fh.FLOOR, 20.0)
    assert q_max == pytest.approx(100.0, abs=2.0)
    assert tiles.full_heat(35, 30, 20) == pytest.approx(q_max * 20, rel=0.01)
    # 30/26 °C: below the limit, carpet gives clearly less.
    assert tiles.full_heat(30, 26, 20) > carpet.full_heat(30, 26, 20) * 1.8
    assert tiles.full_heat(19, 18, 20) == 0.0


def test_screed_lag_and_its_thickness() -> None:
    thick = fh.Circuit(fh.FLOOR, area=10, screed_mm=90)
    assert thick.tau_h == pytest.approx(3.0 * 90 / 65)
    assert fh.Circuit(fh.CEILING, area=10).tau_h == fh.TAU_CEILING
    state = {"t": 0.0, "out": 0.0}
    out = fh.lag(state, 3 * 3600.0, 1000.0, 3.0)  # one time constant
    assert out == pytest.approx(1000 * (1 - 1 / 2.718281828), rel=0.01)


def test_cooling_stays_above_the_dew_point() -> None:
    assert fh.cooling_blocked(16.0, 14.0) is None
    assert "dew point" in fh.cooling_blocked(14.5, 14.0)
    assert fh.cooling_blocked(None, 14.0) == "flow temperature unknown"
    assert fh.cooling_blocked(16.0, None) == "dew point unknown"
    ceiling = fh.Circuit(fh.CEILING, area=15)
    assert ceiling.full_cool(16, 19, 26) == pytest.approx(6.5 * (26 - 17.5) * 15)


def test_duty_for_the_esp() -> None:
    assert fh.percent(0.43) == 45
    assert fh.percent(1.4) == 100
    assert fh.feed_forward(500, 1000) == 0.5
    assert fh.feed_forward(None, 1000) == 0.0
