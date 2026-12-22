"""Heat and cost per room and source; the weekly and monthly report."""

from datetime import date

from custom_components.climate_mesh.core import ledger as ldg


def _book(state, now, day, rooms):
    ldg.add(state, now, day, rooms, electricity_price=0.30, heat_price=0.12)


def test_books_heat_and_cost_by_source():
    st = ldg.new_state()
    rooms = {"r": {"split": (3000.0, 1000.0), "radiator": (1000.0, None), "heater": (0.0, None)}}
    _book(st, 0, "2026-12-21", rooms)  # first call: nothing yet
    _book(st, 600, "2026-12-21", rooms)  # 10 min
    s = ldg.summary(st, date(2026, 12, 21), date(2026, 12, 21))
    # 3 kW for 1/6 h = 0.5 kWh from the split (1/6 kWh electricity), 1/6 kWh radiator.
    assert s["sources"]["split"]["heat"] == 0.5
    assert s["sources"]["split"]["cost"] == round(1 / 6 * 0.30, 2)
    assert s["sources"]["radiator"]["cost"] == round(1 / 6 * 0.12, 2)
    assert "heater" not in s["sources"]
    # Against radiators only: 4/6 kWh at 0.12 = 0.08 €, paid 0.05 + 0.02.
    assert s["reference"] == 0.08 and s["saved"] == round(0.08 - (0.05 + 0.02), 2)
    assert s["rooms"]["r"]["sources"] == {"split": 0.5, "radiator": 0.2}


def test_a_gap_counts_at_most_ten_minutes():
    st = ldg.new_state()
    rooms = {"r": {"radiator": (6000.0, None)}}
    _book(st, 0, "2026-12-21", rooms)
    _book(st, 5 * 3600, "2026-12-21", rooms)
    assert ldg.summary(st, date(2026, 12, 21), date(2026, 12, 21))["heat"] == 1.0


def test_fuel_heater_has_heat_only():
    st = ldg.new_state()
    rooms = {"r": {"fuel": (2000.0, None)}}
    _book(st, 0, "2026-12-21", rooms)
    _book(st, 600, "2026-12-21", rooms)
    s = ldg.summary(st, date(2026, 12, 21), date(2026, 12, 21))
    assert s["heat"] == 0.3 and s["cost"] == 0 and s["reference"] == 0


def test_periods_and_due_once():
    today = date(2026, 12, 28)  # a Monday
    p = ldg.periods(today)
    assert p["last_week"] == (date(2026, 12, 21), date(2026, 12, 27))
    assert p["last_month"] == (date(2026, 11, 1), date(2026, 11, 30))
    st = ldg.new_state()
    assert ldg.due(st, today, "both") is None  # nothing booked
    st["days"]["2026-12-22"] = {}
    key = ldg.due(st, today, "weekly")
    assert key == "week:2026-12-21"
    ldg.mark_sent(st, key)
    assert ldg.due(st, today, "weekly") is None
    assert ldg.due(st, today, "off") is None
    st["days"]["2026-12-05"] = {}
    assert ldg.due(st, date(2027, 1, 1), "monthly") == "month:2026-12"
