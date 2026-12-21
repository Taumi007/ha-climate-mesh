"""Buffer tank: state of charge from its layer sensors, PV surplus as heat.

The tank is split into as many equal layers as there are sensors (top to
bottom). A layer holds V/n · c · (T − T_min) of usable heat, where T_min is
the lowest temperature still useful for the heating (the flow the rooms
need, at least ``MIN_USEFUL``). Full means every layer at T_max. So

    charge = Σ max(T_i − T_min, 0) / (n · (T_max − T_min))
    energy = V · c · Σ max(T_i − T_min, 0) / n           (kWh)

PV surplus
    Electricity fed into the grid earns the feed-in tariff; turned into heat
    by the heat pump it is worth the heat it replaces. While the export
    exceeds ``threshold`` and the tank is not full, ``plan_pv_charge``
    asks for a higher tank setpoint (opt-in: the hub writes it to a number
    entity of the heat pump only when that automatic is switched on), and
    back to the normal one once the surplus is gone, with a hold time so a
    cloud does not toggle it.

Pure Python.
"""

from __future__ import annotations

from dataclasses import dataclass

WATER_KWH_PER_L_K = 4.186 / 3600.0  # kWh per litre and kelvin
MIN_USEFUL = 25.0  # °C
FULL_SHARE = 0.95
HOLD = 900.0  # s a PV request stays at least


def charge(layers: list[float], volume_l: float, t_min: float, t_max: float) -> dict | None:
    """State of charge (0–1) and usable energy (kWh) of the tank."""
    if not layers or volume_l <= 0 or t_max <= t_min:
        return None
    n = len(layers)
    usable = sum(max(t - t_min, 0.0) for t in layers)
    share = min(usable / (n * (t_max - t_min)), 1.0)
    return {
        "charge": round(share, 3),
        "energy_kwh": round(volume_l * WATER_KWH_PER_L_K * usable / n, 2),
        "capacity_kwh": round(volume_l * WATER_KWH_PER_L_K * (t_max - t_min), 2),
        "mean": round(sum(layers) / n, 1),
        "top": layers[0],
        "bottom": layers[-1],
        "stratified": round(layers[0] - layers[-1], 1),
        "t_min": round(t_min, 1),
        "t_max": t_max,
    }


@dataclass(slots=True, frozen=True)
class PvCharge:
    boost: bool
    reason: str


def plan_pv_charge(
    state: dict,
    *,
    now: float,
    export: float | None,
    threshold: float,
    charge_share: float | None,
) -> PvCharge:
    """Whether to store PV surplus in the tank now (with a hold time)."""
    boosting = bool(state.get("boost"))
    since = state.get("since")
    full = charge_share is not None and charge_share >= FULL_SHARE
    wants = export is not None and export >= threshold and not full
    if boosting != wants and since is not None and now - since < HOLD and not full:
        wants = boosting  # hold the last decision a while
    if wants != boosting:
        state["boost"], state["since"] = wants, now
    if full:
        reason = "buffer full"
    elif export is None:
        reason = "no grid power"
    elif wants:
        reason = f"PV surplus {export:.0f} W into the buffer"
    else:
        reason = f"export {export:.0f} W below {threshold:.0f} W"
    return PvCharge(wants, reason)
