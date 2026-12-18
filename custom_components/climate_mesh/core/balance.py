"""Heat balance of the house: what the sources give against what it loses.

Sources:

* district heating: the heat meter when there is one (it includes the losses
  of the pipes), else the sum of the radiators' modelled output;
* splits: heat given to the rooms and the electricity they draw for it
  (heat while cooling is listed apart, it is taken out of the house);
* electric heaters: their power is their heat.

The loss is the sum of the rooms' heat loss to outside at the current
outdoor temperature: from the learned room model where there is one, else
from the envelope (heat moving between rooms stays in the house). Supply
minus loss is the balance: above zero the house stores heat (warms up) or
loses more than estimated; below zero it cools down or gains heat that is
not measured (sun, people, cooking).

Pure Python on plain values.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(slots=True)
class RoomHeat:
    room_id: str
    radiator: float | None = None  # W, modelled
    heat_pump: float | None = None  # W thermal, negative while cooling
    heat_pump_electric: float | None = None  # W
    heater: float | None = None  # W
    loss: float | None = None  # W to outside now
    loss_source: str | None = None  # "learned" or "calculated"


def _sum(values: Iterable[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return sum(vals) if vals else None


def _r(value: float | None) -> float | None:
    return None if value is None else round(value)


def balance(rooms: list[RoomHeat], *, meter: float | None) -> dict:
    """Sources, loss and balance in W; per room what it gets and loses."""
    radiators = _sum(r.radiator for r in rooms)
    heat = _sum(max(r.heat_pump, 0.0) for r in rooms if r.heat_pump is not None)
    cooling = _sum(min(r.heat_pump, 0.0) for r in rooms if r.heat_pump is not None)
    electric = _sum(r.heat_pump_electric for r in rooms)
    heaters = _sum(r.heater for r in rooms)
    district = meter if meter is not None else radiators
    supply = _sum([district, heat, heaters])
    loss = _sum(r.loss for r in rooms)
    missing = [r.room_id for r in rooms if r.loss is None]
    learned = [r.room_id for r in rooms if r.loss is not None and r.loss_source == "learned"]
    net = None if supply is None or loss is None else supply + (cooling or 0.0) - loss

    if net is None:
        reason = "No heat loss calculated yet" if loss is None else "No heat source measured"
    else:
        share = abs(net) / loss * 100 if loss else 0.0
        if share < 10:
            reason = "Supply matches the estimated loss"
        elif net > 0:
            reason = (
                f"The sources give {share:.0f} % more than the calculated loss: "
                "the house warms up, or loses more than calculated"
            )
        else:
            reason = (
                f"The sources give {share:.0f} % less than the calculated loss: "
                "the house cools down, or gains heat that is not measured "
                "(sun, people, cooking)"
            )
    return {
        "district": {
            "power": _r(district),
            "source": "meter" if meter is not None else ("radiators" if radiators else None),
            "radiators": _r(radiators),
        },
        "heat_pump": {
            "heat": _r(heat),
            "cooling": _r(cooling),
            "electric": _r(electric),
            "cop": round(heat / electric, 2) if heat and electric else None,
        },
        "heater": {"power": _r(heaters)},
        "supply": _r(supply),
        "loss": _r(loss),
        "balance": _r(net),
        "missing": missing,
        "learned": learned,
        "reason": reason,
    }
