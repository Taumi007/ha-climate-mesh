"""Surface heating and cooling: underfloor and ceiling circuits.

Output (EN 1264, heating)
    q = K_H · ΔT_H ^ 1.1          W/m²

with the logarithmic mean excess of the water over the room ΔT_H and the
circuit's characteristic K_H. K_H falls with the floor covering's thermal
resistance R_λ,B: about 7 W/(m²·K^1.1) on tiles at 10 cm pipe spacing,
``1 / (1/K_0 + R)`` under a covering. The surface may not get warmer than
29 °C in rooms people stand in (33 °C in a bathroom, 35 °C at the edges),
which caps the output by the base curve

    q_max = 8.92 · (θ_F,max − θ_i) ^ 1.1   W/m².

A ceiling heats with K ≈ 4.5 (the warm air stays at the top) and cools
with K ≈ 6.5 at exponent 1.0; a floor cools with K ≈ 4 at most.

Inertia
    The screed (or plaster of a ceiling) stores the heat: the output
    follows the water with a first-order lag, τ ≈ 3 h for 65 mm wet screed,
    in proportion to its thickness, about 1 h for a ceiling. ``lag`` keeps
    that state.

Control
    The circuit's actuator is a thermal valve, open or shut. Either Home
    Assistant switches it by SlowPWM (``core/heater_pid.py``) with a long
    period (30 min), or it hands a duty in percent to a number entity, and
    the ESP (ESPHome ``slow_pwm`` output) does the timing itself (example in
    ``docs/esphome-floor-heating.yaml``). The duty comes from a slow PI
    controller around the setpoint plus a feed-forward from the room's
    heat loss and the circuit's full output now.

Systems
    Underfloor and ceiling heating are two systems of their own, each with
    its section in the room (``floor_heating``, ``ceiling_heating``) and its
    own control settings (``DEFAULTS``). They start out alike; either can be
    tuned without touching the other. ``split_sections`` moves rooms saved
    before the split (one section with a ``kind`` and an optional second
    one) to the two sections.

Cooling
    Only with the dew point in mind: the water (and so the surface) must
    stay ``DEW_MARGIN`` above the room's dew point, or condensate forms.
    Without a flow temperature or without the dew point, no cooling.

Pure Python.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

FLOOR, CEILING = "floor", "ceiling"
KINDS = (FLOOR, CEILING)

# Room sections of the two systems, and the ones used before the split.
SECTIONS: dict[str, str] = {FLOOR: "floor_heating", CEILING: "ceiling_heating"}
LEGACY_SECOND = "floor_heating_2"
LEGACY_KIND = "kind"

# Thermal resistance of the covering, m²K/W (EN 1264-2 typical values).
COVERINGS: dict[str, float] = {
    "tiles": 0.0,
    "stone": 0.01,
    "vinyl": 0.025,
    "laminate": 0.07,
    "parquet": 0.10,
    "carpet": 0.15,
}
K0_FLOOR = 7.0  # W/(m²·K^1.1), bare screed or tiles, 10 cm spacing
K_CEILING_HEAT = 4.5
K_CEILING_COOL = 6.5
K_FLOOR_COOL = 4.0
EXPONENT_HEAT = 1.1
EXPONENT_COOL = 1.0
BASE_CURVE = 8.92  # W/(m²·K^1.1), surface to room
MAX_SURFACE = 29.0  # °C, rooms people stand in
MAX_SURFACE_CEILING = 30.0  # °C; warmer feels like a hot head
DEW_MARGIN = 1.0  # K above the room's dew point
SCREED_MM = 65.0
TAU_SCREED = 3.0  # h for 65 mm wet screed
TAU_CEILING = 1.0  # h

# Slow PI around the setpoint: full output 4 K below, the integral closes a
# steady offset over the better part of a day.
KP = 0.25  # duty per K
TI = 6 * 3600.0  # s
PERIOD = 30.0  # min, SlowPWM of a thermal actuator
MIN_CYCLE = 5.0  # min
DUTY_STEP = 5  # %, what is sent to an ESP (fewer writes)


@dataclass(slots=True, frozen=True)
class Tuning:
    """Control settings of one system (each room may override them)."""

    kp: float  # duty per K
    ti_h: float  # integral time, h
    period: float  # min, SlowPWM
    min_cycle: float  # min


# The same for both for now; tune one without the other here or per room.
DEFAULTS: dict[str, Tuning] = {
    FLOOR: Tuning(kp=KP, ti_h=TI / 3600.0, period=PERIOD, min_cycle=MIN_CYCLE),
    CEILING: Tuning(kp=KP, ti_h=TI / 3600.0, period=PERIOD, min_cycle=MIN_CYCLE),
}


def tuning(kind: str, conf: Mapping[str, Any]) -> Tuning:
    """A system's control settings: the room's own, else the system default."""
    base = DEFAULTS.get(kind, DEFAULTS[FLOOR])

    def pick(key: str, default: float) -> float:
        value = conf.get(key)
        return float(value) if isinstance(value, int | float) and value > 0 else default

    return Tuning(
        kp=pick("kp", base.kp),
        ti_h=pick("integral_time", base.ti_h),
        period=pick("pwm_period", base.period),
        min_cycle=pick("min_cycle", base.min_cycle),
    )


def split_sections(room: Mapping[str, Any]) -> dict[str, Any] | None:
    """Room data with the old surface sections moved to the two systems.

    Before the split a room had ``floor_heating`` with a ``kind`` (floor or
    ceiling) and maybe ``floor_heating_2`` (a ceiling by default). Returns
    None when there is nothing to move.
    """
    first = dict(room.get(SECTIONS[FLOOR]) or {})
    second = dict(room.get(LEGACY_SECOND) or {})
    has_ceiling = SECTIONS[CEILING] in room
    if LEGACY_SECOND not in room and LEGACY_KIND not in first:
        return None
    out = dict(room)
    out.pop(LEGACY_SECOND, None)
    if has_ceiling:
        first.pop(LEGACY_KIND, None)
        out[SECTIONS[FLOOR]] = first
        return out
    slots: dict[str, dict[str, Any]] = {}
    for conf, default in ((first, FLOOR), (second, CEILING)):
        if not any(v not in (None, "", [], {}) for k, v in conf.items() if k != LEGACY_KIND):
            continue
        kind = conf.pop(LEGACY_KIND, None) or default
        if kind not in KINDS:
            kind = default
        if kind in slots:  # two of a kind: the second takes the other slot
            kind = CEILING if kind == FLOOR else FLOOR
        slots[kind] = conf
    out[SECTIONS[FLOOR]] = slots.get(FLOOR, {})
    if CEILING in slots:
        out[SECTIONS[CEILING]] = slots[CEILING]
    return out


def k_heat(kind: str, covering: str | None) -> float:
    """The circuit's characteristic K_H for heating."""
    if kind == CEILING:
        return K_CEILING_HEAT
    r = COVERINGS.get(covering or "tiles", 0.0)
    return 1.0 / (1.0 / K0_FLOOR + r)


