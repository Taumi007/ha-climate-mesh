"""Choose the heat source for one room.

Phase 1 handles a single room with a split unit and a radiator. The choice
is a merit order on marginal cost with penalties:

* quiet hours: the split gets a penalty factor (noise at night)
* window open: no source at all
* the split is excluded when its COP falls below a configurable minimum
  (frosting, very cold weather); learned defrost statistics come later

The result carries a human-readable reason that the integration exposes
as an entity attribute, so every decision can be followed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from .hvac_mode import Demand


class Source(StrEnum):
    HEAT_PUMP = "heat_pump"
    RADIATOR = "radiator"
    NEIGHBOUR_SPLIT = "neighbour_split"  # a split in another room, via open doors
    NONE = "none"


@dataclass(slots=True, frozen=True)
class SourceOption:
    source: Source
    cost: float  # €/kWh of heat (or of cooling)
    available: bool = True
    note: str = ""


@dataclass(slots=True)
class DispatchResult:
    source: Source
    reason: str
    options: list[SourceOption] = field(default_factory=list)


@dataclass(slots=True, frozen=True)
class DispatchSettings:
    quiet_hours_active: bool = False
    quiet_penalty: float = 1.5  # multiplies the split's cost in quiet hours
    min_cop: float = 1.8
    # Below this outdoor temperature the split does not heat (changeover to
    # district heating). None: no limit.
    min_outdoor: float | None = None
    # Source a schedule prefers right now; used whenever it is available.
    preferred: Source | None = None


def dispatch(
    demand: Demand,
    *,
    window_open: bool,
    heat_pump_cost: float | None,
    heat_pump_cop: float | None,
    radiator_cost: float | None,
    radiator_available: bool,
    settings: DispatchSettings,
    outdoor: float | None = None,
    neighbour_cost: float | None = None,
    neighbour_note: str = "",
    sun_hold: str | None = None,
) -> DispatchResult:
    """Pick the cheapest available source for the demand.

    ``sun_hold`` (a reason) keeps the splits off while the sun is about to
    close the gap (``core/sun_control.py``).
    """
    if window_open:
        return DispatchResult(Source.NONE, "window open")
    if demand is Demand.IDLE:
        return DispatchResult(Source.NONE, "no demand")

    options: list[SourceOption] = []
    if heat_pump_cost is not None:
        cost = heat_pump_cost
        notes = []
        available = True
        if settings.quiet_hours_active:
            cost *= settings.quiet_penalty
            notes.append("quiet hours")
        if demand is Demand.HEAT and heat_pump_cop is not None and heat_pump_cop < settings.min_cop:
            available = False
            notes.append(f"COP {heat_pump_cop:.1f} below minimum")
        if (
            demand is Demand.HEAT
            and settings.min_outdoor is not None
            and outdoor is not None
            and outdoor < settings.min_outdoor
        ):
            available = False
            notes.append(f"outdoor below {settings.min_outdoor:g} °C changeover")
        if demand is Demand.HEAT and sun_hold:
            available = False
            notes.append("waiting for the sun")
        options.append(SourceOption(Source.HEAT_PUMP, cost, available, ", ".join(notes)))

    if neighbour_cost is not None:
        held = demand is Demand.HEAT and bool(sun_hold)
        note = "waiting for the sun" if held else neighbour_note
        options.append(SourceOption(Source.NEIGHBOUR_SPLIT, neighbour_cost, not held, note))

    if demand is Demand.HEAT and radiator_cost is not None:
        options.append(
            SourceOption(
                Source.RADIATOR,
                radiator_cost,
                radiator_available,
                "" if radiator_available else "district heating in summer mode",
            )
        )

    usable = [opt for opt in options if opt.available]
    if not usable:
        if demand is Demand.HEAT and sun_hold:
            return DispatchResult(Source.NONE, f"waiting for the sun: {sun_hold}", options)
        return DispatchResult(Source.NONE, "no source can serve the demand", options)

    preferred = next((o for o in usable if o.source is settings.preferred), None)
    if preferred is not None:
        best = preferred
        reason = f"{best.source.value} preferred by schedule ({best.cost * 100:.1f} ct/kWh)"
    else:
        best = min(usable, key=lambda opt: opt.cost)
        reason = f"{best.source.value} cheapest at {best.cost * 100:.1f} ct/kWh"
    if best.note:
        reason += f" ({best.note})"
    others = [o for o in options if o is not best]
    if others:
        reason += "; " + ", ".join(
            f"{o.source.value} {o.cost * 100:.1f} ct/kWh" + (f" ({o.note})" if o.note else "")
            for o in others
        )
    return DispatchResult(best.source, reason, options)
