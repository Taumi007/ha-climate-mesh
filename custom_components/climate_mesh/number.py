"""Adjustable limits and hand-set values per room, base setpoints of the hub."""

from __future__ import annotations

from typing import Any

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ClimateMeshConfigEntry
from .const import (
    CONF_DH_BASE_CONTROL,
    CONF_DH_COMFORT_ENTITY,
    CONF_DH_SETBACK_ENTITY,
    CONF_PURIFIER,
)
from .coordinator import Circuit, ClimateMeshHub, RoomController
from .core import circuits as cm
from .core.radiator import head_setpoint
from .entity import HubEntity, RoomEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ClimateMeshConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    hub = entry.runtime_data
    for c in hub.circuits:
        dh = c.conf
        if dh.get(CONF_DH_BASE_CONTROL) and dh.get(CONF_DH_COMFORT_ENTITY):
            bases = [BaseSetpoint(hub, "comfort", c)]
            if dh.get(CONF_DH_SETBACK_ENTITY):
                bases.append(BaseSetpoint(hub, "setback", c))
            async_add_entities(bases)
    for subentry_id, room in hub.rooms.items():
        if room.air.get(CONF_PURIFIER):
            async_add_entities([PurifierNightLevel(room)], config_subentry_id=subentry_id)
        if room.has_manual_valve:
            async_add_entities([ManualValve(room)], config_subentry_id=subentry_id)
        if room.has_thermostat_head:
            async_add_entities([ThermostatHead(room)], config_subentry_id=subentry_id)


class BaseSetpoint(HubEntity, RestoreNumber):
    """Base comfort or setback setpoint ClimateMesh writes to the controller."""

    _attr_native_min_value = 10
    _attr_native_max_value = 28
    _attr_native_step = 0.5
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_mode = NumberMode.BOX

    def __init__(self, hub: ClimateMeshHub, kind: str, circuit: Circuit) -> None:
        super().__init__(hub, f"base_{kind}{cm.suffix(circuit.id)}")
        self.kind = kind
        self.circuit = circuit
        if not circuit.is_main:
            self._attr_translation_key = f"base_{kind}_circuit"
            self._attr_translation_placeholders = {"circuit": circuit.name}
        self._attr_icon = "mdi:home-thermometer" if kind == "comfort" else "mdi:weather-night"

    @property
    def native_value(self) -> float | None:
        return self.circuit.base[self.kind]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        base = (self.circuit.heat_curve or {}).get("base") or {}
        if self.kind == "setback":
            return {"written": base.get("setback_written")}
        return {
            "written": base.get("written"),
            "shift": base.get("shift"),
            "split": base.get("split"),
        }

    async def async_set_native_value(self, value: float) -> None:
        self.hub.set_base(self.kind, value, self.circuit.id)
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last is not None and last.native_value is not None:
            self.hub.set_base(self.kind, last.native_value, self.circuit.id)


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
