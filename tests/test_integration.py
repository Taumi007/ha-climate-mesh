"""End-to-end: config flow, room subentry, entities, shadow decisions."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.climate_mesh.const import DOMAIN, SUBENTRY_ROOM

HUB_OPTIONS = {
    "outdoor": {"outdoor_temperature": "sensor.outdoor_temperature"},
    "district_heating": {
        "district_heating_power": "sensor.ecl_power",
        "heating_circuit_pump": "binary_sensor.ecl_pump",
        "heating_circuit_flow_temperature": "sensor.ecl_flow",
        "heating_circuit_return_temperature": "sensor.ecl_return",
    },
    "energy": {
        "grid_power": "sensor.grid_power",
        "electricity_price": 0.30,
        "feed_in_tariff": 0.07,
        "district_heat_price": 0.13,
    },
    "notifications": {},
}

BEDROOM = {
    "area": "schlafzimmer",
    "sensors": {
        "temperature": "sensor.bedroom_temperature",
        "temperature_fallbacks": ["sensor.bedroom_air_temperature"],
        "humidity": "sensor.bedroom_humidity",
        "humidity_fallbacks": ["sensor.bedroom_air_humidity"],
        "co2": "sensor.bedroom_co2",
        "pm25": "sensor.bedroom_pm25",
    },
    "openings": {"windows": ["binary_sensor.bedroom_window"], "doors": []},
    "heat_pump": {"climate": "climate.bedroom_split", "power": "sensor.bedroom_split_power"},
    "radiator": {
        "climate": "climate.bedroom_radiator",
        "valve": "sensor.bedroom_valve",
        "nominal_power": 2350,
        "exponent": 1.3,
    },
    "air": {"humidifier": "humidifier.bedroom", "purifier": "fan.bedroom_purifier"},
    "schedule": {"quiet_start": "22:00:00", "quiet_end": "07:00:00"},
}


def _set_house(hass: HomeAssistant, **overrides) -> None:
    states = {
        "sensor.outdoor_temperature": ("-4.7", {"unit_of_measurement": "°C"}),
        "sensor.ecl_power": ("5.5", {"unit_of_measurement": "kW"}),
        "binary_sensor.ecl_pump": ("on", {}),
        "sensor.ecl_flow": ("49.1", {"unit_of_measurement": "°C"}),
        "sensor.ecl_return": ("43.1", {"unit_of_measurement": "°C"}),
        "sensor.grid_power": ("300", {"unit_of_measurement": "W"}),
        "sensor.bedroom_temperature": ("20.0", {"unit_of_measurement": "°C"}),
        "sensor.bedroom_air_temperature": ("20.4", {"unit_of_measurement": "°C"}),
        "sensor.bedroom_humidity": ("35.5", {"unit_of_measurement": "%"}),
        "sensor.bedroom_air_humidity": ("41.0", {"unit_of_measurement": "%"}),
        "sensor.bedroom_co2": ("680", {"unit_of_measurement": "ppm"}),
        "sensor.bedroom_pm25": ("0", {"unit_of_measurement": "µg/m³"}),
        "binary_sensor.bedroom_window": ("off", {}),
        "climate.bedroom_split": ("off", {}),
        "sensor.bedroom_split_power": ("5.8", {"unit_of_measurement": "W"}),
        "climate.bedroom_radiator": ("heat", {}),
        "sensor.bedroom_valve": ("72", {"unit_of_measurement": "%"}),
    }
    for entity_id, value in overrides.items():
        states[entity_id] = (value, states.get(entity_id, (None, {}))[1])
    for entity_id, (state, attrs) in states.items():
        hass.states.async_set(entity_id, state, attrs)


async def _setup(
    hass: HomeAssistant,
    *,
    schedule: dict | None = None,
    notifications: dict | None = None,
    radiator: dict | None = None,
    extra: dict | None = None,
    district: dict | None = None,
    outdoor: dict | None = None,
    hub_extra: dict | None = None,
    energy: dict | None = None,
) -> MockConfigEntry:
    room = {**BEDROOM, "schedule": {**BEDROOM["schedule"], **(schedule or {})}}
    if radiator is not None:
        room["radiator"] = radiator
    room.update(extra or {})
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="ClimateMesh",
        unique_id=DOMAIN,
        options={
            **HUB_OPTIONS,
            "notifications": notifications or {},
            "district_heating": {**HUB_OPTIONS["district_heating"], **(district or {})},
            "outdoor": {**HUB_OPTIONS["outdoor"], **(outdoor or {})},
            "energy": {**HUB_OPTIONS["energy"], **(energy or {})},
            **(hub_extra or {}),
        },
        subentries_data=[
            ConfigSubentryData(
                data=room,
                subentry_type=SUBENTRY_ROOM,
                title="Schlafzimmer",
                unique_id=None,
            )
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_hub_config_flow(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], HUB_OPTIONS)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"]["energy"]["district_heat_price"] == 0.13

    # Only one hub
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT


async def test_room_subentry_flow(hass: HomeAssistant) -> None:
    _set_house(hass)
    entry = await _setup(hass)
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_ROOM), context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM

    # Valve without nominal power is rejected
    bad = {**BEDROOM, "name": "Bad EG", "radiator": {"valve": "sensor.bedroom_valve"}}
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], bad)
    assert result["errors"] == {"radiator": "nominal_power_required"}

    good = {**BEDROOM, "name": "Bad EG"}
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], good)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    titles = {s.title for s in entry.subentries.values()}
    assert titles == {"Schlafzimmer", "Bad EG"}
    # The entry reloaded and created the second room's thermostat
    assert hass.states.get("climate.bad_eg") is not None


async def test_bedroom_entities_and_shadow_decision(hass: HomeAssistant) -> None:
    _set_house(hass)
    await _setup(hass)

    thermostat = hass.states.get("climate.schlafzimmer")
    assert thermostat is not None
    assert thermostat.state == "heat_cool"
    assert thermostat.attributes["current_temperature"] == 20.0
    # 20.0 °C < 21 - 0.3 -> heat
    assert thermostat.attributes["hvac_action"] == "heating"
    assert thermostat.attributes["shadow_mode"] is True

    radiator = hass.states.get("sensor.schlafzimmer_radiator_heat_output")
    assert radiator.attributes["method"] == "en442"
    assert 500 < float(radiator.state) < 800

    demand = hass.states.get("sensor.schlafzimmer_demand")
    assert demand.state == "heat"

    source = hass.states.get("sensor.schlafzimmer_recommended_source")
    assert source.state in ("heat_pump", "radiator")
    assert "ct/kWh" in source.attributes["reason"]

    assert hass.states.get("sensor.schlafzimmer_air_quality").state == "good"
    assert hass.states.get("binary_sensor.schlafzimmer_window_open").state == "off"
    assert hass.states.get("binary_sensor.schlafzimmer_mould_risk").state == "off"
    fault = hass.states.get("binary_sensor.schlafzimmer_fault")
    assert fault.state == "off"
    assert fault.attributes["reason"] == "No fault found"
    assert hass.states.get("binary_sensor.climatemesh_heating_fault").state == "off"
    heat_balance = hass.states.get("sensor.climatemesh_heat_balance")
    assert heat_balance is not None and "reason" in heat_balance.attributes

    coverage = hass.states.get("sensor.climatemesh_radiator_model_coverage")
    assert coverage is not None and float(coverage.state) > 0


async def test_window_and_co2_react(hass: HomeAssistant) -> None:
    _set_house(hass)
    await _setup(hass)

    hass.states.async_set("sensor.bedroom_co2", "1600", {"unit_of_measurement": "ppm"})
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.schlafzimmer_ventilation_recommended").state == "on"
    assert hass.states.get("sensor.schlafzimmer_air_quality").state == "critical"

    hass.states.async_set("binary_sensor.bedroom_window", "on")
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.schlafzimmer_window_open").state == "on"
    assert hass.states.get("binary_sensor.schlafzimmer_ventilation_recommended").state == "off"
    assert hass.states.get("sensor.schlafzimmer_recommended_source").state == "none"


async def test_hand_operated_valve(hass: HomeAssistant) -> None:
    _set_house(hass)
    await _setup(hass, radiator={"nominal_power": 900, "exponent": 1.3})

    radiator = hass.states.get("sensor.schlafzimmer_radiator_heat_output")
    assert radiator.state == "unknown"  # nothing entered yet
    valve = "number.schlafzimmer_radiator_valve_set_by_hand"
    assert hass.states.get(valve).state == "unknown"

    await hass.services.async_call(
        "number", "set_value", {"entity_id": valve, "value": 50}, blocking=True
    )
    await hass.async_block_till_done()
    radiator = hass.states.get("sensor.schlafzimmer_radiator_heat_output")
    assert radiator.attributes["method"] == "en442"
    assert radiator.attributes["valve"] == 50
    assert radiator.attributes["valve_set_by_hand"] is True
    half = float(radiator.state)
    assert half > 0

    await hass.services.async_call(
        "number", "set_value", {"entity_id": valve, "value": 100}, blocking=True
    )
    await hass.async_block_till_done()
    full = float(hass.states.get("sensor.schlafzimmer_radiator_heat_output").state)
    assert abs(full - 2 * half) < 2

    # Room at 20 °C, below the 21 °C comfort target: a fully open valve stays
    advice = hass.states.get(valve).attributes
    assert (advice["recommendation"], advice["recommended"]) == ("keep", 100)
    # ... and a valve at 20 % in a cold room should open further
    hass.states.async_set("sensor.bedroom_temperature", "18.5", {"unit_of_measurement": "°C"})
    await hass.services.async_call(
        "number", "set_value", {"entity_id": valve, "value": 20}, blocking=True
    )
    await hass.async_block_till_done()
    advice = hass.states.get(valve).attributes
    assert advice["recommendation"] == "open"
    assert advice["recommended"] >= 50


async def test_manual_thermostatic_head(hass: HomeAssistant) -> None:
    _set_house(hass)  # room at 20.0 °C
    await _setup(
        hass, radiator={"nominal_power": 900, "exponent": 1.3, "manual_valve": "thermostat_head"}
    )
    assert hass.states.get("number.schlafzimmer_radiator_valve_set_by_hand") is None
    head = "number.schlafzimmer_thermostatic_head_level"
    await hass.services.async_call(
        "number", "set_value", {"entity_id": head, "value": 3.5}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(head).attributes["setpoint"] == 22.0
    radiator = hass.states.get("sensor.schlafzimmer_radiator_heat_output")
    assert radiator.attributes["valve"] == 100  # 2 K below 22 °C: fully open
    assert radiator.attributes["head_setpoint"] == 22.0
    assert float(radiator.state) > 0

    # Level 3 holds 20 °C, the room is there: the head has closed
    await hass.services.async_call(
        "number", "set_value", {"entity_id": head, "value": 3}, blocking=True
    )
    await hass.async_block_till_done()
    radiator = hass.states.get("sensor.schlafzimmer_radiator_heat_output")
    assert radiator.attributes["valve"] == 0
    assert float(radiator.state) == 0

    # Advice: the comfort target is 21 °C; the bedroom split is cheaper, so
    # the head is recommended as a backup 1 K lower (level 3 = 20 °C)
    state = hass.states.get(head)
    assert state.attributes["recommended"] == 3.0
    assert state.attributes["recommendation"] in ("backup", "target")
    assert state.attributes["reason"]


async def test_no_manual_valve_with_a_valve_sensor(hass: HomeAssistant) -> None:
    _set_house(hass)
    await _setup(hass)
    assert hass.states.get("number.schlafzimmer_radiator_valve_set_by_hand") is None
    radiator = hass.states.get("sensor.schlafzimmer_radiator_heat_output")
    assert radiator.attributes["valve_set_by_hand"] is False


async def test_fallback_temperature_and_setpoint(hass: HomeAssistant) -> None:
    _set_house(hass)
    await _setup(hass)

    hass.states.async_set("sensor.bedroom_temperature", "unavailable")
    await hass.async_block_till_done()
    state = hass.states.get("sensor.schlafzimmer_temperature")
    assert float(state.state) == 20.4
    assert state.attributes["source"] == "sensor.bedroom_air_temperature"

    hass.states.async_set("sensor.bedroom_humidity", "unavailable")
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.schlafzimmer_humidity").state) == 41.0

    await hass.services.async_call(
        "climate",
        "set_temperature",
        {"entity_id": "climate.schlafzimmer", "target_temp_low": 19, "target_temp_high": 24},
        blocking=True,
    )
    assert hass.states.get("sensor.schlafzimmer_demand").state == "idle"


async def test_no_service_calls_in_shadow_mode(hass: HomeAssistant) -> None:
    calls = []
    hass.bus.async_listen("call_service", lambda event: calls.append(event))
    _set_house(hass)
    await _setup(hass)
    hass.states.async_set("sensor.bedroom_temperature", "17")
    await hass.async_block_till_done()
    assert calls == []


async def test_unload(hass: HomeAssistant) -> None:
    _set_house(hass)
    entry = await _setup(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_entity_registry_has_subentry(hass: HomeAssistant) -> None:
    _set_house(hass)
    entry = await _setup(hass)
    registry = er.async_get(hass)
    entity = registry.async_get("climate.schlafzimmer")
    assert entity.config_subentry_id in entry.subentries


async def test_hub_rejects_bad_notify_service(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    bad = {**HUB_OPTIONS, "notifications": {"notify_service": "send me a message"}}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], bad)
    assert result["errors"] == {"notifications": "invalid_service"}


async def test_thermostat_restores_heat_mode_setpoint(hass: HomeAssistant) -> None:
    from homeassistant.core import State
    from pytest_homeassistant_custom_component.common import mock_restore_cache

    mock_restore_cache(
        hass,
        [State("climate.schlafzimmer", "heat", {"temperature": 22.5, "preset_mode": "comfort"})],
    )
    _set_house(hass)
    await _setup(hass)
    state = hass.states.get("climate.schlafzimmer")
    assert state.state == "heat"
    assert state.attributes["temperature"] == 22.5
    assert state.attributes["heat_setpoint"] == 22.5


async def test_prices_from_entities(hass: HomeAssistant) -> None:
    """Price entities win over the fixed prices; ct/kWh is converted."""
    _set_house(hass)
    hass.states.async_set("sensor.price", "0.200076", {"unit_of_measurement": "EUR/kWh"})
    hass.states.async_set("sensor.feed_in", "6.5", {"unit_of_measurement": "ct/kWh"})
    options = {
        **HUB_OPTIONS,
        "energy": {
            **HUB_OPTIONS["energy"],
            "electricity_price_entity": "sensor.price",
            "feed_in_tariff_entity": "sensor.feed_in",
            "district_heat_price_entity": "sensor.missing",
        },
    }
    entry = MockConfigEntry(domain=DOMAIN, title="ClimateMesh", unique_id=DOMAIN, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    price = hass.states.get("sensor.climatemesh_electricity_price")
    assert float(price.state) == 0.2001
    assert price.attributes["source"] == "sensor.price"
    feed_in = hass.states.get("sensor.climatemesh_feed_in_tariff")
    assert float(feed_in.state) == 0.065
    district = hass.states.get("sensor.climatemesh_district_heat_price")
    assert float(district.state) == 0.13
    assert district.attributes["source"] == "fixed"


async def test_hydraulic_check(hass: HomeAssistant) -> None:
    _set_house(hass)
    entry = await _setup(hass)
    hub = entry.runtime_data
    room_id = next(iter(hub.rooms))
    assert hub.snapshot.hydraulics["missing"] == [room_id]  # no heat loss known yet

    hub.heat_load.set_house(
        {
            "design_outdoor": -12,
            "constructions": [{"id": "wall", "name": "Wand", "kind": "wall", "u": 1.2}],
        }
    )
    hub.heat_load.set_room(
        room_id,
        {"area": 14, "height": 2.5, "elements": [{"id": "w", "construction": "wall", "area": 25}]},
    )
    hub.async_evaluate()
    await hass.async_block_till_done()
    out = hub.snapshot.hydraulics
    room = out["rooms"][room_id]
    assert out["index_room"] == room_id
    assert out["flow"] == 49.1 and out["spread"] == 6.0
    assert out["verdict"] in ("ok", "too_low", "too_high")
    assert room["valve"] == 72 and room["demand"] > 0 and room["full_output"] > 0

    registry = er.async_get(hass)
    entity_id = next(
        e.entity_id
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
        if e.unique_id.endswith("required_flow_temperature")
    )
    state = hass.states.get(entity_id)
    assert float(state.state) == out["required_flow"]
    assert state.attributes["index_room"] == room_id


async def test_defrost_detection(hass: HomeAssistant, freezer) -> None:
    _set_house(hass, **{"climate.bedroom_split": "heat"})
    entry = await _setup(hass)
    hub = entry.runtime_data
    room = next(iter(hub.rooms.values()))

    async def power(watts: float, seconds: float) -> None:
        for _ in range(int(seconds // 6)):
            hass.states.async_set(
                "sensor.bedroom_split_power", str(watts), {"unit_of_measurement": "W"}
            )
            await hass.async_block_till_done()  # evaluated at this reading's time
            freezer.tick(6)
            # a new value each time so the state machine sees an update
            watts += 0.1

    await power(1300, 900)  # running and warm
    await power(80, 60)  # valve switches over
    await power(600, 120)  # reversed cycle
    await hass.async_block_till_done()
    assert room.snapshot.defrosting is True
    assert room.snapshot.heat_pump_thermal_power == 0.0
    await power(6, 60)  # switches back
    await power(1200, 120)
    await hass.async_block_till_done()
    assert room.snapshot.defrosting is False
    assert room.snapshot.heat_pump_thermal_power > 1200
    assert room.snapshot.defrost["count_24h"] == 1
    assert hub.learning.defrost[room.room_id]["events"]

    registry = er.async_get(hass)
    ids = {
        e.unique_id: e.entity_id
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
    }
    count = next(v for k, v in ids.items() if k.endswith("defrosts"))
    assert hass.states.get(count).state == "1"
    assert hass.states.get(count).attributes["last"].endswith("+00:00")
    flag = next(v for k, v in ids.items() if k.endswith("defrosting"))
    assert hass.states.get(flag).state == "off"


async def test_cooling_only_unit_never_heats(hass: HomeAssistant) -> None:
    _set_house(hass, **{"climate.bedroom_split": "heat"})
    hass.states.async_set(
        "climate.bedroom_split", "heat", {"hvac_modes": ["off", "cool", "heat", "dry"]}
    )
    portable = {**BEDROOM["heat_pump"], "kind": "cool_only"}
    entry = await _setup(hass, extra={"heat_pump": portable})
    hub = entry.runtime_data
    room = next(iter(hub.rooms.values()))
    assert room.heat_pump_heats is False
    assert room.snapshot.decision.demand.value == "heat"
    assert room.snapshot.dispatch.source.value != "heat_pump"
    assert room.can_assist(room.snapshot.decision.demand) is False
    assert room.snapshot.heat_pump_thermal_power == 0.0  # "heat" on a portable gives none
    assert room.snapshot.cop_learned is None
    assert room.snapshot.heat_pump_cop < 4  # a portable's cooling EER, not a heating COP
    keys = {
        e.unique_id.partition("_")[2]
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    }
    assert "defrosts" not in keys and "defrosting" not in keys
    assert "heat_pump_cop" in keys  # still a cooling unit


async def test_dropped_defrost_entities_are_removed(hass: HomeAssistant) -> None:
    _set_house(hass)
    entry = await _setup(hass)
    registry = er.async_get(hass)
    sub_id = next(iter(entry.runtime_data.rooms))
    assert registry.async_get_entity_id("sensor", "climate_mesh", f"{sub_id}_defrosts")
    sub = entry.subentries[sub_id]
    hass.config_entries.async_update_subentry(
        entry,
        sub,
        data={**sub.data, "heat_pump": {**sub.data["heat_pump"], "kind": "cool_only"}},
    )
    await hass.async_block_till_done()
    assert registry.async_get_entity_id("sensor", "climate_mesh", f"{sub_id}_defrosts") is None
    assert (
        registry.async_get_entity_id("binary_sensor", "climate_mesh", f"{sub_id}_defrosting")
        is None
    )


async def test_thermostat_offset_is_learned(hass: HomeAssistant, freezer) -> None:
    _set_house(hass)
    entry = await _setup(hass)
    room = next(iter(entry.runtime_data.rooms.values()))
    hub = entry.runtime_data
    for _ in range(12 * 7):  # seven hours, a reading every five minutes
        freezer.tick(300)
        hass.states.async_set("climate.bedroom_radiator", "heat", {"current_temperature": 20.8})
        hass.states.async_set("sensor.bedroom_temperature", "20.0")
        await hass.async_block_till_done()
    out = room.snapshot.thermostat_offset
    assert out["status"] == "learned"
    assert abs(out["offset"] - 0.8) < 0.05
    assert hub.learning.thermostat[room.room_id]["hours"] > 6
    sensor = next(
        e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if e.unique_id.endswith("_thermostat_offset")
    )
    assert abs(float(hass.states.get(sensor).state) - 0.8) < 0.05


ECL = {
    "hvac_modes": ["heat", "off"],
    "preset_modes": ["manual", "scheduled", "comfort", "setback", "frost_protection"],
    "preset_mode": "scheduled",
    "temperature": 22,
    "comfort_setpoint": 22,
    "heat_curve": 0.8,
    "outdoor_temperature": -4.7,
    "flow_target": round(22 + 0.8 * 1.5 * (22 + 4.7), 1),
}


async def test_heating_controller_curve_and_summer(hass: HomeAssistant) -> None:
    from homeassistant.helpers import issue_registry as ir
    from pytest_homeassistant_custom_component.common import async_mock_service

    _set_house(hass)
    hass.states.async_set("climate.ecl", "heat", ECL)
    entry = await _setup(hass, district={"heating_controller": "climate.ecl"})
    hub = entry.runtime_data
    calls = async_mock_service(hass, "climate", "set_preset_mode")
    for _ in range(12):
        hub.async_evaluate()
    await hass.async_block_till_done()
    curve = hub.snapshot.heat_curve
    assert curve["current"] == 0.8 and curve["automatic"] is False
    assert abs(curve["gains"]["-5"] - 1.5) < 0.01 and curve["samples"]["-5"] >= 10
    registry = er.async_get(hass)
    assert any(
        e.unique_id.endswith("heating_curve")
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
    )

    # Warm for days: summer mode suggested as a repair notice, nothing switched
    hass.states.async_set("sensor.outdoor_temperature", "20", {"unit_of_measurement": "°C"})
    hass.states.async_set("sensor.bedroom_temperature", "21.0", {"unit_of_measurement": "°C"})
    hub.learning.house["outdoor_slow"] = [20.0, dt_util.utcnow().timestamp()]
    hub.async_evaluate()
    await hass.async_block_till_done()
    assert hub.snapshot.heat_curve["summer"] is True
    assert ir.async_get(hass).async_get_issue(DOMAIN, "summer_mode") is not None
    assert not calls


async def test_summer_mode_automatic(hass: HomeAssistant) -> None:
    from pytest_homeassistant_custom_component.common import async_mock_service

    _set_house(hass, **{"sensor.outdoor_temperature": "5", "sensor.bedroom_temperature": "21.0"})
    hass.states.async_set("climate.ecl", "heat", ECL)
    entry = await _setup(hass, district={"heating_controller": "climate.ecl", "summer_auto": True})
    hub = entry.runtime_data
    calls = async_mock_service(hass, "climate", "set_preset_mode")
    hass.states.async_set("sensor.outdoor_temperature", "20", {"unit_of_measurement": "°C"})
    hub.learning.house["outdoor_slow"] = [20.0, dt_util.utcnow().timestamp()]
    hub.async_evaluate()
    hub.async_evaluate()  # no second call right after the first
    await hass.async_block_till_done()
    assert [c.data for c in calls] == [
        {"entity_id": "climate.ecl", "preset_mode": "frost_protection"}
    ]
    assert hub.learning.house["heat_curve"]["summer_by_us"] is True


async def test_sun_ahead_sets_the_circuit_back_and_restores_it(hass: HomeAssistant) -> None:
    from pytest_homeassistant_custom_component.common import async_mock_service

    _set_house(hass, **{"sensor.outdoor_temperature": "5", "sensor.bedroom_temperature": "22.0"})
    hass.states.async_set("climate.ecl", "heat", ECL)
    entry = await _setup(
        hass, district={"heating_controller": "climate.ecl", "sun_ahead_auto": True}
    )
    hub = entry.runtime_data
    calls = async_mock_service(hass, "climate", "set_preset_mode")
    rid = next(iter(hub.rooms))
    # No weather entity in this test: the forecast pass leaves the series alone.
    hub.sun_net[rid] = (-400.0, 900.0, 1200.0, 1200.0, 900.0, -300.0)
    hub.async_evaluate()
    hub.async_evaluate()  # no second call right after the first
    await hass.async_block_till_done()
    assert [c.data for c in calls] == [{"entity_id": "climate.ecl", "preset_mode": "setback"}]
    state = hub.learning.house["heat_curve"]
    assert state["coast_by_us"] is True and state["coast_prev"] == "scheduled"
    assert hub.snapshot.heat_curve["coast"]["coast"] is True

    # The forecast turns grey: back to the preset it had.
    hass.states.async_set("climate.ecl", "heat", {**ECL, "preset_mode": "setback"})
    hub.sun_net[rid] = (-400.0,) * 6
    state["coast_call_at"] -= 3600
    hub.async_evaluate()
    await hass.async_block_till_done()
    assert calls[-1].data == {"entity_id": "climate.ecl", "preset_mode": "scheduled"}
    assert state["coast_by_us"] is False


async def test_sun_ahead_is_only_a_suggestion_by_default(hass: HomeAssistant) -> None:
    from pytest_homeassistant_custom_component.common import async_mock_service

    _set_house(hass, **{"sensor.outdoor_temperature": "5", "sensor.bedroom_temperature": "22.0"})
    hass.states.async_set("climate.ecl", "heat", ECL)
    entry = await _setup(hass, district={"heating_controller": "climate.ecl"})
    hub = entry.runtime_data
    calls = async_mock_service(hass, "climate", "set_preset_mode")
    hub.sun_net[next(iter(hub.rooms))] = (-400.0, 900.0, 1200.0, 1200.0, 900.0, -300.0)
    hub.async_evaluate()
    await hass.async_block_till_done()
    assert hub.snapshot.heat_curve["coast"]["coast"] is True
    assert not calls


async def test_comfort_shift_of_the_heating_curve(hass: HomeAssistant) -> None:
    from pytest_homeassistant_custom_component.common import async_mock_service

    _set_house(hass)
    hass.states.async_set("climate.ecl", "heat", ECL)
    hass.states.async_set("number.ecl_comfort", "22.0", {"min": 10, "max": 30, "step": 0.5})
    entry = await _setup(
        hass,
        district={
            "heating_controller": "climate.ecl",
            "comfort_entity": "number.ecl_comfort",
            "curve_shift_auto": True,
        },
    )
    hub = entry.runtime_data
    calls = async_mock_service(hass, "number", "set_value")
    hub.async_evaluate()
    await hass.async_block_till_done()
    shift = hub.snapshot.heat_curve["shift"]
    assert shift["current"] == 22.0 and shift["base"] == 22.0 and shift["automatic"]
    assert not calls

    # Every counted valve throttles: one step down once it held for 3 h.
    rooms = {
        "a": {"valve": 25, "temperature": 21.0, "setpoint": 21.0, "note": None},
        "b": {"valve": 30, "temperature": 21.2, "setpoint": 21.0, "note": None},
        "c": {"valve": 100, "temperature": 18.0, "setpoint": 21.0, "undersized": True},
    }
    hub.circuits[0].hydraulics = {"rooms": rooms}
    hub.circuits[0].heat_curve = {}
    state = hub.learning.house["heat_curve"]
    now = dt_util.utcnow().timestamp()
    attrs = hass.states.get("climate.ecl").attributes
    out = hub._shift_pass(hub.circuits[0], state, attrs, now, "scheduled")
    assert out["direction"] == -1 and not calls
    out = hub._shift_pass(hub.circuits[0], state, attrs, now + 3 * 3600, "scheduled")
    await hass.async_block_till_done()
    assert [c.data for c in calls] == [{"entity_id": "number.ecl_comfort", "value": 21.5}]
    assert out["left_out"] == ["c"]

    # A cold room behind a hand valve (no actuator) does not raise the curve.
    rid, room = next(iter(hub.rooms.items()))
    room.snapshot.radiator_valve_by_hand = True
    rooms[rid] = {"valve": 100, "temperature": 18.0, "setpoint": 21.0, "note": None}
    out = hub._shift_pass(hub.circuits[0], state, attrs, now + 4 * 3600, "scheduled")
    assert out["direction"] != 1 and room.name not in out["rooms"]


async def test_base_setpoints_owned_by_climatemesh(hass: HomeAssistant) -> None:
    from pytest_homeassistant_custom_component.common import async_mock_service

    _set_house(hass)
    hass.states.async_set("climate.ecl", "heat", ECL)
    hass.states.async_set("number.ecl_comfort", "19.5", {"min": 10, "max": 30, "step": 0.5})
    hass.states.async_set("number.ecl_setback", "18.0", {"min": 10, "max": 30, "step": 0.5})
    entry = await _setup(
        hass,
        district={
            "heating_controller": "climate.ecl",
            "comfort_entity": "number.ecl_comfort",
            "setback_entity": "number.ecl_setback",
            "base_control": True,
        },
    )
    hub = entry.runtime_data
    assert hass.states.get("number.climatemesh_base_comfort_temperature_district_heating")
    calls = async_mock_service(hass, "number", "set_value")
    hub.set_base("comfort", 21.0)
    hub.set_base("setback", 17.0)
    await hass.async_block_till_done()
    assert {c.data["entity_id"]: c.data["value"] for c in calls} == {
        "number.ecl_comfort": 21.0,
        "number.ecl_setback": 17.0,
    }
    # A change at the controller is written over (not more than every 5 min).
    hass.states.async_set("number.ecl_comfort", "21.0", {"min": 10, "max": 30, "step": 0.5})
    hass.states.async_set("number.ecl_setback", "17.0", {"min": 10, "max": 30, "step": 0.5})
    calls.clear()
    hass.states.async_set("number.ecl_comfort", "23.0", {"min": 10, "max": 30, "step": 0.5})
    await hass.async_block_till_done()
    hub.async_evaluate()
    await hass.async_block_till_done()
    assert not calls  # the same value was just written
    hub._base_writes = {k: (v, w - 301) for k, (v, w) in hub._base_writes.items()}
    hub.async_evaluate()
    await hass.async_block_till_done()
    assert [c.data for c in calls][-1:] == [{"entity_id": "number.ecl_comfort", "value": 21.0}]
    assert hub.snapshot.heat_curve["base"]["comfort"] == 21.0


async def test_sensor_changes_are_taken_together(hass: HomeAssistant, monkeypatch) -> None:
    from datetime import timedelta

    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    from custom_components.climate_mesh import coordinator

    _set_house(hass)
    entry = await _setup(hass)
    hub = entry.runtime_data
    monkeypatch.setattr(coordinator, "EVAL_DEBOUNCE_SECONDS", 5.0)
    count = hub.eval_stats["count"]
    for value in ("20.1", "20.2", "20.3"):
        hass.states.async_set("sensor.bedroom_temperature", value, {"unit_of_measurement": "°C"})
        await hass.async_block_till_done()
    assert hub.eval_stats["count"] == count  # waiting for more changes
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=6))
    await hass.async_block_till_done()
    assert hub.eval_stats["count"] == count + 1  # one run for all three
    assert hub.eval_stats["last"] is not None


async def test_sun_and_window_insulation(hass: HomeAssistant) -> None:
    """Light sensor and windows give the sun; the insulation switch takes it away."""
    _set_house(hass)
    hass.states.async_set("sensor.bedroom_light", "8300", {"unit_of_measurement": "lx"})
    hass.states.async_set("sensor.solar_radiation", "400", {"unit_of_measurement": "W/m²"})
    entry = await _setup(
        hass,
        extra={"sensors": {**BEDROOM["sensors"], "illuminance": "sensor.bedroom_light"}},
        outdoor={"solar_radiation": "sensor.solar_radiation"},
    )
    hub = entry.runtime_data
    room_id = next(iter(hub.rooms))
    hub.heat_load.set_house(
        {
            "constructions": [
                {"id": "wall", "kind": "wall", "u": 1.2},
                {
                    "id": "wool",
                    "kind": "window",
                    "u": 2.8,
                    "layers": [{"material": "mineral_wool", "d": 30}],
                },
            ]
        }
    )
    hub.heat_load.set_room(
        room_id,
        {
            "area": 14,
            "height": 2.5,
            "elements": [
                {"id": "w", "construction": "wall", "area": 25},
                {"id": "f", "construction": "wool", "area": 2, "side": "S", "within": "w"},
            ],
        },
    )
    # Saved (delayed), then reloaded: the switch exists with an insulated window.
    store = hub.heat_load
    await store._store.async_save({"house": store.house, "rooms": store.rooms})
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    hub = entry.runtime_data
    switch = hass.states.get("switch.climatemesh_window_insulation_in_place")
    assert switch is not None and switch.state == "on"
    sun = hass.states.get("sensor.schlafzimmer_sun_gain")
    assert sun is not None
    wins = sun.attributes["windows"]
    assert wins[0]["skip"] == "insulated"
    assert sun.attributes["daylight_klx"] in (0.0, 8.0)  # depends on the test clock
    winter_loss = hub.rooms[room_id].snapshot.heat_loss

    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": switch.entity_id}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(switch.entity_id).state == "off"
    assert hub.heat_load.insulated is False
    sun = hass.states.get("sensor.schlafzimmer_sun_gain")
    assert sun.attributes["windows"][0]["side"] == "S"
    # The bare window loses more than the insulated one.
    assert hub.rooms[room_id].snapshot.heat_loss > winter_loss


async def test_sun_hold_keeps_split_and_heater_waiting(hass: HomeAssistant) -> None:
    """A small gap is left to the sun when it covers the loss now and ahead."""
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    from custom_components.climate_mesh.coordinator import RoomSnapshot
    from custom_components.climate_mesh.core import rc_model as rc

    _set_house(hass)
    entry = await _setup(hass)
    hub = entry.runtime_data
    room_id, room = next(iter(hub.rooms.items()))
    now = dt_util.utcnow()
    prev = room.snapshot
    prev.solar = {"elevation": 30.0}
    prev.solar_gain = 900
    prev.learned = {"status": rc.LEARNED, "ua": 20.0, "gains": 0.0, "capacity": 1.0}
    start = now.replace(minute=0, second=0, microsecond=0)
    hub.sun_series[room_id] = [((start + timedelta(hours=i)).timestamp(), 900.0) for i in range(4)]
    snap = RoomSnapshot()
    snap.temperature, snap.heat_setpoint = 20.5, 21.0
    room._sun_hold(snap, now, 5.0)
    assert snap.sun_control["hold"] is True
    assert snap.sun_control["loss"] == 320
    assert room._sun_hold_reason(snap).startswith("sun 900 W")
    # Further behind: the sun is not waited for.
    snap.temperature = 19.0
    room._sun_hold(snap, now, 5.0)
    assert snap.sun_control["hold"] is False


async def test_away_caps_the_setpoints(hass: HomeAssistant) -> None:
    """Everyone's phone gone: the room holds its away preset; back home it does not."""
    _set_house(hass)
    hass.states.async_set("person.a", "not_home", {"friendly_name": "A"})
    entry = await _setup(hass, hub_extra={"presence": {"persons": ["person.a"], "leave_after": 0}})
    hub = entry.runtime_data
    room = next(iter(hub.rooms.values()))
    hub._evaluate()
    occupied = hass.states.get("binary_sensor.climatemesh_someone_home")
    assert hub.away
    away_heat = hub.presets.get(room.room_id, "away")[0]
    assert room.snapshot.away and room.snapshot.heat_setpoint == away_heat
    assert room.targets.preset != "away"  # the chosen preset stays
    hass.states.async_set("person.a", "home", {"friendly_name": "A"})
    await hass.async_block_till_done()
    assert not hub.away and room.snapshot.away is None
    assert room.snapshot.heat_setpoint > away_heat
    assert occupied is not None
    assert hass.states.get("binary_sensor.climatemesh_someone_home").state == "on"


