"""Air-to-air heat pump (split unit) efficiency estimate.

A Carnot-fraction model; the efficiency η starts at a typical value and is
replaced by the one learned for the split (``core/cop_model.py``):

    COP = η * T_hot / (T_hot - T_cold)

with the condensing temperature some kelvin above the room and the
evaporating temperature some kelvin below outside. η≈0.4–0.5 for modern
inverter splits. The result is capped to a plausible range.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

KELVIN = 273.15
# Where a data-sheet SCOP is read on the curve (average climate, EN 14825).
SCOP_ROOM, SCOP_OUTDOOR = 20.0, 5.0
ETA_PRIOR_MIN, ETA_PRIOR_MAX = 0.25, 0.7
# A portable (single-hose) unit cools far worse than a split: its condenser
# sits in the room and the air it blows out is replaced by warm outside air
# through gaps. Typical data sheets give EER ≈ 2.5–2.7 at 35 °C / 27 °C,
# which is this Carnot fraction.
PORTABLE_EFFICIENCY = 0.28


@dataclass(slots=True, frozen=True)
class HeatPumpModel:
    """Parameters of the Carnot-fraction model."""

    carnot_efficiency: float = 0.45
    condenser_lift: float = 15.0  # K above the room (heating)
    evaporator_drop: float = 8.0  # K below outdoor air (heating)
    cop_min: float = 1.0
    cop_max: float = 6.0

    def cop_heating(self, room: float, outdoor: float) -> float:
        return self._clamp(self.carnot_efficiency * self.carnot_heating(room, outdoor))

    def carnot_heating(self, room: float, outdoor: float) -> float:
        """The ideal heating COP (η = 1, not capped) the learned η scales."""
        hot = room + self.condenser_lift + KELVIN
        cold = outdoor - self.evaporator_drop + KELVIN
        return hot / max(hot - cold, 1.0)

    def with_scop(self, scop: float | None) -> HeatPumpModel:
        """The model whose η matches a data-sheet SCOP (None: unchanged).

        The SCOP (EN 14825, average climate) is the season's heat per
        electricity. It is read as the COP at the season's energy-weighted
        mean outdoor temperature, about +5 °C, with the room at 20 °C; part
        load and defrosts are in it, so it stands for the whole season.
        """
        if not scop or scop <= 0:
            return self
        eta = scop / self.carnot_heating(SCOP_ROOM, SCOP_OUTDOOR)
        return replace(
            self, carnot_efficiency=round(min(max(eta, ETA_PRIOR_MIN), ETA_PRIOR_MAX), 3)
        )

    def with_efficiency(self, efficiency: float | None) -> HeatPumpModel:
        """The same model with a learned Carnot fraction (None: unchanged)."""
        return self if efficiency is None else replace(self, carnot_efficiency=efficiency)

    def cop_cooling(self, room: float, outdoor: float) -> float:
        """Cooling COP (EER): heat removed per electrical energy.

        The condenser rejects heat to the warmer of room and outdoor air (a
        cool night outside does not make it colder than the room it sits in
        or next to).
        """
        cold = room - self.evaporator_drop + KELVIN
        hot = max(room, outdoor) + self.condenser_lift + KELVIN
        return self._clamp(self.carnot_efficiency * cold / max(hot - cold, 1.0))

    def _clamp(self, cop: float) -> float:
        return min(max(cop, self.cop_min), self.cop_max)


# A split's own electronics draw some watts even when the compressor is off.
STANDBY_THRESHOLD_W = 30.0


def thermal_power(electric_power: float, cop: float) -> float:
    """Delivered heat (or removed heat) in W from the measured electrical power."""
    if electric_power <= STANDBY_THRESHOLD_W:
        return 0.0
    return electric_power * cop
