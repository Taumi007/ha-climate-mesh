"""Recommendations: what ClimateMesh found, in one list, most urgent first.

The findings already live in many places (faults, mould check, air quality,
heating curve, return temperature, hydraulics, radiators). This module
collects them into items

    {key, code, urgency, room, reason, since, data}

``urgency`` is ``URGENT`` (3: act soon – damage, no heat, a broken sensor),
``ADVICE`` (2: worth changing – money or comfort) or ``INFO`` (1: good to
know). ``code`` names the kind of finding (the panel and the repair notice
have a title per code), ``reason`` the human-readable why.

Some findings only count once they last: mould risk becomes urgent after
``MOULD_URGENT_AFTER``, condensation after ``WET_URGENT_AFTER``; before that
they are advice. ``since`` (Unix seconds, kept in ``state``) is when an item
was first seen; an item that goes away is dropped, and so is its time.

Pure functions; the hub turns the urgent items into Home Assistant repair
notices and removes those notices when the items are gone.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

URGENT, ADVICE, INFO = 3, 2, 1
MOULD_URGENT_AFTER = 6 * 3600.0
WET_URGENT_AFTER = 2 * 3600.0

# Room faults that need a hand soon; the others are advice.
URGENT_ROOM_FAULTS = frozenset({"cold_radiator", "no_temperature"})
# Air quality levels (core/air_quality.AirQualityLevel): 2 poor, 3 critical.
POOR, CRITICAL = 2, 3
# The return limit holding the flow back this share (%) of the heating time
# is worth a look.
RETURN_LIMIT_SHARE = 20.0


def new_state() -> dict[str, Any]:
    return {"since": {}}


def _item(
    code: str,
    urgency: int,
    reason: str,
    room: str | None = None,
    sub: str | None = None,
    **data: Any,
) -> dict[str, Any]:
    key = ":".join(x for x in (code, room, sub) if x)
    return {
        "key": key,
        "code": code,
        "urgency": urgency,
        "room": room,
        "reason": reason,
        "data": data,
    }


def _num(value: float | None) -> str:
    return "?" if value is None else f"{value:.0f}"


def _hub_items(hub: Mapping[str, Any]) -> Iterable[dict[str, Any]]:
    for f in hub.get("faults") or ():
        yield _item("fault", URGENT, f["reason"], sub=f["code"], fault=f["code"])
    yield from _circuit_items(hub.get("heat_curve"), hub.get("hydraulics"))
    for c in hub.get("circuits") or ():
        yield from _circuit_items(
            c.get("heat_curve"), c.get("hydraulics"), circuit=c["id"], tag=c.get("tag") or ""
        )
    ri = hub.get("return_index") or {}
    if ri.get("rating") == "high":
        yield _item("return_high", ADVICE, ri["reason"], value=ri.get("return"))
    elif ri.get("rating") == "fair":
        yield _item("return_fair", INFO, ri["reason"], value=ri.get("return"))
    rl = hub.get("return_limit") or {}
    if rl.get("share") is not None and rl["share"] >= RETURN_LIMIT_SHARE:
        yield _item(
            "return_limit",
            ADVICE,
            f"The return limit held the flow back {rl['share']:.0f} % of the heating time "
            "in the last day: the rooms give too little heat back (valves too far open, "
            "a pump too fast or radiators missing the balance)",
            share=rl["share"],
        )


def _circuit_items(
    hc: Mapping[str, Any] | None,
    hyd: Mapping[str, Any] | None,
    *,
    circuit: str | None = None,
    tag: str = "",
) -> Iterable[dict[str, Any]]:
    """Heating curve and hydraulics of one heating circuit."""
    hc = hc or {}
    if hc.get("suggested") is not None:
        yield _item(
            "heat_curve",
            ADVICE,
            tag + (hc.get("reason") or ""),
            sub=circuit,
            current=hc.get("current"),
            suggested=hc.get("suggested"),
            automatic=bool(hc.get("automatic")),
        )
    shift = hc.get("shift") or {}
    if shift.get("direction"):
        yield _item(
            "curve_shift",
            INFO,
            tag + (shift.get("reason") or ""),
            sub=circuit,
            shift=shift.get("shift"),
        )
    hyd = hyd or {}
    verdict = hyd.get("verdict")
    if verdict in ("too_high", "too_low") and hyd.get("required_flow") is not None:
        flow, need = hyd.get("flow"), hyd.get("required_flow")
        yield _item(
            "flow_" + verdict,
            ADVICE,
            tag + f"Flow {flow} °C, the rooms need about {need} °C",
            sub=circuit,
            flow=flow,
            required=need,
        )
    for rid in hyd.get("undersized") or ():
        yield _item(
            "undersized",
            ADVICE,
            "Even fully open, the radiator gives less than the room loses on the coldest day",
            room=rid,
            sub=circuit,
        )
    for rid, r in ((hyd.get("balance") or {}).get("rooms") or {}).items():
        if not r.get("open") and r.get("share") is not None and r["share"] < 90:
            yield _item(
                "balance",
                INFO,
                f"Preset the valve to about {round(r['share'])} % "
                f"({round(r.get('flow_rate') or 0)} l/h at design)",
                room=rid,
                share=r["share"],
            )


def _room_items(room: Mapping[str, Any]) -> Iterable[dict[str, Any]]:
    rid = room["id"]
    for f in room.get("faults") or ():
        urgency = URGENT if f["code"] in URGENT_ROOM_FAULTS else ADVICE
        yield _item("room_fault", urgency, f["reason"], room=rid, sub=f["code"], fault=f["code"])
    level = room.get("mould")
    if level in ("risk", "condensation"):
        yield _item("mould_" + level, ADVICE, room.get("mould_reason") or "", room=rid)
    elif level == "watch":
        yield _item("mould_watch", INFO, room.get("mould_reason") or "", room=rid)
    air = room.get("air") or {}
    radon = air.get("radon")
    if radon is not None and radon >= POOR:
        yield _item(
            "radon",
            URGENT if radon >= CRITICAL else ADVICE,
            f"Radon {_num(room.get('radon_value'))} Bq/m³: air the room, seal cracks and pipe "
            "entries to the ground, a radon fan in the basement",
            room=rid,
        )
    co2 = air.get("co2")
    if co2 is not None and co2 >= CRITICAL:
        yield _item("co2", ADVICE, "CO₂ above 1400 ppm: the room needs fresh air", room=rid)


def collect(
    state: dict[str, Any],
    now: float,
    hub: Mapping[str, Any],
    rooms: Iterable[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """All current items, most urgent first, each with ``since``."""
    items = [*_hub_items(hub)]
    for room in rooms:
        items.extend(_room_items(room))
    since = state.setdefault("since", {})
    keys = {i["key"] for i in items}
    for k in [k for k in since if k not in keys]:
        del since[k]
    for i in items:
        i["since"] = since.setdefault(i["key"], now)
        age = now - i["since"]
        if (i["code"] == "mould_risk" and age >= MOULD_URGENT_AFTER) or (
            i["code"] == "mould_condensation" and age >= WET_URGENT_AFTER
        ):
            i["urgency"] = URGENT
    items.sort(key=lambda i: (-i["urgency"], i["since"], i["key"]))
    return items


def urgent(items: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return [i for i in items if i["urgency"] >= URGENT]
