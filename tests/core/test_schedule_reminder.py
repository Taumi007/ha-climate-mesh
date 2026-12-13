"""Schedules, time-of-use tariff, preferred source and the ventilation reminder."""

from datetime import datetime, time, timedelta

from custom_components.climate_mesh.core.dispatch import DispatchSettings, Source, dispatch
from custom_components.climate_mesh.core.hvac_mode import Demand
from custom_components.climate_mesh.core.reminder import Reminder
from custom_components.climate_mesh.core.schedule import (
    LowTariff,
    electricity_price,
    in_window,
    schedule_state,
)

PRESETS = ("comfort", "eco", "sleep", "away", "boost")


def test_in_window_crosses_midnight() -> None:
    assert in_window(time(23), time(22), time(7))
    assert in_window(time(6, 59), time(22), time(7))
    assert not in_window(time(7), time(22), time(7))
    assert not in_window(time(12), time(12), time(12))


def test_schedule_state() -> None:
    off = schedule_state(False, {}, setback_preset="sleep", presets=PRESETS)
    assert off.preset == "sleep" and off.preferred_source is None
    on = schedule_state(True, {}, setback_preset="eco", presets=PRESETS)
    assert on.preset == "comfort"
    block = schedule_state(
        True, {"preset": "Boost", "source": "radiator"}, setback_preset="eco", presets=PRESETS
    )
    assert block.preset == "boost" and block.preferred_source == "radiator"
    junk = schedule_state(
        True, {"preset": "party", "source": "fire"}, setback_preset="eco", presets=PRESETS
    )
    assert junk.preset == "comfort" and junk.preferred_source is None


def test_low_tariff_by_month_and_time() -> None:
    low = LowTariff(0.12, time(12), time(16), frozenset({5, 6, 7, 8}))
    assert electricity_price(0.30, low, datetime(2026, 7, 1, 13)) == 0.12
    assert electricity_price(0.30, low, datetime(2026, 7, 1, 17)) == 0.30
    assert electricity_price(0.30, low, datetime(2026, 12, 1, 13)) == 0.30
    every_month = LowTariff(0.12, time(12), time(16), frozenset())
    assert electricity_price(0.30, every_month, datetime(2026, 12, 1, 13)) == 0.12
    assert electricity_price(0.30, None, datetime(2026, 7, 1, 13)) == 0.30


def test_preferred_source_wins_when_available() -> None:
    common = dict(
        window_open=False,
        heat_pump_cost=0.08,
        heat_pump_cop=3.0,
        radiator_cost=0.13,
        radiator_available=True,
    )
    cheapest = dispatch(Demand.HEAT, settings=DispatchSettings(), **common)
    assert cheapest.source is Source.HEAT_PUMP
    preferred = dispatch(
        Demand.HEAT, settings=DispatchSettings(preferred=Source.RADIATOR), **common
    )
    assert preferred.source is Source.RADIATOR and "preferred by schedule" in preferred.reason
    # A preferred source that cannot serve is skipped
    cold = dispatch(
        Demand.HEAT,
        settings=DispatchSettings(preferred=Source.HEAT_PUMP, min_outdoor=-7),
        outdoor=-10,
        **common,
    )
    assert cold.source is Source.RADIATOR


def test_reminder_settles_repeats_and_respects_quiet_hours() -> None:
    t0 = datetime(2026, 12, 13, 12)
    rem = Reminder(interval=timedelta(minutes=60))
    assert not rem.update(True, False, t0)  # just started
    assert rem.update(True, False, t0 + timedelta(minutes=5))
    assert not rem.update(True, False, t0 + timedelta(minutes=30))
    assert rem.update(True, False, t0 + timedelta(minutes=66))
    assert not rem.update(False, False, t0 + timedelta(minutes=70))  # cleared
    assert not rem.update(True, True, t0 + timedelta(minutes=80))  # quiet hours
    assert not rem.update(True, True, t0 + timedelta(minutes=90))
    assert rem.update(True, False, t0 + timedelta(minutes=91))