async def test_heating_report(hass: HomeAssistant) -> None:
    """The ledger books the radiator; the report names rooms and sends a notification."""
    from datetime import date

    _set_house(hass)
    entry = await _setup(hass)
    hub = entry.runtime_data
    room_id = next(iter(hub.rooms))
    today = date(2026, 12, 28)
    hub.ledger["days"]["2026-12-22"] = {
        room_id: {"radiator": {"heat": 10.0, "elec": 0.0, "cost": 1.3, "ref": 1.3}}
    }
    report = hub.report(today)
    assert report["last_week"]["rooms"]["Schlafzimmer"]["cost"] == 1.3
    from unittest.mock import patch

    with patch(
        "custom_components.climate_mesh.coordinator.persistent_notification.async_create"
    ) as create:
        hub.notify_report("week:2026-12-21", today)
    message, title = create.call_args.args[1:3]
    assert "21.12." in title or "Dec 21" in title
    assert "Schlafzimmer" in message and "10 kWh" in message
    assert hass.states.get("sensor.climatemesh_heating_cost_this_month") is not None


async def test_heating_pipes_warm_their_room(hass: HomeAssistant) -> None:
    import pytest

    from custom_components.climate_mesh.core import pipes as pipe_model

    _set_house(hass)
    entry = await _setup(hass)
    hub = entry.runtime_data
    room_id = next(iter(hub.rooms))
    hub.heat_load.set_house(
        {
            "pipes": [
                {"id": "in", "room": room_id, "length": 10, "diameter": 26.9},
                {"id": "shut", "room": "", "ambient": 15, "length": 10, "feeds": ["other"]},
            ]
        }
    )
    hub.async_evaluate()
    await hass.async_block_till_done()
    room = hub.rooms[room_id]
    k = pipe_model.loss_per_metre(26.9)
    expected = k * 10 * ((49.1 - 20.0) + (43.1 - 20.0))
    assert room.snapshot.pipe_power == pytest.approx(expected, abs=1)
    assert room.snapshot.heat_supply >= room.snapshot.pipe_power
    pipes = hub.snapshot.pipes
    shut = next(i for i in pipes["items"] if i["id"] == "shut")
    assert shut["moving"] is False and shut["heat"] == 0  # never warm, it feeds a shut room
    assert pipes["in_rooms"] == round(expected)
    assert hub.snapshot.balance["district"]["pipes"] is not None


