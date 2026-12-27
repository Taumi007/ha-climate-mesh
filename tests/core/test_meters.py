"""Substation counters per day and the return limit's share."""

from datetime import date

from custom_components.climate_mesh.core import meters, return_limit


def test_counters_book_the_rise_per_day() -> None:
    s = meters.new_state()
    meters.count(s, "2026-01-01", {"heating": 1000.0, "hot_water": 500.0})
    meters.count(s, "2026-01-01", {"heating": 1010.0, "hot_water": 502.0})
    meters.count(s, "2026-01-02", {"heating": 1030.0, "hot_water": 502.0})
    meters.count(s, "2026-01-02", {"heating": 5.0})  # meter replaced
    meters.count(s, "2026-01-02", {"heating": 7.0})
    t = meters.totals(s, date(2026, 1, 1), date(2026, 1, 2))
    assert t == {"heating": 32.0, "hot_water": 2.0}
    assert meters.hot_water_share(t) == round(2 / 34 * 100, 1)


def test_return_limit_share_over_the_heating_time() -> None:
    s = return_limit.new_state()
    t = 1_000_000.0
    return_limit.record(s, t, heating=True, active=False)
    for i in range(1, 25):  # 4 h in 10-minute steps, the limit 1 h of it
        return_limit.record(s, t + i * 600, heating=True, active=i > 18)
    assert return_limit.share(s) == 25.0
    assert return_limit.share(return_limit.new_state()) is None
