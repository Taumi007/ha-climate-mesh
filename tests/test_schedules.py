"""Weekly plans from the panel switch the presets of their rooms."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .test_integration import _set_house, _setup

THERMOSTAT = "climate.schlafzimmer"


async def test_plan_switches_and_manual_holds(hass: HomeAssistant, hass_ws_client) -> None:
    _set_house(hass)
    entry = await _setup(hass)
    hub = entry.runtime_data
    room_id = next(iter(hub.rooms))
    client = await hass_ws_client(hass)

    async def ws(**msg) -> dict:
        await client.send_json_auto_id(msg)
        return await client.receive_json()

    now = dt_util.now()
    past = (now - timedelta(minutes=10)).strftime("%H:%M")
    soon = (now + timedelta(minutes=10)).strftime("%H:%M")
    plan = {
        "name": "Werktag",
        "rooms": [room_id, "unknown"],
        "points": [
            {"time": past, "days": list(range(7)), "preset": "sleep"},
            {"time": soon, "days": list(range(7)), "preset": "eco"},
        ],
    }
    reply = await ws(type="climate_mesh/schedule/save", plan=plan)
    assert reply["success"], reply
    saved = reply["result"][0]
    assert saved["rooms"] == [room_id]
    await hass.async_block_till_done()

    # Saving applies the current switch point at once
    state = hass.states.get(THERMOSTAT)
    assert state.attributes["preset_mode"] == "sleep"
    assert state.attributes["plan"] == "Werktag"
    assert state.attributes["next_preset"] == "eco"

    # A preset chosen by hand holds until the next switch point
    await hass.services.async_call(
        "climate",
        "set_preset_mode",
        {"entity_id": THERMOSTAT, "preset_mode": "boost"},
        blocking=True,
    )
    hub.async_evaluate()
    await hass.async_block_till_done()
    assert hass.states.get(THERMOSTAT).attributes["preset_mode"] == "boost"

    # A room can be in several plans; one without switch points (here only
    # ventilation) leaves the temperature plan alone
    reply = await ws(
        type="climate_mesh/schedule/save",
        plan={
            "name": "Lüften",
            "rooms": [room_id],
            "points": [],
            "ventilation": [
                {"start": "07:00", "end": "07:30", "days": [0, 1, 2, 3, 4], "direction": "exhaust"}
            ],
        },
    )
    assert reply["success"], reply
    assert reply["result"][-1]["ventilation"][0]["level"] == 100
    hub.async_evaluate()
    await hass.async_block_till_done()
    assert hass.states.get(THERMOSTAT).attributes["plan"] == "Werktag"

    # A broken block is refused with a reason
    reply = await ws(
        type="climate_mesh/schedule/save",
        plan={
            "name": "Kaputt",
            "rooms": [],
            "humidity": [{"start": "07:00", "end": "08:00", "target": 90}],
        },
    )
    assert not reply["success"]
    assert "humidity" in reply["error"]["message"]

    # Unknown presets are refused
    reply = await ws(
        type="climate_mesh/schedule/save",
        plan={**plan, "id": saved["id"], "points": [{"time": "06:00", "days": [0], "preset": "x"}]},
    )
    assert not reply["success"]

    desc = (await ws(type="climate_mesh/get"))["result"]
    assert desc["schedules"][0]["name"] == "Werktag"

    reply = await ws(type="climate_mesh/schedule/remove", plan_id=saved["id"])
    assert reply["success"] and [p["name"] for p in reply["result"]] == ["Lüften"]


async def test_plan_condition_switches_between_plans(hass: HomeAssistant, hass_ws_client) -> None:
    """Opening day on: the normal plan; off: the closing-day plan (inverted)."""
    _set_house(hass)
    hass.states.async_set("binary_sensor.open_day", "on")
    entry = await _setup(hass)
    hub = entry.runtime_data
    room_id = next(iter(hub.rooms))
    client = await hass_ws_client(hass)

    async def save(plan: dict) -> dict:
        await client.send_json_auto_id({"type": "climate_mesh/schedule/save", "plan": plan})
        reply = await client.receive_json()
        assert reply["success"], reply
        return reply

    past = (dt_util.now() - timedelta(minutes=10)).strftime("%H:%M")
    every = list(range(7))
    await save(
        {
            "name": "Open",
            "rooms": [room_id],
            "points": [{"time": past, "days": every, "preset": "comfort"}],
            "condition": {"entity": "binary_sensor.open_day"},
        }
    )
    await save(
        {
            "name": "Closed",
            "rooms": [room_id],
            "points": [{"time": past, "days": every, "preset": "eco"}],
            "condition": {"entity": "binary_sensor.open_day", "invert": True},
        }
    )
    await hass.async_block_till_done()
    state = hass.states.get(THERMOSTAT)
    assert state.attributes["plan"] == "Open"
    assert state.attributes["preset_mode"] == "comfort"

    hass.states.async_set("binary_sensor.open_day", "off")
    await hass.async_block_till_done()
    state = hass.states.get(THERMOSTAT)
    assert state.attributes["plan"] == "Closed"
    assert state.attributes["preset_mode"] == "eco"

    # Unavailable keeps the last known state
    hass.states.async_set("binary_sensor.open_day", "unavailable")
    await hass.async_block_till_done()
    assert hass.states.get(THERMOSTAT).attributes["plan"] == "Closed"

    # Only on/off entities can be conditions
    await client.send_json_auto_id(
        {
            "type": "climate_mesh/schedule/save",
            "plan": {"name": "X", "rooms": [], "condition": {"entity": "sensor.x"}},
        }
    )
    assert not (await client.receive_json())["success"]
