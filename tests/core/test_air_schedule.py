"""Ventilation, humidity and purifier blocks in weekly plans."""

from datetime import datetime

import pytest

from custom_components.climate_mesh.core import air_schedule as asch

MON_0715 = datetime(2026, 12, 28, 7, 15)  # a Monday
TUE_0130 = datetime(2026, 12, 29, 1, 30)


def _plan(track, *blocks, rooms=("a",), name="P", **extra):
    return {"name": name, "enabled": True, "rooms": list(rooms), track: list(blocks), **extra}


def test_blocks_and_midnight():
    morning = {"start": "07:00", "end": "07:30", "days": [0], "level": 60}
    night = {"start": "22:00", "end": "06:00", "days": [0], "level": 20}
    blocks = asch.blocks_from([morning, night])
    block, since = asch.active_block(blocks, MON_0715)
    assert block.data["level"] == 60 and since == 15
    # Monday's night block runs into Tuesday
    block, since = asch.active_block(blocks, TUE_0130)
    assert block.data["level"] == 20 and since == 210
    assert asch.active_block(blocks, datetime(2026, 12, 28, 12, 0)) is None


def test_most_specific_plan_wins_per_track():
    house = _plan("ventilation", rooms=("a", "b", "c"), name="Bäder")
    own = _plan("humidity", rooms=("a",), name="Bad OG")
    own_vent = _plan("ventilation", rooms=("a",), name="Bad OG Lüften")
    plans = [house, own]
    assert asch.plan_for(plans, "a", "ventilation")["name"] == "Bäder"
    assert asch.plan_for(plans, "a", "humidity")["name"] == "Bad OG"
    assert asch.plan_for([house, own_vent], "a", "ventilation")["name"] == "Bad OG Lüften"
    assert asch.plan_for(plans, "b", "humidity") is None
    # A plan without switch points sets no temperature
    assert asch.plan_for(plans, "a", "temperature") is None


def _fans(block=None, *, demand=(False, "", ()), window=False, supply=False, **kw):
    plan = _plan("ventilation", *([block] if block else []), **kw)
    state = asch.track_state(plan, "ventilation", MON_0715)
    on, reason, purposes = demand
    return asch.scheduled_fans(
        state,
        demand_on=on,
        demand_reason=reason,
        demand_purposes=purposes,
        window_open=window,
        has_supply=supply,
    )


BLOCK = {"start": "07:00", "end": "07:30", "days": [0], "direction": "exhaust", "level": 60}


def test_block_runs_its_direction_and_level():
    cmd = _fans(BLOCK)
    assert (cmd.exhaust, cmd.supply, cmd.percentage) == (True, False, 60)
    assert "schedule P: exhaust 60 % until 07:30" in cmd.reason
    # With a supply fan the exhaust never runs alone
    cmd = _fans(BLOCK, supply=True)
    assert cmd.exhaust and cmd.supply and "never exhaust alone" in cmd.reason
    supply_only = {**BLOCK, "direction": "supply"}
    cmd = _fans(supply_only, supply=True)
    assert (cmd.exhaust, cmd.supply) == (False, True)
    assert not _fans(BLOCK, window=True).exhaust


def test_no_block_is_off_but_demand_may_run():
    cmd = _fans()
    assert not cmd.exhaust and "no block now, off" in cmd.reason
    shower = (True, "humid 72 %", ("humidity",))
    cmd = _fans(demand=shower)
    assert cmd.exhaust and cmd.supply and "allows demand" in cmd.reason
    # The plan forbids demand outside its blocks; radon still runs
    assert not _fans(demand=shower, ventilation_demand=False).exhaust
    radon = (True, "radon 300 Bq/m³", ("radon",))
    assert _fans(demand=radon, ventilation_demand=False).exhaust
    # A block at 0 % locks the fans off
    locked = {**BLOCK, "level": 0}
    assert not _fans(locked, demand=shower).exhaust


def test_interval_within_a_block():
    block = {**BLOCK, "start": "07:00", "end": "09:00", "run": 10, "every": 30}
    assert _fans(block).exhaust is False  # 15 min in: between runs
    assert "next run in 15 min" in _fans(block).reason
    block = {**block, "start": "07:10"}
    assert _fans(block).exhaust  # 5 min in


def test_fan_extras_only_what_the_fan_supports():
    cmd = asch.ScheduledFans(True, False, 40, "sleep", True, "reverse")
    full = {"percentage": 0, "preset_modes": ["sleep"], "oscillating": False}
    full["direction"] = "forward"
    assert asch.fan_extras(full, cmd, True) == {
        "preset_mode": "sleep",
        "oscillating": True,
        "direction": "reverse",
    }
    assert asch.fan_extras({"percentage": 0}, cmd, True) == {"percentage": 40}
    assert asch.fan_extras(full, cmd, False) == {}


def test_purifier_modes():
    def pur(block=None, **kw):
        plan = _plan("purifier", *([block] if block else []), **kw)
        state = asch.track_state(plan, "purifier", MON_0715)
        return asch.scheduled_purifier(state, night_percentage=20, presets=("auto", "sleep"))

    assert pur().use_auto
    assert not pur(purifier_demand=False).use_auto and not pur(purifier_demand=False).on
    block = {"start": "07:00", "end": "08:00", "days": [0], "mode": "night"}
    assert pur(block).preset == "sleep"
    level = pur({**block, "mode": "level", "level": 55})
    assert (level.on, level.percentage) == (True, 55)


@pytest.mark.parametrize(
    ("track", "raw"),
    [
        ("humidity", {"start": "07:00", "end": "08:00", "target": 90}),
        ("ventilation", {"start": "07:00", "end": "07:00"}),
        ("ventilation", {"start": "07:00", "end": "08:00", "direction": "up"}),
        ("ventilation", {"start": "07:00", "end": "08:00", "run": 40, "every": 30}),
        ("purifier", {"start": "07:00", "end": "08:00", "days": []}),
    ],
)
def test_bad_blocks_are_refused(track, raw):
    with pytest.raises(ValueError):
        asch.clean_block(track, raw)


def test_clean_block_defaults():
    out = asch.clean_block("ventilation", {"start": "7:00", "end": "07:30:00"})
    assert out == {
        "start": "07:00",
        "end": "07:30",
        "days": [0, 1, 2, 3, 4, 5, 6],
        "direction": "both",
        "level": 100,
        "demand": True,
    }