async def test_shadow_decisions_are_logged_with_their_reason(
    hass: HomeAssistant, hass_ws_client
) -> None:
    calls = []
    hass.bus.async_listen("call_service", lambda event: calls.append(event))
    _set_house(hass)
    entry = await _setup(hass)
    hub = entry.runtime_data
    rid = next(iter(hub.rooms))
    # What the radiator wanted before: a lower setpoint.
    hub.decisions.log.last[f"{rid}|radiator"] = {"state": "heat", "temperature": 18.0}
    hub._evaluate()
    entries = hub.decisions.log.query(room=rid)
    assert len(entries) == 1
    e = entries[0]
    assert e["area"] == "radiator" and e["device"] == "climate.bedroom_radiator"
    assert e["old"] == {"state": "heat", "temperature": 18.0}
    assert e["new"]["temperature"] != 18.0
    assert e["mode"] == "shadow" and e["reason"] and e["room_name"] == "Schlafzimmer"
    assert e["values"]["outdoor"] == -4.7
    hub._evaluate()
    assert len(hub.decisions.log.query(room=rid)) == 1  # unchanged: not again
    assert calls == []  # logging is not acting
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "climate_mesh/log", "modes": ["shadow"]})
    msg = await client.receive_json()
    assert msg["success"] and msg["result"]["entries"][0]["id"] == e["id"]
    assert msg["result"]["facets"]["areas"] == ["radiator"]


