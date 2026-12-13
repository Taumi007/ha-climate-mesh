"""Automatic choice between heating, cooling and doing nothing.

Rules (from the requirements):

* cold outside and cold inside           -> heat
* cold outside and too warm inside       -> idle: the walls and a window
  cool the room for free
* warm outside and too warm inside       -> cool (after free cooling, which
  comes in a later phase)
* inside within the comfort band         -> idle

"Cold outside" means the outdoor temperature is below the lower setpoint
minus a margin, i.e. the envelope loses heat. Hysteresis keeps the decision
from flapping at the band edges.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Demand(StrEnum):
    HEAT = "heat"
    COOL = "cool"
    IDLE = "idle"


@dataclass(slots=True, frozen=True)
class ModeInputs:
    room: float
    outdoor: float
    heat_setpoint: float
    cool_setpoint: float


@dataclass(slots=True, frozen=True)
class ModeDecision:
    demand: Demand
    reason: str


def decide(
    inputs: ModeInputs,
    previous: Demand = Demand.IDLE,
    *,
    hysteresis: float = 0.3,
    outdoor_margin: float = 2.0,
) -> ModeDecision:
    """Return the demand for one room."""
    room, outdoor = inputs.room, inputs.outdoor
    heat_sp, cool_sp = inputs.heat_setpoint, inputs.cool_setpoint

    # Keep the previous demand until the room is past the setpoint again.
    if previous is Demand.HEAT and room < heat_sp + hysteresis:
        return ModeDecision(Demand.HEAT, "heating until the setpoint is reached")
    if previous is Demand.COOL and room > cool_sp - hysteresis:
        return ModeDecision(Demand.COOL, "cooling until the setpoint is reached")

    if room < heat_sp - hysteresis:
        return ModeDecision(Demand.HEAT, "room below heating setpoint")

    if room > cool_sp + hysteresis:
        if outdoor < room - outdoor_margin:
            return ModeDecision(
                Demand.IDLE,
                "room too warm, but outside is cooler: losses through the "
                "envelope cool it for free",
            )
        return ModeDecision(Demand.COOL, "room and outside too warm")

    return ModeDecision(Demand.IDLE, "within comfort band")
