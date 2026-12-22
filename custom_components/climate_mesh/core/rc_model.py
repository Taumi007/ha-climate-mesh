"""Learned thermal model of a room (first-order RC model).

    dT/dt = a · (T_out − T) + b · Q + c + d · Σ_open (T_n − T) + e · occupied + f · L

* ``a`` (1/h) = UA / C: how fast the room follows the outside,
* ``b`` (K/kWh) = 1 / C: how much a kWh of heat warms it,
* ``c`` (K/h) = gains / C: what people and appliances add on average,
* ``d`` (1/h) = H_open / C: air exchange with the neighbours through open
  connections (open doors, passages, stairs), per kelvin of difference.
* ``e`` (K/h) = P_person / C: what someone in the room adds (``occupied``
  is the share of the time the room was occupied, from presence or CO₂,
  see ``core/occupancy.py``). Without it a person in a closed room would
  look like a smaller heat loss.
* ``f`` (K/h per klx) = P_sun / C: what a kilolux of daylight at the room's
  light sensor adds (``L``, see ``core/solar.daylight_klx``). Rooms with a
  sensor learn by day as well; rooms without one only at night or on a
  dull day.

So UA = a / b (heat-loss coefficient, W/K), C = 1 / b (heat capacity,
kWh/K), τ = 1 / a (time constant, h), H_open = d / b (W/K per open
connection and kelvin, summed over them). ``Q`` is the room's own heat
supply plus the conduction through inner walls to its neighbours, which the
heat-load calculation already knows (W/K to each neighbour × difference).
Most inner doors stand open in a lived-in house, so they are modelled
rather than excluded.

The parameters are estimated by recursive least squares with a forgetting
factor from half-hour means: every pair of neighbouring intervals gives one
sample of the temperature change. Only clean periods count: at night (no
sun) or on a dull day (measured solar radiation below ``DULL_RADIATION``
for the last ``DULL_AFTER`` seconds, see ``daylight_skip``), with windows
shut, no neighbour's split blowing in and no heat-loss measurement running;
a gap or an unclean moment ends the chain.

The calculated heat load is the prior: early estimates stay close to it
and move as soon as the data say otherwise. When heating follows the loss
too closely (a thermostat holding a steady temperature), UA and C cannot be
told apart; the spread reported with the result shows that.

Once the model is learned, half-hours in which the room's own split heats
no longer teach the model: the split's heat is only an estimate from an
assumed COP. They are handed to the COP learner instead
(``core/cop_model.py``, see ``take_cop_sample``), which works out what the
split really delivered from the model.

A neighbour's split blowing in (``COUPLING_ONLY``) does not end the chain
either: its heat comes through the open connections, which is exactly what
the connection learner (``core/coupling.py``) needs. Such half-hours only
make coupling samples; the room model itself does not learn from them.

The state is a plain dict (stored in ``.storage``). Pure Python.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

INTERVAL = 1800.0  # s: one mean per half hour
MAX_GAP = 600.0  # s between two readings; longer ends the chain
FORGET = 0.998  # per sample: weight halves after ~350 samples (about a week of nights)
NOISE = 0.15  # K/h: assumed noise of one temperature-change sample
MIN_SAMPLES = 24  # before a result is shown as learned (12 h of clean data)
MAX_SPREAD = 0.3  # relative standard deviation of UA for "learned"
MIN_DELTA = 3.0  # K inside–outside: too little drive tells nothing about UA
GAIN_PRIOR = 0.3  # K/h: spread of the gains term in the prior
OPEN_PRIOR = 30.0  # W/K exchanged through one open connection, a start value
PERSON_PRIOR = 90.0  # W a person gives off at rest, a start value
SUN_PRIOR = 40.0  # W per klx of daylight at the sensor, a start value
SUN_MAX = 400.0  # W per klx
PARAMS = 6
# Physical bounds around the prior. A thermostat holding the room steady
# makes supply, outside drive and gains nearly collinear; without bounds the
# estimate then drifts off along that line (seen live: UA 1900 W/K, C 79
# kWh/K in a kitchen).
CAPACITY_RANGE = 4.0  # C within prior / 4 … prior × 4
UA_RANGE = 5.0  # UA within prior / 5 … prior × 5
GAINS_RANGE = (-300.0, 1000.0)  # W of unexplained gains (fridge, cooking …)
OPEN_MAX = 500.0  # W/K through all open connections together
PERSON_MAX = 300.0  # W for an occupied room
DEFAULT_CAPACITY_M2 = 0.06  # kWh/(K·m²) effective heat capacity, a start value
DEFAULT_UA = 30.0  # W/K when the room has no envelope entered
SPLIT_RUNNING = 100.0  # W electric, mean over a half-hour: the split heated

LEARNING, LEARNED = "learning", "learned"


DULL_RADIATION = 40.0  # W/m²; below it the sun adds little through the windows
DULL_AFTER = 3600.0  # s; walls and floors give back stored sun for about an hour


def daylight_skip(
    sun_up: bool, radiation: float | None, bright_at: float | None, now: float
) -> str | None:
    """Why a daytime reading is not learned, or None when it can be.

    Without a radiation sensor every daytime reading is skipped. With one, a
    dull day counts: the radiation is low now and was for the last hour.
    """
    if not sun_up:
        return None
    if radiation is None:
        return "day"
    if radiation >= DULL_RADIATION:
        return "sun"
    if bright_at is not None and now - bright_at < DULL_AFTER:
        return "sun"
    return None


@dataclass(slots=True)
class Inputs:
    inside: float | None
    outdoor: float | None
    heat: float | None  # W, the room's own supply (None: unknown)
    neighbours: float = 0.0  # W through inner walls (+: into the room)
    # Σ (T_neighbour − T) over the open connections to other rooms, K.
    open_drive: float = 0.0
    # The same per connection (its id → T_neighbour − T, K), for learning
    # what each one carries (core/coupling.py).
    open_edges: dict[str, float] = field(default_factory=dict)
    # 1 while someone is in the room, 0 when empty or unknown.
    occupied: float = 0.0
    # Daylight at the room's light sensor, klx (0 at night or without one).
    daylight: float = 0.0
    # The room's own split while heating (0 otherwise): electrical power, the
    # heat assumed from it (part of ``heat``), and electrical power × the
    # ideal (Carnot) COP, all W.
    split_electric: float = 0.0
    split_heat: float = 0.0
    split_ideal: float = 0.0
    # Why this moment does not count (None: it does).
    skip: str | None = None


def new(
    ua_prior: float | None,
    area: float | None,
    now: float,
    capacity_prior: float | None = None,
) -> dict:
    """A fresh learner, its prior from the UA (W/K) and the heat capacity.

    The capacity (kWh/K) comes from a cool-down measurement when there is
    one, else from the floor area.
    """
    ua = ua_prior if ua_prior and ua_prior > 0 else DEFAULT_UA
    if capacity_prior and capacity_prior > 0:
        capacity = max(capacity_prior, 0.3)
    else:
        capacity = max((area or 0.0) * DEFAULT_CAPACITY_M2, 0.3)  # kWh/K
    a, b = ua / 1000.0 / capacity, 1.0 / capacity
    d = OPEN_PRIOR / 1000.0 / capacity
    e = PERSON_PRIOR / 1000.0 / capacity
    f = SUN_PRIOR / 1000.0 / capacity
    # Prior spread: a factor of about two either way on UA and C, wide on
    # the air exchange (anything from a crack to a wide stairwell) and on
    # the sun (a north window or a glazed south front).
    var = [
        (a * 0.8) ** 2,
        (b * 0.8) ** 2,
        GAIN_PRIOR**2,
        (d * 1.5) ** 2,
        (e * 1.0) ** 2,
        (f * 2.0) ** 2,
    ]
    k = range(PARAMS)
    return {
        "theta": [a, b, 0.0, d, e, f],
        "P": [[var[i] / NOISE**2 if i == j else 0.0 for j in k] for i in k],
        "p0": [var[i] / NOISE**2 for i in k],
        "n": 0,
        "since": now,
        "prior": {"ua": ua, "capacity": capacity},
        "acc": None,
        "prev": None,
        "last": None,
        "skip": None,
        "resid": NOISE**2,
        "occupied_h": 0.0,
    }


def _append(state: dict, value: float, var: float) -> None:
    """One more parameter at its prior, uncorrelated with the rest."""
    n = len(state["theta"])
    state["theta"].append(value)
    for row in state["P"]:
        row.append(0.0)
    state["P"].append([0.0] * n + [var / NOISE**2])
    if "p0" in state:
        state["p0"].append(var / NOISE**2)


def upgrade(state: dict) -> bool:
    """Bring a learner saved with fewer parameters up to date.

    Four (no person term) or five (no sun term): the new parameters start
    at their prior and uncorrelated with the rest, so what the room learned
    so far is kept. False when it cannot be.
    """
    if len(state["theta"]) not in (4, 5, PARAMS):
        return False
    capacity = state["prior"]["capacity"]
    if len(state["theta"]) == 4:
        e = PERSON_PRIOR / 1000.0 / capacity
        _append(state, e, e**2)
        state.setdefault("occupied_h", 0.0)
    if len(state["theta"]) == 5:
        f = SUN_PRIOR / 1000.0 / capacity
        _append(state, f, (f * 2.0) ** 2)
    if state.get("acc") is not None and not all(k in state["acc"] for k in KEYS):
        state["acc"] = state["prev"] = None
    return _bounded(state)


def _prior_var(state: dict) -> list[float]:
    """The prior's variances (P scale), also for learners saved without them."""
    fresh = new(state["prior"]["ua"], None, 0.0, state["prior"]["capacity"])
    return fresh["p0"]


