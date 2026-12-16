"""Learned room models (``core/rc_model.py``), kept in ``.storage``.

One learner per room. Saved every few minutes and when Home Assistant
stops; losing the last minutes only costs a few samples.
"""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .core import rc_model as rc

STORAGE_VERSION = 1
SAVE_DELAY = 600.0  # s


class LearningStore:
    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.learning"
        )
        self.rooms: dict[str, dict[str, Any]] = {}

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.rooms = dict(data.get("rooms") or {})

    async def async_flush(self) -> None:
        await self._store.async_save({"rooms": self.rooms})

    def _save(self, delay: float = SAVE_DELAY) -> None:
        self._store.async_delay_save(lambda: {"rooms": self.rooms}, delay)

    def learner(
        self, room_id: str, ua_prior: float | None, area: float | None, now: float
    ) -> dict[str, Any]:
        state = self.rooms.get(room_id)
        fresh = rc.new(ua_prior, area, now)
        # Nothing learned yet: follow the prior (the envelope may come later).
        if (
            state is None
            or len(state["theta"]) != rc.PARAMS  # an older model layout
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
