"""WebSocket API of the heat-load editor (desktop panel).

``get`` returns the stored data with every room's calculated load,
``house`` and ``room`` save (no reload), ``layout`` saves plan edits of
several rooms and the floors at once, ``preview`` calculates a room the
user is still editing without saving it, ``learning/reset`` forgets a
room's learned model (or, with ``what: cop``, its split's efficiency),
``share`` splits the heat supply the panel averaged from the recorder
between rooms and zones
(``core/heat_share.py``). Admin only.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .const import CONF_HEATER_POWER, CONF_HEATER_RATED, CONF_RAD_CLIMATE, CONTROL_ACTIVE, DOMAIN
from .coordinator import measurement_summary
from .core import heater_pid as hpid
from .core.graph import RoomGraph
from .core.heat_load import (
    MATERIALS,
    TEMPLATES,
    HeatLoadError,
    calculate,
    design_load,
    design_temps,
    parse_house,
    parse_room,
    u_value,
)
from .core.heat_share import share_heat
from .measurement import MeasurementError
from .plan_images import PlanImageError


@callback
def async_register_heat_load_commands(hass: HomeAssistant) -> None:
    for command in (
        ws_get,
        ws_house,
        ws_room,
        ws_layout,
        ws_preview,
        ws_share,
        ws_learning_reset,
        ws_measure_start,
        ws_measure_stop,
        ws_measure_dismiss,
        ws_heater_tune,
        ws_plan_image_get,
        ws_plan_image_set,
    ):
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
    planned = design_temps(rooms, defaults)
    setpoints = {rid: _setpoint(r) for rid, r in hub.rooms.items()}
    out = {}
    for rid, data in rooms.items():
        if only is not None and rid != only:
            continue
        design = design_load(rid, rooms, house, defaults).as_dict()
        inside = temps.get(rid)
        now = design_now = setpoint_now = None
        if outdoor is not None:
            if inside is not None:
                now = calculate(data, house, inside, outdoor, temps).as_dict()
            # Design inside temperatures, today's outdoor temperature.
            design_now = _brief(
                calculate(
                    data, house, planned.get(rid, design["inside"]), outdoor, planned, design=True
                )
            )
            if (target := setpoints.get(rid)) is not None:
                setpoint_now = _brief(calculate(data, house, target, outdoor, setpoints))
        out[rid] = {
            "design": design,
            "now": now,
            "design_now": design_now,
            "setpoint_now": setpoint_now,
        }
    return out


def _brief(result: Any) -> dict[str, Any]:
    """A result without its per-element breakdown (the overview needs totals)."""
    out = result.as_dict()
    out.pop("elements", None)
    return out


def _setpoint(room: Any) -> float | None:
    """The heating setpoint the room runs at right now (schedule included)."""
    return room.snapshot.heat_setpoint or room.targets.effective_heat_setpoint


def payload(hub: Any) -> dict[str, Any]:
    store = hub.heat_load
    return {
        "house": store.house,
        "rooms": store.rooms,
        "results": _results(hub, store.rooms, store.house),
        "u": _u_values(store.house),
        # Window insulation in place (winter); switch "window insulation".
        "insulated": store.insulated,
        # Rooms with a light sensor: they learn the sun (core/rc_model.py).
        "light_sensor": [rid for rid, r in hub.rooms.items() if r.sensors.get("illuminance")],
        "design_inside": hub.design_inside(),
        "temperatures": {rid: r.snapshot.temperature for rid, r in hub.rooms.items()},
        # Mould risk of every cold surface (core/mould.py), when known.
        "mould": {rid: r.snapshot.mould for rid, r in hub.rooms.items() if r.snapshot.mould},
        "outdoor": hub.snapshot.outdoor_temperature,
        # Sankey of the heat over the last hour (core/heat_flow.py).
        "flow": hub.snapshot.heat_flow,
        # Air flows and room pressures (core/airflow.py).
        "air": hub.snapshot.air,
        "measurements": _measurements(hub),
        "learning": {rid: r.snapshot.learned for rid, r in hub.rooms.items()},
        "cop": {
            rid: r.snapshot.cop_learned
            for rid, r in hub.rooms.items()
            if r.snapshot.cop_learned is not None
        },
        "materials": MATERIALS,
        "templates": TEMPLATES,
    }


def _readiness(room: Any) -> dict[str, Any]:
    """What a heat-loss measurement in this room needs, and what is missing."""
    heater = room.heater_conf
    return {
        "heater": "heater" in room.controls,
        "active": room.control_mode == CONTROL_ACTIVE,
        "power": bool(heater.get(CONF_HEATER_POWER) or heater.get(CONF_HEATER_RATED)),
        "measured_power": bool(heater.get(CONF_HEATER_POWER)),
        # A radiator without a thermostat ClimateMesh switches: close it by hand.
        "manual_radiator": room.radiator is not None
        and not room.radiator_conf.get(CONF_RAD_CLIMATE),
        "split": "split" in room.controls,
        "temperature": room.snapshot.temperature,
        "comfort": room.hub.presets.get(room.room_id, "comfort")[0],
    }


def _measurements(hub: Any) -> dict[str, Any]:
    store = hub.measurement
    return {
        rid: {
            "run": measurement_summary(run) if (run := store.runs.get(rid)) else None,
            "results": store.results.get(rid, []),
            "ready": _readiness(room),
            "heater_control": room.snapshot.heater_control,
            "bivalence": room.snapshot.bivalence,
        }
        for rid, room in hub.rooms.items()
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
        vol.Required("type"): "climate_mesh/heat_load/layout",
        vol.Required("rooms"): {str: dict},
        vol.Optional("floors"): list,
        vol.Optional("north"): vol.Coerce(float),
    }
)
@websocket_api.require_admin
@callback
def ws_layout(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Plan editor: several rooms' layouts and the floors saved together."""
    if (hub := _hub(hass, connection, msg)) is None:
        return
    unknown = [rid for rid in msg["rooms"] if rid not in hub.rooms]
    if unknown:
        connection.send_error(msg["id"], "unknown_room", ", ".join(unknown))
        return
    try:
        hub.heat_load.set_layouts(msg["rooms"], msg.get("floors"), msg.get("north"))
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


