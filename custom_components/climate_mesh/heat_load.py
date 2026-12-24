"""Heat-load data: the house's constructions and every room's envelope.

Stored in ``.storage`` like presets and schedules, so the panel's editor
saves without reloading ClimateMesh. The calculation itself lives in
``core/heat_load.py``.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .core.heat_load import HeatLoadError, parse_house, parse_room
from .core.solar import seasonal_house

STORAGE_VERSION = 1
SAVE_DELAY = 2.0


class HeatLoadStore:
    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.heat_load"
        )
        self.house: dict[str, Any] = parse_house(None)
        self.rooms: dict[str, dict[str, Any]] = {}
        # Removable window insulation (mineral wool behind the shutters) in
        # place: winter. The switch "window insulation" turns it off for the summer.
        self.insulated: bool = True
        self._listeners: list[Callable[[], None]] = []

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.insulated = bool(data.get("insulated", True))
        try:
            self.house = parse_house(data.get("house"))
        except HeatLoadError:
            self.house = parse_house(None)
        self.rooms = {}
        for room_id, room in (data.get("rooms") or {}).items():
            try:
                self.rooms[str(room_id)] = parse_room(room, self.house)
            except HeatLoadError:
                continue  # a construction it used is gone; drop rather than fail

    def _save(self) -> None:
        self._store.async_delay_save(
            lambda: {"house": self.house, "rooms": self.rooms, "insulated": self.insulated},
            SAVE_DELAY,
        )
        for listener in list(self._listeners):
            listener()

    @property
    def active_house(self) -> dict[str, Any]:
        """The house as it is now: window insulation out in the summer."""
        return seasonal_house(self.house, self.insulated)  # type: ignore[return-value]

    def set_insulated(self, insulated: bool) -> None:
        if insulated != self.insulated:
            self.insulated = insulated
            self._save()

    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def set_house(self, data: dict[str, Any]) -> None:
        house = parse_house(data)
        # Rooms must still validate against the new constructions.
        rooms = {room_id: parse_room(room, house) for room_id, room in self.rooms.items()}
        self.house, self.rooms = house, rooms
        self._save()

    def set_room(self, room_id: str, data: dict[str, Any] | None) -> None:
        if data is None:
            self.rooms.pop(room_id, None)
        else:
            self.rooms[room_id] = parse_room(data, self.house)
        self._save()

    def set_layouts(
        self,
        rooms: dict[str, dict[str, Any]],
        floors: list[Any] | None = None,
        north: float | None = None,
    ) -> None:
        """Plan edits in one go: rooms' layouts, their openings' positions
        (``at``, ``ref``, ``fixed``, ``width``, ``height``), openings added
        (``add``) or removed (``remove``), areas, the floors (spaces) and the
        plan's north. A room without heat-load data yet starts from its plan
        area. Nothing is saved unless every room still validates."""
        house = self.house
        if floors is not None or north is not None:
            changed = dict(self.house)
            if floors is not None:
                changed["floors"] = floors
            if north is not None:
                changed["north"] = north
            house = parse_house(changed)
        new_rooms = dict(self.rooms)
        for room_id, patch in rooms.items():
            base = self.rooms.get(room_id)
            if base is None:
                rects = (patch.get("layout") or {}).get("rects") or []
                area = patch.get("area") or sum(
                    float(q[2]) * float(q[3]) for q in rects if len(q) == 4
                )
                if not area:
                    raise HeatLoadError("unknown_room", room_id)
                base = {"area": round(area, 2), "height": 2.5, "elements": []}
            room = copy.deepcopy(base)
            if "layout" in patch:
                if patch["layout"] is None:
                    room.pop("layout", None)
                else:
                    room["layout"] = patch["layout"]
            for el_id, pin in (patch.get("elements") or {}).items():
                el = next((e for e in room["elements"] if e["id"] == el_id), None)
                if el is None or not isinstance(pin, dict):
                    raise HeatLoadError("invalid", f"element {el_id}")
                for key in ("at", "ref", "fixed", "width", "height"):
                    if key in pin:
                        if pin[key] in (None, False, ""):
                            el.pop(key, None)
                        else:
                            el[key] = pin[key]
            if remove := set(patch.get("remove") or []):
                # An opening goes; so does anything set in it.
                room["elements"] = [
                    e
                    for e in room["elements"]
                    if e["id"] not in remove and e.get("within") not in remove
                ]
            for el in patch.get("add") or []:
                if not isinstance(el, dict):
                    raise HeatLoadError("invalid", "added element")
                room["elements"].append(el)
            if patch.get("area") is not None:
                room["area"] = patch["area"]
            new_rooms[room_id] = parse_room(room, house)
        self.house, self.rooms = house, new_rooms
        self._save()

    def forget_room(self, room_id: str) -> None:
        if self.rooms.pop(room_id, None) is not None:
            self._save()
