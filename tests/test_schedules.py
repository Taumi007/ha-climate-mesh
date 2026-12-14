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

    # A room can only be in one enabled plan
    reply = await ws(
        type="climate_mesh/schedule/save",
        plan={"name": "Zweiter", "rooms": [room_id], "points": []},
    )
    assert not reply["success"]
    assert "Werktag" in reply["error"]["message"]

    # Unknown presets are refused
    reply = await ws(
        type="climate_mesh/schedule/save",
        plan={**plan, "id": saved["id"], "points": [{"time": "06:00", "days": [0], "preset": "x"}]},
    )
    assert not reply["success"]

    desc = (await ws(type="climate_mesh/get"))["result"]
    assert desc["schedules"][0]["name"] == "Werktag"

    reply = await ws(type="climate_mesh/schedule/remove", plan_id=saved["id"])
    assert reply["success"] and reply["result"] == []
