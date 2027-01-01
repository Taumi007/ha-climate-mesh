"""Air volume flows, the pressure balance and pressure targets in the hub."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.climate_mesh.airflow_store import AirflowError

from .test_active_control import NOON, _devices
from .test_integration import _set_house, _setup


async def _house(hass: HomeAssistant, freezer: FrozenDateTimeFactory):
    freezer.move_to(NOON)
    _set_house(hass)
    _devices(hass)
    hass.states.async_set("fan.bath", "off")
    hass.states.async_set("fan.fresh", "off")
    hass.states.async_set("switch.hood", "off")
    await _setup(
        hass,
        extra={"air": {"ventilation": ["fan.bath"], "ventilation_supply": ["fan.fresh"]}},
    )
    hub = hass.config_entries.async_entries("climate_mesh")[0].runtime_data
    room_id = next(iter(hub.rooms))
    hub.airflow.save(
        {
            "devices": {
                "fan.bath": {"source": "fixed", "flow": 90},
                "fan.fresh": {"source": "fixed", "flow": 120},
                "switch.hood": {
                    "source": "fixed",
                    "flow": 400,
                    "room": room_id,
                    "direction": "exhaust",
                    "name": "Hood",
                },
            },
            "house": {"n50": 30},
            "balance": {"enabled": True, "fans": ["fan.fresh"], "threshold": 50},
        },
        set(hub.rooms),
    )
    await hass.async_block_till_done()
    return hub, room_id


async def test_hood_starts_the_pressure_balance(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    hub, room_id = await _house(hass, freezer)
    assert hub.snapshot.air["net"] == 0
    assert hub.snapshot.air["calm"] is True

    hass.states.async_set("switch.hood", "on")
    await hass.async_block_till_done()
    air = hub.snapshot.air
    assert air["net"] == -400
    assert air["rooms"][room_id]["pressure"] < -5
    assert air["balance"]["active"] and air["balance"]["fans"] == ["fan.fresh"]
    attrs = hass.states.get("select.schlafzimmer_control").attributes
    assert attrs["supply:fan.fresh"]["plan"]["state"] == "on"
    assert "pressure balance" in attrs["supply:fan.fresh"]["reason"]
    sensor = hass.states.get("sensor.climatemesh_air_balance")
    assert float(sensor.state) == -400


async def test_weekly_pressure_target_runs_the_exhaust(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    hub, room_id = await _house(hass, freezer)
    local = dt_util.now()
    hub.schedules.save(
        {
            "name": "Unterdruck",
            "rooms": [room_id],
            "pressure": [
                {
                    "start": (local - timedelta(minutes=5)).strftime("%H:%M"),
                    "end": (local + timedelta(minutes=55)).strftime("%H:%M"),
                    "days": [local.weekday()],
                    "target": -2,
                    "ref": "outside",
                }
            ],
        },
        {room_id: "Schlafzimmer"},
        hub.presets.names,
    )
    hub.async_evaluate()
    await hass.async_block_till_done()
    target = hub.snapshot.air["targets"][room_id]
    assert target["fans"] == ["fan.bath"]
    attrs = hass.states.get("select.schlafzimmer_control").attributes
    assert attrs["fan:fan.bath"]["plan"]["state"] == "on"
    assert "-2 Pa against outside" in attrs["fan:fan.bath"]["reason"]


async def _save(hass: HomeAssistant, hub, **balance) -> None:
    conf = {**hub.airflow.config, "balance": {"enabled": True, "fans": ["fan.fresh"], **balance}}
    hub.airflow.save(conf, set(hub.rooms))
    await hass.async_block_till_done()


async def test_balance_needs_opt_in_to_set_the_unit(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Shadow rooms never switch fans; the unit's setpoint only with "active"."""
    hub, _room = await _house(hass, freezer)
    hass.states.async_set("input_number.unit_flow", "150")
    set_value = async_mock_service(hass, "input_number", "set_value")
    calls = []
    hass.bus.async_listen("call_service", lambda event: calls.append(event))
    await _save(hass, hub, unit_entity="input_number.unit_flow", unit_base=150, unit_max=400)
    hass.states.async_set("switch.hood", "on")
    await hass.async_block_till_done()
    assert hub.snapshot.air["balance"]["unit_setpoint"] > 150
    assert calls == []  # computed only

    await _save(
        hass, hub, active=True, unit_entity="input_number.unit_flow", unit_base=150, unit_max=400
    )
    await hass.async_block_till_done()
    assert [c.data["value"] for c in set_value] == [400]
    # The supply fan of the shadow room is never switched.
    assert not [c for c in calls if c.data.get("domain") == "fan"]


async def test_airflow_store_refuses_bad_config(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    hub, room_id = await _house(hass, freezer)
    rooms = set(hub.rooms)
    bad = [
        {"devices": {"switch.hood": {"source": "fixed", "flow": 300, "room": "nowhere"}}},
        {"diffs": [{"sensor": "sensor.dp", "room": room_id, "other": room_id}]},
        {"balance": {"enabled": True, "unit_entity": "input_number.unit_flow"}},
        {"balance": {"enabled": True, "preset_entity": "climate.unit"}},
        {"devices": {"switch.hood": {"source": "fixed", "flow": 99999}}},
    ]
    for raw in bad:
        with pytest.raises(AirflowError):
            hub.airflow.save(raw, rooms)


async def test_airflow_websocket(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, hass_ws_client
) -> None:
    client = await hass_ws_client(hass)  # before the clock moves (token)
    hub, room_id = await _house(hass, freezer)
    await client.send_json_auto_id({"type": "climate_mesh/airflow/get"})
    msg = await client.receive_json()
    assert msg["success"], msg
    assert {f["entity_id"] for f in msg["result"]["fans"]} >= {"fan.bath", "fan.fresh"}
    assert msg["result"]["live"]["net"] == 0

    config = {**msg["result"]["config"], "house": {"n50": 1.5}}
    await client.send_json_auto_id({"type": "climate_mesh/airflow/save", "config": config})
    msg = await client.receive_json()
    assert msg["success"], msg
    assert hub.airflow.config["house"]["n50"] == 1.5

    bad = {**config, "diffs": [{"sensor": "sensor.dp", "room": room_id, "other": room_id}]}
    await client.send_json_auto_id({"type": "climate_mesh/airflow/save", "config": bad})
    msg = await client.receive_json()
    assert not msg["success"] and msg["error"]["code"] == "invalid"

    hub.airflow.zeroing.offsets["sensor.baro"] = 1.0
    await client.send_json_auto_id({"type": "climate_mesh/airflow/reset"})
    msg = await client.receive_json()
    assert msg["success"] and msg["result"]["offsets"] == {}
