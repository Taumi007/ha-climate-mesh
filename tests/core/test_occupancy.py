"""Occupancy from a presence sensor or the CO₂ curve."""

from custom_components.climate_mesh.core import occupancy as occ


def _feed(state, readings, step=60.0, presence=None):
    out, now = None, 0.0
    for co2 in readings:
        now += step
        out = occ.step(state, now, co2, presence)
    return out


def test_rising_co2_means_someone_is_there() -> None:
    state = occ.new()
    out = _feed(state, [500 + i * 1.0 for i in range(40)])  # +60 ppm/h
    assert out.occupied is True and out.source == "co2"
    assert out.slope > occ.RISING


def test_empty_room_airing_out() -> None:
    state = occ.new()
    out = _feed(state, [900 - i * 2.0 for i in range(40)])  # −120 ppm/h
    assert out.occupied is False


def test_high_and_steady_is_occupied_low_and_steady_is_not() -> None:
    assert _feed(occ.new(), [800.0] * 40).occupied is True
    assert _feed(occ.new(), [450.0] * 40).occupied is False


def test_presence_sensor_wins_and_no_signal_is_unknown() -> None:
    assert _feed(occ.new(), [450.0] * 5, presence=True).source == "presence"
    assert _feed(occ.new(), [450.0] * 5, presence=True).occupied is True
    assert occ.step(occ.new(), 1.0, None, None).occupied is None
