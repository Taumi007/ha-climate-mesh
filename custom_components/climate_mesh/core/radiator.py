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


def share_of_meter(weight: float, total_weight: float, meter_power: float) -> float:
    """Share of the meter's power for one radiator (nominal-share method)."""
    if weight <= 0 or total_weight <= 0 or meter_power <= 0:
        return 0.0
    return meter_power * weight / total_weight
