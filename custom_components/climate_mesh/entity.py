"""Base entities."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, NAME
from .coordinator import ClimateMeshHub, RoomController

# Home Assistant 2026.11+ links devices by registry id; older releases only
# know the identifier tuple (deprecated since then, removed in 2027.8).
HAS_VIA_DEVICE_ID = "via_device_id" in DeviceInfo.__annotations__


def hub_device_fields(entry_id: str) -> dict[str, object]:
    """Fields of the hub device, as plain keyword arguments."""
    return {
        "identifiers": {(DOMAIN, entry_id)},
        "name": NAME,
        "manufacturer": NAME,
        "model": "Hub",
        "entry_type": DeviceEntryType.SERVICE,
    }


def hub_device_info(entry_id: str) -> DeviceInfo:
    return DeviceInfo(**hub_device_fields(entry_id))  # type: ignore[typeddict-item]


class HubEntity(Entity):
    """Entity of the house-wide hub device."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, hub: ClimateMeshHub, key: str) -> None:
        self.hub = hub
        entry_id = hub.entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = hub_device_info(entry_id)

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
        # Build the whole DeviceInfo at once: since 2026.12 it is a dataclass
        # and setting keys afterwards is deprecated.
        link: dict[str, object] = (
            {"via_device_id": room.hub.device_id}
            if HAS_VIA_DEVICE_ID and room.hub.device_id
            else {"via_device": (DOMAIN, room.hub.entry.entry_id)}
        )
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, sub_id)},
            name=room.name,
            manufacturer=NAME,
            model="Room",
            entry_type=DeviceEntryType.SERVICE,
            **link,  # type: ignore[typeddict-item]
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.room.hub.async_add_listener(self._handle_update))

    def _handle_update(self) -> None:
        self.async_write_ha_state()
