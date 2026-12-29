"""Where the heat of the house comes from and where it goes (a Sankey chart).

Four columns, left to right:

1. sources: district heating (its meter), the splits' electricity and the
   heat they take from the outside air, electric heaters, fuel heaters;
2. carriers: radiators, heating pipes (in rooms, elsewhere), the splits, and
   what the meter gives beyond the radiators and pipes ("unexplained");
3. rooms: what reaches each room. A split's heat that its room does not need
   goes on through the open doors (core/heat_share.py); it is shown as the
   split's heat reaching the neighbour;
4. sinks: each room's loss to the outside, and the rest: the room warms up
   (more in than out) or gets heat nobody measures (sun, people, its walls
   cooling down) when less comes in than goes out.

Rooms and links below ``MIN_SHARE`` of the total are put together, so the
chart stays readable on a phone.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

MIN_SHARE = 0.04  # of the total: smaller rooms become "other rooms"
MIN_LINK = 5.0  # W; smaller links are left out
CARRIERS = ("radiator", "pipe", "split", "heater", "fuel", "ventilation")


@dataclass(frozen=True)
class RoomFlow:
    """What one room gets (W, after sharing) and loses to the outside."""

    room_id: str
    name: str
    radiator: float = 0.0
    pipe: float = 0.0
    split: float = 0.0
    heater: float = 0.0
    fuel: float = 0.0
    ventilation: float = 0.0
    loss: float | None = None


def shared(
    own: Mapping[str, Mapping[str, float]],
    flows: Iterable[tuple[str, str, float]],
) -> dict[str, dict[str, float]]:
    """Each room's heat by carrier once ``flows`` (from, to, W) moved it.

    Heat leaving a room takes the mix of that room's own sources with it.
    """
    out = {rid: dict(v) for rid, v in own.items()}
    for src, dst, power in flows:
        mix = own.get(src) or {}
        total = sum(v for k, v in mix.items() if k != "radiator" and k != "pipe")
        if total <= 0 or power <= 0:
            continue
        for kind, value in mix.items():
            if kind in ("radiator", "pipe") or value <= 0:
                continue
            part = power * value / total
            out.setdefault(src, {})[kind] = out[src].get(kind, 0.0) - part
            out.setdefault(dst, {})[kind] = out[dst].get(kind, 0.0) + part
    return out


def build(
    rooms: list[RoomFlow],
    *,
    meter: float | None,
    pipes_elsewhere: float = 0.0,
    split_electric: float | None = None,
    min_share: float = MIN_SHARE,
) -> dict:
    """Nodes and links of the chart; values in W."""
    links: list[dict] = []
    nodes: dict[str, dict] = {}

    def node(nid: str, kind: str, col: int, label: str | None = None) -> str:
        nodes.setdefault(nid, {"id": nid, "kind": kind, "col": col, "label": label})
        return nid

    def link(src: str, dst: str, value: float, kind: str) -> None:
        if value >= MIN_LINK:
            links.append({"source": src, "target": dst, "value": round(value), "kind": kind})

    total_in = sum(max(getattr(r, k), 0.0) for r in rooms for k in CARRIERS) + max(
        pipes_elsewhere, 0.0
    )
    small = {
        r.room_id
        for r in rooms
        if total_in > 0
        and sum(max(getattr(r, k), 0.0) for k in CARRIERS) < min_share * total_in
        and (r.loss or 0.0) < min_share * total_in
    }

    def room_node(r: RoomFlow) -> str:
        if r.room_id in small and len(small) > 1:
            return node("room:other", "room", 2)
        return node(f"room:{r.room_id}", "room", 2, r.name)

    sums = {k: sum(max(getattr(r, k), 0.0) for r in rooms) for k in CARRIERS}
    district_parts = sums["radiator"] + sums["pipe"] + max(pipes_elsewhere, 0.0)
    district = meter if meter is not None else district_parts
    unexplained = max((meter or 0.0) - district_parts, 0.0) if meter is not None else 0.0

    # Sources -> carriers.
    if district:
        node("src:district", "source", 0)
        if sums["radiator"]:
            link("src:district", node("via:radiator", "carrier", 1), sums["radiator"], "district")
        if sums["pipe"] or pipes_elsewhere:
            link(
                "src:district",
                node("via:pipe", "carrier", 1),
                sums["pipe"] + pipes_elsewhere,
                "district",
            )
        if unexplained:
            link("src:district", node("via:unexplained", "carrier", 1), unexplained, "district")
    if sums["split"]:
        node("via:split", "carrier", 1)
        electric = min(split_electric or 0.0, sums["split"])
        if electric:
            link(node("src:electric", "source", 0), "via:split", electric, "electric")
        link(node("src:air", "source", 0), "via:split", sums["split"] - electric, "air")
    for kind in ("heater", "fuel", "ventilation"):
        if sums[kind]:
            src = node(f"src:{kind}", "source", 0)
            link(src, node(f"via:{kind}", "carrier", 1), sums[kind], kind)

    # Carriers -> rooms -> sinks.
    into: dict[str, float] = {}
    out_of: dict[str, float] = {}
    agg: dict[tuple[str, str], float] = {}
    for r in rooms:
        rn = room_node(r)
        for kind in CARRIERS:
            v = max(getattr(r, kind), 0.0)
            if v:
                agg[(f"via:{kind}", rn)] = agg.get((f"via:{kind}", rn), 0.0) + v
                into[rn] = into.get(rn, 0.0) + v
        if r.loss:
            out_of[rn] = out_of.get(rn, 0.0) + r.loss
    for (src, dst), v in agg.items():
        link(src, dst, v, src.split(":")[1])
    if pipes_elsewhere:
        link("via:pipe", node("sink:pipes_lost", "sink", 3), pipes_elsewhere, "pipe")
    if unexplained:
        link("via:unexplained", node("sink:unexplained", "sink", 3), unexplained, "district")
    for rn in sorted(set(into) | set(out_of)):
        gets, loses = into.get(rn, 0.0), out_of.get(rn, 0.0)
        if loses:
            link(rn, node("sink:outside", "sink", 3), loses, "loss")
        if gets > loses:
            link(rn, node("sink:storage", "sink", 3), gets - loses, "storage")
        elif loses > gets:
            # Less in than out: sun, people or the walls cooling down give it.
            link(node("src:unmeasured", "source", 0), rn, loses - gets, "unmeasured")

    used = {lk["source"] for lk in links} | {lk["target"] for lk in links}
    out_nodes = [n for n in nodes.values() if n["id"] in used]
    for n in out_nodes:
        n["value"] = round(
            max(
                sum(lk["value"] for lk in links if lk["target"] == n["id"]),
                sum(lk["value"] for lk in links if lk["source"] == n["id"]),
            )
        )
    loss_total = sum(r.loss or 0.0 for r in rooms)
    return {
        "nodes": out_nodes,
        "links": links,
        "supply": round(
            district + sums["split"] + sums["heater"] + sums["fuel"] + sums["ventilation"]
        ),
        "loss": round(loss_total),
        "other_rooms": sorted(r.name for r in rooms if r.room_id in small)
        if len(small) > 1
        else [],
    }
