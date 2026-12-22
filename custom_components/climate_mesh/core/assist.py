"""Is a split next door enough for a room it heats through open doors?

A room whose cheapest heat is a neighbour's split keeps its radiator at a
backup setpoint below its own. That only works when enough of the split's
heat comes through the connection. The heat arriving is

    Q = H · (T_from − T_room)                      (W)

with ``H`` (W/K) the exchange through the connection the heat comes in by:
its own learned value (``core/coupling.py``) when it has one, else the
room model's open-connection term when the room has just this one open
connection (``core/rc_model.py``), else the assumed share of the split's
output (``core/graph.py`` transfer).

The neighbour is not enough when the heat arriving stays below
``SHORT_RATIO`` of the room's heat loss at its setpoint, or, as a safety
net when the figures are off, when the room has been more than ``BEHIND``
below its setpoint for ``BEHIND_FOR`` until it reaches it again. Then the
radiator heats to the full setpoint as well; the split stays on, as it is
the cheaper heat. Pure Python.
"""

from __future__ import annotations

from dataclasses import dataclass

SHORT_RATIO = 0.9  # arriving heat below this share of the loss is short
BEHIND = 0.3  # K below the setpoint that starts the safety net's clock
BEHIND_FOR = 3600.0  # s behind before the radiator helps
REACHED = 0.1  # K: closer than this counts as reached

LEARNED, ROOM_MODEL, ASSUMED = "learned", "room_model", "assumed"


@dataclass(slots=True, frozen=True)
class Supply:
    arriving: float | None  # W through the connection
    need: float | None  # W the room loses at its setpoint
    basis: str | None  # where H came from: LEARNED, ROOM_MODEL, ASSUMED
    short: bool  # the radiator should heat to the full setpoint
    reason: str
    behind_since: float | None  # timestamp, carried to the next pass

    def as_dict(self) -> dict:
        return {
            "arriving": None if self.arriving is None else round(self.arriving),
            "need": None if self.need is None else round(self.need),
            "basis": self.basis,
            "short": self.short,
            "reason": self.reason,
        }


def arriving(
    *,
    edge_h: float | None,
    room_open: float | None,
    single: bool,
    delta: float | None,
    assumed: float | None,
) -> tuple[float | None, str | None]:
    """Heat (W) coming through the connection, and the basis of the figure.

    ``edge_h``: the connection's learned W/K; ``room_open``: the room
    model's W/K for all its open connections together, used only when
    ``single`` (this is the room's one open connection); ``delta``:
    T_from − T_room (K); ``assumed``: the split's output times its share.
    """
    if edge_h is not None and delta is not None:
        return edge_h * delta, LEARNED
    if room_open is not None and single and delta is not None:
        return room_open * delta, ROOM_MODEL
    if assumed is not None:
        return assumed, ASSUMED
    return None, None


def need(
    loss: float | None, inside: float | None, outdoor: float | None, setpoint: float | None
) -> float | None:
    """The room's heat loss (W) at its setpoint, from the loss now at ``inside``."""
    if loss is None or setpoint is None:
        return None
    if inside is None or outdoor is None or inside - outdoor < 1.0:
        return loss
    return max(loss * (setpoint - outdoor) / (inside - outdoor), 0.0)


def check(
    *,
    helper: str,
    arriving_w: float | None,
    basis: str | None,
    need_w: float | None,
    temperature: float | None,
    setpoint: float | None,
    behind_since: float | None,
    now: float,
) -> Supply:
    """Whether the radiator should help the neighbour's split, and why."""
    if temperature is None or setpoint is None or temperature >= setpoint - REACHED:
        behind_since = None
    elif temperature < setpoint - BEHIND and behind_since is None:
        behind_since = now
    figures = (
        f"{helper} brings about {arriving_w:.0f} W of {need_w:.0f} W"
        if arriving_w is not None and need_w is not None
        else None
    )
    if figures is not None and need_w and arriving_w < need_w * SHORT_RATIO:  # type: ignore[operator]
        return Supply(
            arriving_w, need_w, basis, True, f"{figures} ({basis}), radiator helps", behind_since
        )
    if behind_since is not None and now - behind_since >= BEHIND_FOR:
        minutes = (now - behind_since) / 60
        gap = (setpoint or 0.0) - (temperature or 0.0)
        return Supply(
            arriving_w,
            need_w,
            basis,
            True,
            f"{gap:.1f} K below the setpoint for {minutes:.0f} min despite {helper}, "
            "radiator helps",
            behind_since,
        )
    reason = f"{figures} ({basis})" if figures else f"{helper} heats, no figures yet"
    return Supply(arriving_w, need_w, basis, False, reason, behind_since)
