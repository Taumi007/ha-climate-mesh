"""Solar thermal collectors: yield now and today, and their priority.

Yield
    With a flow meter: P = ṁ · c · (T_collector − T_return), the pump
    running. Without one, from the collector's efficiency curve (EN 12975)

        P = A · (η0 · G − a1 · ΔT − a2 · ΔT²),  ΔT = T_collector − T_outdoor

    with the irradiance G of the weather station; typical flat plates
    η0 0.78, a1 3.5, a2 0.015. Only while the pump runs (or, without a pump
    signal, while the collector is warmer than the tank).

Priority
    The sun's heat costs nothing: while the collector is warmer than the
    tank by ``START_DIFF`` (the pump's own switch-on difference) or the
    tank is above what the rooms need, the other generators should wait.
    ``priority`` says so with the reason; it is advice the heat pump's own
    controller usually follows already.

Pure Python.
"""

from __future__ import annotations

ETA0, A1, A2 = 0.78, 3.5, 0.015
WATER_W_PER_LMIN_K = 4186.0 / 60.0  # W per (L/min · K)
START_DIFF = 5.0  # K collector over tank


def power(
    *,
    pump_on: bool | None,
    collector: float | None,
    tank: float | None,
    outdoor: float | None,
    radiation: float | None,
    area: float | None,
    flow_lmin: float | None = None,
    return_temp: float | None = None,
) -> float | None:
    """Heat the collectors deliver now, W (None: unknown)."""
    running = pump_on
    if running is None and collector is not None and tank is not None:
        running = collector > tank + START_DIFF / 2
    if running is False:
        return 0.0
    if flow_lmin is not None and collector is not None:
        back = return_temp if return_temp is not None else tank
        if back is None:
            return None
        return max(flow_lmin * WATER_W_PER_LMIN_K * (collector - back), 0.0)
    if None in (collector, outdoor, radiation, area):
        return None
    dt = collector - outdoor  # type: ignore[operator]
    eta_g = ETA0 * radiation - A1 * dt - A2 * dt * dt  # type: ignore[operator]
    return max(area * eta_g, 0.0)  # type: ignore[operator]


def integrate(state: dict, now: float, watts: float | None, day: str) -> float:
    """kWh today (``day``: the local date)."""
    if state.get("day") != day:
        state["day"], state["kwh"] = day, 0.0
    last = state.get("t")
    if last is not None and watts is not None and 0 < now - last <= 900:
        state["kwh"] = state.get("kwh", 0.0) + watts * (now - last) / 3.6e6
    state["t"] = now
    return round(state.get("kwh", 0.0), 2)


def priority(
    *,
    collector: float | None,
    tank: float | None,
    needed: float | None,
    watts: float | None,
) -> tuple[bool, str]:
    """Whether the sun covers the heat now, and why."""
    if tank is not None and needed is not None and tank >= needed:
        return True, f"tank {tank:.0f} °C covers the {needed:.0f} °C the rooms need"
    if watts and collector is not None and tank is not None and collector >= tank + START_DIFF:
        return True, f"collector {collector:.0f} °C loads the tank ({watts:.0f} W)"
    return False, "no solar heat to use now"
