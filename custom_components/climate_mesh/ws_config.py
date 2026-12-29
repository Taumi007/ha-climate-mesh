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
    keep_more_radiators,
    room_schema,
    validate_connection,
    validate_hub,
    validate_room,
)
from .const import (
    CONF_AWNINGS,
    CONF_COVERS,
    CONF_CURTAIN,
    CONF_CURTAIN_DRAWN,
    CONF_FUEL_CLIMATE,
    CONF_FUEL_RATE,
    CONF_FUEL_RATED,
    CONF_HEATER,
    CONF_HEATER_CONTROL,
    CONF_HEATER_MIN_CYCLE,
    CONF_HEATER_MOBILE,
    CONF_HEATER_PERIOD,
    CONF_HEATER_PLUG,
    CONF_HEATER_POWER,
    CONF_HEATER_RATED,
    CONF_HEATER_START,
    CONF_HP_CAPACITY,
    CONF_HP_CLIMATE,
    CONF_HP_KIND,
    CONF_HP_MIN_OUTDOOR,
    CONF_HP_POWER,
    CONF_HP_SCOP,
    CONF_HUMIDIFIER,
    CONF_HUMIDIFIER_WATER_LOW,
    CONF_PURIFIER,
    CONF_RAD_CLIMATE,
    CONF_RAD_EXPONENT,
    CONF_RAD_HEIGHT,
    CONF_RAD_LENGTH,
    CONF_RAD_MANUAL,
    CONF_RAD_MORE,
    CONF_RAD_NOMINAL_POWER,
    CONF_RAD_OFFSET,
    CONF_RAD_TYPE,
    CONF_RAD_VALVE,
    CONF_RAD_WIRELESS,
    CONF_RADON_FAN,
    CONF_ROOM_A,
    CONF_ROOM_B,
    CONF_SHADE_POSITION,
    CONF_VENT_ABS_START,
    CONF_VENT_AFTER_RUN,
    CONF_VENT_HUMIDITY,
    CONF_VENT_INTERVAL,
    CONF_VENT_INTERVAL_RUN,
    CONF_VENT_PURPOSE,
    CONF_VENT_SUPPLY,
    CONF_VENTILATION,
    CONF_VU_AIRFLOW,
    CONF_VU_CLIMATE,
    CONF_VU_HEAT_POWER,
    CONF_VU_IDLE,
    CONF_VU_RUNNING,
    CONF_VU_SUPPLY_TEMP,
    DOMAIN,
    SECTION_AIR,
    SECTION_FUEL_HEATER,
    SECTION_HEAT_PUMP,
    SECTION_HEATER,
    SECTION_RADIATOR,
    SECTION_SHADING,
    SECTION_VENT_UNIT,
    SUBENTRY_CONNECTION,
    SUBENTRY_ROOM,
)
from .core import modules

