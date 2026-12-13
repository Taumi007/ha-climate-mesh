"""Time windows, schedules and tariffs over time.

A room can follow a schedule entity (an HA ``schedule`` helper, an
``input_boolean`` or any binary on/off entity):

* on  -> comfort preset
* off -> the room's setback preset (eco, sleep or away)

Blocks of an HA schedule helper can carry extra data, which Home Assistant
exposes as attributes while the block is active:

* ``preset``: a preset to use instead of comfort (e.g. ``boost``)
* ``source``: the preferred heat source during the block
  (``heat_pump`` or ``radiator``)

A preset the user picks by hand stays until the schedule changes next.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime, time
from typing import Any

SOURCES = ("heat_pump", "radiator")


def in_window(now: time, start: time, end: time) -> bool:
    """True when ``now`` lies in [start, end), which may cross midnight."""
    if start == end:
        return False
    if start < end:
        return start <= now < end
    return now >= start or now < end


@dataclass(slots=True, frozen=True)
class ScheduleState:
    on: bool
    preset: str
    preferred_source: str | None = None

    @property
    def key(self) -> tuple[bool, str, str | None]:
        """Changes when the schedule changes; a new key re-applies the preset."""
        return (self.on, self.preset, self.preferred_source)


def schedule_state(
    on: bool,
    attributes: Mapping[str, Any],
    *,
    setback_preset: str,
    presets: Collection[str],
) -> ScheduleState:
    if not on:
        return ScheduleState(False, setback_preset)
    preset = str(attributes.get("preset", "comfort")).lower()
    if preset not in presets:
        preset = "comfort"
    source = attributes.get("source")
    source = str(source).lower() if source is not None else None
    return ScheduleState(True, preset, source if source in SOURCES else None)


# --- Time-of-use electricity price ---------------------------------------------


@dataclass(slots=True, frozen=True)
class LowTariff:
    price: float
    start: time
    end: time
    months: frozenset[int]  # 1..12; empty means every month

    def active(self, local: datetime) -> bool:
        if self.months and local.month not in self.months:
            return False
        return in_window(local.time(), self.start, self.end)


def electricity_price(base: float, low: LowTariff | None, local: datetime) -> float:
    """Grid electricity price at ``local`` time."""
    if low is not None and low.active(local):
        return low.price
    return base
