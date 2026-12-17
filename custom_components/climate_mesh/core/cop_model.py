"""Learned efficiency of a room's split unit (heating COP curve).

The learned room model (``core/rc_model.py``) knows how much heat the room
needs to change its temperature the way it did: once UA, C, the gains and
the open-door exchange are sure, a half-hour in which the split heats gives

    Q_split = C · dT/dt − UA · (T_out − T) − gains − H_open · Σ(T_n − T)
              − (other heat: radiator, heater, conduction from neighbours)

and with the measured electrical power one sample of the COP. Single
samples are noisy (a tenth of a kelvin per hour is ~100 W in a small room),
so the curve is not fitted point by point: the samples set the efficiency
η of the Carnot-fraction model (``core/heat_pump.py``)

    COP = η · T_hot / (T_hot − T_cold)

as the energy-weighted ratio of delivered heat to ideal heat
(Σ Q_split / Σ P_el · COP_carnot). That keeps the physics (COP falls as it
gets colder outside) and needs few samples. Measured COP per outdoor band
is kept as well, so a curve that does not follow Carnot shows up.

Only heating; cooling is not learned. Older samples fade (forgetting), so
the result follows a dirty filter or a service. Pure Python.
"""

from __future__ import annotations

import math

FORGET = 0.995  # per sample: weight halves after ~140 samples (about 70 h of heating)
MIN_SAMPLES = 12  # 6 h of the split heating in clean conditions
MAX_SPREAD = 0.15  # relative standard deviation of η for "learned"
ETA_MIN, ETA_MAX = 0.15, 0.8  # plausible Carnot fractions of real splits
MAX_RATIO = 2.0  # a sample beyond 2× Carnot is a disturbance (sun, a door), not data
BAND = 5.0  # K: outdoor bands for the measured COP
REFERENCE_POINTS = (7.0, 2.0, -7.0)  # outdoor °C, as on the data sheet (EN 14511)
REFERENCE_ROOM = 20.0

LEARNING, LEARNED = "learning", "learned"


def new(now: float) -> dict:
    return {
        "n": 0,
        "since": now,
        "heat": 0.0,  # kWh delivered (estimated)
        "electric": 0.0,  # kWh drawn
        "ideal": 0.0,  # kWh the same electricity would give at Carnot (η = 1)
        "sw": 0.0,  # Σ weights (ideal kWh per sample)
        "sww": 0.0,  # Σ weights²
        "swr": 0.0,  # Σ weight · ratio
        "swrr": 0.0,  # Σ weight · ratio²
        "bands": {},  # outdoor band → [heat kWh, electric kWh]
    }


def add(state: dict, sample: dict) -> bool:
    """One half-hour of the split heating; True when it counted.

    ``sample``: ``heat`` (W, estimated from the room model), ``electric``
    (W), ``ideal`` (W, electric × Carnot COP), ``hours``, ``outdoor`` (°C).
    """
    hours, ideal = sample["hours"], sample["ideal"]
    if hours <= 0 or ideal <= 0:
        return False
    ratio = sample["heat"] / ideal
    if not -MAX_RATIO <= ratio <= MAX_RATIO:
        return False
    for key in ("heat", "electric", "ideal", "sw", "sww", "swr", "swrr"):
        state[key] *= FORGET
    for band in state["bands"].values():
        band[0] *= FORGET
        band[1] *= FORGET
    w = ideal * hours / 1000.0
    state["heat"] += sample["heat"] * hours / 1000.0
    state["electric"] += sample["electric"] * hours / 1000.0
    state["ideal"] += w
    state["sw"] += w
    state["sww"] += w * w
    state["swr"] += w * ratio
    state["swrr"] += w * ratio * ratio
    key = str(int(round(sample["outdoor"] / BAND) * BAND))
    band = state["bands"].setdefault(key, [0.0, 0.0])
    band[0] += sample["heat"] * hours / 1000.0
    band[1] += sample["electric"] * hours / 1000.0
    state["n"] += 1
    return True


def efficiency(state: dict | None) -> float | None:
    """The learned η once it is sure, else None (use the default model)."""
    if not state:
        return None
    out = summary(state)
    return out["efficiency"] if out["status"] == LEARNED else None


def summary(state: dict, cop_at=None) -> dict:
    """η with its spread, measured COP and COP at the data-sheet points.

    ``cop_at(η, room, outdoor)`` evaluates the model for the reference
    points (passed in so this module stays free of the default model).
    """
    out: dict = {
        "samples": state["n"],
        "since": state.get("since"),
        "status": LEARNING,
        "efficiency": None,
        "spread": None,
        "cop": None,
        "heat_kwh": round(state["heat"], 1),
        "electric_kwh": round(state["electric"], 1),
        "points": None,
        "bands": [],
    }
    sw = state["sw"]
    if sw <= 0:
        return out
    eta = state["swr"] / sw
    var = max(state["swrr"] / sw - eta * eta, 0.0)
    n_eff = sw * sw / state["sww"] if state["sww"] > 0 else 0.0
    spread = math.sqrt(var / n_eff) / eta if n_eff > 1 and eta > 0 else None
    out.update(
        efficiency=round(eta, 3),
        spread=None if spread is None else round(spread, 3),
        cop=round(state["heat"] / state["electric"], 2) if state["electric"] > 0 else None,
    )
    out["bands"] = [
        {"outdoor": float(k), "cop": round(h / e, 2), "electric_kwh": round(e, 2)}
        for k, (h, e) in sorted(state["bands"].items(), key=lambda kv: float(kv[0]))
        if e >= 0.2
    ]
    if (
        state["n"] >= MIN_SAMPLES
        and spread is not None
        and spread <= MAX_SPREAD
        and ETA_MIN <= eta <= ETA_MAX
    ):
        out["status"] = LEARNED
    if cop_at is not None and ETA_MIN <= eta <= ETA_MAX:
        out["points"] = [
            {"outdoor": t, "cop": round(cop_at(eta, REFERENCE_ROOM, t), 2)}
            for t in REFERENCE_POINTS
        ]
    return out