# Devices that can move to another room: their section, their fields, and the
# field that tells whether a room already has one (lists are merged instead).
MOVABLE: dict[str, tuple[str, tuple[str, ...], tuple[str, ...]]] = {
    "radiator": (
        SECTION_RADIATOR,
        (
            CONF_RAD_CLIMATE,
            CONF_RAD_VALVE,
            CONF_RAD_NOMINAL_POWER,
            CONF_RAD_EXPONENT,
            CONF_RAD_MANUAL,
            CONF_RAD_OFFSET,
            CONF_RAD_WIRELESS,
            CONF_RAD_MORE,
        ),
        (CONF_RAD_CLIMATE, CONF_RAD_VALVE, CONF_RAD_NOMINAL_POWER),
    ),
    "heat_pump": (
        SECTION_HEAT_PUMP,
        (
            CONF_HP_CLIMATE,
            CONF_HP_KIND,
            CONF_HP_POWER,
            CONF_HP_CAPACITY,
            CONF_HP_SCOP,
            CONF_HP_MIN_OUTDOOR,
        ),
        (CONF_HP_CLIMATE,),
    ),
    "electric_heater": (
        SECTION_HEATER,
        (
            CONF_HEATER,
            CONF_HEATER_PLUG,
            CONF_HEATER_POWER,
            CONF_HEATER_RATED,
            CONF_HEATER_START,
            CONF_HEATER_CONTROL,
            CONF_HEATER_PERIOD,
            CONF_HEATER_MIN_CYCLE,
            CONF_HEATER_MOBILE,
        ),
        (CONF_HEATER,),
    ),
    "humidifier": (SECTION_AIR, (CONF_HUMIDIFIER, CONF_HUMIDIFIER_WATER_LOW), (CONF_HUMIDIFIER,)),
    "purifier": (SECTION_AIR, (CONF_PURIFIER,), (CONF_PURIFIER,)),
    "ventilation": (
        SECTION_AIR,
        (
            CONF_VENTILATION,
            CONF_VENT_SUPPLY,
            CONF_VENT_PURPOSE,
            CONF_VENT_HUMIDITY,
            CONF_VENT_AFTER_RUN,
            CONF_VENT_INTERVAL,
            CONF_VENT_ABS_START,
            CONF_VENT_INTERVAL_RUN,
        ),
        (),
    ),
    "radon_fan": (SECTION_AIR, (CONF_RADON_FAN,), (CONF_RADON_FAN,)),
    "fuel_heater": (
        SECTION_FUEL_HEATER,
        (CONF_FUEL_CLIMATE, CONF_FUEL_RATE, CONF_FUEL_RATED),
        (CONF_FUEL_CLIMATE, CONF_FUEL_RATE),
    ),
    "ventilation_unit": (
        SECTION_VENT_UNIT,
        (
            CONF_VU_CLIMATE,
            CONF_VU_SUPPLY_TEMP,
            CONF_VU_AIRFLOW,
            CONF_VU_HEAT_POWER,
            CONF_VU_RUNNING,
            CONF_VU_IDLE,
        ),
        (CONF_VU_CLIMATE, CONF_VU_AIRFLOW),
    ),
    "shading": (
        SECTION_SHADING,
        (CONF_COVERS, CONF_AWNINGS, CONF_SHADE_POSITION, CONF_CURTAIN, CONF_CURTAIN_DRAWN),
        (),
    ),
}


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
        ws_config_move_device,
        ws_config_radiators,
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
    rooms = _subentries(entry, SUBENTRY_ROOM)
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
        # The house's systems: saved, or derived from the configuration.
        "modules": modules.effective(entry.options, [dict(s.data) for s in rooms.values()]),
        "rooms": [
            {"id": sid, "name": sub.title, "data": dict(sub.data)} for sid, sub in rooms.items()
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
            room_schema(current.data if current else {}, include_name=False),
            keep_more_radiators(msg["data"], current.data if current else {}),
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


@websocket_api.websocket_command(
    {
        vol.Required("type"): "climate_mesh/config/move_device",
        vol.Required("from"): str,
        vol.Required("to"): str,
        vol.Required("device"): vol.In(list(MOVABLE)),
    }
)
@websocket_api.require_admin
@callback
def ws_config_move_device(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Move a device with all its settings from one room to another."""

    def change(entry: ConfigEntry) -> dict[str, str]:
        rooms = _subentries(entry, SUBENTRY_ROOM)
        src, dst = rooms.get(msg["from"]), rooms.get(msg["to"])
        if src is None or dst is None:
            raise ConfigError("unknown_room")
        if src is dst:
            raise ConfigError("same_room")
        src_data, dst_data = move_device(dict(src.data), dict(dst.data), msg["device"])
        src_data = _validate(room_schema(src.data, include_name=False), src_data)
        dst_data = _validate(room_schema(dst.data, include_name=False), dst_data)
        _check(validate_room(src_data))
        _check(validate_room(dst_data))
        hass.config_entries.async_update_subentry(entry, src, data=src_data)
        hass.config_entries.async_update_subentry(entry, dst, data=dst_data)
        return {"subentry_id": dst.subentry_id}

    _run(hass, connection, msg, change)


# Fields the radiator table edits; everything else in a room's radiator
# section (thermostat, valve, offset entity) stays as it is.
RADIATOR_TABLE_FIELDS = (
    CONF_RAD_TYPE,
    CONF_RAD_LENGTH,
    CONF_RAD_HEIGHT,
    CONF_RAD_NOMINAL_POWER,
    CONF_RAD_EXPONENT,
    CONF_RAD_HEIGHT,
    CONF_RAD_LENGTH,
    CONF_RAD_MANUAL,
    CONF_RAD_MORE,
)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "climate_mesh/config/radiators",
        # subentry id -> the table's fields; None clears a field
        vol.Required("rooms"): {str: dict},
    }
)
@websocket_api.require_admin
@callback
def ws_config_radiators(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Save the radiator table: several rooms' radiators at once, all or none."""

    def change(entry: ConfigEntry) -> None:
        rooms = _subentries(entry, SUBENTRY_ROOM)
        updates = []
        for sid, fields in msg["rooms"].items():
            room = rooms.get(sid)
            if room is None:
                raise ConfigError("unknown_room")
            data = merge_radiator(dict(room.data), fields)
            try:
                data = _validate(room_schema(room.data, include_name=False), data)
                _check(validate_room(data))
            except ConfigError as err:
                # Name the room; "invalid" also keeps which field.
                where = f"{room.title}: {err}" if err.code == "invalid" else room.title
                raise ConfigError(err.code, where) from err
            updates.append((room, data))
        # Validate every room first so a bad row saves nothing.
        for room, data in updates:
            if data != dict(room.data):
                hass.config_entries.async_update_subentry(entry, room, data=data)

    _run(hass, connection, msg, change)


def merge_radiator(data: dict, fields: Mapping[str, Any]) -> dict:
    """Room data with the radiator table's ``fields`` applied."""
    unknown = set(fields) - set(RADIATOR_TABLE_FIELDS)
    if unknown:
        raise ConfigError("invalid", f"radiator: {', '.join(sorted(unknown))}")
    rad = dict(data.get(SECTION_RADIATOR, {}))
    for name, value in fields.items():
        if value is None or value == "" or value == []:
            rad.pop(name, None)
        else:
            rad[name] = value
    return {**data, SECTION_RADIATOR: rad}


def move_device(src: dict, dst: dict, device: str) -> tuple[dict, dict]:
    """Room data after moving ``device`` from ``src`` to ``dst``."""
    section, names, keys = MOVABLE[device]
    have = {k: v for k, v in src.get(section, {}).items() if k in names and v not in (None, "", [])}
    if not (any(have.get(k) for k in keys) if keys else have):
        raise ConfigError("nothing_to_move")
    target = dict(dst.get(section, {}))
    if any(target.get(k) for k in keys):
        raise ConfigError("target_has_device")
    source = dict(src.get(section, {}))
    for name, value in have.items():
        if isinstance(value, list):
            target[name] = [
                *target.get(name, []),
                *(v for v in value if v not in target.get(name, [])),
            ]
        else:
            target[name] = value
        source.pop(name, None)
    return {**src, section: source}, {**dst, section: target}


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
            hub.learning.forget_room(room_id)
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