def _bounded(state: dict) -> bool:
    """Saved learners from before the bounds: keep them only when plausible."""
    if "p0" in state:
        return True
    theta = state["theta"]
    if theta != _project(state, theta):
        return False  # drifted off: start over from the prior
    state["p0"] = _prior_var(state)
    _cap(state)
    return True


# Skip reasons that still make coupling samples (the model does not learn).
COUPLING_ONLY = frozenset({"neighbour_split"})


def step(state: dict, now: float, x: Inputs) -> bool:
    """Feed one reading; True when a sample was learned."""
    last = state.get("last")
    if last is not None and now <= last:
        return False
    state["last"] = now
    reason = state["skip"] = _skip(x)
    coupling_only = reason in COUPLING_ONLY and None not in (x.inside, x.outdoor, x.heat)
    if (reason is not None and not coupling_only) or last is None or now - last > MAX_GAP:
        # Broken chain: start over with the next clean reading.
        state["acc"] = state["prev"] = None
        return False
    acc = state["acc"]
    if acc is None or not all(k in acc for k in KEYS):  # saved by an older version
        acc = state["acc"] = _acc(last)
    dt = now - last
    acc["span"] += dt
    acc["in"] += x.inside * dt  # type: ignore[operator]
    acc["out"] += x.outdoor * dt  # type: ignore[operator]
    acc["q"] += (x.heat + x.neighbours) * dt  # type: ignore[operator]
    acc["o"] += x.open_drive * dt
    acc["oc"] += x.occupied * dt
    acc["lx"] += x.daylight * dt
    acc["se"] += x.split_electric * dt
    acc["sh"] += x.split_heat * dt
    acc["si"] += x.split_ideal * dt
    if coupling_only:
        acc["cpl"] = True
    edges = acc.setdefault("oe", {})
    for eid, drive in x.open_edges.items():
        edges[eid] = edges.get(eid, 0.0) + drive * dt
    if acc["span"] < INTERVAL:
        return False
    span = acc["span"]
    mean = {k: acc[k] / span for k in KEYS}
    mean["h"] = span / 3600.0
    mean["oe"] = {eid: v / span for eid, v in (acc.get("oe") or {}).items()}
    mean["cpl"] = bool(acc.get("cpl"))
    state["acc"] = _acc(now)
    prev, state["prev"] = state.get("prev"), mean
    if prev is None or "lx" not in prev:  # a chain from an older layout
        return False
    pair = {k: (prev[k] + mean[k]) / 2 for k in (*KEYS, "h")}
    prev_edges, edges_now = prev.get("oe") or {}, mean["oe"]
    # A connection closed for part of the pair counts with its mean drive.
    pair_edges = {
        eid: (prev_edges.get(eid, 0.0) + edges_now.get(eid, 0.0)) / 2
        for eid in set(prev_edges) | set(edges_now)
    }
    hours = pair["h"]
    y = (mean["in"] - prev["in"]) / hours
    drive = pair["out"] - pair["in"]
    coupling_pair = mean["cpl"] or bool(prev.get("cpl"))
    if not coupling_pair and pair["se"] >= SPLIT_RUNNING and summary(state)["status"] == LEARNED:
        state["cop_sample"] = _cop_sample(state, pair, y, drive)
        return False
    if abs(drive) < MIN_DELTA:
        return False
    if pair_edges and summary(state)["status"] == LEARNED:
        state["coupling_sample"] = {
            "y": y,
            "drive": drive,
            "q": pair["q"],
            "oc": pair["oc"],
            "lx": pair["lx"],
            "edges": pair_edges,
            "theta": list(state["theta"]),  # the model before this sample
        }
    if coupling_pair:
        return False  # a neighbour's split blew in: only the connection learns
    _update(state, [drive, pair["q"] / 1000.0, 1.0, pair["o"], pair["oc"], pair["lx"]], y)
    state["occupied_h"] = state.get("occupied_h", 0.0) + pair["oc"] * hours
    return True


