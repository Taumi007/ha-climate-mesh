"""Bivalence points of a room heated by a split and by district heating.

Two outdoor temperatures matter:

* **cost point**: below it a kWh of heat from district heating is cheaper
  than from the split. The split's heat costs electricity price / COP, and
  the COP falls with the outdoor temperature, so the point is where

      COP(room, T_out) = electricity price / district heat price

  (the learned COP curve of the split, ``HeatPumpModel``). Electricity from
  PV surplus is cheaper still; the point is for grid electricity, the case
  that decides the cold days.
* **capacity point**: below it the split alone cannot hold the room,

      UA · (setpoint − T_out) − gains = capacity

  The split's capacity falls a little in the cold and it defrosts; the data
  sheet value is taken as it is, so the point is on the warm side.

The operating limit of the split (``min_outdoor_temperature``) is a third,
hard limit. The effective point is the highest of them: above it the split
can heat the room alone and is the cheaper source. Pure Python.
"""

from __future__ import annotations

from dataclasses import dataclass

from .heat_pump import HeatPumpModel

SEARCH = (-30.0, 25.0)  # °C searched for the cost point


@dataclass(slots=True, frozen=True)
class Bivalence:
    cost: float | None  # °C; None: not known
    cost_side: str | None  # "always" (split cheaper all the way down), "never", None
    capacity: float | None  # °C; None: capacity or heat loss unknown
    limit: float | None  # °C, operating limit of the split
    point: float | None  # the highest of the known points
    cop_needed: float | None
    reason: str

    def as_dict(self) -> dict:
        return {
            "cost": None if self.cost is None else round(self.cost, 1),
            "cost_side": self.cost_side,
            "capacity": None if self.capacity is None else round(self.capacity, 1),
            "limit": self.limit,
            "point": None if self.point is None else round(self.point, 1),
            "cop_needed": None if self.cop_needed is None else round(self.cop_needed, 2),
            "reason": self.reason,
        }


def cost_point(
    model: HeatPumpModel, room: float, electricity_price: float, district_price: float
) -> tuple[float | None, str | None, float | None]:
    """Outdoor temperature where both sources cost the same (see the docstring)."""
    if district_price <= 0 or electricity_price <= 0:
        return None, None, None
    need = electricity_price / district_price
    lo, hi = SEARCH
    if model.cop_heating(room, lo) >= need:
        return None, "always", need
    if model.cop_heating(room, hi) < need:
        return None, "never", need
    for _ in range(40):  # COP rises with the outdoor temperature
        mid = (lo + hi) / 2
        if model.cop_heating(room, mid) >= need:
            hi = mid
        else:
            lo = mid
    return hi, None, need


def capacity_point(
    ua: float | None, gains: float, setpoint: float, capacity: float | None
) -> float | None:
    """Outdoor temperature below which the split alone falls short."""
    if not ua or ua <= 0 or not capacity or capacity <= 0:
        return None
    return setpoint - (capacity + max(gains, 0.0)) / ua


def bivalence(
    model: HeatPumpModel,
    *,
    setpoint: float,
    electricity_price: float,
    district_price: float,
    ua: float | None = None,
    gains: float = 0.0,
    capacity: float | None = None,
    limit: float | None = None,
) -> Bivalence:
    cost, side, need = cost_point(model, setpoint, electricity_price, district_price)
    cap = capacity_point(ua, gains, setpoint, capacity)
    known = [p for p in (cost, cap, limit) if p is not None]
    if side == "never":
        point = None
        reason = f"district heating is always cheaper (the split would need a COP of {need:.1f})"
    else:
        point = max(known) if known else None
        parts = []
        if cost is not None:
            parts.append(f"cheaper than district heating above {cost:.1f} °C (COP {need:.1f})")
        elif side == "always":
            parts.append("cheaper than district heating at any outdoor temperature")
        if cap is not None:
            parts.append(f"enough on its own above {cap:.1f} °C")
        if limit is not None:
            parts.append(f"runs down to {limit:g} °C")
        reason = "split: " + "; ".join(parts) if parts else "prices or the split's data unknown"
    return Bivalence(cost, side, cap, limit, point, need, reason)