async def test_heating_circuits(hass: HomeAssistant) -> None:
    """A second circuit with its own water, controller and curve (core/circuits.py)."""
    from homeassistant.helpers import entity_registry as er

    _set_house(hass)
    hass.states.async_set("climate.ecl", "heat", ECL)
    hass.states.async_set("climate.ecl_floor", "heat", {**ECL, "heat_curve": 0.4})
    hass.states.async_set("sensor.floor_flow", "31.0", {"unit_of_measurement": "°C"})
    hass.states.async_set("sensor.floor_return", "27.0", {"unit_of_measurement": "°C"})
    hass.states.async_set("binary_sensor.floor_pump", "on", {})
    entry = await _setup(
        hass,
        district={
            "heating_controller": "climate.ecl",
            "circuit_name": "Radiators",
            "circuits": [
                {
                    "id": "floor",
                    "name": "Floor",
                    "heating_controller": "climate.ecl_floor",
                    "heating_circuit_flow_temperature": "sensor.floor_flow",
                    "heating_circuit_return_temperature": "sensor.floor_return",
                    "heating_circuit_pump": "binary_sensor.floor_pump",
                }
            ],
        },
        radiator={**BEDROOM["radiator"], "heating_circuit": "floor"},
    )
    hub = entry.runtime_data
    for _ in range(3):
        hub.async_evaluate()
    await hass.async_block_till_done()
    main, floor = hub.circuits
    assert (main.name, floor.name, floor.tag) == ("Radiators", "Floor", "Floor: ")
    assert (floor.flow, floor.ret, floor.pump_on) == (31.0, 27.0, True)
    room = next(iter(hub.rooms.values()))
    assert room.radiator_circuit == "floor"
    rs = room.snapshot
    assert rs.radiator_method == "en442"
    assert rs.radiator_power == room.radiator.output(rs.radiator_valve, 31.0, 27.0, rs.temperature)
    # The radiator is on the floor circuit's water, so only that circuit checks it.
    assert floor.hydraulics is not None and floor.hydraulics["missing"] in ([], [room.room_id])
    assert main.hydraulics is None and hub.snapshot.hydraulics is None
    assert floor.heat_curve["current"] == 0.4 and main.heat_curve["current"] == 0.8
    assert hub.served(floor) == {room.room_id} and hub.served(main) == set()
    # Each circuit learns its own curve.
    assert "heat_curve#floor" in hub.learning.house
    reg = er.async_get(hass)
    ids = {e.unique_id for e in er.async_entries_for_config_entry(reg, entry.entry_id)}
    assert f"{entry.entry_id}_heating_curve_floor" in ids
    assert f"{entry.entry_id}_required_flow_temperature_floor" in ids