def sharing(hub: Any, supply: dict[str, float | None]) -> dict:
    """Zones and redistributed supply over the room network as it is now.

    Demand is the calculated heat loss at each room's actual temperature;
    rooms without an envelope have none and take no part.
    """
    graph = hub.graph or RoomGraph(set(hub.rooms), [], hub.levels)
    demand = {rid: r.snapshot.heat_loss for rid, r in hub.rooms.items()}
    known = {rid: v for rid, v in supply.items() if rid in hub.rooms}
    return share_heat(graph, known, demand).as_dict()


@websocket_api.websocket_command(
    {
        vol.Required("type"): "climate_mesh/heat_load/share",
        vol.Required("supply"): {str: vol.Any(None, vol.Coerce(float))},
    }
)
@websocket_api.require_admin
@callback
def ws_share(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    if (hub := _hub(hass, connection, msg)) is not None:
        connection.send_result(msg["id"], sharing(hub, msg["supply"]))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "climate_mesh/learning/reset",
        vol.Required("room_id"): str,
        vol.Optional("what", default="model"): vol.In(["model", "cop"]),
    }
)
@websocket_api.require_admin
@callback
def ws_learning_reset(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Forget a room's learned model (after insulating, new windows ...) or
    its split's efficiency (a new or serviced unit)."""
    if (hub := _hub(hass, connection, msg)) is None:
        return
    if (room := hub.rooms.get(msg["room_id"])) is None:
        connection.send_error(msg["id"], "unknown_room", "unknown room")
        return
    if msg["what"] == "cop":
        hub.reset_cop(room)
    else:
        hub.reset_learning(room)
    connection.send_result(msg["id"], payload(hub))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "climate_mesh/measurement/start",
        vol.Required("room_id"): str,
        vol.Required("target"): vol.All(vol.Coerce(float), vol.Range(min=10, max=26)),
        vol.Optional("settle_h", default=2.0): vol.All(vol.Coerce(float), vol.Range(min=0, max=12)),
        vol.Optional("measure_h", default=8.0): vol.All(
            vol.Coerce(float), vol.Range(min=3, max=36)
        ),
        vol.Optional("night_only", default=True): bool,
        vol.Optional("cool_h", default=0.0): vol.All(vol.Coerce(float), vol.Range(min=0, max=12)),
        vol.Optional("auto_stop", default=False): bool,
    }
)
@websocket_api.require_admin
@callback
def ws_measure_start(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    if (hub := _hub(hass, connection, msg)) is None:
        return
    room = hub.rooms.get(msg["room_id"])
    if room is None:
        connection.send_error(msg["id"], "unknown_room", "unknown room")
        return
    ready = _readiness(room)
    for need in ("heater", "active", "power"):
        if not ready[need]:
            connection.send_error(msg["id"], f"needs_{need}", need)
            return
    try:
        hub.measurement.start(
            msg["room_id"],
            msg["target"],
            dt_util.utcnow().timestamp(),
            msg["settle_h"],
            msg["measure_h"],
            msg["night_only"],
            msg["cool_h"],
            msg["auto_stop"],
        )
    except MeasurementError as err:
        connection.send_error(msg["id"], err.code, err.code)
        return
    hub.async_evaluate()
    connection.send_result(msg["id"], payload(hub))


def _room_command(hass, connection, msg, action) -> None:
    if (hub := _hub(hass, connection, msg)) is None:
        return
    room = hub.rooms.get(msg["room_id"])
    if room is None:
        connection.send_error(msg["id"], "unknown_room", "unknown room")
        return
    try:
        action(hub, room)
    except MeasurementError as err:
        connection.send_error(msg["id"], err.code, err.code)
        return
    hub.async_evaluate()
    connection.send_result(msg["id"], payload(hub))


@websocket_api.websocket_command(
    {vol.Required("type"): "climate_mesh/measurement/stop", vol.Required("room_id"): str}
)
@websocket_api.require_admin
@callback
def ws_measure_stop(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    def stop(hub: Any, room: Any) -> None:
        if hub.measurement.running(room.room_id) is None:
            raise MeasurementError("not_running")
        hub.stop_measurement(room, "stopped")

    _room_command(hass, connection, msg, stop)


@websocket_api.websocket_command(
    {vol.Required("type"): "climate_mesh/measurement/dismiss", vol.Required("room_id"): str}
)
@websocket_api.require_admin
@callback
def ws_measure_dismiss(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    _room_command(hass, connection, msg, lambda hub, room: hub.measurement.dismiss(room.room_id))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "climate_mesh/heater_tune",
        vol.Required("room_id"): str,
        vol.Required("action"): vol.In(["start", "stop", "reset"]),
    }
)
@websocket_api.require_admin
@callback
def ws_heater_tune(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Start or stop the heater's relay autotune, or forget its tuned gains."""

    def act(hub: Any, room: Any) -> None:
        if "heater" not in room.controls:
            raise MeasurementError("needs_heater")
        state = room.heater_state()
        now = dt_util.utcnow().timestamp()
        if msg["action"] == "start":
            if room.control_mode != CONTROL_ACTIVE:
                raise MeasurementError("needs_active")
            if hub.measurement.running(room.room_id) is not None:
                raise MeasurementError("measuring")
            setpoint = room.snapshot.heat_setpoint or room.targets.effective_heat_setpoint
            hpid.start_tune(state, now=now, setpoint=float(setpoint))
        elif msg["action"] == "stop":
            if state.get("tune") is None:
                raise MeasurementError("not_running")
            hpid.stop_tune(state, "stopped", now)
        else:
            state["gains"] = None
            state["last_tune"] = None
            hpid.reset_pid(state)
        hub.learning.stepped()

    _room_command(hass, connection, msg, act)


@websocket_api.websocket_command(
    {vol.Required("type"): "climate_mesh/plan_image/get", vol.Required("floor"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_plan_image_get(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """The building plan under a floor of the plan editor (or none)."""
    if (hub := _hub(hass, connection, msg)) is None:
        return
    connection.send_result(msg["id"], {"image": await hub.plan_images.get(msg["floor"])})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "climate_mesh/plan_image/set",
        vol.Required("floor"): str,
        vol.Required("image"): vol.Any(None, str),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_plan_image_set(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Store (a data URL) or remove the building plan of a floor."""
    if (hub := _hub(hass, connection, msg)) is None:
        return
    try:
        await hub.plan_images.set(msg["floor"], msg["image"])
    except PlanImageError as err:
        connection.send_error(msg["id"], str(err), "not a PNG, JPEG or WebP image, or too large")
        return
    connection.send_result(msg["id"], {"ok": True})
