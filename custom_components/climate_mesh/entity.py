"""Base entities."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, NAME
from .coordinator import ClimateMeshHub, RoomController


class HubEntity(Entity):
    """Entity of the house-wide hub device."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, hub: ClimateMeshHub, key: str) -> None:
        self.hub = hub
        entry_id = hub.entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name=NAME,
            manufacturer=NAME,
            model="Hub",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.hub.async_add_listener(self._handle_update))

    def _handle_update(self) -> None:
        self.async_write_ha_state()


class RoomEntity(Entity):
    """Entity that belongs to one room device."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, room: RoomController, key: str) -> None:
        self.room = room
        sub_id = room.subentry.subentry_id
        self._attr_unique_id = f"{sub_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, sub_id)},
            name=room.name,
            manufacturer=NAME,
            model="Room",
            entry_type=DeviceEntryType.SERVICE,
            via_device=(DOMAIN, room.hub.entry.entry_id),
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.room.hub.async_add_listener(self._handle_update))

    def _handle_update(self) -> None:
        self.async_write_ha_state()
