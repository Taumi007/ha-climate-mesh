"""Building plans as images under the plan editor's drawing, one per floor.

Kept apart from the heat-load data (a scanned plan is far larger than the
rest) in its own ``.storage`` file, read only when the editor asks. The
image's place and scale live with the floor (``underlay`` in
core/heat_load.py). Nothing leaves Home Assistant.
"""

from __future__ import annotations

import re

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

STORAGE_VERSION = 1
MAX_BYTES = 3_000_000  # a data URL; the panel shrinks the image to fit
DATA_URL = re.compile(r"^data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+$")


class PlanImageError(ValueError):
    """Not an image the editor sends, or too large."""


class PlanImages:
    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, str]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.plan_images"
        )
        self._images: dict[str, str] | None = None

    async def _load(self) -> dict[str, str]:
        if self._images is None:
            data = await self._store.async_load() or {}
            self._images = {str(k): v for k, v in data.items() if isinstance(v, str)}
        return self._images

    async def get(self, floor: str) -> str | None:
        return (await self._load()).get(floor)

    async def set(self, floor: str, image: str | None) -> None:
        images = await self._load()
        if image is None:
            images.pop(floor, None)
        else:
            if len(image) > MAX_BYTES or not DATA_URL.match(image):
                raise PlanImageError("bad_image")
            images[floor] = image
        await self._store.async_save(images)
