"""WebSocket API for the panel: the structure of the house.

Live values are not sent here; the panel reads them from the entity states it
already receives, using the entity ids listed per room.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import floor_registry as fr

from .const import (
    CONF_AREA,
    CONF_CONTACT,
    CONF_KIND,
    CONF_ROOM_A,
    CONF_ROOM_B,
    DOMAIN,
    OUTSIDE,
)


@callback
def async_register_commands(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_get)


def describe(hass: HomeAssistant, entry: Any) -> dict[str, Any]:
    """Rooms with their entities, connections, floors."""
    hub = entry.runtime_data
    areas, floors = ar.async_get(hass), fr.async_get(hass)

    room_entities: dict[str, dict[str, str]] = {}
    hub_entities: dict[str, str] = {}
    hub_prefix = f"{entry.entry_id}_"
    for ent in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        sub = ent.config_subentry_id
        if sub and ent.unique_id.startswith(f"{sub}_"):
            room_entities.setdefault(sub, {})[ent.unique_id[len(sub) + 1 :]] = ent.entity_id
        elif ent.unique_id.startswith(hub_prefix):
            hub_entities[ent.unique_id[len(hub_prefix) :]] = ent.entity_id

    used_floors: dict[str, dict[str, Any]] = {}
    rooms = []
    for room_id, room in hub.rooms.items():
        area = areas.async_get_area(room.subentry.data.get(CONF_AREA) or "")
        floor = floors.async_get_floor(area.floor_id) if area and area.floor_id else None
        if floor is not None:
            used_floors[floor.floor_id] = {
                "id": floor.floor_id,
                "name": floor.name,
                "level": floor.level,
            }
        rooms.append(
            {
                "id": room_id,
                "name": room.name,
                "area": area.id if area else None,
                "area_name": area.name if area else None,
                "floor": floor.floor_id if floor else None,
                "level": hub.levels.get(room_id),
                "entities": room_entities.get(room_id, {}),
                "config": dict(room.subentry.data),
                "controls": sorted(room.controls),
            }
        )

    connections = [
        {
            "id": sub.subentry_id,
            "name": sub.title,
            "a": sub.data.get(CONF_ROOM_A),
            "b": sub.data.get(CONF_ROOM_B),
            "kind": sub.data.get(CONF_KIND, "door"),
            "contact": sub.data.get(CONF_CONTACT),
        }
        for sub in hub.connections
    ]
    return {
        "entry_id": entry.entry_id,
        "rooms": rooms,
        "connections": connections,
        "floors": sorted(
            used_floors.values(),
            key=lambda f: -(f["level"] if f["level"] is not None else -99),
        ),
        "hub": hub_entities,
        "outside": OUTSIDE,
    }


@websocket_api.websocket_command({vol.Required("type"): "climate_mesh/get"})
@callback
def ws_get(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    entries = [
        e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED
    ]
    if not entries:
        connection.send_error(msg["id"], "not_loaded", "ClimateMesh is not set up")
        return
    connection.send_result(msg["id"], describe(hass, entries[0]))
