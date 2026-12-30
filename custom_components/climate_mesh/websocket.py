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

from .airflow_store import AirflowError
from .const import (
    CONF_AREA,
    CONF_CONTACT,
    CONF_KIND,
    CONF_OUTDOOR_TEMPERATURE,
    CONF_ROOM_A,
    CONF_ROOM_B,
    CONF_TRANSFER,
    CONF_WEATHER,
    DOMAIN,
    OUTSIDE,
    SECTION_OUTDOOR,
)
from .core.air_schedule import TRACKS
from .presets import BUILTIN, PresetError
from .schedules import ScheduleError


@callback
def async_register_commands(hass: HomeAssistant) -> None:
    for command in (
        ws_get,
        ws_preset_set,
        ws_preset_add,
        ws_preset_remove,
        ws_schedule_save,
        ws_schedule_remove,
        ws_log,
        ws_airflow_get,
        ws_airflow_save,
        ws_airflow_reset,
    ):
        websocket_api.async_register_command(hass, command)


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
            "transfer": sub.data.get(CONF_TRANSFER),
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
        # For the header: outdoor temperature and weather as configured.
        "outdoor": {
            "temperature": entry.options.get(SECTION_OUTDOOR, {}).get(CONF_OUTDOOR_TEMPERATURE),
            "weather": entry.options.get(SECTION_OUTDOOR, {}).get(CONF_WEATHER),
        },
        "presets": {
            "names": hub.presets.names,
            "builtin": list(BUILTIN),
            "rooms": {room_id: hub.presets.table(room_id) for room_id in hub.rooms},
        },
        "schedules": hub.schedules.plans,
        # How long the evaluations take (s): for diagnosing a slow system.
        "evaluation": dict(hub.eval_stats),
    }


