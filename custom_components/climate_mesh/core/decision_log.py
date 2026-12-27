"""The decision log: what ClimateMesh decided, why, and what it measured.

Every entry carries many fields so the panel can filter it by room, area,
device, mode and time, and draw it on the history curves:

``at`` (unix s), ``room`` (id, None for the house), ``room_name``, ``area``
(split, radiator, heater, heating_curve, split_assist, ...), ``device``
(entity id), ``action`` (short word: set, on, off, notify, override ...),
``old`` and ``new`` (the device settings before and after), ``reason`` (the
human-readable reason of the decision), ``mode`` (``active``: sent to the
device; ``shadow``: only planned; ``user``: someone changed the device by
hand), ``status`` (what became of the command) and ``values`` (the
measurements at the time: temperatures, setpoints, valve, powers ...).

A room's device plan is logged when what it wants changes, not on every
evaluation; the reason alone changing (a countdown, a power figure) is not
a new decision.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Mapping
from typing import Any

MAX_ENTRIES = 4000
MAX_AGE = 14 * 86400  # s
DEFAULT_LIMIT = 300

# Areas of the room's device plan by the plan key's prefix.
PLAN_AREAS = {
    "split": "split",
    "radiator": "radiator",
    "radiator_offset": "radiator",
    "heater": "heater",
    "fuel_heater": "heater",
    "humidifier": "air",
    "purifier": "air",
    "fan": "ventilation",
    "supply": "ventilation",
    "radon_fan": "ventilation",
    "awning": "shading",
    "blind": "shading",
    "cover": "shading",
    "floor": "floor_heating",
    "floor_duty": "floor_heating",
    "ceiling": "ceiling_heating",
    "ceiling_duty": "ceiling_heating",
}


def area_of(key: str) -> str:
    """The area of a plan key such as ``split`` or ``fan:fan.bath``."""
    head = key.split(":", 1)[0]
    return PLAN_AREAS.get(head, head)


def clean(value: Any) -> Any:
    """Settings without empty fields, floats rounded, for comparing and showing."""
    if isinstance(value, Mapping):
        return {k: clean(v) for k, v in sorted(value.items()) if v is not None}
    if isinstance(value, float):
        return round(value, 2)
    return value


def action_of(old: Any, new: Any) -> str:
    """One word for what changed: on, off, set."""
    state_new = new.get("state") if isinstance(new, Mapping) else None
    state_old = old.get("state") if isinstance(old, Mapping) else None
    if state_new == "off" and state_old != "off":
        return "off"
    if state_new not in (None, "off") and state_old in (None, "off") and old is not None:
        return "on"
    return "set"


class DecisionLog:
    """A ring of entries, newest last, plus what each plan key wanted last."""

    def __init__(self, entries: Iterable[dict] = (), last: Mapping[str, Any] | None = None):
        self.entries: deque[dict] = deque(entries, maxlen=MAX_ENTRIES)
        self.last: dict[str, Any] = dict(last or {})
        self._seq = max((e.get("id", 0) for e in self.entries), default=0)
        self.changed = False

    def add(self, now: float, **fields: Any) -> dict:
        self._seq += 1
        entry = {
            "id": self._seq,
            "at": round(now, 1),
            "room": None,
            "room_name": None,
            "area": None,
            "device": None,
            "action": "set",
            "old": None,
            "new": None,
            "reason": "",
            "mode": "active",
            "status": None,
            "values": {},
        }
        entry.update(
            {k: clean(v) if k in ("old", "new", "values") else v for k, v in fields.items()}
        )
        self.entries.append(entry)
        self._prune(now)
        self.changed = True
        return entry

    def track(
        self,
        key: str,
        wanted: Any,
        now: float,
        **fields: Any,
    ) -> dict | None:
        """Log a plan's setting when it differs from the one it wanted last.

        ``key`` names the room and device (``room_id|plan key``). The first
        sight of a key is only remembered: after a restart the old value is
        known from storage, so nothing is lost.
        """
        new = clean(wanted)
        old = self.last.get(key)
        self.last[key] = new
        if old == new:
            return None
        self.changed = True
        if old is None:
            return None
        return self.add(now, old=old, new=new, action=action_of(old, new), **fields)

    def forget(self, prefix: str) -> None:
        """Drop what a removed room's devices wanted last."""
        for key in [k for k in self.last if k.startswith(prefix)]:
            del self.last[key]
            self.changed = True

    def _prune(self, now: float) -> None:
        while self.entries and now - self.entries[0]["at"] > MAX_AGE:
            self.entries.popleft()

    def query(
        self,
        *,
        room: str | None = None,
        areas: Iterable[str] | None = None,
        modes: Iterable[str] | None = None,
        device: str | None = None,
        since: float | None = None,
        until: float | None = None,
        text: str | None = None,
        limit: int = DEFAULT_LIMIT,
    ) -> list[dict]:
        """Matching entries, newest first. ``room`` "house" means no room."""
        areas = set(areas) if areas else None
        modes = set(modes) if modes else None
        needle = text.lower().strip() if text else None
        out: list[dict] = []
        for e in reversed(self.entries):
            if since is not None and e["at"] < since:
                break
            if until is not None and e["at"] > until:
                continue
            if room == "house" and e["room"] is not None:
                continue
            if room not in (None, "house") and e["room"] != room:
                continue
            if areas is not None and e["area"] not in areas:
                continue
            if modes is not None and e["mode"] not in modes:
                continue
            if device is not None and e["device"] != device:
                continue
            if (
                needle
                and needle
                not in " ".join(
                    str(e.get(k) or "") for k in ("reason", "device", "room_name", "area", "status")
                ).lower()
            ):
                continue
            out.append(e)
            if len(out) >= limit:
                break
        return out

    def facets(self) -> dict[str, list]:
        """The areas, rooms and modes present, for the filter chips."""
        areas: set[str] = set()
        modes: set[str] = set()
        rooms: dict[str, str] = {}
        for e in self.entries:
            if e["area"]:
                areas.add(e["area"])
            modes.add(e["mode"])
            if e["room"]:
                rooms[e["room"]] = e["room_name"] or e["room"]
        return {
            "areas": sorted(areas),
            "modes": sorted(modes),
            "rooms": [{"id": k, "name": v} for k, v in sorted(rooms.items(), key=lambda x: x[1])],
        }

    def as_dict(self) -> dict:
        self.changed = False
        return {"entries": list(self.entries), "last": self.last}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> DecisionLog:
        data = data or {}
        return cls(data.get("entries") or (), data.get("last") or {})
