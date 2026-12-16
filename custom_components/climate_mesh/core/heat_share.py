"""Heat shared between rooms: zone balance and redistribution.

A room's own heat supply (split, radiator, heater) is not all the heat it
gets: a split in a hall also warms the rooms it opens into. The reach of a
split (``RoomGraph.reach``) is a coverage measure, its shares add up to more
than 100 %, so it cannot be added to the neighbours' supply as such.

Two views that stay an energy balance:

* **Zones**: rooms joined through open connections (passage, stairs, open
  door) exchange air freely. Supply and demand of a zone are compared as a
  whole, without any assumption on how the heat spreads inside it.
* **Redistribution**: inside a zone, a room's surplus (supply minus demand
  at its actual temperature) is handed to rooms with a deficit, weighted by
  deficit times reach (product of the transfer factors along the best path).
  A receiver never gets more than its deficit, a donor never gives more than
  its surplus; what cannot be placed stays with the donor. Total supply is
  unchanged, so the zone balance still holds.

Demand at the actual temperature already contains conduction through inner
walls (towards warmer or colder neighbours), so what is redistributed here
is the rest: warm air moving through openings.

Signs work for cooling too: a cooling split has negative supply, its room a
negative surplus, and it takes heat from rooms with a positive one.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from .graph import RoomGraph

ROUNDS = 4  # passes that place what a capped receiver left over
MIN_FLOW = 1.0  # W; smaller flows are not listed (still counted)


@dataclass(slots=True)
class RoomShare:
    own: float
    demand: float | None
    received: float = 0.0
    given: float = 0.0

    @property
    def net(self) -> float:
        return self.own + self.received - self.given

    def as_dict(self) -> dict[str, float | None]:
        return {
            "own": round(self.own, 1),
            "demand": None if self.demand is None else round(self.demand, 1),
            "received": round(self.received, 1),
            "given": round(self.given, 1),
            "net": round(self.net, 1),
        }


@dataclass(slots=True)
class Zone:
    rooms: list[str]
    supply: float
    demand: float | None  # None if a room's demand is unknown
    missing: list[str] = field(default_factory=list)  # rooms without a demand

    def as_dict(self) -> dict:
        return {
            "rooms": self.rooms,
            "supply": round(self.supply, 1),
            "demand": None if self.demand is None else round(self.demand, 1),
            "balance": None if self.demand is None else round(self.supply - self.demand, 1),
            "missing": self.missing,
        }


@dataclass(slots=True)
class Sharing:
    rooms: dict[str, RoomShare]
    zones: list[Zone]
    flows: list[tuple[str, str, float]]  # (from, to, W), heat moving from -> to

    def as_dict(self) -> dict:
        return {
            "rooms": {rid: r.as_dict() for rid, r in self.rooms.items()},
            "zones": [z.as_dict() for z in self.zones],
            "flows": [{"from": a, "to": b, "power": round(p, 1)} for a, b, p in self.flows],
        }


def share_heat(
    graph: RoomGraph,
    supply: Mapping[str, float | None],
    demand: Mapping[str, float | None],
) -> Sharing:
    """Zone balance and redistributed supply of every room of ``graph``.

    ``supply``: each room's own heat supply in W (missing or None: 0, the
    room has no heat source). ``demand``: heat loss at the room's actual
    temperature in W (missing or None: unknown, the room neither gives nor
    receives and its zone has no demand).
    """
    rooms = {
        rid: RoomShare(float(supply.get(rid) or 0.0), _num(demand.get(rid)))
        for rid in sorted(graph.rooms)
    }
    zones: list[Zone] = []
    for part in sorted(graph.components(), key=lambda p: sorted(p)):
        members = sorted(part)
        missing = [rid for rid in members if rooms[rid].demand is None]
        zones.append(
            Zone(
                members,
                sum(rooms[rid].own for rid in members),
                None if missing else sum(rooms[rid].demand or 0.0 for rid in members),
                missing,
            )
        )

    known = [rid for rid, r in rooms.items() if r.demand is not None]
    surplus = {rid: rooms[rid].own - (rooms[rid].demand or 0.0) for rid in known}
    reach = {rid: graph.reach(rid, heating=True) for rid in known if surplus[rid] > 0}

    moved: dict[tuple[str, str], float] = {}
    for _ in range(ROUNDS):
        offers: dict[tuple[str, str], float] = {}
        for donor, targets in reach.items():
            left = surplus[donor]
            if left <= 0:
                continue
            weights = {
                rid: share * -surplus[rid]
                for rid, share in targets.items()
                if rid in surplus and surplus[rid] < 0
            }
            total = sum(weights.values())
            for rid, w in weights.items():
                offers[(donor, rid)] = left * w / total
        if not offers:
            break
        # Cap what each receiver gets at its deficit.
        incoming: dict[str, float] = {}
        for (_, rid), power in offers.items():
            incoming[rid] = incoming.get(rid, 0.0) + power
        placed = False
        for (donor, rid), power in offers.items():
            scale = min(1.0, -surplus[rid] / incoming[rid]) if incoming[rid] > 0 else 0.0
            power *= scale
            if power <= 0:
                continue
            moved[(donor, rid)] = moved.get((donor, rid), 0.0) + power
            surplus[donor] -= power
            surplus[rid] += power
            placed = True
        if not placed:
            break
    flows = []
    for (donor, rid), power in sorted(moved.items()):
        rooms[donor].given += power
        rooms[rid].received += power
        if power >= MIN_FLOW:
            flows.append((donor, rid, power))
    return Sharing(rooms, zones, flows)


def _num(value: float | None) -> float | None:
    return None if value is None else float(value)
