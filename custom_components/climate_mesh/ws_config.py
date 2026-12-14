"""WebSocket API for the settings tab: read and change the configuration.

The same schemas and checks as the config flow apply, so a room saved in the
panel looks exactly like one saved in Settings → Devices & services. Every
change is written to the config entry; the update listener then reloads
ClimateMesh (a few seconds), which the panel tells the user.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry, ConfigEntryState, ConfigSubentry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv

from .config_flow import (
    connection_schema,
    connection_title,
    hub_schema,
    room_schema,
    validate_connection,
    validate_hub,
    validate_room,
)
from .const import CONF_ROOM_A, CONF_ROOM_B, DOMAIN, SUBENTRY_CONNECTION, SUBENTRY_ROOM


class ConfigError(Exception):
    """A change the API refuses: ``code`` for the panel, ``message`` for logs."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


@callback
def async_register_config_commands(hass: HomeAssistant) -> None:
    for command in (
        ws_config_get,
        ws_config_hub,
        ws_config_room,
        ws_config_room_remove,
        ws_config_connection,
        ws_config_connection_remove,
    ):
        websocket_api.async_register_command(hass, command)


def _entry(hass: HomeAssistant) -> ConfigEntry:
    entries = hass.config_entries.async_entries(DOMAIN)
    if not entries:
        raise ConfigError("not_set_up", "ClimateMesh is not set up")
    return entries[0]


def _outside_label(hass: HomeAssistant) -> str:
    return "Draußen" if hass.config.language.startswith("de") else "Outside"


def _subentries(entry: ConfigEntry, kind: str) -> dict[str, ConfigSubentry]:
    return {sid: sub for sid, sub in entry.subentries.items() if sub.subentry_type == kind}


def _room_names(entry: ConfigEntry) -> dict[str, str]:
    return {sid: sub.title for sid, sub in _subentries(entry, SUBENTRY_ROOM).items()}


def _validate(schema: vol.Schema, data: Mapping[str, Any]) -> dict[str, Any]:
    try:
        return schema(dict(data))
    except vol.Invalid as err:
        path = ".".join(str(p) for p in err.path)
        raise ConfigError("invalid", f"{path}: {err.msg}" if path else err.msg) from err


def _check(errors: Mapping[str, str]) -> None:
    if errors:
        raise ConfigError(next(iter(errors.values())))


def _serialize(schema: vol.Schema) -> list[dict[str, Any]]:
    # Home Assistant 2026.10 serializes flow forms with probatio; older
    # releases with voluptuous_serialize. Same output.
    try:
        from probatio import to_field_list  # noqa: PLC0415
    except ImportError:
        from voluptuous_serialize import convert as to_field_list  # noqa: PLC0415
    return to_field_list(schema, custom_serializer=cv.custom_serializer)


def snapshot(hass: HomeAssistant) -> dict[str, Any]:
    entry = _entry(hass)
    names = _room_names(entry)
    return {
        # Field lists for the panel's forms, the same as the config flow's.
        "schema": {
            "hub": _serialize(hub_schema({})),
            "room": _serialize(room_schema({}, include_name=False)),
            "connection": _serialize(connection_schema(names, {}, _outside_label(hass))),
        },
        "entry_id": entry.entry_id,
        "loaded": entry.state is ConfigEntryState.LOADED,
        "options": dict(entry.options),
        "rooms": [
            {"id": sid, "name": sub.title, "data": dict(sub.data)}
            for sid, sub in _subentries(entry, SUBENTRY_ROOM).items()
        ],
        "connections": [
            {"id": sid, "name": sub.title, "data": dict(sub.data)}
            for sid, sub in _subentries(entry, SUBENTRY_CONNECTION).items()
        ],
    }