async def test_substation_primary_and_master(hass: HomeAssistant) -> None:
    """Primary and master side of the substation are read and rated."""
    from custom_components.climate_mesh.core import pipes

    _set_house(hass)
    for entity_id, value in (
        ("sensor.prim_flow", "75.0"),
        ("sensor.prim_return", "38.0"),
        ("sensor.master_flow", "62.0"),
        ("sensor.master_return", "40.0"),
    ):
        hass.states.async_set(entity_id, value, {"unit_of_measurement": "°C"})
    entry = await _setup(
        hass,
        district={
            "primary_flow_temperature": "sensor.prim_flow",
            "primary_return_temperature": "sensor.prim_return",
            "master_flow_temperature": "sensor.master_flow",
            "master_return_temperature": "sensor.master_return",
        },
    )
    hub = entry.runtime_data
    hub.async_evaluate()
    await hass.async_block_till_done()
    s = hub.snapshot
    assert (s.primary_flow, s.primary_return, s.master_flow, s.master_return) == (
        75.0,
        38.0,
        62.0,
        40.0,
    )
    assert "return_index_primary" in hub.learning.house
    run = {"always": False, "circuit": "master", "feeds": []}
    assert pipes.moving(run, pump_on=None, open_rooms=[])
    assert not pipes.moving(run, pump_on=False, open_rooms=["a"])


