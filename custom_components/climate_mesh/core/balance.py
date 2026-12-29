"""Heat balance of the house: what the sources give against what it loses.

Sources:

* district heating: the heat meter when there is one (it includes the losses
  of the pipes), else the sum of the radiators' modelled output;
* splits: heat given to the rooms and the electricity they draw for it
  (heat while cooling is listed apart, it is taken out of the house);
* electric heaters: their power is their heat;
* fuel heaters (diesel): heat from their fuel use;
* a central ventilation unit: heat (or cooling) of its supply air.

The loss is the sum of the rooms' heat loss to outside at the current
outdoor temperature: from the learned room model where there is one, else
from the envelope (heat moving between rooms stays in the house). Supply
minus loss is the balance: above zero the house stores heat (warms up) or
loses more than estimated; below zero it cools down or gains heat that is
not measured (sun, people, cooking).

Thermostats switch their radiators on and off, so the readings jump from
minute to minute. With a ``history`` every total is averaged over the last
hour (time-weighted, each reading held until the next one); the readings of
the moment are kept under ``now``.

Pure Python on plain values.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

WINDOW = 3600.0  # s averaged over
TOTALS = (
    "district",
    "radiators",
    "pipes",
    "heat",
    "cooling",
    "electric",
    "heaters",
    "fuel",
    "vent_heat",
    "vent_cool",
    "loss",
)


@dataclass(slots=True)
class RoomHeat:
    room_id: str
    radiator: float | None = None  # W, modelled
    heat_pump: float | None = None  # W thermal, negative while cooling
    heat_pump_electric: float | None = None  # W
    heater: float | None = None  # W
    fuel: float | None = None  # W, fuel heater
    ventilation: float | None = None  # W, supply air of a ventilation unit (±)
    loss: float | None = None  # W to outside now
    loss_source: str | None = None  # "learned" or "calculated"


def _sum(values: Iterable[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return sum(vals) if vals else None


def _r(value: float | None) -> float | None:
    return None if value is None else round(value)


def average(
    history: list, now: float, values: dict[str, float | None], window: float = WINDOW
) -> tuple[dict[str, float | None], float]:
    """Add ``values`` at ``now``; each one's time-weighted mean over ``window``.

    ``history`` is a list of ``[time, values]`` kept by the caller (it is
    trimmed here). A value that was unknown for a while is averaged over the
    time it was known. Also returns the seconds the history covers.
    """
    if history and now < history[-1][0]:
        history.clear()  # clock went back
    history.append([now, dict(values)])
    start = now - window
    while len(history) > 1 and history[1][0] <= start:
        history.pop(0)
    sums: dict[str, float] = {}
    secs: dict[str, float] = {}
    for i, (t, vals) in enumerate(history):
        t0 = max(t, start)
        t1 = history[i + 1][0] if i + 1 < len(history) else now
        dt = max(t1 - t0, 0.0)
        for key, v in vals.items():
            if v is None:
                continue
            sums[key] = sums.get(key, 0.0) + v * dt
            secs[key] = secs.get(key, 0.0) + dt
    out: dict[str, float | None] = {}
    for key, v in values.items():
        out[key] = sums[key] / secs[key] if secs.get(key) else v
    return out, now - max(history[0][0], start)


def balance(
    rooms: list[RoomHeat],
    *,
    meter: float | None,
    pipes: float | None = None,
    history: list | None = None,
    now: float | None = None,
) -> dict:
    """Sources, loss and balance in W; averaged over an hour with a history."""
    radiators = _sum(r.radiator for r in rooms)
    current = {
        "district": meter if meter is not None else radiators,
        "radiators": radiators,
        "pipes": pipes,
        "heat": _sum(max(r.heat_pump, 0.0) for r in rooms if r.heat_pump is not None),
        "cooling": _sum(min(r.heat_pump, 0.0) for r in rooms if r.heat_pump is not None),
        "electric": _sum(r.heat_pump_electric for r in rooms),
        "heaters": _sum(r.heater for r in rooms),
        "fuel": _sum(r.fuel for r in rooms),
        "vent_heat": _sum(max(r.ventilation, 0.0) for r in rooms if r.ventilation is not None),
        "vent_cool": _sum(min(r.ventilation, 0.0) for r in rooms if r.ventilation is not None),
        "loss": _sum(r.loss for r in rooms),
    }
    covered = 0.0
    totals = current
    if history is not None and now is not None:
        totals, covered = average(history, now, current)
    district, radiators = totals["district"], totals["radiators"]
    heat, cooling = totals["heat"], totals["cooling"]
    electric, heaters, loss = totals["electric"], totals["heaters"], totals["loss"]
    fuel = totals["fuel"]
    vent_heat, vent_cool = totals["vent_heat"], totals["vent_cool"]
    supply = _sum([district, heat, heaters, fuel, vent_heat])
    now_supply = _sum(
        [
            current["district"],
            current["heat"],
            current["heaters"],
            current["fuel"],
            current["vent_heat"],
        ]
    )
    now_net = (
        None
        if now_supply is None or current["loss"] is None
        else now_supply
        + (current["cooling"] or 0.0)
        + (current["vent_cool"] or 0.0)
        - current["loss"]
    )
    missing = [r.room_id for r in rooms if r.loss is None]
    learned = [r.room_id for r in rooms if r.loss is not None and r.loss_source == "learned"]
    net = (
        None
        if supply is None or loss is None
        else supply + (cooling or 0.0) + (vent_cool or 0.0) - loss
    )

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
            # Heating pipes (core/pipes.py), and what the meter gives beyond
            # both: losses not entered, or radiators giving more than modelled.
            "pipes": _r(totals.get("pipes")),
            "unexplained": None
            if meter is None or district is None or radiators is None
            else _r(district - radiators - (totals.get("pipes") or 0.0)),
        },
        "heat_pump": {
            "heat": _r(heat),
            "cooling": _r(cooling),
            "electric": _r(electric),
            "cop": round(heat / electric, 2) if heat and electric else None,
        },
        "heater": {"power": _r(heaters)},
        "fuel": {"power": _r(fuel)},
        "ventilation": {
            "heat": _r(vent_heat),
            "cooling": _r(vent_cool),
            "power": _r(_sum([vent_heat, vent_cool])),
        },
        "supply": _r(supply),
        "loss": _r(loss),
        "balance": _r(net),
        "missing": missing,
        "learned": learned,
        "reason": reason,
        # Minutes the averages cover (0: readings of the moment).
        "averaged_min": round(covered / 60),
        "now": {"supply": _r(now_supply), "loss": _r(current["loss"]), "balance": _r(now_net)},
    }
