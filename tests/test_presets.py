"""Presets: values per room, set by hand, custom presets, websocket API."""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from .test_integration import _set_house, _setup

THERMOSTAT = "climate.schlafzimmer"


async def _preset(hass: HomeAssistant, preset: str) -> None:
    await hass.services.async_call(
        "climate",
        "set_preset_mode",
        {"entity_id": THERMOSTAT, "preset_mode": preset},
        blocking=True,
    )


async def test_presets_follow_the_table(hass: HomeAssistant, hass_ws_client) -> None:
    _set_house(hass)
    entry = await _setup(hass)
    room_id = next(iter(entry.runtime_data.rooms))
    client = await hass_ws_client(hass)

    async def ws(**msg) -> dict:
        await client.send_json_auto_id(msg)
        reply = await client.receive_json()
        return reply

    state = hass.states.get(THERMOSTAT)
    assert state.attributes["preset_mode"] == "comfort"
    assert state.attributes["preset_modes"] == [
        "comfort",
        "eco",
        "sleep",
        "away",
        "boost",
        "manual",
    ]

    # Defaults follow comfort with the classic offsets
    desc = (await ws(type="climate_mesh/get"))["result"]
    table = desc["presets"]["rooms"][room_id]
    assert table["eco"] == {"heat": 19.0, "cool": 27.0, "own": False}

    # A value of its own; the room in that preset follows at once
    await _preset(hass, "boost")
    reply = await ws(type="climate_mesh/preset/set", room_id=room_id, preset="boost", heat=25)
    assert reply["success"], reply
    assert reply["result"]["rooms"][room_id]["boost"] == {"heat": 25.0, "cool": 26.0, "own": True}
    await hass.async_block_till_done()
    state = hass.states.get(THERMOSTAT)
    assert state.attributes["target_temp_low"] == 25.0
    assert state.attributes["preset_mode"] == "boost"

    # Setting the temperature by hand leaves the preset ...
    await hass.services.async_call(
        "climate",
        "set_temperature",
        {"entity_id": THERMOSTAT, "target_temp_low": 22.5, "target_temp_high": 26},
        blocking=True,
    )
    assert hass.states.get(THERMOSTAT).attributes["preset_mode"] == "manual"
    # ... and choosing a preset brings its values back
    await _preset(hass, "comfort")
    assert hass.states.get(THERMOSTAT).attributes["target_temp_low"] == 21.0


async def test_custom_presets(hass: HomeAssistant, hass_ws_client) -> None:
    _set_house(hass)
    entry = await _setup(hass)
    room_id = next(iter(entry.runtime_data.rooms))
    client = await hass_ws_client(hass)

    async def ws(**msg) -> dict:
        await client.send_json_auto_id(msg)
        return await client.receive_json()

    reply = await ws(type="climate_mesh/preset/add", name="  Duschen ")
    assert reply["success"], reply
    assert reply["result"]["names"][-1] == "Duschen"
    assert (await ws(type="climate_mesh/preset/add", name="duschen"))["success"] is False
    assert (await ws(type="climate_mesh/preset/remove", name="eco"))["success"] is False

    await ws(type="climate_mesh/preset/set", room_id=room_id, preset="Duschen", heat=24)
    await hass.async_block_till_done()
    assert "Duschen" in hass.states.get(THERMOSTAT).attributes["preset_modes"]
    await _preset(hass, "Duschen")
    assert hass.states.get(THERMOSTAT).attributes["target_temp_low"] == 24.0

    # Removing the active preset falls back to comfort
    assert (await ws(type="climate_mesh/preset/remove", name="Duschen"))["success"]
    await hass.async_block_till_done()
    state = hass.states.get(THERMOSTAT)
    assert state.attributes["preset_mode"] == "comfort"
    assert state.attributes["target_temp_low"] == 21.0


def test_derived_presets_keep_the_band() -> None:
    from custom_components.climate_mesh.presets import PresetStore

    store = PresetStore.__new__(PresetStore)
    store.values = {"r": {"comfort": [23.0, 25.0]}}
    store.custom = []
    heat, cool = store.get("r", "boost")
    assert (heat, cool) == (24.0, 25.0)
