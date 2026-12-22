"""House-wide switches."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ClimateMeshConfigEntry
from .coordinator import ClimateMeshHub
from .core.solar import removable
from .entity import HubEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ClimateMeshConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    hub = entry.runtime_data
    if any(removable(c) for c in hub.heat_load.house["constructions"]):
        async_add_entities([WindowInsulation(hub)])


class WindowInsulation(HubEntity, SwitchEntity):
    """Insulation behind the window shutters in place (winter) or out (summer).

    In: the windows' U value includes it and no sun comes through them.
    Out: the bare window, and the sun counts. Stored with the heat-load data.
    """

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:window-shutter-cog"

    def __init__(self, hub: ClimateMeshHub) -> None:
        super().__init__(hub, "window_insulation")

    @property
    def is_on(self) -> bool:
        return self.hub.heat_load.insulated

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        windows = [c["name"] for c in self.hub.heat_load.house["constructions"] if removable(c)]
        return {"constructions": windows}

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._set(False)

    def _set(self, insulated: bool) -> None:
        self.hub.heat_load.set_insulated(insulated)
        self.hub.async_evaluate()
        self.async_write_ha_state()
