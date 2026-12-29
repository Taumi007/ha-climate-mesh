"""Active control: commands, cycle limits, manual overrides."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service

from .test_integration import _set_house, _setup

NOON = "2026-12-13 20:00:00+00:00"  # 12:00 in the test time zone (US/Pacific)

SPLIT = (
    "off",
    {
        "hvac_modes": ["off", "heat_cool", "cool", "heat", "fan_only", "dry"],
        "fan_modes": ["auto", "low", "medium", "high", "middle", "focus", "diffuse", "quiet"],
        "min_temp": 16,
        "max_temp": 31,
        "target_temp_step": 1,
        "temperature": 21,
        "fan_mode": "auto",
    },
)
RADIATOR = (
    "heat",
    {"hvac_modes": ["off", "heat"], "min_temp": 5, "max_temp": 25, "temperature": 21},
)
HUMIDIFIER = (
    "off",
    {
        "available_modes": ["auto", "normal", "sleep"],
        "min_humidity": 30,
        "max_humidity": 80,
        "humidity": 57,
        "mode": "auto",
    },
)
PURIFIER = ("off", {"preset_modes": ["Auto", "Normal"], "percentage": 0})


def _devices(hass: HomeAssistant, split=SPLIT, context: Context | None = None) -> None:
    hass.states.async_set("climate.bedroom_split", split[0], split[1], context=context)
    hass.states.async_set("climate.bedroom_radiator", *RADIATOR)
    hass.states.async_set("humidifier.bedroom", *HUMIDIFIER)
    hass.states.async_set("fan.bedroom_purifier", *PURIFIER)


def _mock_services(hass: HomeAssistant) -> dict[str, list]:
    """Mock device services; call after setup, which registers the real ones."""
    calls: dict[str, list] = {}
    for domain, names in {
        "climate": ("set_hvac_mode", "set_temperature", "set_fan_mode"),
        "humidifier": ("turn_on", "turn_off", "set_humidity", "set_mode"),
        "fan": ("turn_on", "turn_off", "set_percentage"),
    }.items():
        for name in names:
            calls[f"{domain}.{name}"] = async_mock_service(hass, domain, name)
    return calls


def _sent(calls: dict[str, list], entity_id: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for key, items in calls.items():
        for call in items:
            target = call.data["entity_id"]
            if entity_id in ([target] if isinstance(target, str) else target):
                out[key] = {k: v for k, v in call.data.items() if k != "entity_id"}
    return out


async def _activate(hass: HomeAssistant) -> None:
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": "select.schlafzimmer_control", "option": "active"},
        blocking=True,
    )
    await hass.async_block_till_done()


async def test_shadow_shows_plan_without_calls(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    await _setup(hass)
    services = _mock_services(hass)
    select = hass.states.get("select.schlafzimmer_control")
    assert select.state == "shadow"
    assert select.attributes["split"]["plan"]["state"] == "heat"
    assert select.attributes["split"]["status"] == "shadow"
    assert all(not c for c in services.values())


async def test_active_heats_with_split_and_radiator_backup(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    await _setup(hass)
    services = _mock_services(hass)
    await _activate(hass)

    split = _sent(services, "climate.bedroom_split")
    # Mode and setpoint in one command; nothing else until the unit follows
    assert split == {"climate.set_temperature": {"hvac_mode": "heat", "temperature": 21.0}}

    radiator = _sent(services, "climate.bedroom_radiator")
    assert radiator["climate.set_temperature"] == {"temperature": 19.0}

    humidifier = _sent(services, "humidifier.bedroom")
    assert list(humidifier) == ["humidifier.turn_on"]  # settings follow once it is on
    hass.states.async_set("humidifier.bedroom", "on", HUMIDIFIER[1])
    await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    humidifier = _sent(services, "humidifier.bedroom")
    assert humidifier["humidifier.set_humidity"]["humidity"] <= 45

    # Clean air: the purifier stays off, nothing sent
    assert _sent(services, "fan.bedroom_purifier") == {}

    select = hass.states.get("select.schlafzimmer_control")
    status = select.attributes["split"]["status"]
    assert status.startswith("sent") or "waiting" in status or "fell back" in status
    assert hass.states.get("climate.schlafzimmer").attributes["shadow_mode"] is False

    # The unit reports heating; the fan follows once it has settled
    _devices(hass, split=("heat", SPLIT[1]))
    await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    # 1 K below setpoint -> medium
    assert _sent(services, "climate.bedroom_split")["climate.set_fan_mode"] == {
        "fan_mode": "medium"
    }


async def test_split_settings_one_at_a_time(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    # Heating already, but with the wrong setpoint and fan
    _devices(hass, split=("heat", {**SPLIT[1], "temperature": 18, "fan_mode": "high"}))
    await _setup(hass)
    services = _mock_services(hass)
    await _activate(hass)
    split = _sent(services, "climate.bedroom_split")
    assert split == {"climate.set_temperature": {"temperature": 21.0}}

    # Nothing more until the unit reports the new setpoint
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert "climate.set_fan_mode" not in _sent(services, "climate.bedroom_split")

    _devices(hass, split=("heat", {**SPLIT[1], "temperature": 21, "fan_mode": "high"}))
    await hass.async_block_till_done()
    assert _sent(services, "climate.bedroom_split")["climate.set_fan_mode"] == {
        "fan_mode": "medium"
    }


async def test_split_falling_back_is_retried(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    await _setup(hass)
    services = _mock_services(hass)
    await _activate(hass)

    def commands() -> list:
        return [
            c
            for c in services["climate.set_temperature"]
            if c.data["entity_id"] == "climate.bedroom_split"
        ]

    sent = len(commands())
    assert sent == 1

    def status() -> str:
        return hass.states.get("select.schlafzimmer_control").attributes["split"]["status"]

    for _ in range(3):
        # The unit takes the command, then drops back to off on its own
        _devices(hass, split=("heat", SPLIT[1]))
        await hass.async_block_till_done()
        freezer.tick(timedelta(seconds=5))
        _devices(hass)
        await hass.async_block_till_done()
        assert "minimum cycle" not in status()
        assert "manual override" not in status()
        freezer.tick(timedelta(minutes=2))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        assert len(commands()) == sent + 1
        assert commands()[-1].data["hvac_mode"] == "heat"
        sent += 1

    # One more fall-back: give up for a while instead of hammering the unit
    _devices(hass, split=("heat", SPLIT[1]))
    await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=5))
    _devices(hass)
    await hass.async_block_till_done()
    freezer.tick(timedelta(minutes=2))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert status().startswith("error: device did not keep heat")
    assert len(commands()) == sent


async def test_minimum_cycle_and_window(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    await _setup(hass)
    services = _mock_services(hass)
    await _activate(hass)
    # The split reports heating as commanded
    _devices(hass, split=("heat", {**SPLIT[1], "fan_mode": "medium"}))
    await hass.async_block_till_done()
    services["climate.set_hvac_mode"].clear()
    services["climate.set_temperature"].clear()

    # Room overheats right away: wants off, but the minimum cycle holds it
    hass.states.async_set("sensor.bedroom_temperature", "23.0", {"unit_of_measurement": "°C"})
    await hass.async_block_till_done()
    assert not _sent(services, "climate.bedroom_split").get("climate.set_hvac_mode")
    assert (
        "minimum cycle"
        in hass.states.get("select.schlafzimmer_control").attributes["split"]["status"]
    )

    # An open window switches off at once
    hass.states.async_set("binary_sensor.bedroom_window", "on")
    await hass.async_block_till_done()
    assert _sent(services, "climate.bedroom_split")["climate.set_hvac_mode"] == {"hvac_mode": "off"}


async def test_failing_device_backs_off(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    await _setup(hass)
    services = _mock_services(hass)
    attempts = []

    async def refuse(call) -> None:
        attempts.append(call)
        raise HomeAssistantError("Water lock error")

    hass.services.async_register("humidifier", "turn_on", refuse)
    await _activate(hass)
    assert len(attempts) == 1
    status = hass.states.get("select.schlafzimmer_control").attributes["humidifier"]["status"]
    assert status.startswith("error: Water lock error (retry at")

    freezer.tick(timedelta(minutes=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(attempts) == 1

    freezer.tick(timedelta(minutes=11))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(attempts) == 2
    # The refused attempts did not start the minimum cycle time
    status = hass.states.get("select.schlafzimmer_control").attributes["humidifier"]["status"]
    assert "minimum cycle" not in status
    assert services  # other devices still mocked


async def test_humidifier_droplets_and_night_level(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-12-13 06:30:00+00:00")
    _devices(hass)  # the humidifier has been off for a while
    freezer.move_to("2026-12-13 07:00:00+00:00")  # 23:00 local: quiet hours
    _set_house(hass)
    hass.states.async_set("sensor.bedroom_pm25", "60", {"unit_of_measurement": "µg/m³"})
    await _setup(hass)
    _mock_services(hass)
    select = "select.schlafzimmer_control"
    purifier = hass.states.get(select).attributes["purifier"]
    assert purifier["plan"] == {"state": "on", "percentage": 20}  # level 2 of 10

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": "number.schlafzimmer_air_purifier_max_level_at_night", "value": 1},
        blocking=True,
    )
    assert hass.states.get(select).attributes["purifier"]["plan"]["percentage"] == 10

    # The humidifier runs: PM2.5 is probably droplets. The purifier still runs,
    # limited; air quality and the reminder ignore PM2.5.
    hass.states.async_set("humidifier.bedroom", "on", HUMIDIFIER[1])
    await hass.async_block_till_done()
    purifier = hass.states.get(select).attributes["purifier"]
    assert purifier["plan"] == {"state": "on", "percentage": 10}
    assert "humidifier running" in purifier["reason"]
    quality = hass.states.get("sensor.schlafzimmer_air_quality")
    assert quality.attributes["pm25_ignored_humidifier"] is True
    assert quality.state == "good"

    # 15 min after it stopped, PM2.5 counts again
    hass.states.async_set("humidifier.bedroom", "off", HUMIDIFIER[1])
    freezer.tick(timedelta(minutes=16))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(select).attributes["purifier"]["plan"]["state"] == "on"


async def test_manual_change_pauses_control(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    await _setup(hass)
    services = _mock_services(hass)
    await _activate(hass)
    _devices(hass, split=("heat", {**SPLIT[1], "fan_mode": "medium"}))
    await hass.async_block_till_done()

    # Later someone sets the fan to high in the app
    freezer.tick(timedelta(minutes=5))
    _devices(
        hass,
        split=("heat", {**SPLIT[1], "fan_mode": "high"}),
        context=Context(user_id="someone"),
    )
    await hass.async_block_till_done()
    services["climate.set_fan_mode"].clear()
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert not _sent(services, "climate.bedroom_split").get("climate.set_fan_mode")
    status = hass.states.get("select.schlafzimmer_control").attributes["split"]["status"]
    assert status.startswith("manual override")

    # After the pause ClimateMesh takes over again
    freezer.tick(timedelta(minutes=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _sent(services, "climate.bedroom_split")["climate.set_fan_mode"] == {
        "fan_mode": "medium"
    }


async def test_schedule_sets_preset_and_preferred_source(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    hass.states.async_set("schedule.bedroom", "on", {"source": "radiator"})
    await _setup(hass, schedule={"schedule_entity": "schedule.bedroom"})
    thermostat = hass.states.get("climate.schlafzimmer")
    assert thermostat.attributes["preset_mode"] == "comfort"
    assert thermostat.attributes["preferred_source"] == "radiator"
    source = hass.states.get("sensor.schlafzimmer_recommended_source")
    assert source.state == "radiator" and "preferred by schedule" in source.attributes["reason"]

    # A manual preset stays until the schedule changes
    await hass.services.async_call(
        "climate",
        "set_preset_mode",
        {"entity_id": "climate.schlafzimmer", "preset_mode": "boost"},
        blocking=True,
    )
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("climate.schlafzimmer").attributes["preset_mode"] == "boost"

    hass.states.async_set("schedule.bedroom", "off", {})
    await hass.async_block_till_done()
    thermostat = hass.states.get("climate.schlafzimmer")
    assert thermostat.attributes["preset_mode"] == "eco"
    assert thermostat.attributes["schedule"] == "off"


async def test_pv_bonus_raises_split_setpoint(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    # Room at the setpoint: no demand without PV
    hass.states.async_set("sensor.bedroom_temperature", "21.0", {"unit_of_measurement": "°C"})
    await _setup(hass)
    assert hass.states.get("sensor.schlafzimmer_demand").state == "idle"

    hass.states.async_set("sensor.grid_power", "-1500", {"unit_of_measurement": "W"})
    await hass.async_block_till_done()
    thermostat = hass.states.get("climate.schlafzimmer")
    assert thermostat.attributes["pv_bonus_active"] is True
    assert thermostat.attributes["effective_heat_setpoint"] == 22.0
    assert hass.states.get("sensor.schlafzimmer_demand").state == "heat"
    plan = hass.states.get("select.schlafzimmer_control").attributes["split"]["plan"]
    assert plan["state"] == "heat" and plan["temperature"] == 22.0


async def test_ventilation_reminder(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    events = []
    hass.bus.async_listen("climate_mesh_ventilation_reminder", events.append)
    await _setup(
        hass,
        notifications={
            "notify_service": "script.benachrichtigung_senden",
            "notify_data": {"interruption_level": "active"},
            "reminder_level": "critical",
            "reminder_interval": 60,
        },
    )
    sent = async_mock_service(hass, "script", "benachrichtigung_senden")

    hass.states.async_set("sensor.bedroom_co2", "1600", {"unit_of_measurement": "ppm"})
    await hass.async_block_till_done()
    assert not events  # settles for a few minutes first

    freezer.tick(timedelta(minutes=6))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(events) == 1 and events[0].data["pollutants"] == ["co2"]
    assert len(sent) == 1
    assert sent[0].data["interruption_level"] == "active"
    assert "CO₂" in sent[0].data["message"]

    freezer.tick(timedelta(minutes=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(sent) == 1  # not again within the interval


HEATER = (
    "off",
    {
        "hvac_modes": ["off", "heat", "fan_only"],
        "min_temp": 18,
        "max_temp": 30,
        "target_temp_step": 1,
    },
)


async def test_electric_heater_for_a_shower(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    hass.states.async_set("climate.bathroom_heater", *HEATER)
    hass.states.async_set("switch.heater_plug", "off")
    hass.states.async_set("sensor.heater_power", "0", {"unit_of_measurement": "W"})
    entry = await _setup(
        hass,
        extra={
            "electric_heater": {
                "heater": "climate.bathroom_heater",
                "plug": "switch.heater_plug",
                "power": "sensor.heater_power",
                "start_below": 2.0,
            }
        },
    )
    services = _mock_services(hass)
    switch_on = async_mock_service(hass, "switch", "turn_on")
    switch_off = async_mock_service(hass, "switch", "turn_off")
    await _activate(hass)

    def heater_status() -> dict:
        return hass.states.get("select.schlafzimmer_control").attributes["heater"]

    # climate.set_temperature is mocked for the devices: set the room directly
    room = next(iter(entry.runtime_data.rooms.values()))

    async def setpoint(value: float) -> None:
        room.targets.heat_setpoint = value
        room.targets.cool_setpoint = max(room.targets.cool_setpoint, value + 1)
        room.targets_changed()
        await hass.async_block_till_done()

    # Room at 20 °C, setpoint 21 °C: the radiator and split are enough
    assert heater_status()["plan"] == {"state": "off"}
    assert not _sent(services, "climate.bathroom_heater")

    # Shower: setpoint 25 °C -> heater and its plug on, aimed above the setpoint
    await setpoint(25)
    assert _sent(services, "climate.bathroom_heater")["climate.set_temperature"] == {
        "hvac_mode": "heat",
        "temperature": 27.0,
    }
    assert [c.data["entity_id"] for c in switch_on] == ["switch.heater_plug"]
    hass.states.async_set("climate.bathroom_heater", "heat", {**HEATER[1], "temperature": 27})
    hass.states.async_set("sensor.heater_power", "2000", {"unit_of_measurement": "W"})
    hass.states.async_set("switch.heater_plug", "on")
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.schlafzimmer_heat_supply").state) >= 2000

    # Shower over, setpoint back to 21 °C and the room is warm: off again
    freezer.tick(timedelta(minutes=15))
    hass.states.async_set("sensor.bedroom_temperature", "23.5", {"unit_of_measurement": "°C"})
    await setpoint(21)
    assert _sent(services, "climate.bathroom_heater")["climate.set_hvac_mode"] == {
        "hvac_mode": "off"
    }
    # The plug stays on for the fan's after-run
    assert not switch_off


async def test_heat_loss_measurement_survives_a_reload(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Only the heater runs, held at the target; a restart does not end it."""
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    hass.states.async_set("climate.bathroom_heater", *HEATER)
    hass.states.async_set("sensor.heater_power", "0", {"unit_of_measurement": "W"})
    entry = await _setup(
        hass,
        extra={
            "electric_heater": {
                "heater": "climate.bathroom_heater",
                "power": "sensor.heater_power",
            }
        },
    )
    services = _mock_services(hass)
    hub = entry.runtime_data
    room_id = next(iter(hub.rooms))
    await _activate(hass)

    def start() -> None:
        hub.measurement.start(room_id, 22.0, dt_util.utcnow().timestamp(), 0.0, 8.0, False)
        hub.async_evaluate()

    start()
    await hass.async_block_till_done()
    status = hass.states.get("select.schlafzimmer_control").attributes
    assert status["split"]["plan"]["state"] == "off"
    assert status["radiator"]["plan"]["state"] == "off"
    assert status["heater"]["plan"] == {"state": "heat", "temperature": 24.0}
    assert "measurement" in status["heater"]["reason"]
    assert _sent(services, "climate.bathroom_heater")
    loss = hass.states.get("sensor.schlafzimmer_heat_loss").attributes
    assert loss["measurement"]["phase"] == "heat_up"

    # Target reached: on to settling / measuring
    hass.states.async_set("sensor.bedroom_temperature", "22.0", {"unit_of_measurement": "°C"})
    await hass.async_block_till_done()
    freezer.tick(timedelta(minutes=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    phase = hass.states.get("sensor.schlafzimmer_heat_loss").attributes["measurement"]["phase"]
    assert phase in ("settle", "measure")

    # Restart: the stored measurement carries on
    freezer.tick(timedelta(minutes=2))
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    hub = entry.runtime_data
    assert hub.measurement.running(room_id) is not None
    phase = hass.states.get("sensor.schlafzimmer_heat_loss").attributes["measurement"]["phase"]
    assert phase in ("settle", "measure")

    # Shadow mode ends it: ClimateMesh may not switch the heater any more
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": "select.schlafzimmer_control", "option": "shadow"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert hub.measurement.running(room_id) is None


OFFSET = "number.bedroom_radiator_offset"
OFFSET_ATTRS = {"min": -10.0, "max": 10.0, "step": 0.1}


def _heating_hours(hub, room) -> float:
    return (hub.learning.thermostat.get(room.room_id) or {}).get("heating_hours", 0.0)


async def test_settled_offset_moves_into_the_thermostat(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    hass.states.async_set(OFFSET, "-1.0", OFFSET_ATTRS)
    entry = await _setup(
        hass,
        radiator={
            "climate": "climate.bedroom_radiator",
            "valve": "sensor.bedroom_valve",
            "nominal_power": 2350,
            "exponent": 1.3,
            "offset_entity": OFFSET,
        },
    )
    hub = entry.runtime_data
    room = next(iter(hub.rooms.values()))
    _mock_services(hass)
    set_value = async_mock_service(hass, "number", "set_value")
    settled = {
        "since": 0.0,
        "last": None,
        "offset": 0.8,
        "hours": 14.0,
        "heating_offset": 0.8,
        "heating_hours": 14.0,
    }
    hub.learning.thermostat[room.room_id] = dict(settled)

    # Shadow mode: only shown, nothing sent, nothing forgotten
    hass.states.async_set("sensor.bedroom_temperature", "20.1")
    await hass.async_block_till_done()
    assert room.snapshot.thermostat_offset["transfer"].endswith("(only in active mode)")
    assert not set_value
    assert hub.learning.thermostat[room.room_id]["heating_hours"] >= 14.0

    await _activate(hass)
    assert set_value[-1].data == {"entity_id": OFFSET, "value": -1.8}
    record = hub.learning.offset_transfer[room.room_id]
    assert record["value"] == -1.8 and record["amount"] == -0.8
    assert _heating_hours(hub, room) == 0.0  # learning again

    # The thermostat confirms: that is no outside change
    hass.states.async_set(OFFSET, "-1.8", OFFSET_ATTRS)
    await hass.async_block_till_done()
    assert hub.learning.offset_transfer[room.room_id]["amount"] == -0.8

    # Later someone calibrates in the Tado app: learning starts over from there
    hub.learning.thermostat[room.room_id] = dict(settled, heating_offset=0.3)
    freezer.tick(timedelta(minutes=20))
    hass.states.async_set(OFFSET, "-0.5", OFFSET_ATTRS, context=Context(user_id="someone"))
    await hass.async_block_till_done()
    record = hub.learning.offset_transfer[room.room_id]
    assert record["value"] == -0.5 and record["amount"] is None
    assert _heating_hours(hub, room) == 0.0
    assert all(c.data["value"] != -0.5 for c in set_value)


async def test_offset_stays_out_of_a_valve_on_a_wall_thermostat(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    hass.states.async_set(OFFSET, "-1.0", OFFSET_ATTRS)
    entry = await _setup(
        hass,
        radiator={
            "climate": "climate.bedroom_radiator",
            "valve": "sensor.bedroom_valve",
            "nominal_power": 2350,
            "exponent": 1.3,
            "offset_entity": OFFSET,
            "wireless_thermostat": "yes",
        },
    )
    hub = entry.runtime_data
    room = next(iter(hub.rooms.values()))
    _mock_services(hass)
    set_value = async_mock_service(hass, "number", "set_value")
    hub.learning.thermostat[room.room_id] = {
        "since": 0.0,
        "last": None,
        "offset": 0.8,
        "hours": 14.0,
        "heating_offset": 0.8,
        "heating_hours": 14.0,
    }
    await _activate(hass)
    assert not [c for c in set_value if c.data["entity_id"] == OFFSET]
    out = room.snapshot.thermostat_offset
    assert out["wireless"] is True
    assert "wireless room thermostat" in out["transfer"]


def test_wireless_thermostat_found_from_the_area(hass: HomeAssistant) -> None:
    from homeassistant.helpers import area_registry as ar
    from homeassistant.helpers import device_registry as dr
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.climate_mesh.coordinator import find_wireless_thermostat

    area = ar.async_get(hass).async_create("Bedroom")
    other = ar.async_get(hass).async_create("Hall")
    entry = MockConfigEntry(domain="tado")
    entry.add_to_hass(hass)
    reg = dr.async_get(hass)
    valve = reg.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={("tado", "VA1")},
        manufacturer="tado°",
        model="SRT01",
    )
    reg.async_update_device(valve.id, area_id=other.id)
    wall = reg.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={("tado", "SU1")},
        manufacturer="tado°",
        model="SU02",
    )
    reg.async_update_device(wall.id, area_id=area.id)
    assert find_wireless_thermostat(hass, area.id)
    assert not find_wireless_thermostat(hass, other.id)
    assert not find_wireless_thermostat(hass, None)


def test_measurement_message() -> None:
    from custom_components.climate_mesh.coordinator import _measurement_text

    run = {
        "phase": "done",
        "result": {
            "h_outside": 12.34,
            "h_calc": 15.0,
            "hours": 3.5,
            "stable": True,
            "cool_down": {"capacity": 0.82, "tau": 40.1},
        },
    }
    title, text = _measurement_text("de", "Klo OG", run)
    assert title == "Wärmeverlust Klo OG"
    assert text == (
        "Messung stabil, automatisch beendet nach 3,5 h: 12,3 W/K · berechnet 15,0 W/K (82 %)"
        " · Wärmespeicher 0,82 kWh/K, τ 40,1 h"
    )
    _, text = _measurement_text("en", "Loo", {"phase": "aborted", "reason": "door"})
    assert text == "Measurement aborted (door), no result."


async def test_fan_pair_radon_and_fuel_heater(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    hass.states.async_set("fan.cellar_exhaust", "off")
    hass.states.async_set("fan.cellar_supply", "off")
    hass.states.async_set("fan.radon_suction", "on")
    hass.states.async_set("sensor.cellar_radon", "260", {"unit_of_measurement": "Bq/m³"})
    hass.states.async_set("climate.diesel", "heat", {"hvac_action": "heating", "temperature": 21})
    hass.states.async_set("sensor.diesel_fuel", "0.2", {"unit_of_measurement": "L/h"})
    await _setup(
        hass,
        extra={
            "sensors": {
                "temperature": "sensor.bedroom_temperature",
                "humidity": "sensor.bedroom_humidity",
                "radon": "sensor.cellar_radon",
            },
            "air": {
                "ventilation": ["fan.cellar_exhaust"],
                "ventilation_supply": ["fan.cellar_supply"],
                "ventilation_purpose": ["radon"],
                "radon_fan": "fan.radon_suction",
            },
            "fuel_heater": {"climate": "climate.diesel", "fuel_rate": "sensor.diesel_fuel"},
        },
    )
    services = _mock_services(hass)
    climate_calls = async_mock_service(hass, "climate", "turn_on")
    attrs = hass.states.get("select.schlafzimmer_control").attributes
    # Shadow: both fans of the pair planned on, nothing sent
    assert attrs["fan:fan.cellar_exhaust"]["plan"] == {"state": "on"}
    assert attrs["supply:fan.cellar_supply"]["plan"] == {"state": "on"}
    assert "radon 260" in attrs["fan:fan.cellar_exhaust"]["reason"]
    assert attrs["radon_fan"]["plan"] == {"state": "on"}
    # The diesel heater is a heat source, never a controlled device
    assert not any("diesel" in str(v) for v in attrs.values())
    supply = hass.states.get("sensor.schlafzimmer_heat_supply")
    assert supply.attributes["sources"]["fuel_heater"]["power"] == 1780
    assert all(not c for c in services.values())

    await _activate(hass)
    assert _sent(services, "fan.cellar_exhaust") == {"fan.turn_on": {}}
    assert _sent(services, "fan.cellar_supply") == {"fan.turn_on": {}}
    assert not _sent(services, "climate.diesel") and not climate_calls

    # Supply fan gone: the exhaust must not run alone
    hass.states.async_set("fan.cellar_exhaust", "on")
    hass.states.async_set("fan.cellar_supply", "unavailable")
    freezer.tick(timedelta(minutes=15))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    attrs = hass.states.get("select.schlafzimmer_control").attributes
    assert attrs["fan:fan.cellar_exhaust"]["plan"] == {"state": "off"}
    assert "never exhaust alone" in attrs["fan:fan.cellar_exhaust"]["reason"]
    assert _sent(services, "fan.cellar_exhaust")["fan.turn_off"] == {}


async def test_fan_timer_action(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    hass.states.async_set("fan.toilet", "off")
    await _setup(hass, extra={"air": {"ventilation": ["fan.toilet"]}})
    services = _mock_services(hass)
    await _activate(hass)
    assert not _sent(services, "fan.toilet")

    await hass.services.async_call(
        "climate_mesh", "fan_timer", {"entity_id": "fan.toilet", "duration": 20}, blocking=True
    )
    await hass.async_block_till_done()
    attrs = hass.states.get("select.schlafzimmer_control").attributes
    assert attrs["fan:fan.toilet"]["plan"] == {"state": "on"}
    assert attrs["fan_timer_until"] is not None
    assert _sent(services, "fan.toilet") == {"fan.turn_on": {}}

    # A button toggles: a running timer stops, the fan goes off at once
    hass.states.async_set("fan.toilet", "on")
    await hass.services.async_call(
        "climate_mesh", "fan_timer", {"entity_id": "fan.toilet", "toggle": True}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get("select.schlafzimmer_control").attributes["fan_timer_until"] is None
    assert _sent(services, "fan.toilet")["fan.turn_off"] == {}


async def test_preheat_starts_next_block_early(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    hass.states.async_set("sensor.bedroom_temperature", "19.5", {"unit_of_measurement": "°C"})
    at = dt_util.utcnow() + timedelta(hours=3)
    hass.states.async_set("schedule.bedroom", "off", {"next_event": at.isoformat()})
    await _setup(hass, schedule={"schedule_entity": "schedule.bedroom"})
    thermostat = hass.states.get("climate.schlafzimmer")
    assert thermostat.attributes["preset_mode"] == "eco"
    pre = thermostat.attributes["preheat"]
    assert pre["enabled"] and not pre["active"] and pre["lead"] > 0
    lead = pre["lead"]

    freezer.tick(timedelta(hours=3) - timedelta(hours=lead) + timedelta(minutes=2))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    thermostat = hass.states.get("climate.schlafzimmer")
    assert thermostat.attributes["preset_mode"] == "comfort"
    assert thermostat.attributes["preheat"]["active"]

    # The schedule switching on later keeps comfort
    hass.states.async_set("schedule.bedroom", "on", {})
    await hass.async_block_till_done()
    assert hass.states.get("climate.schlafzimmer").attributes["preset_mode"] == "comfort"


async def test_shading_moves_blinds_only_in_active_mode(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    hass.states.async_set("sensor.bedroom_temperature", "26.0", {"unit_of_measurement": "°C"})
    hass.states.async_set("sensor.radiation", "600", {"unit_of_measurement": "W/m²"})
    hass.states.async_set("cover.bedroom_blind", "open", {"current_position": 100})
    await _setup(
        hass,
        extra={"shading": {"covers": ["cover.bedroom_blind"], "shade_position": 30}},
        outdoor={"solar_radiation": "sensor.radiation"},
    )
    calls = async_mock_service(hass, "cover", "set_cover_position")
    select = hass.states.get("select.schlafzimmer_control")
    assert select.attributes["cover:cover.bedroom_blind"]["plan"] == {"current_position": 30}
    assert hass.states.get("climate.schlafzimmer").attributes["shading"]["mode"] == "shade"
    assert not calls

    await _activate(hass)
    assert calls and calls[-1].data["position"] == 30


async def test_heater_pid_pwm_and_autotune(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, hass_ws_client
) -> None:
    """PID mode pulses the heater; the autotune is started from the panel."""
    client = await hass_ws_client(hass)  # authenticate before the clock is frozen
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    hass.states.async_set("switch.bedroom_heater", "off")
    entry = await _setup(
        hass,
        extra={
            "electric_heater": {
                "heater": "switch.bedroom_heater",
                "control": "pid_pwm",
                "pwm_period": 15,
                "min_cycle": 5,
            }
        },
    )
    _mock_services(hass)
    on = async_mock_service(hass, "switch", "turn_on")
    off = async_mock_service(hass, "switch", "turn_off")
    room = next(iter(entry.runtime_data.rooms.values()))

    # Shadow mode: the autotune needs an active room.
    await client.send_json_auto_id(
        {"type": "climate_mesh/heater_tune", "room_id": room.room_id, "action": "start"}
    )
    assert (await client.receive_json())["error"]["code"] == "needs_active"

    await _activate(hass)
    room.targets.heat_setpoint = 21.0
    room.targets.cool_setpoint = max(room.targets.cool_setpoint, 22.0)
    room.targets_changed()
    await hass.async_block_till_done()
    ctl = hass.states.get("climate.schlafzimmer").attributes["heater_control"]
    assert ctl["mode"] == "pid_pwm" and not ctl["learned"]
    # 20 °C against 21 °C: Kp 0.5 -> half the period on.
    assert 0.4 < ctl["duty"] < 0.7
    assert [c.data["entity_id"] for c in on] == ["switch.bedroom_heater"]
    hass.states.async_set("switch.bedroom_heater", "on")
    for _ in range(9):
        freezer.tick(timedelta(minutes=1))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    assert [c.data["entity_id"] for c in off] == ["switch.bedroom_heater"]

    await client.send_json_auto_id(
        {"type": "climate_mesh/heater_tune", "room_id": room.room_id, "action": "start"}
    )
    assert (await client.receive_json())["success"]
    freezer.tick(timedelta(minutes=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    ctl = hass.states.get("climate.schlafzimmer").attributes["heater_control"]
    assert ctl["tune"]["running"] and ctl["tune"]["setpoint"] == 21.0
    select = hass.states.get("select.schlafzimmer_control").attributes["heater"]
    assert "autotune" in select["reason"]

    await client.send_json_auto_id(
        {"type": "climate_mesh/heater_tune", "room_id": room.room_id, "action": "stop"}
    )
    assert (await client.receive_json())["success"]
    await hass.async_block_till_done()
    ctl = hass.states.get("climate.schlafzimmer").attributes["heater_control"]
    assert ctl["tune"] is None and ctl["last_tune"]["reason"] == "stopped"


async def test_floor_heating_hands_a_duty_to_the_esp(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Shadow mode only shows the duty; active mode writes it to the ESP's number."""
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    hass.states.async_set("number.bedroom_floor_duty", "0", {"min": 0, "max": 100})
    hass.states.async_set("sensor.floor_flow", "33", {"unit_of_measurement": "°C"})
    entry = await _setup(
        hass,
        extra={
            "floor_heating": {
                "kind": "floor",
                "surface": 14,
                "covering": "parquet",
                "duty_entity": "number.bedroom_floor_duty",
                "flow_temperature": "sensor.floor_flow",
            }
        },
    )
    calls = async_mock_service(hass, "number", "set_value")
    room = next(iter(entry.runtime_data.rooms.values()))
    room.targets.heat_setpoint = 23.0
    room.targets.cool_setpoint = max(room.targets.cool_setpoint, 25.0)
    room.targets_changed()
    await hass.async_block_till_done()
    plan = hass.states.get("select.schlafzimmer_control").attributes["floor_duty"]["plan"]
    assert plan["state"] > 0 and plan["state"] % 5 == 0
    assert not calls
    power = hass.states.get("sensor.schlafzimmer_surface_heating")
    assert power is not None and power.attributes["output"] == "percent"

    await _activate(hass)
    assert calls and calls[-1].data["value"] == plan["state"]

    # The ESP reports the duty back: the surface gives heat through the screed's lag.
    hass.states.async_set("number.bedroom_floor_duty", str(plan["state"]), {"min": 0, "max": 100})
    freezer.tick(timedelta(hours=2))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.schlafzimmer_surface_heating").state) > 0


async def test_floor_heating_measures_the_valve_state_in_shadow_mode(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """A measured valve state wins over the duty number the ESP's own PID ignores."""
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    hass.states.async_set("number.bedroom_floor_duty", "0", {"min": 0, "max": 100})
    hass.states.async_set("sensor.bedroom_valve", "60", {"unit_of_measurement": "%"})
    hass.states.async_set("sensor.floor_flow", "33", {"unit_of_measurement": "°C"})
    await _setup(
        hass,
        extra={
            "floor_heating": {
                "kind": "floor",
                "surface": 14,
                "covering": "parquet",
                "duty_entity": "number.bedroom_floor_duty",
                "duty_state": "sensor.bedroom_valve",
                "flow_temperature": "sensor.floor_flow",
            }
        },
    )
    freezer.tick(timedelta(hours=2))
    hass.states.async_set("sensor.bedroom_valve", "60", {"unit_of_measurement": "%"})
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    power = hass.states.get("sensor.schlafzimmer_surface_heating")
    # The number says 0 %: only the measured 60 % makes the surface give heat.
    assert float(power.state) > 0


async def test_floor_and_ceiling_heating_in_one_room(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Two surface circuits: both give heat, each gets its own duty."""
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    for name in ("floor", "ceiling"):
        hass.states.async_set(f"number.bedroom_{name}_duty", "0", {"min": 0, "max": 100})
        hass.states.async_set(f"sensor.bedroom_{name}_valve", "50", {"unit_of_measurement": "%"})
    hass.states.async_set("sensor.floor_flow", "33", {"unit_of_measurement": "°C"})
    entry = await _setup(
        hass,
        extra={
            "floor_heating": {
                "kind": "floor",
                "surface": 14,
                "duty_entity": "number.bedroom_floor_duty",
                "duty_state": "sensor.bedroom_floor_valve",
                "flow_temperature": "sensor.floor_flow",
            },
            "floor_heating_2": {
                "kind": "ceiling",
                "surface": 14,
                "duty_entity": "number.bedroom_ceiling_duty",
                "duty_state": "sensor.bedroom_ceiling_valve",
                "flow_temperature": "sensor.floor_flow",
            },
        },
    )
    room = next(iter(entry.runtime_data.rooms.values()))
    room.targets.heat_setpoint = 23.0
    room.targets.cool_setpoint = max(room.targets.cool_setpoint, 25.0)
    room.targets_changed()
    await hass.async_block_till_done()
    select = hass.states.get("select.schlafzimmer_control").attributes
    assert select["floor_duty"]["plan"]["state"] > 0
    assert select["ceiling_duty"]["plan"]["state"] > 0
    assert "ceiling" in select["ceiling_duty"]["reason"]
    # Saved before the split: the second circuit moved to its own section.
    data = next(iter(entry.subentries.values())).data
    assert "floor_heating_2" not in data
    assert "kind" not in data["floor_heating"]
    assert data["ceiling_heating"]["duty_entity"] == "number.bedroom_ceiling_duty"
    freezer.tick(timedelta(hours=2))
    for name in ("floor", "ceiling"):
        hass.states.async_set(f"sensor.bedroom_{name}_valve", "50", {"unit_of_measurement": "%"})
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    power = hass.states.get("sensor.schlafzimmer_surface_heating")
    circuits = power.attributes["circuits"]
    assert [c["kind"] for c in circuits] == ["floor", "ceiling"]
    assert all(c["power"] > 0 for c in circuits)
    assert float(power.state) == pytest.approx(sum(c["power"] for c in circuits), abs=1)


async def test_central_heat_pump_prices_the_water_and_fills_the_buffer(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """The heat pump's COP prices the radiators' heat; PV surplus raises the tank (opt-in)."""
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    hass.states.async_set("sensor.hp_electric", "1000", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.hp_thermal", "3500", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.hp_flow", "35", {"unit_of_measurement": "°C"})
    for name, value in (("top", "55"), ("mid", "45"), ("bottom", "35")):
        hass.states.async_set(f"sensor.buffer_{name}", value, {"unit_of_measurement": "°C"})
    hass.states.async_set("number.hp_tank_setpoint", "45", {"min": 20, "max": 70})
    hass.states.async_set("sensor.grid", "-2500", {"unit_of_measurement": "W"})
    entry = await _setup(
        hass,
        hub_extra={
            "central_heat_pump": {
                "kind": "air_water",
                "electric_power": "sensor.hp_electric",
                "thermal_power": "sensor.hp_thermal",
                "flow_temperature": "sensor.hp_flow",
            },
            "buffer": {
                "volume": 800,
                "layers": ["sensor.buffer_top", "sensor.buffer_mid", "sensor.buffer_bottom"],
                "max_temperature": 60,
                "pv_charge_entity": "number.hp_tank_setpoint",
                "pv_charge_normal": 45,
                "pv_charge_boost": 55,
                "pv_charge_auto": True,
            },
        },
        energy={"grid_power": "sensor.grid"},
    )
    set_value = async_mock_service(hass, "number", "set_value")
    hub = entry.runtime_data
    freezer.tick(timedelta(minutes=6))  # the first call at setup went to the real service
    hub.async_evaluate()
    await hass.async_block_till_done()
    cop = hass.states.get("sensor.climatemesh_central_heat_pump_cop")
    assert float(cop.state) == 3.5
    assert hub.snapshot.price_sources["district_heat_price"] == "central_heat_pump"
    assert hub.snapshot.tariffs.district_heat_price == pytest.approx(
        hub.snapshot.tariffs.electricity_price / 3.5
    )
    charge = hass.states.get("sensor.climatemesh_buffer_charge")
    assert charge.attributes["pv_charge"] is True
    assert set_value and set_value[-1].data["value"] == 55


async def test_unheated_room_is_never_too_cold_to_air(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """A garage at 3 °C with no heat source airs when outdoor air is drier."""
    freezer.move_to(NOON)
    _set_house(hass, **{"sensor.bedroom_temperature": "3.0", "sensor.bedroom_humidity": "87"})
    hass.states.async_set("sensor.outdoor_humidity", "95", {"unit_of_measurement": "%"})
    hass.states.async_set("fan.garage", "off")
    await _setup(
        hass,
        extra={
            "sensors": {
                "temperature": "sensor.bedroom_temperature",
                "humidity": "sensor.bedroom_humidity",
            },
            "heat_pump": {},
            "radiator": {},
            "air": {"ventilation": ["fan.garage"], "ventilation_purpose": ["humidity"]},
        },
        outdoor={"outdoor_humidity": "sensor.outdoor_humidity"},
    )
    attrs = hass.states.get("select.schlafzimmer_control").attributes
    assert attrs["fan:fan.garage"]["plan"] == {"state": "on"}
    assert "drier" in attrs["fan:fan.garage"]["reason"]


async def test_heated_room_too_cold_to_air(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass, **{"sensor.bedroom_temperature": "15.0", "sensor.bedroom_humidity": "80"})
    _devices(hass)
    hass.states.async_set("sensor.outdoor_humidity", "95", {"unit_of_measurement": "%"})
    hass.states.async_set("fan.bath", "off")
    await _setup(
        hass,
        extra={"air": {"ventilation": ["fan.bath"], "ventilation_purpose": ["humidity"]}},
        outdoor={"outdoor_humidity": "sensor.outdoor_humidity"},
    )
    attrs = hass.states.get("select.schlafzimmer_control").attributes
    assert attrs["fan:fan.bath"]["plan"] == {"state": "off"}
    assert "too cold" in attrs["fan:fan.bath"]["reason"]


POSITION = "number.bedroom_radiator_valve_position"
MANUAL = "switch.bedroom_radiator_manual_mode"


async def test_valve_position_from_own_pi(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    hass.states.async_set(POSITION, "10", {"min": 0, "max": 100, "step": 1})
    hass.states.async_set(MANUAL, "off")
    entry = await _setup(
        hass,
        radiator={
            "climate": "climate.bedroom_radiator",
            "nominal_power": 2350,
            "exponent": 1.3,
            "position_entity": POSITION,
            "manual_mode_entity": MANUAL,
        },
    )
    room = next(iter(entry.runtime_data.rooms.values()))
    services = _mock_services(hass)
    set_value = async_mock_service(hass, "number", "set_value")
    turn_on = async_mock_service(hass, "switch", "turn_on")
    # The number is read as the valve opening
    assert room.snapshot.radiator_valve == 0.1
    # Shadow mode: planned, nothing sent
    select = hass.states.get("select.schlafzimmer_control")
    assert "valve" in select.attributes["radiator_position"]["reason"]
    assert not set_value and not turn_on

    await _activate(hass)
    assert [c.data["entity_id"] for c in turn_on] == [MANUAL]
    assert set_value and set_value[-1].data["entity_id"] == POSITION
    assert 0 <= set_value[-1].data["value"] <= 100
    # The thermostat's setpoint is left alone: the valve is positioned
    assert _sent(services, "climate.bedroom_radiator") == {}

    # Window open: closed at once
    hass.states.async_set(POSITION, str(set_value[-1].data["value"]))
    hass.states.async_set("binary_sensor.bedroom_window", "on")
    await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert set_value[-1].data["value"] == 0


async def test_ventilation_and_purifier_follow_weekly_plan_blocks(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    hass.states.async_set("fan.bath", "off", {"percentage": 0, "oscillating": False})
    await _setup(
        hass,
        extra={"air": {"ventilation": ["fan.bath"], "purifier": "fan.bedroom_purifier"}},
    )
    hub = hass.config_entries.async_entries("climate_mesh")[0].runtime_data
    room_id = next(iter(hub.rooms))
    local = dt_util.now()
    start = (local - timedelta(minutes=5)).strftime("%H:%M")
    end = (local + timedelta(minutes=25)).strftime("%H:%M")
    day = local.weekday()
    hub.schedules.save(
        {
            "name": "Bäder",
            "rooms": [room_id],
            "ventilation": [
                {
                    "start": start,
                    "end": end,
                    "days": [day],
                    "direction": "exhaust",
                    "level": 40,
                    "oscillate": True,
                }
            ],
            "purifier": [],
            "purifier_demand": False,
        },
        {room_id: "Schlafzimmer"},
        hub.presets.names,
    )
    hub.async_evaluate()
    await hass.async_block_till_done()
    attrs = hass.states.get("select.schlafzimmer_control").attributes
    assert attrs["fan:fan.bath"]["plan"] == {"state": "on", "percentage": 40, "oscillating": True}
    assert "schedule Bäder: exhaust 40 %" in attrs["fan:fan.bath"]["reason"]
    assert attrs["purifier"]["plan"]["state"] == "off"
    assert "no block now, off" in attrs["purifier"]["reason"]

    services = _mock_services(hass)
    oscillate = async_mock_service(hass, "fan", "oscillate")
    await _activate(hass)
    assert _sent(services, "fan.bath") == {"fan.turn_on": {"percentage": 40}}
    hass.states.async_set("fan.bath", "on", {"percentage": 40, "oscillating": False})
    hub.async_evaluate()
    await hass.async_block_till_done()
    assert oscillate and oscillate[-1].data["oscillating"] is True

    # After the block the fan goes off
    freezer.tick(timedelta(minutes=40))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    attrs = hass.states.get("select.schlafzimmer_control").attributes
    assert attrs["fan:fan.bath"]["plan"]["state"] == "off"
    assert "no block now" in attrs["fan:fan.bath"]["reason"]


async def test_ventilation_unit_zone_heat_and_plan_preset(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    zone = {"hvac_modes": ["off", "fan_only"], "preset_modes": ["eco", "comfort"]}
    hass.states.async_set("climate.unit_zone", "fan_only", {**zone, "preset_mode": "eco"})
    hass.states.async_set("sensor.unit_supply", "26.0", {"unit_of_measurement": "°C"})
    hass.states.async_set("sensor.unit_airflow", "150", {"unit_of_measurement": "m³/h"})
    hass.states.async_set("sensor.unit_heater", "600", {"unit_of_measurement": "W"})
    await _setup(
        hass,
        extra={
            "ventilation_unit": {
                "climate": "climate.unit_zone",
                "supply_temperature": "sensor.unit_supply",
                "airflow": "sensor.unit_airflow",
                "heating_power": "sensor.unit_heater",
                "idle": "off",
            }
        },
    )
    hub = hass.config_entries.async_entries("climate_mesh")[0].runtime_data
    room = next(iter(hub.rooms.values()))
    # 0.34 × 150 m³/h × (26 − 20 °C)
    assert room.snapshot.vent_unit_power == pytest.approx(306.0)
    assert room.snapshot.vent_unit_electric == pytest.approx(600.0)
    supply = hass.states.get("sensor.schlafzimmer_heat_supply")
    assert supply.attributes["sources"]["ventilation_unit"]["power"] == 306
    assert supply.attributes["ventilation_unit"]["airflow"] == 150
    # No weekly plan: the zone is left alone
    attrs = hass.states.get("select.schlafzimmer_control").attributes
    assert attrs["vent_unit"]["plan"] == {}

    local = dt_util.now()
    hub.schedules.save(
        {
            "name": "Daytime",
            "rooms": [room.room_id],
            "ventilation": [
                {
                    "start": (local - timedelta(minutes=5)).strftime("%H:%M"),
                    "end": (local + timedelta(minutes=25)).strftime("%H:%M"),
                    "days": [local.weekday()],
                    "preset": "comfort",
                }
            ],
        },
        {room.room_id: "Schlafzimmer"},
        hub.presets.names,
    )
    hub.async_evaluate()
    await hass.async_block_till_done()
    attrs = hass.states.get("select.schlafzimmer_control").attributes
    assert attrs["vent_unit"]["plan"] == {"preset_mode": "comfort"}
    assert "schedule Daytime: block until" in attrs["vent_unit"]["reason"]

    services = _mock_services(hass)
    preset = async_mock_service(hass, "climate", "set_preset_mode")
    assert not preset  # shadow mode sends nothing
    await _activate(hass)
    assert preset and preset[-1].data["preset_mode"] == "comfort"

    # After the block: off, as configured
    hass.states.async_set("climate.unit_zone", "fan_only", {**zone, "preset_mode": "comfort"})
    freezer.tick(timedelta(minutes=40))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    attrs = hass.states.get("select.schlafzimmer_control").attributes
    assert attrs["vent_unit"]["plan"] == {"state": "off"}
    assert "no block now, off" in attrs["vent_unit"]["reason"]
    assert _sent(services, "climate.unit_zone")["climate.set_hvac_mode"] == {"hvac_mode": "off"}
