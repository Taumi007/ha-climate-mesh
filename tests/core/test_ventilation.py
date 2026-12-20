"""Fans, supply/exhaust pairs, radon suction and dehumidifier."""

from __future__ import annotations

from custom_components.climate_mesh.core import ventilation as v


def _inp(**kw) -> v.FanInputs:
    base = {
        "purposes": frozenset({"humidity"}),
        "humidity": 70.0,
        "abs_inside": 10.0,
        "abs_outside": 5.0,
        "humidity_limit": 60.0,
    }
    base.update(kw)
    return v.FanInputs(**base)


def test_humid_room_with_drier_outdoor_air_runs() -> None:
    cmd = v.plan_fan(_inp())
    assert cmd.on and cmd.purposes == ("humidity",)
    assert "5.0 g/m³ drier" in cmd.reason


def test_wetter_outdoor_air_keeps_the_fan_off() -> None:
    cmd = v.plan_fan(_inp(abs_outside=9.8))
    assert not cmd.on
    assert "not drier" in cmd.reason


def test_humidity_hysteresis() -> None:
    # Below the limit: off; running and only 3 % below: keeps running
    assert not v.plan_fan(_inp(humidity=58.0)).on
    assert v.plan_fan(_inp(humidity=58.0, currently_on=True)).on
    assert not v.plan_fan(_inp(humidity=54.0, currently_on=True)).on
    # Absolute difference: 0.8 g/m³ does not start, but keeps a running fan
    assert not v.plan_fan(_inp(abs_outside=9.2)).on
    assert v.plan_fan(_inp(abs_outside=9.2, currently_on=True)).on


def test_cold_room_is_not_aired_for_humidity() -> None:
    cmd = v.plan_fan(_inp(too_cold=True))
    assert not cmd.on and "too cold" in cmd.reason


def test_presence_with_after_run() -> None:
    p = frozenset({"presence"})
    assert v.plan_fan(_inp(purposes=p, occupied=True, now=1000.0)).on
    after = v.plan_fan(_inp(purposes=p, occupied=False, last_occupied=1000.0, now=1300.0))
    assert after.on and "5 min left" in after.reason
    assert not v.plan_fan(_inp(purposes=p, occupied=False, last_occupied=1000.0, now=1700.0)).on
    # Smell is no heat question
    assert v.plan_fan(_inp(purposes=p, occupied=True, too_cold=True)).on


def test_radon_through_an_open_door() -> None:
    p = frozenset({"radon"})
    cmd = v.plan_fan(_inp(purposes=p, radon=250.0, radon_from="Gang Keller"))
    assert cmd.on and "Gang Keller (door open)" in cmd.reason
    assert not v.plan_fan(_inp(purposes=p, radon=150.0)).on
    assert v.plan_fan(_inp(purposes=p, radon=150.0, currently_on=True)).on
    assert not v.plan_fan(_inp(purposes=p, radon=90.0, currently_on=True)).on


def test_pair_never_exhausts_alone() -> None:
    cmd = v.plan_fan(_inp(supply_missing=("Zuluft",)))
    assert not cmd.on and "never exhaust alone" in cmd.reason


def test_window_open_stops_the_fan() -> None:
    assert not v.plan_fan(_inp(window_open=True)).on


def test_wall_limit() -> None:
    assert v.effective_limit(60, 52) == 52
    assert v.effective_limit(60, 30) == v.MIN_HUMIDITY_LIMIT
    assert v.effective_limit(60, None) == 60


def test_radon_suction_always_on() -> None:
    assert v.plan_radon_suction(radon=None).on
    assert v.plan_radon_suction(radon=40).on


def test_dehumidifier() -> None:
    kw = {"enabled": True, "limit": 60.0, "window_open": False, "currently_on": False}
    cmd = v.plan_dehumidifier(humidity=65.0, **kw)
    assert cmd.on and cmd.humidity == 55
    assert not v.plan_dehumidifier(humidity=58.0, **kw).on
    assert v.plan_dehumidifier(humidity=58.0, **{**kw, "currently_on": True}).on
    # The fan dries with outdoor air: wait, unless far too humid
    assert not v.plan_dehumidifier(humidity=65.0, fan_drying=True, **kw).on
    assert v.plan_dehumidifier(humidity=72.0, fan_drying=True, **kw).on
    assert not v.plan_dehumidifier(humidity=65.0, **{**kw, "enabled": False}).on


