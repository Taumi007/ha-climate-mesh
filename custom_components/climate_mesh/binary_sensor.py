"""Binary sensors per room."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ClimateMeshConfigEntry
from .const import CONF_DH_FLOW_TEMP, CONF_DH_RETURN_TEMP, CONF_PRESENCE_PERSONS
from .coordinator import ClimateMeshHub, RoomController, RoomSnapshot
from .core import faults, mould
from .entity import HubEntity, RoomEntity


@dataclass(frozen=True, kw_only=True)
class RoomBinaryDescription(BinarySensorEntityDescription):
    value_fn: Callable[[RoomSnapshot], bool | None]
    attrs_fn: Callable[[RoomSnapshot], dict[str, Any]] | None = None
    exists_fn: Callable[[RoomController], bool] = lambda room: True


ROOM_BINARY_SENSORS: tuple[RoomBinaryDescription, ...] = (
    RoomBinaryDescription(
        key="opening",
        device_class=BinarySensorDeviceClass.WINDOW,
        value_fn=lambda s: s.window_open or s.exterior_door_open,
        attrs_fn=lambda s: {"open": s.open_openings},
        exists_fn=lambda r: bool(r.openings.get("windows") or r.openings.get("exterior_doors")),
    ),
    RoomBinaryDescription(
        key="ventilation_recommended",
        value_fn=lambda s: s.ventilation_recommended,
        attrs_fn=lambda s: {"pollutants": s.air_quality.worst_pollutants if s.air_quality else []},
        exists_fn=lambda r: any(r.sensors.get(k) for k in ("co2", "voc", "radon")),
    ),
    RoomBinaryDescription(
        key="draught",
        icon="mdi:weather-windy",
        value_fn=lambda s: s.draught,
        exists_fn=lambda r: r.hub.has_network,
    ),
    RoomBinaryDescription(
        key="occupied",
        device_class=BinarySensorDeviceClass.OCCUPANCY,
        value_fn=lambda s: s.occupied,
        attrs_fn=lambda s: {"source": s.occupancy_source, "co2_slope": s.co2_slope},
        exists_fn=lambda r: bool(r.sensors.get("co2") or r.sensors.get("presence")),
    ),
    RoomBinaryDescription(
        key="defrosting",
        icon="mdi:snowflake-melt",
        value_fn=lambda s: s.defrosting,
        exists_fn=lambda r: bool(r.heat_pump_heats and r.heat_pump.get("power")),
    ),
    RoomBinaryDescription(
        key="mould_risk",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda s: s.mould_risk,
        attrs_fn=lambda s: {
            "level": s.mould["level"] if s.mould else None,
            "surface_humidity": s.wall_surface_humidity,
            "reason": mould.reason(s.mould),
            "surfaces": s.mould["surfaces"][:8] if s.mould else [],
            "weak": s.mould["weak"] if s.mould else [],
        },
        exists_fn=lambda r: bool(r.sensors.get("humidity")),
    ),
    RoomBinaryDescription(
        key="fault",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda s: bool(s.faults),
        attrs_fn=lambda s: {"faults": s.faults, "reason": faults.reason(s.faults)},
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ClimateMeshConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    hub = entry.runtime_data
    for subentry_id, room in hub.rooms.items():
        async_add_entities(
            (RoomBinarySensor(room, desc) for desc in ROOM_BINARY_SENSORS if desc.exists_fn(room)),
            config_subentry_id=subentry_id,
        )
    if hub.district.get(CONF_DH_FLOW_TEMP) and hub.district.get(CONF_DH_RETURN_TEMP):
        async_add_entities([HeatingFaultSensor(hub)])
    if hub.presence_conf.get(CONF_PRESENCE_PERSONS):
        async_add_entities([OccupiedSensor(hub)])


class RoomBinarySensor(RoomEntity, BinarySensorEntity):
    entity_description: RoomBinaryDescription

    def __init__(self, room: RoomController, description: RoomBinaryDescription) -> None:
        super().__init__(room, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.value_fn(self.room.snapshot)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.room.snapshot)


class HeatingFaultSensor(HubEntity, BinarySensorEntity):
    """A fault of the radiator circuit (core/faults.py)."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, hub: ClimateMeshHub) -> None:
        super().__init__(hub, "heating_fault")

    @property
    def is_on(self) -> bool:
        return bool(self.hub.snapshot.faults)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        faults_now = self.hub.snapshot.faults
        return {"faults": faults_now, "reason": faults.reason(faults_now)}


class OccupiedSensor(HubEntity, BinarySensorEntity):
    """Someone home, from the people's phones (core/presence.py)."""

    _attr_device_class = BinarySensorDeviceClass.OCCUPANCY

    def __init__(self, hub: ClimateMeshHub) -> None:
        super().__init__(hub, "occupied")

    @property
    def is_on(self) -> bool | None:
        p = self.hub.snapshot.presence
        return None if p is None else not p["away"]

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        p = self.hub.snapshot.presence
        if p is None:
            return None
        return {k: p[k] for k in ("reason", "home", "returning", "away_since", "people")}
