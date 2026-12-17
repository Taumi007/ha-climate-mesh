"""Heat demand of the coming hours from the weather forecast.

Each room needs, hour by hour,

    P = UA · (setpoint − T_out) − gains        (never below zero)

with UA the room's heat-loss coefficient to outside (learned when the room
model is sure, else calculated from the envelope) and the gains the room
model learned. Heat between rooms cancels out for the house, so only the
loss to outside counts. Sun is left out: forecast irradiance is too rough
per room, so a sunny day comes out a little high.

Pure Python: the hub fetches the forecast (``weather.get_forecasts``) and
passes plain values.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

HORIZON = 24  # hours


@dataclass(slots=True, frozen=True)
class Hour:
    time: datetime
    outdoor: float
    cloud: float | None = None  # %


@dataclass(slots=True, frozen=True)
class RoomLoad:
    room_id: str
    ua: float  # W/K to outside
    setpoint: float  # °C
    gains: float = 0.0  # W


def parse(entries: list[dict], now: datetime, horizon: int = HORIZON) -> list[Hour]:
    """The next ``horizon`` hours of an hourly forecast (from the current hour on)."""
    out: list[Hour] = []
    for e in entries:
        try:
            when = datetime.fromisoformat(str(e["datetime"]))
            temp = float(e["temperature"])
        except (KeyError, TypeError, ValueError):
            continue
        if when.tzinfo is None or (now - when).total_seconds() >= 3600:
            continue  # unknown zone, or an hour already past
        cloud = e.get("cloud_coverage")
        out.append(Hour(when, temp, float(cloud) if cloud is not None else None))
        if len(out) >= horizon:
            break
    return out


def demand(hours: list[Hour], rooms: list[RoomLoad]) -> dict:
    """Hour-by-hour heat demand of the house and kWh per room."""
    per_room = dict.fromkeys((r.room_id for r in rooms), 0.0)
    series = []
    for h in hours:
        total = 0.0
        for r in rooms:
            w = max(r.ua * (r.setpoint - h.outdoor) - r.gains, 0.0)
            per_room[r.room_id] += w / 1000.0  # one hour each
            total += w
        series.append({"time": h.time.isoformat(), "outdoor": h.outdoor, "power": round(total)})
    temps = [h.outdoor for h in hours]
    return {
        "hours": series,
        "rooms": {rid: round(kwh, 2) for rid, kwh in per_room.items()},
        "total_kwh": round(sum(per_room.values()), 1),
        "peak_w": max((s["power"] for s in series), default=None),
        "min_outdoor": min(temps, default=None),
        "max_outdoor": max(temps, default=None),
        "mean_outdoor": round(sum(temps) / len(temps), 1) if temps else None,
    }
