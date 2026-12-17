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
from .coordinator import RoomController, RoomSnapshot
from .entity import RoomEntity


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
        exists_fn=lambda r: bool(r.sensors.get("humidity")),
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
