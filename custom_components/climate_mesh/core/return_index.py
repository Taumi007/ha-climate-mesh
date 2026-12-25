"""Return temperature of the district heating: the day's figure and a verdict.

A district heating network wants its water back cold: the colder the
return, the more heat each litre carried, the smaller the pumps and losses
of the network. Many utilities write a highest return into their technical
terms (often 40–50 °C in winter) and some bill a surcharge when it is
higher. A warm return also means the house's water runs too fast through
the radiators: a pump set too high, radiators not balanced, a bypass or
overflow valve open, or a heating curve higher than the rooms need.

Per day (local date) while the heating pump runs:

    return = Σ w · T_return / Σ w     flow and spread the same way

weighted by the district heating power where a meter gives it (the return
of the heat that was actually drawn), else by time. Yesterday's figure is
the one to judge; today's grows during the day.

Verdict (``rating``):

* ``good``: return at most ``GOOD_RETURN`` (40 °C) or a spread of at least
  ``GOOD_SPREAD`` (15 K).
* ``fair``: return up to ``HIGH_RETURN`` (50 °C) and spread at least
  ``LOW_SPREAD`` (8 K).
* ``high``: anything warmer or narrower; the reason names the likely cause:
  a small spread at a high flow points at the water running too fast
  (pump, balancing, bypass), a high return with a normal spread at a flow
  higher than the curve needs.

Pure functions on plain dicts (JSON in the learning store).
"""

from __future__ import annotations

from typing import Any

GOOD_RETURN = 40.0  # °C
HIGH_RETURN = 50.0  # °C
GOOD_SPREAD = 15.0  # K
LOW_SPREAD = 8.0  # K
MIN_HOURS = 2.0  # h of running pump before a day is judged
MAX_STEP = 900.0  # s: a longer gap counts as this long
DAYS = 14  # days kept


def new_state() -> dict[str, Any]:
    return {"days": {}, "last": None}


def record(
    state: dict[str, Any],
    now: float,
    day: str,
    *,
    pump_on: bool | None,
    flow: float | None,
    ret: float | None,
    power: float | None,
    outdoor: float | None,
) -> None:
    """Add the time since the last call to ``day``'s sums."""
    last = state.get("last")
    state["last"] = now
    if last is None or pump_on is False or flow is None or ret is None or ret > flow + 1:
        return
    dt = min(max(now - last, 0.0), MAX_STEP)
    if dt <= 0:
        return
    d = state["days"].setdefault(day, {"s": 0.0, "w": 0.0, "f": 0.0, "r": 0.0, "o": 0.0, "on": 0})
    # Power weight when a meter shows heat being drawn, else time.
    weighted = power is not None and power > 0
    w = dt * (power / 1000.0 if weighted else 1.0)
    if weighted and not d.get("pw"):
        # Switch the day to power weights; earlier time-weighted parts drop.
        d.update({"w": 0.0, "f": 0.0, "r": 0.0, "pw": True})
    if d.get("pw") and not weighted:
        w = 0.0
    d["s"] += dt
    d["w"] += w
    d["f"] += w * flow
    d["r"] += w * ret
    if outdoor is not None:
        d["o"] += dt * outdoor
        d["on"] += int(dt)
    for old in sorted(state["days"])[:-DAYS]:
        del state["days"][old]


def day_figure(d: dict[str, Any] | None) -> dict[str, Any] | None:
    """Mean flow, return, spread and outdoor of a day, or None if too short."""
    if not d or d["w"] <= 0 or d["s"] < MIN_HOURS * 3600:
        return None
    flow = d["f"] / d["w"]
    ret = d["r"] / d["w"]
    out = {
        "flow": round(flow, 1),
        "return": round(ret, 1),
        "spread": round(flow - ret, 1),
        "hours": round(d["s"] / 3600, 1),
        "weighted": "power" if d.get("pw") else "time",
    }
    if d.get("on"):
        out["outdoor"] = round(d["o"] / d["on"], 1)
    return out


def verdict(fig: dict[str, Any]) -> tuple[str, str]:
    """Rating and a reason for a day's figure."""
    ret, spread, flow = fig["return"], fig["spread"], fig["flow"]
    head = f"Return {ret:.1f} °C, spread {spread:.1f} K at a flow of {flow:.1f} °C"
    if ret <= GOOD_RETURN or spread >= GOOD_SPREAD:
        return "good", f"{head}: the water comes back well cooled"
    if ret <= HIGH_RETURN and spread >= LOW_SPREAD:
        return "fair", (
            f"{head}: acceptable; a lower pump stage or balanced radiators would cool it further"
        )
    if spread < LOW_SPREAD:
        return "high", (
            f"{head}: the water runs too fast through the radiators – pump stage too "
            "high, radiators not balanced (lockshields open) or a bypass/overflow valve open"
        )
    return "high", (
        f"{head}: return too warm – the flow is higher than the rooms need; "
        "lower the heating curve or check the return limit of the controller"
    )


def summary(state: dict[str, Any], today: str) -> dict[str, Any] | None:
    """Yesterday's (else the last full day's) verdict, today so far, the trend."""
    days = state.get("days") or {}
    figs = {k: day_figure(v) for k, v in sorted(days.items())}
    figs = {k: v for k, v in figs.items() if v}
    done = [k for k in figs if k < today]
    if not done and today not in figs:
        return None
    key = done[-1] if done else today
    fig = figs[key]
    rating, why = verdict(fig)
    return {
        **fig,
        "day": key,
        "rating": rating,
        "reason": why,
        "today": figs.get(today),
        "history": [
            {"day": k, "return": v["return"], "spread": v["spread"]} for k, v in figs.items()
        ],
    }
