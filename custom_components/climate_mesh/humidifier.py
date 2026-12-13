"""Master hygrostat per room (humidify and dehumidify)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.humidifier import (
    ATTR_HUMIDITY,
    HumidifierAction,
    HumidifierEntity,
)
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import ClimateMeshConfigEntry
from .coordinator import RoomController
from .entity import RoomEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ClimateMeshConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    hub = entry.runtime_data
    for subentry_id, room in hub.rooms.items():
        if room.sensors.get("humidity"):
            async_add_entities([MasterHygrostat(room)], config_subentry_id=subentry_id)


_ACTIONS = {
    "humidify": HumidifierAction.HUMIDIFYING,
    "dehumidify": HumidifierAction.DRYING,
    "idle": HumidifierAction.IDLE,
    "off": HumidifierAction.OFF,
}


class MasterHygrostat(RoomEntity, HumidifierEntity, RestoreEntity):
    """Target humidity of a room."""

    _attr_min_humidity = 30
    _attr_max_humidity = 70

    def __init__(self, room: RoomController) -> None:
        super().__init__(room, "hygrostat")

    @property
    def is_on(self) -> bool:
        return self.room.targets.humidity_on

    @property
    def target_humidity(self) -> float:
        return self.room.targets.target_humidity

    @property
    def current_humidity(self) -> float | None:
        return self.room.snapshot.humidity

    @property
    def action(self) -> HumidifierAction | None:
        return _ACTIONS.get(self.room.snapshot.humidity_action or "")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        snap = self.room.snapshot
        return {
            "shadow_mode": True,
            "max_humidity_for_walls": None
            if snap.max_humidity is None
            else round(snap.max_humidity),
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.room.targets.humidity_on = True
        self._changed()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.room.targets.humidity_on = False
        self._changed()

    async def async_set_humidity(self, humidity: int) -> None:
        self.room.targets.target_humidity = float(humidity)
        self._changed()

    def _changed(self) -> None:
        self.room.targets_changed()
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is None:
            return
        self.room.targets.humidity_on = last.state == STATE_ON
        if (humidity := last.attributes.get(ATTR_HUMIDITY)) is not None:
            self.room.targets.target_humidity = float(humidity)
        self.room.targets_changed()
