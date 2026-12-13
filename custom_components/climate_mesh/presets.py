"""Presets: per room a heating and cooling setpoint for every preset.

The built-in presets (comfort, eco, sleep, away, boost) always exist; the
user can add their own. Values the user has not set follow the room's
comfort setpoints with the classic offsets. Stored in ``.storage`` so the
panel can edit them without reloading the integration.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

STORAGE_VERSION = 1
SAVE_DELAY = 5.0

COMFORT = "comfort"
MANUAL = "manual"  # set by hand on the thermostat: no preset
BUILTIN: tuple[str, ...] = ("comfort", "eco", "sleep", "away", "boost")
# Offsets from comfort for presets without a value of their own.
DEFAULT_OFFSETS: dict[str, tuple[float, float]] = {
    "comfort": (0.0, 0.0),
    "eco": (-2.0, 2.0),
    "sleep": (-1.0, 1.0),
    "away": (-4.0, 4.0),
    "boost": (1.0, -1.0),
}
DEFAULT_COMFORT: tuple[float, float] = (21.0, 25.0)
MAX_PRESETS = 16
MAX_NAME = 24
MIN_TEMP = 5.0
MAX_TEMP = 30.0
MIN_BAND = 1.0  # cooling stays at least this far above heating


class PresetError(ValueError):
    """A preset change the store refuses; the message says why."""


class PresetStore:
    """The preset list and the per-room values."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.presets"
        )
        self.custom: list[str] = []
        self.values: dict[str, dict[str, list[float]]] = {}
        self._listeners: list[Callable[[], None]] = []

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.custom = [str(p) for p in data.get("custom", []) if p not in BUILTIN]
        self.values = {
            str(room): {str(p): [float(v[0]), float(v[1])] for p, v in presets.items()}
            for room, presets in data.get("values", {}).items()
        }

    def _save(self) -> None:
        self._store.async_delay_save(
            lambda: {"custom": self.custom, "values": self.values}, SAVE_DELAY
        )
        for listener in list(self._listeners):
            listener()

    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    # --- Reading -------------------------------------------------------------

    @property
    def names(self) -> list[str]:
        return [*BUILTIN, *self.custom]

    def has_comfort(self, room: str) -> bool:
        return COMFORT in self.values.get(room, {})

    def get(self, room: str, preset: str) -> tuple[float, float]:
        """Heating and cooling setpoint of ``preset`` in ``room``."""
        own = self.values.get(room, {})
        if preset in own:
            heat, cool = own[preset]
            return heat, cool
        comfort = tuple(own.get(COMFORT, DEFAULT_COMFORT))
        d_heat, d_cool = DEFAULT_OFFSETS.get(preset, (0.0, 0.0))
        heat = min(max(comfort[0] + d_heat, MIN_TEMP), MAX_TEMP - MIN_BAND)
        cool = min(max(comfort[1] + d_cool, heat + MIN_BAND), MAX_TEMP)
        return heat, cool

    def table(self, room: str) -> dict[str, dict[str, Any]]:
        own = self.values.get(room, {})
        return {
            p: {"heat": self.get(room, p)[0], "cool": self.get(room, p)[1], "own": p in own}
            for p in self.names
        }

    # --- Changing ------------------------------------------------------------

    def set(
        self, room: str, preset: str, heat: float | None = None, cool: float | None = None
    ) -> tuple[float, float]:
        if preset not in self.names:
            raise PresetError(f"unknown preset {preset}")
        old_heat, old_cool = self.get(room, preset)
        heat = old_heat if heat is None else float(heat)
        cool = old_cool if cool is None else float(cool)
        heat = min(max(heat, MIN_TEMP), MAX_TEMP)
        cool = min(max(cool, MIN_TEMP), MAX_TEMP)
        if cool < heat + MIN_BAND:
            cool = heat + MIN_BAND
        self.values.setdefault(room, {})[preset] = [heat, cool]
        self._save()
        return heat, cool

    def seed_comfort(self, room: str, heat: float, cool: float) -> None:
        """Comfort from the thermostat of a version without presets in the store."""
        if not self.has_comfort(room):
            self.values.setdefault(room, {})[COMFORT] = [float(heat), float(cool)]
            self._save()

    def add(self, name: str) -> str:
        name = " ".join(str(name).split())
        if not name:
            raise PresetError("the name is empty")
        if len(name) > MAX_NAME:
            raise PresetError(f"the name is longer than {MAX_NAME} characters")
        if name.lower() in (p.lower() for p in (*self.names, MANUAL)):
            raise PresetError(f"{name} exists already")
        if len(self.names) >= MAX_PRESETS:
            raise PresetError(f"at most {MAX_PRESETS} presets")
        self.custom.append(name)
        self._save()
        return name

    def remove(self, name: str) -> None:
        if name in BUILTIN:
            raise PresetError(f"{name} is built in")
        if name not in self.custom:
            raise PresetError(f"unknown preset {name}")
        self.custom.remove(name)
        for presets in self.values.values():
            presets.pop(name, None)
        self._save()

    def forget_room(self, room: str) -> None:
        if self.values.pop(room, None) is not None:
            self._save()
