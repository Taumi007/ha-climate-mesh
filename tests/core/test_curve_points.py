"""Heating curve as six points (Danfoss ECL Y1-Y6), core/heating_curve.py."""

from custom_components.climate_mesh.core import heating_curve as hc


def test_points_follow_the_slope_and_the_learned_gain() -> None:
    state = hc.new_state()
    plain = hc.curve_points(state, 1.0, 20.0)
    assert plain == [70.0, 55.0, 45.0, 40.0, 35.0, 25.0]  # gain 1 before learning
    state["gains"] = {"-10": [1.2, hc.MIN_SAMPLES]}
    learned = hc.curve_points(state, 1.0, 20.0)
    assert learned[1] == 62.0  # 20 + 1.0 · 1.2 · 35
    assert all(a > b for a, b in zip(learned, learned[1:], strict=False))
