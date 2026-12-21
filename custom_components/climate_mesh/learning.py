"""Learned room models (``core/rc_model.py``), split efficiencies
(``core/cop_model.py``) and defrosts (``core/defrost.py``), kept in ``.storage``.

One learner of each per room. Saved every few minutes and when Home Assistant
stops; losing the last minutes only costs a few samples.
"""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .core import cop_model
from .core import coupling as cpl
from .core import defrost as df
from .core import rc_model as rc
from .core import thermostat_offset as tof

STORAGE_VERSION = 1
SAVE_DELAY = 600.0  # s


class LearningStore:
    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.learning"
        )
        self.rooms: dict[str, dict[str, Any]] = {}
        # The split's efficiency belongs to the device, not the room model:
        # starting the room model again keeps it.
        self.cop: dict[str, dict[str, Any]] = {}
        # Defrosts of each split (core/defrost.py), also kept with the device.
        self.defrost: dict[str, dict[str, Any]] = {}
        # Offset of each radiator thermostat against the room sensor.
        self.thermostat: dict[str, dict[str, Any]] = {}
        # The thermostat's own offset setting and the last transfer into it.
        self.offset_transfer: dict[str, dict[str, Any]] = {}
        # House-wide slow values, e.g. the day-smoothed outdoor temperature
        # [value, at], so a restart does not start it over at the night's low.
        self.house: dict[str, Any] = {}
        # Air exchange learned per connection (core/coupling.py), by its id.
        self.coupling: dict[str, dict[str, Any]] = {}

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.rooms = dict(data.get("rooms") or {})
        self.cop = dict(data.get("cop") or {})
        self.defrost = dict(data.get("defrost") or {})
        self.thermostat = dict(data.get("thermostat") or {})
        self.offset_transfer = dict(data.get("offset_transfer") or {})
        self.house = dict(data.get("house") or {})
        self.coupling = dict(data.get("coupling") or {})

    def _data(self) -> dict[str, Any]:
        return {
            "rooms": self.rooms,
            "cop": self.cop,
            "defrost": self.defrost,
            "thermostat": self.thermostat,
            "offset_transfer": self.offset_transfer,
            "house": self.house,
            "coupling": self.coupling,
        }

    async def async_flush(self) -> None:
        await self._store.async_save(self._data())

    def _save(self, delay: float = SAVE_DELAY) -> None:
        self._store.async_delay_save(self._data, delay)

    def add_cop_sample(self, room_id: str, sample: dict[str, Any], now: float) -> None:
        state = self.cop.setdefault(room_id, cop_model.new(now))
        cop_model.add(state, sample)

    def defrost_stats(self, room_id: str) -> dict[str, Any]:
        return self.defrost.setdefault(room_id, df.new_stats())

    def reset_defrost(self, room_id: str) -> None:
        if self.defrost.pop(room_id, None) is not None:
            self._save(1.0)

    def thermostat_state(self, room_id: str, now: float) -> dict[str, Any]:
        return self.thermostat.setdefault(room_id, tof.new(now))

    def reset_thermostat(self, room_id: str) -> None:
        if self.thermostat.pop(room_id, None) is not None:
            self._save(1.0)

    def forget_offset_transfer(self, room_id: str) -> None:
        if self.offset_transfer.pop(room_id, None) is not None:
            self._save(1.0)

    def add_coupling_sample(self, connection_id: str, h: float, now: float) -> None:
        cpl.add(self.coupling.setdefault(connection_id, cpl.new()), h, now)

    def reset_coupling(self, connection_id: str) -> None:
        if self.coupling.pop(connection_id, None) is not None:
            self._save(1.0)

    def reset_cop(self, room_id: str) -> None:
        """Start the split's efficiency over (a new or serviced unit)."""
        if self.cop.pop(room_id, None) is not None:
            self._save(1.0)

    def learner(
        self,
        room_id: str,
        ua_prior: float | None,
        area: float | None,
        now: float,
        capacity: float | None = None,
    ) -> dict[str, Any]:
        state = self.rooms.get(room_id)
        fresh = rc.new(ua_prior, area, now, capacity)
        # Nothing learned yet: follow the prior (the envelope may come later).
        if (
            state is None
            or not rc.upgrade(state)  # an older model layout that cannot be kept
            or (state["n"] == 0 and state["prior"] != fresh["prior"])
        ):
            state = self.rooms[room_id] = fresh
            self._save(1.0)
        return state

    def stepped(self) -> None:
        self._save()

    def reset(self, room_id: str) -> None:
        """Start over (the room was changed: insulation, new windows ...)."""
        if self.rooms.pop(room_id, None) is not None:
            self._save(1.0)

    def forget_room(self, room_id: str) -> None:
        self.reset(room_id)
        self.reset_cop(room_id)
        self.reset_defrost(room_id)
        self.reset_thermostat(room_id)
        self.forget_offset_transfer(room_id)
