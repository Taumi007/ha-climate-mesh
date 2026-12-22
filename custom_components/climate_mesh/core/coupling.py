"""Learned air exchange through each connection (open door, passage, stairs).

The room model (``core/rc_model.py``) learns one lumped term ``d`` for all
open connections of a room together. Which connection carries how much is
learned here, one estimate per connection in W/K (heat exchanged per kelvin
of difference while it is open).

A half-hour pair of a room whose model is learned gives a residual: the
temperature change its model explains without the open connections

    r = y − a·drive − b·Q − c − e·occupied        (K/h)

is what the air through the open connections brought, ``Σ d_i·ΔT_i``. When
exactly one connection carried a usable difference over that half-hour
(``|ΔT| ≥ MIN_DRIVE``), it gets the whole residual:

    H = r / ΔT / b × 1000                          (W/K)

Both rooms of a connection feed the same estimate, so a stairwell learns
from the floor below and the floor above. The estimate is an exponentially
weighted mean with a forgetting factor; samples far outside the physical
range are dropped as noise. Pure Python.
"""

from __future__ import annotations

import math

MIN_DRIVE = 1.0  # K: a smaller difference says nothing about the exchange
H_RANGE = (-50.0, 1500.0)  # W/K: samples outside are noise, not air
H_CLAMP = (0.0, 1000.0)  # W/K: what is reported
FORGET = 0.98  # per sample: weight halves after ~35 samples
MIN_SAMPLES = 12  # before an estimate counts as learned
MAX_SPREAD = 0.5  # relative standard error for "learned"

LEARNING, LEARNED = "learning", "learned"


def new() -> dict:
    return {"w": 0.0, "mean": 0.0, "m2": 0.0, "n": 0, "last": None}


def sample(pair: dict) -> tuple[str, float] | None:
    """The connection and its exchange (W/K) one half-hour pair tells, if any.

    ``pair`` comes from ``rc_model.take_coupling_sample``: the room model
    ``theta`` (a, b, c, d, e, f) before the pair, the means ``y``, ``drive``,
    ``q`` (W), ``oc`` and ``edges``, the mean difference T_neighbour − T (K)
    across each open connection.
    """
    theta, edges = pair["theta"], pair["edges"]
    usable = {eid: dt for eid, dt in edges.items() if abs(dt) >= MIN_DRIVE}
    if len(usable) != 1 or any(
        abs(dt) >= MIN_DRIVE / 2 for eid, dt in edges.items() if eid not in usable
    ):
        return None  # two connections at once cannot be told apart
    ((eid, dt),) = usable.items()
    a, b, c, _d, e = theta[:5]
    f = theta[5] if len(theta) > 5 else 0.0
    if b <= 0:
        return None
    resid = pair["y"] - a * pair["drive"] - b * pair["q"] / 1000.0 - c - e * pair["oc"]
    resid -= f * pair.get("lx", 0.0)
    h = resid / dt / b * 1000.0
    if not H_RANGE[0] <= h <= H_RANGE[1]:
        return None
    return eid, h


def add(state: dict, h: float, now: float) -> None:
    """Fold one sample into the weighted mean and variance."""
    w = state["w"] * FORGET + 1.0
    delta = h - state["mean"]
    mean = state["mean"] + delta / w
    state["m2"] = state["m2"] * FORGET + delta * (h - mean)
    state["mean"], state["w"] = mean, w
    state["n"] += 1
    state["last"] = now


def summary(state: dict | None) -> dict:
    """Learned W/K with its spread, or how far the learning is."""
    if not state or not state["n"]:
        return {"status": LEARNING, "h": None, "spread": None, "samples": 0, "last": None}
    w = state["w"]
    var = state["m2"] / w if w > 1 else 0.0
    # Standard error of the weighted mean (effective sample count ≈ w).
    se = math.sqrt(max(var, 0.0) / max(w, 1.0))
    h = min(max(state["mean"], H_CLAMP[0]), H_CLAMP[1])
    spread = se / h if h > 1 else None
    learned = state["n"] >= MIN_SAMPLES and spread is not None and spread <= MAX_SPREAD
    return {
        "status": LEARNED if learned else LEARNING,
        "h": round(h),
        "spread": None if spread is None else round(spread, 2),
        "samples": state["n"],
        "last": state["last"],
    }
