"""Sun ahead: set the heating circuit back before a sunny spell.

A floor or ceiling heating stores its heat in the screed: it keeps giving
heat for hours after the water is turned down (τ ≈ 3 h for wet screed).
A sunny morning then overheats the rooms, although the controller switches
off on its outdoor sensor: by then the floor is still full of heat.

Turning down ahead of the sun by the clock fails on a grey day: the floor
is cold when the sun does not come. So this looks at the forecast every
hour instead (``core/forecast.py``: sun through each room's windows by the
cloud cover, the room's loss to outside):

* a room *coasts* when, within ``lead`` hours, a spell of at least
  ``MIN_RUN`` hours starts in which the sun brings more than the room
  loses, and that spell brings back at least what the room loses until it
  starts;
* the circuit is set back once a room coasts, all rooms are near their
  setpoint (``MARGIN``) and none is cold;
* it heats again ``lead`` hours before the spell ends (the floor needs
  that long to warm up for the evening), at once when the forecast no
  longer shows the spell, and when any room falls ``SAFETY`` below its
  setpoint.

Pure Python: the coordinator passes plain numbers and does the calls.
"""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_LEAD = 3.0  # h, the screed's time constant
MIN_RUN = 2  # h of sun surplus that make a spell
MARGIN = 0.3  # K below the setpoint that still allow to start coasting
SAFETY = 0.7  # K below the setpoint: heat again whatever the forecast says
DRIFT = 1.0  # h the spell may move later once coasting (forecast updates)
DEFAULT_PRESET = "setback"
CALL_EVERY = 600.0  # s between two calls to the controller


@dataclass(slots=True, frozen=True)
class Room:
    name: str
    temperature: float | None
    setpoint: float | None
    # W per forecast hour (hour 0 = the current one): sun minus loss;
    # empty when the room has no windows or no model.
    net: tuple[float, ...] = ()


@dataclass(slots=True, frozen=True)
class Advice:
    coast: bool
    reason: str
    rooms: tuple[str, ...] = ()
    start: int | None = None  # hours from now until the spell starts
    end: int | None = None  # hours from now until it ends


def _spell(net: tuple[float, ...]) -> tuple[int, int, float, float] | None:
    """First sun spell: start hour, length, surplus Wh, loss Wh before it."""
    start = next((i for i, w in enumerate(net) if w > 0), None)
    if start is None:
        return None
    length = 0
    surplus = 0.0
    for w in net[start:]:
        if w <= 0:
            break
        length += 1
        surplus += w
    before = -sum(w for w in net[:start] if w < 0)
    return start, length, surplus, before


def plan(rooms: list[Room], *, lead: float = DEFAULT_LEAD, active: bool = False) -> Advice:
    """Whether the circuit should be set back now, with the reason."""
    sunny = [r for r in rooms if r.net]
    if not sunny:
        return Advice(False, "no sun forecast: enter the windows of the rooms on the plan")
    for r in rooms:
        if (
            r.temperature is not None
            and r.setpoint is not None
            and r.temperature < r.setpoint - SAFETY
        ):
            return Advice(
                False, f"{r.name} is {r.setpoint - r.temperature:.1f} K below its setpoint"
            )
    reach = lead + (DRIFT if active else 0.0)
    coasting: list[str] = []
    starts: list[int] = []
    ends: list[int] = []
    best: tuple[int, int] | None = None
    for r in sunny:
        spell = _spell(r.net)
        if spell is None:
            continue
        start, length, surplus, before = spell
        if best is None or start < best[0]:
            best = (start, start + length)
        if length < MIN_RUN or surplus < before:
            continue
        if start > reach or start + length - lead <= 0:
            continue  # too far ahead, or the floor must warm up for the evening
        coasting.append(r.name)
        starts.append(start)
        ends.append(start + length)
    if not coasting:
        if best is None:
            return Advice(False, "no sunny spell in the forecast")
        return Advice(
            False,
            f"sun in {best[0]} h for {best[1] - best[0]} h: too far ahead, too short "
            "or not enough to make up for the cooling",
            start=best[0],
            end=best[1],
        )
    if not active:
        for r in rooms:
            cold = r.temperature is not None and r.setpoint is not None
            if cold and r.temperature < r.setpoint - MARGIN:
                return Advice(
                    False,
                    f"sun ahead for {', '.join(coasting)}, but {r.name} is "
                    f"{r.setpoint - r.temperature:.1f} K below its setpoint",
                    tuple(coasting),
                    min(starts),
                    max(ends),
                )
    start, end = min(starts), max(ends)
    return Advice(
        True,
        f"sun from in {start} h to in {end} h warms {', '.join(coasting)}: "
        f"the floor's stored heat bridges the time until then",
        tuple(coasting),
        start,
        end,
    )