def _entry(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> Any:
    entries = [
        e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED
    ]
    if not entries:
        connection.send_error(msg["id"], "not_loaded", "ClimateMesh is not set up")
        return None
    return entries[0]


@websocket_api.websocket_command({vol.Required("type"): "climate_mesh/get"})
@callback
def ws_get(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    if (entry := _entry(hass, connection, msg)) is not None:
        connection.send_result(msg["id"], describe(hass, entry))


def _preset_change(hass, connection, msg, change) -> None:
    if (entry := _entry(hass, connection, msg)) is None:
        return
    hub = entry.runtime_data
    try:
        change(hub)
    except PresetError as err:
        connection.send_error(msg["id"], "invalid", str(err))
        return
    connection.send_result(
        msg["id"],
        {
            "names": hub.presets.names,
            "builtin": list(BUILTIN),
            "rooms": {room_id: hub.presets.table(room_id) for room_id in hub.rooms},
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): "climate_mesh/preset/set",
        vol.Required("room_id"): str,
        vol.Required("preset"): str,
        vol.Optional("heat"): vol.Coerce(float),
        vol.Optional("cool"): vol.Coerce(float),
    }
)
@callback
def ws_preset_set(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    def change(hub: Any) -> None:
        if msg["room_id"] not in hub.rooms:
            raise PresetError("unknown room")
        hub.presets.set(msg["room_id"], msg["preset"], msg.get("heat"), msg.get("cool"))

    _preset_change(hass, connection, msg, change)


@websocket_api.websocket_command(
    {vol.Required("type"): "climate_mesh/preset/add", vol.Required("name"): str}
)
@websocket_api.require_admin
@callback
def ws_preset_add(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    _preset_change(hass, connection, msg, lambda hub: hub.presets.add(msg["name"]))


@websocket_api.websocket_command(
    {vol.Required("type"): "climate_mesh/preset/remove", vol.Required("name"): str}
)
@websocket_api.require_admin
@callback
def ws_preset_remove(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    _preset_change(hass, connection, msg, lambda hub: hub.presets.remove(msg["name"]))


def _schedule_change(hass, connection, msg, change) -> None:
    if (entry := _entry(hass, connection, msg)) is None:
        return
    hub = entry.runtime_data
    try:
        change(hub)
    except ScheduleError as err:
        connection.send_error(msg["id"], "invalid", str(err))
        return
    connection.send_result(msg["id"], hub.schedules.plans)


POINT = vol.Schema(
    {
        vol.Required("time"): str,
        vol.Required("days"): [vol.All(vol.Coerce(int), vol.Range(min=0, max=6))],
        vol.Required("preset"): str,
    }
)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "climate_mesh/schedule/save",
        vol.Required("plan"): {
            vol.Optional("id"): vol.Any(str, None),
            vol.Required("name"): str,
            vol.Optional("enabled", default=True): bool,
            vol.Optional("rooms", default=list): [str],
            vol.Optional("points", default=list): [POINT],
            # Blocks of the other tracks (core/air_schedule.py checks them)
            **{vol.Optional(track): vol.Any(None, [dict]) for track in TRACKS},
            **{vol.Optional(f"{track}_demand"): bool for track in TRACKS},
            vol.Optional("condition"): vol.Any(
                None, {vol.Required("entity"): str, vol.Optional("invert", default=False): bool}
            ),
        },
    }
)
@websocket_api.require_admin
@callback
def ws_schedule_save(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    def change(hub: Any) -> None:
        names = {room_id: room.name for room_id, room in hub.rooms.items()}
        hub.schedules.save(msg["plan"], names, hub.presets.names)

    _schedule_change(hass, connection, msg, change)


@websocket_api.websocket_command(
    {vol.Required("type"): "climate_mesh/schedule/remove", vol.Required("plan_id"): str}
)
@websocket_api.require_admin
@callback
def ws_schedule_remove(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    _schedule_change(hass, connection, msg, lambda hub: hub.schedules.remove(msg["plan_id"]))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "climate_mesh/log",
        vol.Optional("room"): vol.Any(None, str),
        vol.Optional("areas"): [str],
        vol.Optional("modes"): [str],
        vol.Optional("device"): vol.Any(None, str),
        vol.Optional("since"): vol.Any(None, vol.Coerce(float)),
        vol.Optional("until"): vol.Any(None, vol.Coerce(float)),
        vol.Optional("text"): vol.Any(None, str),
        vol.Optional("limit", default=300): vol.All(int, vol.Range(min=1, max=2000)),
    }
)
@callback
def ws_log(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Decision log entries, filtered (core/decision_log.py), newest first."""
    if (entry := _entry(hass, connection, msg)) is None:
        return
    log = entry.runtime_data.decisions.log
    entries = log.query(
        room=msg.get("room"),
        areas=msg.get("areas"),
        modes=msg.get("modes"),
        device=msg.get("device"),
        since=msg.get("since"),
        until=msg.get("until"),
        text=msg.get("text"),
        limit=msg["limit"],
    )
    connection.send_result(msg["id"], {"entries": entries, "facets": log.facets()})


def _airflow_result(hub: Any) -> dict[str, Any]:
    store = hub.airflow
    return {
        "config": store.config,
        "live": hub.snapshot.air,
        # Fans of the rooms: they need no room or direction of their own.
        "fans": [
            {k: d[k] for k in ("entity_id", "room", "direction", "controlled")}
            for d in hub.air_devices()
        ],
        "offsets": store.zeroing.offsets,
        "learned_k": store.learned_k,
    }


@websocket_api.websocket_command({vol.Required("type"): "climate_mesh/airflow/get"})
@callback
def ws_airflow_get(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Air volume flows, pressure sensors and the pressure balance."""
    if (entry := _entry(hass, connection, msg)) is None:
        return
    connection.send_result(msg["id"], _airflow_result(entry.runtime_data))


@websocket_api.websocket_command(
    {vol.Required("type"): "climate_mesh/airflow/save", vol.Required("config"): dict}
)
@websocket_api.require_admin
@callback
def ws_airflow_save(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    if (entry := _entry(hass, connection, msg)) is None:
        return
    hub = entry.runtime_data
    try:
        hub.airflow.save(msg["config"], set(hub.rooms))
    except AirflowError as err:
        connection.send_error(msg["id"], "invalid", str(err))
        return
    connection.send_result(msg["id"], _airflow_result(hub))


@websocket_api.websocket_command({vol.Required("type"): "climate_mesh/airflow/reset"})
@websocket_api.require_admin
@callback
def ws_airflow_reset(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Forget the barometer offsets and the learned leakage."""
    if (entry := _entry(hass, connection, msg)) is None:
        return
    entry.runtime_data.airflow.reset_learning()
    connection.send_result(msg["id"], _airflow_result(entry.runtime_data))