def _cop_sample(state: dict, pair: dict, y: float, drive: float) -> dict:
    """What the split delivered over a half-hour pair, from the learned model."""
    a, b, c, d, e, f = state["theta"]
    total = (y - a * drive - c - d * pair["o"] - e * pair["oc"] - f * pair["lx"]) / b * 1000.0
    other = pair["q"] - pair["sh"]  # radiator, heater, neighbours through walls
    return {
        "heat": total - other,
        "electric": pair["se"],
        "ideal": pair["si"],
        "hours": pair["h"],
        "outdoor": pair["out"],
        "inside": pair["in"],
    }


def take_coupling_sample(state: dict) -> dict | None:
    """The half-hour pair for the connection learner, if the last step made one."""
    return state.pop("coupling_sample", None)


def take_cop_sample(state: dict) -> dict | None:
    """The split sample the last step produced, if any (taken only once)."""
    return state.pop("cop_sample", None)


KEYS = ("in", "out", "q", "o", "oc", "lx", "se", "sh", "si")


def _acc(start: float) -> dict:
    return {"start": start, "span": 0.0, **dict.fromkeys(KEYS, 0.0), "oe": {}}


def _skip(x: Inputs) -> str | None:
    if x.skip is not None:
        return x.skip
    if x.inside is None or x.outdoor is None:
        return "no_temperature"
    if x.heat is None:
        return "no_heat"
    return None


