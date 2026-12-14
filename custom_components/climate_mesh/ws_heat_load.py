"""WebSocket API of the heat-load editor (desktop panel).

``get`` returns the stored data with every room's calculated load,
``house`` and ``room`` save (no reload), ``preview`` calculates a room the
user is still editing without saving it. Admin only.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN
from .core.heat_load import (
    MATERIALS,
    TEMPLATES,
    HeatLoadError,
    calculate,
    design_load,
    parse_house,
    parse_room,
    u_value,
)


@callback
def async_register_heat_load_commands(hass: HomeAssistant) -> None:
    for command in (ws_get, ws_house, ws_room, ws_preview):
        websocket_api.async_register_command(hass, command)


def _hub(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> Any:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    connection.send_error(msg["id"], "not_loaded", "ClimateMesh is not set up")
    return None


def _u_values(house: dict[str, Any]) -> dict[str, dict[str, float]]:
    return {
        c["id"]: {
            "exterior": round(u_value(c, exterior=True), 3),
            "interior": round(u_value(c, exterior=False), 3),
        }
        for c in house["constructions"]
    }


def _results(
    hub: Any, rooms: dict[str, dict[str, Any]], house: dict[str, Any], only: str | None = None
) -> dict:
    defaults = hub.design_inside()
    outdoor = hub.snapshot.outdoor_temperature
    temps = {rid: r.snapshot.temperature for rid, r in hub.rooms.items()}
    out = {}
    for rid, data in rooms.items():
        if only is not None and rid != only:
            continue
        design = design_load(rid, rooms, house, defaults).as_dict()
        inside = temps.get(rid)
        now = (
            calculate(data, house, inside, outdoor, temps).as_dict()
            if inside is not None and outdoor is not None
            else None
        )
        out[rid] = {"design": design, "now": now}
    return out


def payload(hub: Any) -> dict[str, Any]:
    store = hub.heat_load
    return {
        "house": store.house,
        "rooms": store.rooms,
        "results": _results(hub, store.rooms, store.house),
        "u": _u_values(store.house),
        "design_inside": hub.design_inside(),
        "temperatures": {rid: r.snapshot.temperature for rid, r in hub.rooms.items()},
        "outdoor": hub.snapshot.outdoor_temperature,
        "materials": MATERIALS,
        "templates": TEMPLATES,
    }


def _error(connection: websocket_api.ActiveConnection, msg: dict, err: HeatLoadError) -> None:
    connection.send_error(msg["id"], err.code, err.detail or err.code)


@websocket_api.websocket_command({vol.Required("type"): "climate_mesh/heat_load/get"})
@websocket_api.require_admin
@callback
def ws_get(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    if (hub := _hub(hass, connection, msg)) is not None:
        connection.send_result(msg["id"], payload(hub))


@websocket_api.websocket_command(
    {vol.Required("type"): "climate_mesh/heat_load/house", vol.Required("house"): dict}
)
@websocket_api.require_admin
@callback
def ws_house(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    if (hub := _hub(hass, connection, msg)) is None:
        return
    try:
        hub.heat_load.set_house(msg["house"])
    except HeatLoadError as err:
        _error(connection, msg, err)
        return
    connection.send_result(msg["id"], payload(hub))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "climate_mesh/heat_load/room",
        vol.Required("room_id"): str,
        vol.Required("data"): vol.Any(dict, None),
    }
)
@websocket_api.require_admin
@callback
def ws_room(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    if (hub := _hub(hass, connection, msg)) is None:
        return
    if msg["room_id"] not in hub.rooms:
        connection.send_error(msg["id"], "unknown_room", "unknown room")
        return
    try:
        hub.heat_load.set_room(msg["room_id"], msg["data"])
    except HeatLoadError as err:
        _error(connection, msg, err)
        return
    connection.send_result(msg["id"], payload(hub))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "climate_mesh/heat_load/preview",
        vol.Required("room_id"): str,
        vol.Required("data"): dict,
        vol.Optional("house"): dict,
    }
)
@websocket_api.require_admin
@callback
def ws_preview(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Calculate a draft (room and optionally house) without saving it."""
    if (hub := _hub(hass, connection, msg)) is None:
        return
    store = hub.heat_load
    try:
        house = parse_house(msg["house"]) if "house" in msg else store.house
        room = parse_room(msg["data"], house)
    except HeatLoadError as err:
        _error(connection, msg, err)
        return
    # Every room's data: the neighbours' design temperatures count.
    rooms = {**store.rooms, msg["room_id"]: room}
    result = _results(hub, rooms, house, only=msg["room_id"])[msg["room_id"]]
    connection.send_result(msg["id"], {**result, "u": _u_values(house)})
