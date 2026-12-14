"""Weekly plans edited in the panel, stored in ``.storage``.

Each plan switches a group of rooms to a preset at its switch points. The
store remembers which switch it applied last per plan, so a preset chosen by
hand holds until the next switch point, and a switch missed while Home
Assistant was down is caught up after the start.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .core.week import Switch, format_minute, last_switch, next_switch, parse_minute, points_from

STORAGE_VERSION = 1
SAVE_DELAY = 5.0
MAX_PLANS = 32
MAX_POINTS = 48
MAX_NAME = 32


class ScheduleError(ValueError):
    """A plan the store refuses; the message says why."""


class ScheduleStore:
    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.schedules"
        )
        self.plans: list[dict[str, Any]] = []
        self.applied: dict[str, str] = {}  # plan id -> key of the last switch applied
        self._listeners: list[Callable[[], None]] = []

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.plans = [p for p in data.get("plans", []) if isinstance(p, dict) and p.get("id")]
        self.applied = {str(k): str(v) for k, v in data.get("applied", {}).items()}

    def _save(self, notify: bool = True) -> None:
        self._store.async_delay_save(
            lambda: {"plans": self.plans, "applied": self.applied}, SAVE_DELAY
        )
        if notify:
            for listener in list(self._listeners):
                listener()

    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    # --- Reading -------------------------------------------------------------

    def plan_of(self, room_id: str) -> dict[str, Any] | None:
        """The enabled plan a room belongs to, if any."""
        for plan in self.plans:
            if plan.get("enabled", True) and room_id in plan.get("rooms", []):
                return plan
        return None

    def current(self, plan: dict[str, Any], now: datetime) -> Switch | None:
        return last_switch(points_from(plan.get("points", [])), now)

    def upcoming(self, plan: dict[str, Any], now: datetime) -> Switch | None:
        return next_switch(points_from(plan.get("points", [])), now)

    def due(self, now: datetime) -> list[tuple[dict[str, Any], Switch]]:
        """Plans whose latest switch has not been applied yet; marks them applied."""
        result = []
        for plan in self.plans:
            if not plan.get("enabled", True):
                continue
            switch = self.current(plan, now)
            if switch is None or self.applied.get(plan["id"]) == switch.key:
                continue
            self.applied[plan["id"]] = switch.key
            result.append((plan, switch))
        if result:
            self._save(notify=False)
        return result

    # --- Changing ------------------------------------------------------------

    def save(self, raw: dict[str, Any], rooms: dict[str, str], presets: list[str]) -> dict:
        """Create or replace a plan; ``rooms`` maps room id -> name."""
        name = str(raw.get("name") or "").strip()
        if not name or len(name) > MAX_NAME:
            raise ScheduleError(f"the name needs 1–{MAX_NAME} characters")
        plan_id = str(raw.get("id") or uuid.uuid4().hex)
        enabled = bool(raw.get("enabled", True))
        room_ids = [r for r in dict.fromkeys(raw.get("rooms", [])) if r in rooms]
        if enabled:
            for other in self.plans:
                if other["id"] == plan_id or not other.get("enabled", True):
                    continue
                taken = [rooms[r] for r in room_ids if r in other.get("rooms", [])]
                if taken:
                    raise ScheduleError(f"{', '.join(taken)} already in plan {other['name']}")
        points = []
        for point in raw.get("points", []):
            try:
                minute = parse_minute(point["time"])
            except (KeyError, ValueError) as err:
                raise ScheduleError(f"invalid time {point.get('time')}") from err
            days = sorted({int(d) for d in point.get("days", []) if 0 <= int(d) < 7})
            preset = str(point.get("preset") or "")
            if preset not in presets:
                raise ScheduleError(f"unknown preset {preset}")
            if days:
                points.append({"time": format_minute(minute), "days": days, "preset": preset})
        if len(points) > MAX_POINTS:
            raise ScheduleError(f"at most {MAX_POINTS} switch points")
        points.sort(key=lambda p: (p["time"], p["days"]))
        plan = {
            "id": plan_id,
            "name": name,
            "enabled": enabled,
            "rooms": room_ids,
            "points": points,
        }
        existing = [i for i, p in enumerate(self.plans) if p["id"] == plan_id]
        if existing:
            self.plans[existing[0]] = plan
        elif len(self.plans) >= MAX_PLANS:
            raise ScheduleError(f"at most {MAX_PLANS} plans")
        else:
            self.plans.append(plan)
        # A saved plan takes effect at once: its current switch applies again.
        self.applied.pop(plan_id, None)
        self._save()
        return plan

    def forget_room(self, room_id: str) -> None:
        changed = False
        for plan in self.plans:
            if room_id in plan.get("rooms", []):
                plan["rooms"] = [r for r in plan["rooms"] if r != room_id]
                changed = True
        if changed:
            self._save(notify=False)

    def remove(self, plan_id: str) -> None:
        before = len(self.plans)
        self.plans = [p for p in self.plans if p["id"] != plan_id]
        if len(self.plans) == before:
            raise ScheduleError("unknown plan")
        self.applied.pop(plan_id, None)
        self._save()
