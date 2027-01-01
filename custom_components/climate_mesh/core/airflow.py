"""Air volume flows of fans, the air balance of the house and its pressures.

Every fan (or a device ClimateMesh only measures, such as a cooker hood) can
have a volume flow in m³/h:

* ``sensor``: a sensor reports it (a ventilation unit);
* ``fixed``: a fixed flow while the fan runs (measured with an anemometer,
  see ``anemometer``);
* ``power``: a curve power (W) -> flow from a calibration, for fans with a
  power meter;
* ``level``: a curve speed (%) -> flow, for fans with speeds.

Supply counts positive, exhaust negative. The pressure of every room against
outside follows from a leakage network: each room leaks to the outside
(power law ``Q = C·|Δp|^n``, the house's leakage shared by volume) and to its
neighbours through doors, stairs and passages (orifices, ``n = 0.5``).
Measured pressures (barometers zeroed while nothing blows, or differential
sensors) are shown next to the estimate and teach the leakage of the house.

Pure functions; the hub keeps the state.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

SOURCES = ("fixed", "sensor", "power", "level")
DIRECTIONS = ("exhaust", "supply")
N_ENVELOPE = 0.65  # flow exponent of cracks in the envelope
N_OPENING = 0.5  # large openings (doors, stairs)
RHO = 1.2  # kg/m³
CD = 0.6  # discharge coefficient of an opening
DEFAULT_N50 = 3.0  # 1/h at 50 Pa: an average existing house
DEFAULT_VOLUME = 30.0  # m³ of a room without a heat-load model
# Opening areas (m²): open door, gap under a closed door, stairs, passage.
AREA_DOOR_OPEN = 1.6
AREA_DOOR_GAP = 0.015
AREA_STAIRS = 3.0
AREA_PASSAGE = 2.0
AREA_WINDOW_OPEN = 0.5
CALM_FLOW = 20.0  # m³/h: below this the house counts as calm
CALM_MINUTES = 30.0  # calm this long before barometers are zeroed
ZERO_WEIGHT = 0.2  # EMA weight of a new zero reading
LEARN_MIN_PA = 3.0  # measured |Δp| needed to learn the leakage
LEARN_MIN_FLOW = 50.0  # m³/h
LEARN_WEIGHT = 0.1
MAX_BLOCKS = 12  # calibration points of a curve


def anemometer(
    readings: Iterable[float],
    *,
    diameter: float | None = None,
    width: float | None = None,
    height: float | None = None,
    factor: float = 1.0,
) -> float | None:
    """m³/h from air speeds (m/s) over a round (mm) or rectangular (mm) duct."""
    vals = [float(v) for v in readings if v is not None and float(v) >= 0]
    if not vals:
        return None
    if diameter:
        area = math.pi * (float(diameter) / 2000.0) ** 2
    elif width and height:
        area = float(width) / 1000.0 * float(height) / 1000.0
    else:
        return None
    return sum(vals) / len(vals) * area * 3600.0 * factor


def interpolate(points: Sequence[Sequence[float]], x: float) -> float | None:
    """Linear between calibration points, held at the ends."""
    pts = sorted((float(p[0]), float(p[1])) for p in points if len(p) >= 2)
    if not pts:
        return None
    if x <= pts[0][0]:
        if pts[0][0] <= 0:
            return pts[0][1]
        # From nothing at 0 to the first point.
        return max(pts[0][1] * x / pts[0][0], 0.0)
    for (x0, y0), (x1, y1) in zip(pts, pts[1:], strict=False):
        if x <= x1:
            return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[-1][1]


def clean_device(raw: Mapping[str, Any]) -> dict[str, Any]:
    """A stored device from user input; raises ValueError when unusable."""
    source = str(raw.get("source") or "fixed")
    if source not in SOURCES:
        raise ValueError(f"unknown source {source}")
    out: dict[str, Any] = {"source": source}
    if raw.get("flow") not in (None, ""):
        flow = float(raw["flow"])
        if not 0 <= flow <= 20000:
            raise ValueError("flow 0 … 20000 m³/h")
        out["flow"] = round(flow, 1)
    for key in ("sensor", "power", "on_entity", "name"):
        if raw.get(key):
            out[key] = str(raw[key])
    points = []
    for p in raw.get("points") or []:
        x, y = float(p[0]), float(p[1])
        if x < 0 or y < 0:
            raise ValueError("calibration points are not negative")
        points.append([round(x, 2), round(y, 1)])
    if len(points) > MAX_BLOCKS:
        raise ValueError(f"at most {MAX_BLOCKS} calibration points")
    if points:
        out["points"] = sorted(points)
    if source == "sensor" and not out.get("sensor"):
        raise ValueError("a sensor source needs a sensor")
    if source == "power" and not (out.get("power") and points):
        raise ValueError("a power curve needs a power sensor and points")
    if source == "level" and not points:
        raise ValueError("a speed curve needs points")
    if source == "fixed" and "flow" not in out:
        raise ValueError("a fixed flow needs a value")
    if raw.get("unit"):
        # Part of a ventilation unit that balances itself: left out of the
        # pressure balance's surplus (it would chase its own setpoint).
        out["unit"] = True
    if raw.get("room"):
        out["room"] = str(raw["room"])
        direction = str(raw.get("direction") or "exhaust")
        if direction not in DIRECTIONS:
            raise ValueError(f"unknown direction {direction}")
        out["direction"] = direction
    return out


def device_flow(
    conf: Mapping[str, Any],
    *,
    on: bool | None,
    sensor: float | None = None,
    power: float | None = None,
    level: float | None = None,
) -> tuple[float | None, str]:
    """m³/h a device moves now, and how it was found."""
    source = conf.get("source", "fixed")
    fixed = conf.get("flow")
    if source == "sensor":
        if sensor is not None:
            return max(sensor, 0.0), "sensor"
        return (0.0, "off") if on is False else (None, "sensor unavailable")
    if on is False:
        return 0.0, "off"
    if source == "power" and power is not None:
        flow = interpolate(conf.get("points") or [], power)
        if flow is not None:
            return flow, f"curve at {power:.0f} W"
    if source == "level" and level is not None:
        flow = interpolate(conf.get("points") or [], level)
        if flow is not None:
            return flow, f"curve at {level:.0f} %"
    if fixed is not None and on:
        return float(fixed), "fixed"
    if on is None:
        return None, "state unknown"
    return None, "no flow known"


@dataclass(frozen=True)
class Link:
    a: str
    b: str  # room id or "outside"
    k: float  # m³/h at 1 Pa
    n: float


def opening_k(area: float) -> float:
    """m³/h at 1 Pa through an opening of ``area`` m² (orifice, n = 0.5)."""
    return CD * area * math.sqrt(2.0 / RHO) * 3600.0


def envelope_k(n50: float, volume: float) -> float:
    """m³/h at 1 Pa of an envelope of ``volume`` m³ at an air change n50."""
    return n50 * volume / 50.0**N_ENVELOPE


def _flow(k: float, n: float, dp: float) -> tuple[float, float]:
    """Flow from the high to the low side and its derivative."""
    mag = abs(dp)
    flow = k * mag**n
    deriv = k * n * max(mag, 0.01) ** (n - 1)
    return (flow if dp >= 0 else -flow), deriv


def solve(
    rooms: Sequence[str],
    net: Mapping[str, float],
    links: Sequence[Link],
    *,
    iterations: int = 60,
) -> dict[str, float]:
    """Pressure (Pa against outside) of every room so that air balances.

    ``net``: m³/h blown into each room by fans (supply +, exhaust −).
    """
    index = {r: i for i, r in enumerate(rooms)}
    size = len(rooms)
    if not size:
        return {}
    p = [0.0] * size
    for _ in range(iterations):
        # Residual: what flows in by fans minus what leaves through links.
        res = [float(net.get(r, 0.0)) for r in rooms]
        jac = [[0.0] * size for _ in range(size)]
        for link in links:
            ia = index.get(link.a)
            ib = index.get(link.b)
            if ia is None:
                continue
            pb = p[ib] if ib is not None else 0.0
            flow, d = _flow(link.k, link.n, p[ia] - pb)
            res[ia] -= flow
            jac[ia][ia] += d
            if ib is not None:
                res[ib] += flow
                jac[ib][ib] += d
                jac[ia][ib] -= d
                jac[ib][ia] -= d
        if max(abs(x) for x in res) < 0.05:
            break
        step = _gauss(jac, res)
        if step is None:
            break
        # Damped Newton: power laws overshoot near zero.
        biggest = max(abs(s) for s in step) or 1.0
        scale = min(1.0, 20.0 / biggest)
        p = [pi + si * scale for pi, si in zip(p, step, strict=True)]
    return {r: p[i] for r, i in index.items()}


def _gauss(a: list[list[float]], b: list[float]) -> list[float] | None:
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-12:
            return None
        m[col], m[piv] = m[piv], m[col]
        for r in range(n):
            if r != col and m[r][col]:
                f = m[r][col] / m[col][col]
                for c in range(col, n + 1):
                    m[r][c] -= f * m[col][c]
    return [m[i][n] / m[i][i] for i in range(n)]


def link_flows(pressures: Mapping[str, float], links: Sequence[Link]) -> list[dict[str, Any]]:
    """Air through every link at the solved pressures (from -> to, m³/h)."""
    out = []
    for link in links:
        pa = pressures.get(link.a, 0.0)
        pb = pressures.get(link.b, 0.0) if link.b != "outside" else 0.0
        flow, _ = _flow(link.k, link.n, pa - pb)
        if abs(flow) < 1.0:
            continue
        src, dst = (link.a, link.b) if flow > 0 else (link.b, link.a)
        out.append({"from": src, "to": dst, "flow": round(abs(flow))})
    return out


# --- Measured pressures -----------------------------------------------------


@dataclass
class Zeroing:
    """Offsets of barometers (hPa) and differential sensors (Pa)."""

    offsets: dict[str, float] = field(default_factory=dict)
    calm_since: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"offsets": self.offsets, "calm_since": self.calm_since}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> Zeroing:
        data = data or {}
        return cls(dict(data.get("offsets") or {}), data.get("calm_since"))


def zero(
    state: Zeroing,
    now: float,
    calm: bool,
    barometers: Mapping[str, float | None],
    reference: float | None,
    diffs: Mapping[str, float | None],
) -> bool:
    """Learn offsets while calm; True when they were updated."""
    if not calm:
        state.calm_since = None
        return False
    if state.calm_since is None:
        state.calm_since = now
    if now - state.calm_since < CALM_MINUTES * 60:
        return False
    known = {k: v for k, v in barometers.items() if v is not None}
    ref = reference
    if ref is None and len(known) >= 2:
        ref = sum(known.values()) / len(known)
    changed = False
    if ref is not None:
        for key, value in known.items():
            old = state.offsets.get(key)
            new = value - ref
            state.offsets[key] = new if old is None else old + (new - old) * ZERO_WEIGHT
            changed = True
    for key, value in diffs.items():
        if value is None:
            continue
        old = state.offsets.get(key)
        state.offsets[key] = value if old is None else old + (value - old) * ZERO_WEIGHT
        changed = True
    return changed


def measured(
    state: Zeroing,
    barometers: Mapping[str, float | None],
    reference: float | None,
) -> dict[str, float]:
    """Pa against the reference (outside, else the house mean) per barometer."""
    known = {k: v for k, v in barometers.items() if v is not None and k in state.offsets}
    if not known:
        return {}
    corrected = {k: v - state.offsets[k] for k, v in known.items()}
    ref = reference
    if ref is None:
        if len(corrected) < 2:
            return {}
        ref = sum(corrected.values()) / len(corrected)
    return {k: (v - ref) * 100.0 for k, v in corrected.items()}


def learn_leakage(
    current: float | None, estimate: float, net: float, dp: float | None
) -> float | None:
    """A new house leakage (m³/h at 1 Pa) from a measured house pressure."""
    if dp is None or abs(dp) < LEARN_MIN_PA or abs(net) < LEARN_MIN_FLOW or net * dp <= 0:
        return current
    value = abs(net) / abs(dp) ** N_ENVELOPE
    value = min(max(value, estimate * 0.2), estimate * 5.0)
    if current is None:
        return value
    return current + (value - current) * LEARN_WEIGHT


# --- Pressure balance ---------------------------------------------------------


@dataclass(frozen=True)
class BalancePlan:
    active: bool
    deficit: float  # m³/h of supply missing (0 when balanced)
    fans: tuple[str, ...]  # supply fans to run
    unit_setpoint: float | None
    preset: str | None
    reason: str


PRESSURE_DEAD_BAND = 0.5  # Pa a target must be passed before its fans stop


def pressure_goal(target: float, holding: bool) -> float:
    """The pressure a room must reach: past the target by a dead band while
    its fans already run for it, so noisy readings do not toggle them."""
    if not holding:
        return target
    band = max(PRESSURE_DEAD_BAND, 0.1 * abs(target))
    return target - band if target < 0 else target + band


def plan_balance(
    *,
    net: float | None,
    helpers: Sequence[tuple[str, float]],
    threshold: float,
    was_active: bool,
    unit_base: float | None = None,
    unit_min: float | None = None,
    unit_max: float | None = None,
    preset: str | None = None,
) -> BalancePlan:
    """Supply to add when exhaust outweighs supply (``net`` without the helpers)."""
    if net is None:
        return BalancePlan(False, 0.0, (), unit_base, None, "air balance unknown")
    deficit = max(0.0, -net)  # never -0
    # Hysteresis: start above the threshold, stop below half of it.
    active = deficit > threshold or (was_active and deficit > threshold / 2)
    if not active:
        return BalancePlan(
            False, 0.0, (), unit_base, None, f"balanced (exhaust surplus {deficit:.0f} m³/h)"
        )
    chosen: list[str] = []
    left = deficit
    for entity, flow in helpers:
        if left <= 0:
            break
        if flow > 0:
            chosen.append(entity)
            left -= flow
    setpoint = unit_base
    if unit_base is not None and left > 0:
        setpoint = unit_base + left
        if unit_max is not None:
            setpoint = min(setpoint, unit_max)
        if unit_min is not None:
            setpoint = max(setpoint, unit_min)
        left -= setpoint - unit_base
    parts = [f"exhaust outweighs supply by {deficit:.0f} m³/h"]
    if chosen:
        parts.append(f"{len(chosen)} supply fan(s) on")
    if setpoint is not None and unit_base is not None and setpoint != unit_base:
        parts.append(f"unit {setpoint:.0f} m³/h")
    if preset:
        parts.append(f"unit preset {preset}")
    if left > 1:
        parts.append(f"{left:.0f} m³/h still missing")
    return BalancePlan(True, deficit, tuple(chosen), setpoint, preset, "; ".join(parts))