def test_timer_runs_whatever_else() -> None:
    cmd = v.plan_fan(_inp(humidity=30.0, window_open=True, timer_until=1600.0, now=1000.0))
    assert cmd.on and cmd.purposes == ("timer",) and "10 min left" in cmd.reason
    assert not v.plan_fan(_inp(humidity=30.0, timer_until=900.0, now=1000.0)).on
    # Never exhaust alone, not even on a timer
    assert not v.plan_fan(_inp(timer_until=1600.0, now=1000.0, supply_missing=("Zuluft",))).on


def test_interval_runs() -> None:
    p = frozenset({"interval"})
    # 02:05 with 2 h / 15 min: running, 10 min left; 02:20: off
    on = v.plan_fan(_inp(purposes=p, local_seconds=2 * 3600 + 300))
    assert on.on and "10 min left" in on.reason
    assert not v.plan_fan(_inp(purposes=p, local_seconds=2 * 3600 + 1200)).on
    assert not v.plan_fan(_inp(purposes=p, local_seconds=3 * 3600 + 60)).on


def test_abs_start_runs_a_drying_room() -> None:
    # 40 % but 4.2 g/m³ more water than outside, start at 4: runs
    cmd = v.plan_fan(_inp(humidity=40.0, abs_inside=9.2, abs_outside=5.0, abs_start=4.0))
    assert cmd.on and "4.2 g/m³" in cmd.reason
    assert not v.plan_fan(_inp(humidity=40.0, abs_inside=8.6, abs_outside=5.0, abs_start=4.0)).on
    on = _inp(humidity=40.0, abs_inside=8.6, abs_outside=5.0, abs_start=4.0, currently_on=True)
    assert v.plan_fan(on).on


def test_dusty_outdoor_air_skips_air_exchange_only() -> None:
    base = dict(purposes=frozenset({"interval", "humidity", "radon", "air_quality"}))
    run = v.FanInputs(**base, local_seconds=60, outdoor_pm25=40)
    cmd = v.plan_fan(run)
    assert not cmd.on and "interval run skipped" in cmd.reason
    assert v.plan_fan(v.FanInputs(**base, local_seconds=60, outdoor_pm25=10)).on
    assert not v.plan_fan(v.FanInputs(**base, air_level=2, outdoor_pm25=40)).on
    # Radon and humidity still run
    assert v.plan_fan(v.FanInputs(**base, radon=250, outdoor_pm25=40)).on
    wet = v.FanInputs(**base, humidity=75, abs_inside=12, abs_outside=4, outdoor_pm25=40)
    assert v.plan_fan(wet).on


def test_free_cooling_runs_with_cooler_drier_air():
    from custom_components.climate_mesh.core import ventilation as v

    base = dict(
        purposes=frozenset({"cooling"}),
        temperature=26.0,
        outdoor_temperature=19.0,
        cool_limit=25.0,
        abs_inside=12.0,
        abs_outside=11.0,
    )
    cmd = v.plan_fan(v.FanInputs(**base))
    assert cmd.on and cmd.purposes == ("cooling",)
    # only 2 K cooler: not started, but a running fan keeps going
    cmd = v.plan_fan(v.FanInputs(**{**base, "outdoor_temperature": 24.0}))
    assert not cmd.on and "only 2.0 K cooler" in cmd.reason
    assert v.plan_fan(v.FanInputs(**{**base, "outdoor_temperature": 24.0, "currently_on": True})).on
    # muggy outside
    cmd = v.plan_fan(v.FanInputs(**{**base, "abs_outside": 14.0}))
    assert not cmd.on and "more humid" in cmd.reason
    # room not warm
    assert not v.plan_fan(v.FanInputs(**{**base, "temperature": 23.0})).on
    # not among the purposes
    assert not v.plan_fan(v.FanInputs(**{**base, "purposes": frozenset({"humidity"})})).on
