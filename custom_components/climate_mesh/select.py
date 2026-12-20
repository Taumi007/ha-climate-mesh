"""Control mode per room: shadow (only show the plan) or active."""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from . import ClimateMeshConfigEntry
from .const import CONTROL_MODES, CONTROL_SHADOW
from .coordinator import RoomController
from .entity import RoomEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ClimateMeshConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    hub = entry.runtime_data
    for subentry_id, room in hub.rooms.items():
        if room.controls:
            async_add_entities([ControlModeSelect(room)], config_subentry_id=subentry_id)


class ControlModeSelect(RoomEntity, SelectEntity, RestoreEntity):
    """Shadow or active control of the room's devices."""

    _attr_options = list(CONTROL_MODES)
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, room: RoomController) -> None:
        super().__init__(room, "control_mode")

    @property
    def current_option(self) -> str:
        return self.room.control_mode

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs: dict[str, Any] = {}
        for key, control in self.room.controls.items():
            desired, reason = self.room.plan.get(key, ({}, None))
            attrs[key] = {
                "entity_id": control.entity_id,
                "plan": {k: v for k, v in desired.items() if v is not None},
                "reason": reason,
                "status": control.status if self.room.control_mode != CONTROL_SHADOW else "shadow",
            }
        if self.room.has_fans:
            until = self.room.fan_timer_until
            attrs["fan_timer_until"] = (
                dt_util.utc_from_timestamp(until).isoformat()
                if until is not None and until > dt_util.utcnow().timestamp()
                else None
            )
        if "split" in self.room.controls:
            attrs["split_setpoint_trim"] = round(self.room.split_trim, 2)
        return attrs

    async def async_select_option(self, option: str) -> None:
        self.room.set_control_mode(option)
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is None:
            return
        if last.state in CONTROL_MODES:
            self.room.control_mode = last.state
        if (trim := last.attributes.get("split_setpoint_trim")) is not None:
            self.room.split_trim = float(trim)
        self.room.hub.async_evaluate()