async def test_hoval_curve_from_design_flow(hass: HomeAssistant) -> None:
    """Design format: the slope comes from the design flow when the controller has none."""
    _set_house(hass)
    hoval = {k: v for k, v in ECL.items() if k not in ("heat_curve", "flow_target")}
    hass.states.async_set("climate.hoval", "heat", hoval)
    hass.states.async_set("number.hoval_design", "55", {"min": 20, "max": 80, "step": 1})
    hass.states.async_set("number.hoval_foot", "22", {"min": 15, "max": 40, "step": 1})
    entry = await _setup(
        hass,
        district={
            "heating_controller": "climate.hoval",
            "heating_curve_format": "design",
            "heating_curve_design_flow": "number.hoval_design",
            "heating_curve_foot": "number.hoval_foot",
            "heating_curve_design_outdoor": -12,
        },
    )
    hub = entry.runtime_data
    hub.async_evaluate()
    await hass.async_block_till_done()
    # 55 °C at -12 °C with the comfort setpoint of 22 °C: (55 - 22) / 34.
    assert hub.snapshot.heat_curve["current"] == round(33 / 34, 2)


async def test_surface_circuit_gets_a_flow_curve(hass: HomeAssistant) -> None:
    """A circuit of only floor heating: the needed curve from the surface model."""
    _set_house(hass)
    hass.states.async_set("climate.ecl", "heat", ECL)
    hass.states.async_set("climate.ecl_floor", "heat", {**ECL, "heat_curve": 0.4})
    entry = await _setup(
        hass,
        district={
            "heating_controller": "climate.ecl",
            "circuits": [
                {"id": "floor", "name": "Floor", "heating_controller": "climate.ecl_floor"}
            ],
        },
        radiator={},
        extra={
            "floor_heating": {
                "kind": "floor",
                "surface": 14,
                "covering": "parquet",
                "heating_circuit": "floor",
            },
        },
    )
    hub = entry.runtime_data
    for _ in range(3):
        hub.async_evaluate()
    await hass.async_block_till_done()
    hub.heat_load.set_house(
        {
            "design_outdoor": -12,
            "constructions": [{"id": "wall", "name": "Wand", "kind": "wall", "u": 0.3}],
        }
    )
    hub.heat_load.set_room(
        next(iter(hub.rooms)),
        {"area": 14, "height": 2.5, "elements": [{"id": "w", "construction": "wall", "area": 25}]},
    )
    hub.async_evaluate()
    await hass.async_block_till_done()
    floor = hub.circuits[1]
    hyd = floor.hydraulics
    assert hyd is not None and hyd["kind"] == "surface"
    served = [p["served"] for p in hyd["curve"] if p["served"] is not None]
    assert served and all(a >= b for a, b in zip(served, served[1:], strict=False))
    assert max(served) < 45  # a floor needs a low flow


