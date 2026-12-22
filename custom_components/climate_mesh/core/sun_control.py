"""The sun in the control: wait for it, and count it in a preheat.

Two decisions use the sun that comes through a room's windows (W, see
``core/solar.py``): measured now (light sensor or windows) and forecast
hour by hour (cloud cover of the weather forecast).

* Sun hold: a room a little below its setpoint (at most ``MAX_BEHIND``)
  does not start its split or electric heater when the sun already covers
  the room's heat loss now and is forecast to do so over the next
  ``HORIZON`` hours, and the surplus warms the room back within that time.
  The radiator is left to its thermostat (the sun closes the valve).
* Preheat: the warm-up rate learned without regard to the weather gains
  ``sun surplus / capacity`` (K/h) from the sun expected before the switch,
  so a sunny morning starts later.

Pure Python.
"""

from __future__ import annotations

from dataclasses import dataclass

MAX_BEHIND = 1.0  # K: further behind, the sun is not waited for
HORIZON = 2.0  # h the sun must keep covering the loss
MIN_SURPLUS = 50.0  # W above the loss before the sun counts as warming
SMALL_BEHIND = 0.3  # K a room may wait out without a learned capacity


def mean_ahead(series: list[tuple[float, float]], start: float, end: float) -> float | None:
    """Time-weighted mean (W) of an hourly series ``[(hour_start, W)]`` over ``[start, end]``.

    None when the series does not cover the window.
    """
    if end <= start:
        return None
    total = covered = 0.0
    for t0, w in series:
        a, b = max(start, t0), min(end, t0 + 3600.0)
        if b > a:
            total += w * (b - a)
            covered += b - a
    if covered < 0.9 * (end - start):
        return None
    return total / covered


@dataclass(slots=True, frozen=True)
class Hold:
    active: bool
    reason: str
    minutes: float | None = None  # expected time for the sun to close the gap


def hold(
    *,
    behind: float,
    sun_now: float | None,
    sun_ahead: float | None,
    loss: float | None,
    capacity: float | None,
) -> Hold:
    """Whether the split and the electric heater wait for the sun.

    ``behind`` K below the setpoint, ``sun_now``/``sun_ahead`` W through the
    windows, ``loss`` W to outside at the setpoint, ``capacity`` kWh/K.
    """
    if behind <= 0:
        return Hold(False, "setpoint reached")
    if behind > MAX_BEHIND:
        return Hold(False, f"{behind:.1f} K behind: too far to wait for the sun")
    if sun_now is None or loss is None:
        return Hold(False, "no sun figure")
    if sun_ahead is None:
        return Hold(False, "no sun forecast")
    sun = min(sun_now, sun_ahead)
    surplus = sun - max(loss, 0.0)
    if surplus < MIN_SURPLUS:
        return Hold(False, f"sun {sun:.0f} W does not cover the loss {max(loss, 0.0):.0f} W")
    if capacity is None or capacity <= 0:
        if behind > SMALL_BEHIND:
            return Hold(False, "room capacity not learned yet")
        return Hold(
            True,
            f"sun {sun:.0f} W covers the loss {max(loss, 0.0):.0f} W; {behind:.1f} K is left to it",
        )
    rise = surplus / 1000.0 / capacity  # K/h
    hours = behind / rise
    if hours > HORIZON:
        return Hold(
            False,
            f"sun surplus {surplus:.0f} W would take {hours * 60:.0f} min for {behind:.1f} K",
        )
    return Hold(
        True,
        f"sun {sun:.0f} W covers the loss {max(loss, 0.0):.0f} W and closes "
        f"{behind:.1f} K in about {hours * 60:.0f} min",
        round(hours * 60),
    )


def sun_rate(sun: float | None, loss: float | None, capacity: float | None) -> float:
    """Extra warm-up speed (K/h) from the sun beyond the room's loss."""
    if sun is None or loss is None or capacity is None or capacity <= 0:
        return 0.0
    return max(sun - max(loss, 0.0), 0.0) / 1000.0 / capacity
