"""The decision log in ``.storage`` (logic in ``core/decision_log.py``)."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .core.decision_log import DecisionLog

STORAGE_VERSION = 1
SAVE_DELAY = 120.0  # s; a restart loses at most two minutes of entries


class DecisionLogStore:
    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.log")
        self.log = DecisionLog()

    async def async_load(self) -> None:
        self.log = DecisionLog.from_dict(await self._store.async_load())

    async def async_flush(self) -> None:
        await self._store.async_save(self.log.as_dict())

    def save(self) -> None:
        if self.log.changed:
            self._store.async_delay_save(self.log.as_dict, SAVE_DELAY)
