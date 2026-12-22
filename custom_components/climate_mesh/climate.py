"""Master thermostat per room.

The user sets the targets here; ClimateMesh decides which devices reach
them. The decision is shown as ``hvac_action`` and attributes; whether the
devices are actually driven is chosen with the room's control mode select.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ATTR_TARGET_TEMP_HIGH,
    ATTR_TARGET_TEMP_LOW,
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import ClimateMeshConfigEntry
from .const import CONTROL_ACTIVE
from .coordinator import RoomController
from .core.hvac_mode import Demand
from .entity import RoomEntity
from .presets import MANUAL

# Home Assistant 2026.12+ exposes temperatures as native_* properties.
NATIVE_TEMPERATURES = hasattr(ClimateEntity, "native_current_temperature")

MIN_TEMP = 5.0
MAX_TEMP = 30.0
MIN_BAND = 1.0  # cooling setpoint stays at least this far above heating


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ClimateMeshConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    hub = entry.runtime_data
    for subentry_id, room in hub.rooms.items():
        async_add_entities([MasterThermostat(room)], config_subentry_id=subentry_id)


class MasterThermostat(RoomEntity, ClimateEntity, RestoreEntity):
    """The one thermostat of a room."""

    _attr_name = None  # the device name is enough
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT, HVACMode.COOL, HVACMode.HEAT_COOL]
    _attr_min_temp = MIN_TEMP
    _attr_max_temp = MAX_TEMP
    _attr_target_temperature_step = 0.5

    def __init__(self, room: RoomController) -> None:
        super().__init__(room, "thermostat")

    # --- State --------------------------------------------------------------

    @property
    def supported_features(self) -> ClimateEntityFeature:
        features = (
            ClimateEntityFeature.PRESET_MODE
            | ClimateEntityFeature.TURN_OFF
            | ClimateEntityFeature.TURN_ON
        )
        if self.hvac_mode == HVACMode.HEAT_COOL:
            return features | ClimateEntityFeature.TARGET_TEMPERATURE_RANGE
        return features | ClimateEntityFeature.TARGET_TEMPERATURE

    @property
    def hvac_mode(self) -> HVACMode:
        return HVACMode(self.room.targets.mode)

    @property
    def preset_mode(self) -> str:
        return self.room.targets.preset

    @property
    def preset_modes(self) -> list[str]:
        return [*self.room.hub.presets.names, MANUAL]

    # Temperatures. Home Assistant 2026.12 renamed these to native_*; the
    # values are produced once and exposed under the names the running
    # release expects, so neither old nor new releases log a deprecation.
    def _current_temperature(self) -> float | None:
        return self.room.snapshot.temperature

    def _target_temperature(self) -> float | None:
        targets = self.room.targets
        if self.hvac_mode == HVACMode.HEAT:
            return targets.heat_setpoint
        if self.hvac_mode == HVACMode.COOL:
            return targets.cool_setpoint
        return None

    def _target_temperature_low(self) -> float | None:
        return self.room.targets.heat_setpoint

    def _target_temperature_high(self) -> float | None:
        return self.room.targets.cool_setpoint

    if NATIVE_TEMPERATURES:
        _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
        native_current_temperature = property(_current_temperature)
        native_target_temperature = property(_target_temperature)
        native_target_temperature_low = property(_target_temperature_low)
        native_target_temperature_high = property(_target_temperature_high)
    else:
        _attr_temperature_unit = UnitOfTemperature.CELSIUS
        current_temperature = property(_current_temperature)
        target_temperature = property(_target_temperature)
        target_temperature_low = property(_target_temperature_low)
        target_temperature_high = property(_target_temperature_high)

    @property
    def current_humidity(self) -> float | None:
        return self.room.snapshot.humidity

    @property
    def hvac_action(self) -> HVACAction | None:
        snap = self.room.snapshot
        if self.hvac_mode == HVACMode.OFF:
            return HVACAction.OFF
        if snap.decision is None:
            return None
        if snap.decision.demand is Demand.HEAT:
            return HVACAction.HEATING
        if snap.decision.demand is Demand.COOL:
            return HVACAction.COOLING
        return HVACAction.IDLE

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        snap = self.room.snapshot
        targets = self.room.targets
        return {
            "shadow_mode": self.room.control_mode != CONTROL_ACTIVE,
            "effective_heat_setpoint": snap.heat_setpoint or targets.effective_heat_setpoint,
            "effective_cool_setpoint": snap.cool_setpoint or targets.effective_cool_setpoint,
            # Stored for restore: Home Assistant only writes target_temp_low/high
            # in heat_cool mode.
            "heat_setpoint": targets.heat_setpoint,
            "cool_setpoint": targets.cool_setpoint,
            "preset_table": True,
            "pv_bonus_active": snap.pv_bonus_active,
            "schedule": None if snap.schedule_on is None else ("on" if snap.schedule_on else "off"),
            "preferred_source": snap.preferred_source,
            "plan": snap.plan,
            "next_switch": snap.next_switch.isoformat() if snap.next_switch else None,
            "next_preset": snap.next_preset,
            "preheat": snap.preheat,
            "sun_control": snap.sun_control,
            "away": snap.away,
            "neighbour_supply": snap.neighbour_supply,
            "heater_control": snap.heater_control,
            "bivalence": snap.bivalence,
            "free_cooling": snap.free_cooling,
            "shading": snap.shading,
            "decision": snap.decision.reason if snap.decision else None,
            "source": snap.dispatch.source.value if snap.dispatch else None,
            "source_reason": snap.dispatch.reason if snap.dispatch else None,
        }

    # --- Commands -----------------------------------------------------------

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        self.room.targets.mode = HVACMode(hvac_mode).value
        self._changed()

    async def async_turn_on(self) -> None:
        await self.async_set_hvac_mode(HVACMode.HEAT_COOL)

    async def async_turn_off(self) -> None:
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        self.room.select_preset(preset_mode)
        self._changed()

    async def async_set_temperature(self, **kwargs: Any) -> None:
        targets = self.room.targets
        if (mode := kwargs.get("hvac_mode")) is not None:
            targets.mode = HVACMode(mode).value
        if (temp := kwargs.get(ATTR_TEMPERATURE)) is not None:
            if self.hvac_mode == HVACMode.COOL:
                targets.cool_setpoint = float(temp)
            else:
                targets.heat_setpoint = float(temp)
        if (low := kwargs.get(ATTR_TARGET_TEMP_LOW)) is not None:
            targets.heat_setpoint = float(low)
        if (high := kwargs.get(ATTR_TARGET_TEMP_HIGH)) is not None:
            targets.cool_setpoint = float(high)
        # Keep a dead band between heating and cooling.
        if targets.cool_setpoint < targets.heat_setpoint + MIN_BAND:
            if high is not None or self.hvac_mode == HVACMode.COOL:
                targets.heat_setpoint = targets.cool_setpoint - MIN_BAND
            else:
                targets.cool_setpoint = targets.heat_setpoint + MIN_BAND
        # A setpoint set by hand leaves the preset, unless it is the preset's own.
        if targets.preset != MANUAL:
            preset = self.room.hub.presets.get(self.room.room_id, targets.preset)
            if (targets.heat_setpoint, targets.cool_setpoint) != preset:
                targets.preset = MANUAL
        self._changed()

    def _changed(self) -> None:
        self.room.targets_changed()
        self.async_write_ha_state()

    # --- Restore ------------------------------------------------------------

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is None:
            self.room.select_preset(self.room.targets.preset)
            return
        targets = self.room.targets
        if last.state in (m.value for m in HVACMode):
            targets.mode = last.state
        attrs = last.attributes
        heat = attrs.get("heat_setpoint", attrs.get(ATTR_TARGET_TEMP_LOW))
        cool = attrs.get("cool_setpoint", attrs.get(ATTR_TARGET_TEMP_HIGH))
        # Older versions in heat or cool mode only left "temperature".
        single = attrs.get(ATTR_TEMPERATURE)
        if heat is None and last.state == HVACMode.HEAT and single is not None:
            heat = single
        if cool is None and last.state == HVACMode.COOL and single is not None:
            cool = single
        if heat is not None:
            targets.heat_setpoint = float(heat)
        if cool is not None:
            targets.cool_setpoint = float(cool)
        presets = self.room.hub.presets
        preset = attrs.get("preset_mode")
        if not presets.has_comfort(self.room.room_id) and "preset_table" not in attrs:
            # Before presets had their own values the setpoints were comfort's.
            presets.seed_comfort(self.room.room_id, targets.heat_setpoint, targets.cool_setpoint)
        if preset == MANUAL:
            targets.preset = MANUAL
        else:
            self.room.select_preset(preset if preset in presets.names else "comfort")
        self.room.targets_changed()
