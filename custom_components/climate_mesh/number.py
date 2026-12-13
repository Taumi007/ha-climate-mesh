"""Adjustable limits and hand-set values per room."""

from __future__ import annotations

from typing import Any

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ClimateMeshConfigEntry
from .const import CONF_PURIFIER
from .coordinator import RoomController
from .core.radiator import head_setpoint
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
        if room.has_manual_valve:
            async_add_entities([ManualValve(room)], config_subentry_id=subentry_id)
        if room.has_thermostat_head:
            async_add_entities([ThermostatHead(room)], config_subentry_id=subentry_id)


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


class ManualValve(RoomEntity, RestoreNumber):
    """Opening of a hand-operated radiator valve, for the heat estimate."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 5
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER
    _attr_icon = "mdi:valve"

    def __init__(self, room: RoomController) -> None:
        super().__init__(room, "radiator_valve")

    @property
    def native_value(self) -> float | None:
        return self.room.manual_valve

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return _advice(self.room)

    async def async_set_native_value(self, value: float) -> None:
        self.room.manual_valve = float(value)
        self.async_write_ha_state()
        self.room.hub.async_evaluate()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last is not None and last.native_value is not None:
            self.room.manual_valve = float(last.native_value)
            self.room.hub.async_evaluate()


class ThermostatHead(RoomEntity, RestoreNumber):
    """Level of a manual thermostatic head (0 = frost "*", 1-5), for the heat estimate."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 0
    _attr_native_max_value = 5
    _attr_native_step = 0.5
    _attr_mode = NumberMode.SLIDER
    _attr_icon = "mdi:thermostat"

    def __init__(self, room: RoomController) -> None:
        super().__init__(room, "thermostat_head")

    @property
    def native_value(self) -> float | None:
        return self.room.head_level

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        level = self.room.head_level
        return {
            "setpoint": None if level is None else round(head_setpoint(level), 1),
            **_advice(self.room),
        }

    async def async_set_native_value(self, value: float) -> None:
        self.room.head_level = float(value)
        self.async_write_ha_state()
        self.room.hub.async_evaluate()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last is not None and last.native_value is not None:
            self.room.head_level = float(last.native_value)
            self.room.hub.async_evaluate()


def _advice(room: RoomController) -> dict[str, Any]:
    advice = room.snapshot.radiator_advice
    if advice is None:
        return {"recommended": None}
    return {
        "recommended": advice.value,
        "recommended_for": advice.target,
        "recommendation": advice.key,
        "reason": advice.reason,
    }
