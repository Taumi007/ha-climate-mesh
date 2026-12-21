"""Radiator heat output estimation.

Two methods, both derived from the original ``configuration_pack_radiators``:

* **EN 442 (physical)** — when the heating circuit's flow and return
  temperatures are known, the output of a fully open radiator follows

      Q = Q_n * (ΔT_log / ΔT_log,n) ^ n

  with the logarithmic mean excess temperature ΔT_log and the radiator
  exponent n (≈1.3 for panel radiators, 1.2–1.4 in general). The valve
  opening scales that output. The rating point Q_n is EN 442's 75/65/20 °C
  unless configured otherwise.

* **Nominal share (fallback)** — weight = Q_n * valve; the district heating
  meter's measured power is split between radiators by weight. This is what
  the old YAML pack did. It is only correct when *every* radiator on the
  circuit is known, so the hub reports the share of covered rooms.

The valve opening of a Tado V3 is not a linear flow characteristic, but
over hours the mean error is small and the meter calibration absorbs it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

EN442_FLOW = 75.0
EN442_RETURN = 65.0
EN442_ROOM = 20.0
DEFAULT_EXPONENT = 1.3


def log_mean_excess(flow: float, ret: float, room: float) -> float | None:
    """Logarithmic mean excess temperature in K, or None if not heating."""
    d_in = flow - room
    d_out = ret - room
    if d_in <= 0 or d_out <= 0:
        return None
    if math.isclose(d_in, d_out, rel_tol=1e-6):
        return d_in
    return (d_in - d_out) / math.log(d_in / d_out)


@dataclass(slots=True, frozen=True)
class Radiator:
    """A radiator's rating."""

    nominal_power: float  # W at the rating point
    exponent: float = DEFAULT_EXPONENT
    rated_flow: float = EN442_FLOW
    rated_return: float = EN442_RETURN
    rated_room: float = EN442_ROOM

    @property
    def rated_excess(self) -> float:
        excess = log_mean_excess(self.rated_flow, self.rated_return, self.rated_room)
        assert excess is not None
        return excess

    def full_output(self, flow: float, ret: float, room: float) -> float:
        """Output in W with the valve fully open, at the given temperatures."""
        excess = log_mean_excess(flow, ret, room)
        if excess is None:
            return 0.0
        return self.nominal_power * (excess / self.rated_excess) ** self.exponent

    def output(self, valve: float, flow: float, ret: float, room: float) -> float:
        """Estimated output in W; ``valve`` is the opening 0..1."""
        valve = min(max(valve, 0.0), 1.0)
        return valve * self.full_output(flow, ret, room)

    def weight(self, valve: float) -> float:
        """Weight for the nominal-share method."""
        return self.nominal_power * min(max(valve, 0.0), 1.0)


def combined(radiators: list[Radiator]) -> Radiator | None:
    """Several radiators on one valve as one: outputs add up.

    The exponent is the output-weighted mean; for radiators of one kind
    (all panels: 1.3) that is exact, otherwise it is off by a few percent
    far from the rating point only.
    """
    total = sum(r.nominal_power for r in radiators)
    if total <= 0:
        return None
    exponent = sum(r.nominal_power * r.exponent for r in radiators) / total
    return Radiator(nominal_power=total, exponent=exponent)


def share_of_meter(weight: float, total_weight: float, meter_power: float) -> float:
    """Share of the meter's power for one radiator (nominal-share method)."""
    if weight <= 0 or total_weight <= 0 or meter_power <= 0:
        return 0.0
    return meter_power * weight / total_weight


# --- Manual thermostatic heads ------------------------------------------------
#
# A thermostatic head (Danfoss RA, Heimeier, Oventrop ...) is a proportional
# controller: its wax or liquid element closes the valve as the air around it
# warms. The scale maps to a room temperature; the valve is rated (EN 215) at a
# proportional band of 2 K, so it is fully open 2 K below the set point and
# closed at the set point. Level 0 is the frost mark "*".

HEAD_SETPOINTS: tuple[tuple[float, float], ...] = (
    (0.0, 7.0),
    (1.0, 12.0),
    (2.0, 16.0),
    (3.0, 20.0),
    (4.0, 24.0),
    (5.0, 28.0),
)
HEAD_BAND = 2.0


def head_setpoint(level: float) -> float:
    """Room temperature in °C a thermostatic head holds at ``level`` (0-5)."""
    points = HEAD_SETPOINTS
    level = min(max(level, points[0][0]), points[-1][0])
    for (l0, t0), (l1, t1) in zip(points, points[1:], strict=False):
        if level <= l1:
            return t0 + (t1 - t0) * (level - l0) / (l1 - l0)
    return points[-1][1]


def head_opening(level: float, room: float, band: float = HEAD_BAND) -> float:
    """Valve opening 0..1 of a thermostatic head at ``level`` in a room at ``room`` °C."""
    return min(max((head_setpoint(level) - room) / band, 0.0), 1.0)


# --- Advice for radiators set by hand ------------------------------------------

BACKUP_OFFSET = 1.0  # K below the target when a split heats more cheaply
VALVE_GAIN = 20.0  # % more opening per K the room is below its target


@dataclass(slots=True, frozen=True)
class Advice:
    """What to set a hand-operated radiator to, and why."""

    value: float  # head level 0-5 or valve opening in %
    target: float  # room temperature the advice aims at, °C
    key: str  # "target", "backup", "open", "close", "keep"
    reason: str


def head_level_for(temperature: float) -> float:
    """The head level (in half steps) that holds ``temperature``."""
    points = HEAD_SETPOINTS
    temperature = min(max(temperature, points[0][1]), points[-1][1])
    for (l0, t0), (l1, t1) in zip(points, points[1:], strict=False):
        if temperature <= t1:
            level = l0 + (l1 - l0) * (temperature - t0) / (t1 - t0)
            return round(level * 2) / 2
    return points[-1][0]


def advise_head(comfort: float, *, backup: bool) -> Advice:
    """Head level for the room's comfort target; lower when a split is cheaper."""
    target = comfort - BACKUP_OFFSET if backup else comfort
    level = head_level_for(target)
    holds = head_setpoint(level)
    if backup:
        reason = (
            f"split heat is cheaper: level {level:g} (about {holds:.0f} °C) keeps the "
            f"radiator as a backup {BACKUP_OFFSET:g} K below the {comfort:g} °C target"
        )
        return Advice(level, target, "backup", reason)
    reason = f"level {level:g} holds about {holds:.0f} °C, the {comfort:g} °C comfort target"
    return Advice(level, target, "target", reason)


def advise_valve(
    current: float | None, room: float | None, comfort: float, *, backup: bool
) -> Advice | None:
    """Valve opening in % (steps of 10) that moves the room towards its target."""
    target = comfort - BACKUP_OFFSET if backup else comfort
    if room is None:
        return None
    base = 50.0 if current is None else current
    value = min(max(round((base + VALVE_GAIN * (target - room)) / 10) * 10, 0.0), 100.0)
    if current is not None and abs(value - current) < 10:
        return Advice(current, target, "keep", f"{room:.1f} °C is close to {target:g} °C")
    if value > base:
        reason = f"{room:.1f} °C is below {target:g} °C: open to {value:.0f} %"
        return Advice(value, target, "open", reason)
    if value < base:
        reason = f"{room:.1f} °C is above {target:g} °C: close to {value:.0f} %"
        return Advice(value, target, "close", reason)
    return Advice(value, target, "keep", f"{room:.1f} °C is close to {target:g} °C")
