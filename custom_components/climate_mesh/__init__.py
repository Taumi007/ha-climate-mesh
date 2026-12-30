"""ClimateMesh: room climate orchestration for Home Assistant."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.typing import ConfigType

from .const import CONF_AREA, DOMAIN, SUBENTRY_CONNECTION, SUBENTRY_ROOM
from .coordinator import ClimateMeshHub
from .core import floor_heating as fh
from .entity import hub_device_fields
from .panel import async_register_panel, async_remove_panel
from .services import async_register_services
from .websocket import async_register_commands
from .ws_config import async_register_config_commands
from .ws_heat_load import async_register_heat_load_commands

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.CLIMATE,
    Platform.HUMIDIFIER,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]

type ClimateMeshConfigEntry = ConfigEntry[ClimateMeshHub]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async_register_commands(hass)
    async_register_config_commands(hass)
    async_register_heat_load_commands(hass)
    async_register_services(hass)
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ClimateMeshConfigEntry) -> bool:
    """Bring older entries up to date."""
    if entry.version > 1:
        return False  # saved by a newer ClimateMesh
    if entry.minor_version < 2:
        # Underfloor and ceiling heating became two systems: a room's
        # second surface circuit (or one marked as a ceiling) moves to its
        # own ceiling section.
        for subentry in list(entry.subentries.values()):
            if subentry.subentry_type != SUBENTRY_ROOM:
                continue
            if (moved := fh.split_sections(subentry.data)) is not None:
                hass.config_entries.async_update_subentry(entry, subentry, data=moved)
        hass.config_entries.async_update_entry(entry, minor_version=2)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ClimateMeshConfigEntry) -> bool:
    """Set up the hub and one controller per room subentry."""
    hub = ClimateMeshHub(hass, entry)
    for subentry in entry.subentries.values():
        if subentry.subentry_type == SUBENTRY_ROOM:
            hub.add_room(subentry)
    for subentry in entry.subentries.values():
        if subentry.subentry_type == SUBENTRY_CONNECTION:
            hub.add_connection(subentry)
    hub.configuration = _configuration(entry)
    # Register the hub device first so room devices can link to it by id.
    hub.device_id = (
        dr.async_get(hass)
        .async_get_or_create(config_entry_id=entry.entry_id, **hub_device_fields(entry.entry_id))
        .id
    )
    entry.runtime_data = hub
    await hub.presets.async_load()
    await hub.schedules.async_load()
    await hub.airflow.async_load()
    await hub.heat_load.async_load()
    await hub.measurement.async_load()
    await hub.learning.async_load()
    await hub.decisions.async_load()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _remove_dropped_entities(hass, entry)
    _assign_areas(hass, entry)
    hub.async_start()
    entry.async_on_unload(hub.async_stop)
    # Hub options, added, removed or reconfigured rooms: reload to rebuild.
    entry.async_on_unload(entry.add_update_listener(_async_reload_on_change))
    await async_register_panel(hass)
    return True


# Room entities that only exist for some configurations: when a room no longer
# has what they need, the registry entry is removed instead of left unavailable.
_CONDITIONAL = {
    "defrosting": lambda room: room.heat_pump_heats and room.heat_pump.get("power"),
    "defrosts": lambda room: room.heat_pump_heats and room.heat_pump.get("power"),
    "thermostat_offset": lambda room: bool(room.radiator_conf.get("climate")),
}


def _remove_dropped_entities(hass: HomeAssistant, entry: ClimateMeshConfigEntry) -> None:
    registry = er.async_get(hass)
    hub = entry.runtime_data
    rooms = hub.rooms
    # Entities of a heating circuit that was removed (core/circuits.py).
    circuit_keys = (
        "heating_curve_",
        "required_flow_temperature_",
        "base_comfort_",
        "base_setback_",
    )
    prefix = f"{entry.entry_id}_"
    for ent in er.async_entries_for_config_entry(registry, entry.entry_id):
        if ent.unique_id.startswith(prefix):
            key = ent.unique_id[len(prefix) :]
            for start in circuit_keys:
                if key.startswith(start) and key[len(start) :] not in hub.circuit_ids:
                    registry.async_remove(ent.entity_id)
            continue
        sub_id, _, key = ent.unique_id.partition("_")
        room = rooms.get(sub_id)
        keep = _CONDITIONAL.get(key)
        if room is not None and keep is not None and not keep(room):
            registry.async_remove(ent.entity_id)


def _assign_areas(hass: HomeAssistant, entry: ClimateMeshConfigEntry) -> None:
    """Put each room device into its configured area, unless the user moved it."""
    registry = dr.async_get(hass)
    for subentry_id, room in entry.runtime_data.rooms.items():
        area_id = room.subentry.data.get(CONF_AREA)
        if hasattr(registry, "async_get_device_by_identifier"):  # 2026.11+
            device = registry.async_get_device_by_identifier((DOMAIN, subentry_id), entry.entry_id)
        else:
            device = registry.async_get_device(identifiers={(DOMAIN, subentry_id)})
        if area_id and device is not None and device.area_id is None:
            registry.async_update_device(device.id, area_id=area_id)


async def _async_reload_on_change(hass: HomeAssistant, entry: ClimateMeshConfigEntry) -> None:
    if _configuration(entry) != entry.runtime_data.configuration:
        hass.config_entries.async_schedule_reload(entry.entry_id)


def _configuration(entry: ClimateMeshConfigEntry) -> tuple:
    """What the running hub was built from; a change needs a reload."""
    return (
        dict(entry.options),
        {
            sid: (sub.title, dict(sub.data))
            for sid, sub in entry.subentries.items()
            if sub.subentry_type in (SUBENTRY_ROOM, SUBENTRY_CONNECTION)
        },
    )


async def async_unload_entry(hass: HomeAssistant, entry: ClimateMeshConfigEntry) -> bool:
    # Running measurements must be on disk before the next setup reads them.
    await entry.runtime_data.measurement.async_flush()
    await entry.runtime_data.learning.async_flush()
    await entry.runtime_data.decisions.async_flush()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ClimateMeshConfigEntry) -> None:
    async_remove_panel(hass)