def _run(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict,
    change: Callable[[ConfigEntry], Any],
) -> None:
    try:
        entry = _entry(hass)
        extra = change(entry)
    except ConfigError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    result = snapshot(hass)
    if extra:
        result.update(extra)
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command({vol.Required("type"): "climate_mesh/config/get"})
@websocket_api.require_admin
@callback
def ws_config_get(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    _run(hass, connection, msg, lambda entry: None)


@websocket_api.websocket_command(
    {vol.Required("type"): "climate_mesh/config/hub", vol.Required("options"): dict}
)
@websocket_api.require_admin
@callback
def ws_config_hub(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    def change(entry: ConfigEntry) -> None:
        options = _validate(hub_schema(entry.options), msg["options"])
        _check(validate_hub(options))
        hass.config_entries.async_update_entry(entry, options=options)

    _run(hass, connection, msg, change)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "climate_mesh/config/room",
        vol.Optional("subentry_id"): str,
        vol.Required("name"): vol.All(str, vol.Length(min=1, max=64)),
        vol.Required("data"): dict,
    }
)
@websocket_api.require_admin
@callback
def ws_config_room(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    def change(entry: ConfigEntry) -> dict[str, str]:
        name = msg["name"].strip()
        if not name:
            raise ConfigError("name_required")
        rooms = _subentries(entry, SUBENTRY_ROOM)
        current = rooms.get(msg.get("subentry_id", ""))
        if msg.get("subentry_id") and current is None:
            raise ConfigError("unknown_room")
        data = _validate(
            room_schema(current.data if current else {}, include_name=False), msg["data"]
        )
        _check(validate_room(data))
        if current is None:
            sub = ConfigSubentry(
                data=MappingProxyType(data),
                subentry_type=SUBENTRY_ROOM,
                title=name,
                unique_id=None,
            )
            hass.config_entries.async_add_subentry(entry, sub)
            return {"subentry_id": sub.subentry_id}
        renamed = current.title != name
        hass.config_entries.async_update_subentry(entry, current, title=name, data=data)
        if renamed:
            _retitle_connections(hass, entry)
        return {"subentry_id": current.subentry_id}

    _run(hass, connection, msg, change)


def _retitle_connections(hass: HomeAssistant, entry: ConfigEntry) -> None:
    names, outside = _room_names(entry), _outside_label(hass)
    for sub in _subentries(entry, SUBENTRY_CONNECTION).values():
        hass.config_entries.async_update_subentry(
            entry, sub, title=connection_title(names, sub.data, outside)
        )


@websocket_api.websocket_command(
    {vol.Required("type"): "climate_mesh/config/room/remove", vol.Required("subentry_id"): str}
)
@websocket_api.require_admin
@callback
def ws_config_room_remove(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    def change(entry: ConfigEntry) -> None:
        room_id = msg["subentry_id"]
        if room_id not in _subentries(entry, SUBENTRY_ROOM):
            raise ConfigError("unknown_room")
        # Its connections go too; they would point nowhere.
        for sid, sub in _subentries(entry, SUBENTRY_CONNECTION).items():
            if room_id in (sub.data.get(CONF_ROOM_A), sub.data.get(CONF_ROOM_B)):
                hass.config_entries.async_remove_subentry(entry, sid)
        hub = getattr(entry, "runtime_data", None)
        if hub is not None and entry.state is ConfigEntryState.LOADED:
            hub.presets.forget_room(room_id)
            hub.schedules.forget_room(room_id)
            hub.heat_load.forget_room(room_id)
            hub.measurement.forget_room(room_id)
        hass.config_entries.async_remove_subentry(entry, room_id)

    _run(hass, connection, msg, change)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "climate_mesh/config/connection",
        vol.Optional("subentry_id"): str,
        vol.Required("data"): dict,
    }
)
@websocket_api.require_admin
@callback
def ws_config_connection(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    def change(entry: ConfigEntry) -> dict[str, str]:
        names, outside = _room_names(entry), _outside_label(hass)
        connections = _subentries(entry, SUBENTRY_CONNECTION)
        current = connections.get(msg.get("subentry_id", ""))
        if msg.get("subentry_id") and current is None:
            raise ConfigError("unknown_connection")
        data = _validate(
            connection_schema(names, current.data if current else {}, outside), msg["data"]
        )
        _check(validate_connection(data))
        title = connection_title(names, data, outside)
        if current is None:
            sub = ConfigSubentry(
                data=MappingProxyType(data),
                subentry_type=SUBENTRY_CONNECTION,
                title=title,
                unique_id=None,
            )
            hass.config_entries.async_add_subentry(entry, sub)
            return {"subentry_id": sub.subentry_id}
        hass.config_entries.async_update_subentry(entry, current, title=title, data=data)
        return {"subentry_id": current.subentry_id}

    _run(hass, connection, msg, change)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "climate_mesh/config/connection/remove",
        vol.Required("subentry_id"): str,
    }
)
@websocket_api.require_admin
@callback
def ws_config_connection_remove(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    def change(entry: ConfigEntry) -> None:
        if msg["subentry_id"] not in _subentries(entry, SUBENTRY_CONNECTION):
            raise ConfigError("unknown_connection")
        hass.config_entries.async_remove_subentry(entry, msg["subentry_id"])

    _run(hass, connection, msg, change)