def log_mean_excess(flow: float, ret: float, room: float) -> float | None:
    """ΔT_H of heating water over the room in K (None: it does not heat)."""
    d_in, d_out = flow - room, ret - room
    if d_in <= 0 or d_out <= 0:
        return None
    if math.isclose(d_in, d_out, rel_tol=1e-6):
        return d_in
    return (d_in - d_out) / math.log(d_in / d_out)


def max_heat_flux(kind: str, room: float, max_surface: float | None = None) -> float:
    """Most a surface may give, W/m², from its surface temperature limit."""
    limit = max_surface or (MAX_SURFACE_CEILING if kind == CEILING else MAX_SURFACE)
    if limit <= room:
        return 0.0
    return BASE_CURVE * (limit - room) ** EXPONENT_HEAT


@dataclass(slots=True, frozen=True)
class Circuit:
    kind: str
    area: float  # m² of laid surface
    covering: str | None = None
    screed_mm: float | None = None
    max_surface: float | None = None

    @property
    def tau_h(self) -> float:
        if self.kind == CEILING:
            return TAU_CEILING
        return TAU_SCREED * (self.screed_mm or SCREED_MM) / SCREED_MM

    def full_heat(self, flow: float, ret: float | None, room: float) -> float:
        """Heat in W with the valve open all the time, at these temperatures."""
        if ret is None:
            ret = flow - 5.0  # a typical spread for surface heating
        excess = log_mean_excess(flow, ret, room)
        if excess is None:
            return 0.0
        q = k_heat(self.kind, self.covering) * excess**EXPONENT_HEAT
        return min(q, max_heat_flux(self.kind, room, self.max_surface)) * self.area

    def full_cool(self, flow: float, ret: float | None, room: float) -> float:
        """Cooling in W (positive) with the valve open, at these temperatures."""
        if ret is None:
            ret = flow + 3.0
        mean = (flow + ret) / 2.0
        if mean >= room:
            return 0.0
        k = K_CEILING_COOL if self.kind == CEILING else K_FLOOR_COOL
        return k * (room - mean) ** EXPONENT_COOL * self.area


def required_flow(
    circuit: Circuit, need: float, room: float, *, spread: float = 5.0, max_flow: float = 60.0
) -> float | None:
    """Lowest flow at which the surface, open all the time, gives ``need`` W.

    None when even ``max_flow`` is not enough (the surface is too small or
    its surface temperature limit caps it); the room's own temperature when
    it needs nothing.
    """
    if need <= 0:
        return round(room, 1)
    if circuit.full_heat(max_flow, max_flow - spread, room) < need:
        return None
    lo, hi = room, max_flow
    for _ in range(40):
        mid = (lo + hi) / 2.0
        if circuit.full_heat(mid, mid - spread, room) >= need:
            hi = mid
        else:
            lo = mid
    return round(hi, 1)


def lag(state: dict, now: float, target: float, tau_h: float) -> float:
    """The output now, following ``target`` (W) through the screed's lag."""
    last, out = state.get("t"), state.get("out")
    if last is None or out is None or now <= last:
        state["t"], state["out"] = now, out if out is not None else 0.0
        return state["out"]
    dt_h = min(now - last, 6 * 3600.0) / 3600.0
    out += (target - out) * (1.0 - math.exp(-dt_h / max(tau_h, 0.1)))
    state["t"], state["out"] = now, out
    return out


def cooling_blocked(
    flow: float | None, dew_point: float | None, *, margin: float = DEW_MARGIN
) -> str | None:
    """Why the circuit must not cool now (None: it may)."""
    if dew_point is None:
        return "dew point unknown"
    if flow is None:
        return "flow temperature unknown"
    if flow < dew_point + margin:
        return f"flow {flow:.1f} °C below dew point {dew_point:.1f} °C + {margin:g} K"
    return None


def feed_forward(loss: float | None, full: float | None) -> float:
    """Share of the time the valve must be open to cover ``loss`` (W)."""
    if not loss or not full or full <= 0 or loss <= 0:
        return 0.0
    return min(loss / full, 1.0)


def percent(duty: float) -> int:
    """Duty as the percentage sent to an ESP, in steps of ``DUTY_STEP``."""
    return int(round(min(max(duty, 0.0), 1.0) * 100 / DUTY_STEP) * DUTY_STEP)
