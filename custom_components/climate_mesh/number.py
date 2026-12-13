"""Adjustable limits per room."""

from __future__ import annotations

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ClimateMeshConfigEntry
from .const import CONF_PURIFIER
from .coordinator import RoomController
from .entity import RoomEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ClimateMeshConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    hub = entry.runtime_data
    for subentry_id, room in hub.rooms.items():
        if room.air.get(CONF_PURIFIER):
            async_add_entities([PurifierNightLevel(room)], config_subentry_id=subentry_id)


class PurifierNightLevel(RoomEntity, RestoreNumber):
    """Highest air purifier speed step during quiet hours."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 1
    _attr_native_max_value = 10
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER
    _attr_icon = "mdi:fan-chevron-down"

    def __init__(self, room: RoomController) -> None:
        super().__init__(room, "purifier_night_level")

    @property
    def native_value(self) -> float:
        return self.room.purifier_night_level

    async def async_set_native_value(self, value: float) -> None:
        self.room.purifier_night_level = int(value)
        self.async_write_ha_state()
        self.room.hub.async_evaluate()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last is not None and last.native_value is not None:
            self.room.purifier_night_level = int(last.native_value)
            self.room.hub.async_evaluate()