async def test_substation_counters_and_return_limit(hass: HomeAssistant) -> None:
    """Heating and warm water counters per day; the return limit becomes advice."""
    _set_house(hass)
    hass.states.async_set("climate.ecl", "heat", ECL)
    hass.states.async_set("sensor.heat_kwh", "1000.0", {"unit_of_measurement": "kWh"})
    hass.states.async_set("sensor.water_kwh", "500.0", {"unit_of_measurement": "kWh"})
    hass.states.async_set("binary_sensor.limit", "on", {})
    entry = await _setup(
        hass,
        district={
            "heating_controller": "climate.ecl",
            "heating_energy": "sensor.heat_kwh",
            "hot_water_energy": "sensor.water_kwh",
            "return_limit_active": "binary_sensor.limit",
        },
    )
    hub = entry.runtime_data
    hub.async_evaluate()
    hass.states.async_set("sensor.heat_kwh", "1009.0", {"unit_of_measurement": "kWh"})
    hass.states.async_set("sensor.water_kwh", "501.0", {"unit_of_measurement": "kWh"})
    hub.async_evaluate()
    await hass.async_block_till_done()
    assert hub.snapshot.meters_today == {"heating": 9.0, "hot_water": 1.0, "hot_water_share": 10.0}
    # Three hours of heating with the limit on: advice.
    lstate = hub.learning.house["return_limit"]
    t = lstate["t"]
    lstate["slots"] = [[int(t // 3600) - 3, 3 * 3600.0, 3 * 3600.0]]
    hub.async_evaluate()
    await hass.async_block_till_done()
    assert hub.snapshot.return_limit["share"] == 100.0
    assert any(i["code"] == "return_limit" for i in hub.snapshot.advice)
    summary = hub.report()["this_week"]
    assert summary["meters"]["hot_water"] == 1.0


async def test_house_away_switch(hass: HomeAssistant) -> None:
    """A holiday switch on: every room is away, whoever is home."""
    _set_house(hass)
    hass.states.async_set("input_boolean.holiday", "off", {"friendly_name": "Holiday"})
    entry = await _setup(hass, hub_extra={"presence": {"away_entity": "input_boolean.holiday"}})
    hub = entry.runtime_data
    room = next(iter(hub.rooms.values()))
    assert not hub.away
    hass.states.async_set("input_boolean.holiday", "on", {"friendly_name": "Holiday"})
    await hass.async_block_till_done()
    assert hub.away
    assert "Holiday on" in room.snapshot.away
    assert room.snapshot.heat_setpoint == hub.presets.get(room.room_id, "away")[0]
