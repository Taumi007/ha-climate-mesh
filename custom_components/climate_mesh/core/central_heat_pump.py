"""Central heat pump of the water circuit: air/water or brine/water.

COP
    COP = η · T_flow / (T_flow − T_source)   (temperatures in K)

the Carnot COP between the flow and the source, times the unit's quality
η: about 0.42 for air/water (the defrosts and the fan take their share)
and 0.50 for brine/water. The source is the outdoor air, or the brine
(sensor, else 5 °C, about what a ground loop gives in winter). An air
unit loses another ~10 % between −5 and +5 °C, where it defrosts most.

With an electric and a thermal power sensor the COP is measured, and η is
learned from it (a slow mean over the hours the unit really heats), so the
model is right at the next flow temperature too.

Lock times and hot water
    While the utility lock (EVU-Sperre) is on, the pump gives nothing. While
    it makes hot water (DHW priority), the heating circuit gets nothing;
    the buffer, the screed and the rooms bridge it. Both are reported with
    the reason, so a cold hour has its explanation.

Heat price
    electricity price / COP is the price of a kWh of heat in the water; the
    hub uses it for the radiators and surface heating instead of a district
    heat price.

Pure Python.
"""

from __future__ import annotations

from dataclasses import dataclass

AIR, BRINE = "air_water", "brine_water"
KINDS = (AIR, BRINE)
ETA = {AIR: 0.42, BRINE: 0.50}
BRINE_DEFAULT = 5.0  # °C
FROST_BAND = (-5.0, 5.0)  # °C outdoor: most defrosts
FROST_FACTOR = 0.9
MIN_LIFT = 5.0  # K; a smaller lift makes the Carnot COP meaningless
COP_RANGE = (1.0, 8.0)
LEARN_MIN_THERMAL = 800.0  # W: below, start-up and standby distort the COP
LEARN_WEIGHT = 0.02  # per sample (one per evaluation minute): about a day
ETA_RANGE = (0.2, 0.7)


def ideal_cop(flow: float, source: float) -> float | None:
    """Carnot COP from the source up to the flow temperature (°C)."""
    lift = flow - source
    if lift < MIN_LIFT:
        lift = MIN_LIFT
    return (flow + 273.15) / lift


@dataclass(slots=True, frozen=True)
class Reading:
    flow: float | None
    outdoor: float | None
    brine: float | None = None
    electric: float | None = None  # W
    thermal: float | None = None  # W
    locked: bool = False
    hot_water: bool = False


def source_temperature(kind: str, r: Reading) -> float | None:
    if kind == BRINE:
        return r.brine if r.brine is not None else BRINE_DEFAULT
    return r.outdoor


def model_cop(kind: str, eta: float, flow: float | None, r: Reading) -> float | None:
    source = source_temperature(kind, r)
    if flow is None or source is None:
        return None
    cop = eta * ideal_cop(flow, source)
    if kind == AIR and FROST_BAND[0] <= source <= FROST_BAND[1]:
        cop *= FROST_FACTOR
    return min(max(cop, COP_RANGE[0]), COP_RANGE[1])


def new_state() -> dict:
    return {"eta": None, "samples": 0}


def step(state: dict, kind: str, r: Reading) -> dict:
    """Learn from one reading; the COP now (measured or modelled) and why."""
    eta = state.get("eta") or ETA[kind]
    measured = None
    if r.electric and r.thermal and r.electric > 50 and not r.hot_water and not r.locked:
        measured = r.thermal / r.electric
        source = source_temperature(kind, r)
        if (
            r.thermal >= LEARN_MIN_THERMAL
            and r.flow is not None
            and source is not None
            and COP_RANGE[0] <= measured <= COP_RANGE[1]
        ):
            ideal = ideal_cop(r.flow, source)
            if kind == AIR and FROST_BAND[0] <= source <= FROST_BAND[1]:
                ideal *= FROST_FACTOR
            sample = min(max(measured / ideal, ETA_RANGE[0]), ETA_RANGE[1])
            eta += LEARN_WEIGHT * (sample - eta)
            state["eta"] = eta
            state["samples"] = state.get("samples", 0) + 1
    model = model_cop(kind, eta, r.flow, r)
    cop = measured if measured is not None and COP_RANGE[0] <= measured <= COP_RANGE[1] else model
    if r.locked:
        status, reason = "locked", "utility lock: the heat pump may not run"
    elif r.hot_water:
        status, reason = "hot_water", "hot water has priority: no heat for the heating circuit"
    elif r.thermal is not None and r.thermal > 100:
        status, reason = "heating", f"heating, COP {cop:.1f}" if cop else "heating"
    else:
        status, reason = "idle", "idle"
    return {
        "kind": kind,
        "status": status,
        "reason": reason,
        "cop": None if cop is None else round(cop, 2),
        "cop_measured": None if measured is None else round(measured, 2),
        "cop_model": None if model is None else round(model, 2),
        "eta": round(eta, 3),
        "eta_learned": bool(state.get("eta")),
        "samples": state.get("samples", 0),
        "source": source_temperature(kind, r),
        "flow": r.flow,
        "electric": r.electric,
        "thermal": r.thermal,
    }


def heat_price(electricity: float, cop: float | None) -> float | None:
    """€ per kWh of heat in the water."""
    if not cop or cop <= 0:
        return None
    return electricity / cop