def _update(state: dict, phi: list[float], y: float) -> None:
    """One step of recursive least squares with forgetting."""
    theta, p, k = state["theta"], state["P"], range(PARAMS)
    p_phi = [sum(p[i][j] * phi[j] for j in k) for i in k]
    denom = FORGET + sum(phi[i] * p_phi[i] for i in k)
    gain = [v / denom for v in p_phi]
    err = y - sum(theta[i] * phi[i] for i in k)
    state["theta"] = _project(state, [theta[i] + gain[i] * err for i in k])
    state["P"] = [[(p[i][j] - gain[i] * p_phi[j]) / FORGET for j in k] for i in k]
    _cap(state)
    state["n"] += 1
    # Smoothed squared residual (a priori error): the noise actually seen.
    state["resid"] = 0.95 * state["resid"] + 0.05 * err * err


def _cap(state: dict) -> None:
    """Keep every variance at or below the prior's.

    Forgetting inflates the covariance in directions the data do not
    excite; capped, the prior keeps holding them instead of letting the
    estimate wander (bounded-covariance forgetting).
    """
    p, p0 = state["P"], state.get("p0")
    if not p0:
        return
    for i in range(PARAMS):
        if p[i][i] > p0[i] > 0:
            f = math.sqrt(p0[i] / p[i][i])
            for j in range(PARAMS):
                p[i][j] *= f
                p[j][i] *= f


def _project(state: dict, theta: list[float]) -> list[float]:
    """The parameters clipped to physically plausible values around the prior."""
    a, b, c, d, e, f = theta
    ua0, c0 = state["prior"]["ua"] / 1000.0, state["prior"]["capacity"]
    b = min(max(b, 1.0 / (c0 * CAPACITY_RANGE)), CAPACITY_RANGE / c0)
    a = min(max(a, b * ua0 / UA_RANGE), b * ua0 * UA_RANGE)
    c = min(max(c, b * GAINS_RANGE[0] / 1000.0), b * GAINS_RANGE[1] / 1000.0)
    d = min(max(d, 0.0), b * OPEN_MAX / 1000.0)
    e = min(max(e, 0.0), b * PERSON_MAX / 1000.0)
    f = min(max(f, 0.0), b * SUN_MAX / 1000.0)
    return [a, b, c, d, e, f]


def summary(state: dict) -> dict:
    """UA, heat capacity, time constant and gains with their spread."""
    a, b, c, d, e, f = state["theta"]
    p, n = state["P"], state["n"]
    sigma2 = max(state.get("resid", NOISE**2), (NOISE / 3) ** 2)
    out: dict = {
        "samples": n,
        "since": state.get("since"),
        "skip": state.get("skip"),
        "prior_ua": round(state["prior"]["ua"], 1),
        "status": LEARNING,
        "ua": None,
        "ua_spread": None,
        "capacity": None,
        "tau": None,
        "gains": None,
        "open": None,
        "person": None,
        "sun": None,
        "occupied_h": round(state.get("occupied_h", 0.0), 1),
    }
    if a <= 0 or b <= 0:
        return out
    ua = a / b * 1000.0
    # Spread of UA = a/b by first-order propagation of the covariance.
    var_a, var_b, cov = p[0][0] * sigma2, p[1][1] * sigma2, p[0][1] * sigma2
    rel2 = var_a / a**2 + var_b / b**2 - 2 * cov / (a * b)
    spread = math.sqrt(max(rel2, 0.0))
    out.update(
        ua=round(ua, 1),
        ua_spread=round(spread, 3),
        capacity=round(1.0 / b, 2),
        tau=round(1.0 / a, 1),
        gains=round(c / b * 1000.0),
        open=round(d / b * 1000.0, 1),
        person=round(e / b * 1000.0),
        sun=round(f / b * 1000.0, 1),
    )
    if n >= MIN_SAMPLES and spread <= MAX_SPREAD:
        out["status"] = LEARNED
    return out
