"""Air volume flows, the pressure balance and pressure targets in the hub."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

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
