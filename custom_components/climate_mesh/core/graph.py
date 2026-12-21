"""The room network: rooms as nodes, connections as edges.

Edges join two rooms, or a room and the outside. Each edge has a kind:

* ``door``: open when its contact sensor says so (no sensor: closed)
* ``passage``: an opening without a door, always open
* ``stairs``: an open stairwell between floors, always open

How much of a split unit's output reaches another room is estimated as the
product of transfer factors along the best path through open edges. Warm
air rises and cold air sinks, so stairs transfer differently up and down,
and the other way round when cooling.

Draught: rooms that are joined through open edges and where at least two
rooms have an opening to the outside (window, exterior door) form a
draught path; every room on it has draught.
"""

from __future__ import annotations

import heapq
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum

OUTSIDE = "outside"


class EdgeKind(StrEnum):
    DOOR = "door"
    PASSAGE = "passage"
    STAIRS = "stairs"


# Share of the warm (or cold) air that passes one open edge.
TRANSFER: dict[EdgeKind, float] = {
    EdgeKind.DOOR: 0.5,
    EdgeKind.PASSAGE: 0.7,
}
STAIRS_WITH_FLOW = 0.6  # heat upwards, cold downwards
STAIRS_AGAINST_FLOW = 0.25

# Below this a room does not count as reached at all.
MIN_COVERAGE = 0.2
MAX_HOPS = 3


@dataclass(slots=True, frozen=True)
class Edge:
    a: str
    b: str  # a room id or OUTSIDE
    kind: EdgeKind
    open: bool
    name: str = ""
    # Share passing this edge (0-1) set by the user; None: the default of its kind.
    transfer: float | None = None
    id: str = ""  # the connection's subentry id

    def other(self, node: str) -> str:
        return self.b if node == self.a else self.a


@dataclass(slots=True)
class RoomGraph:
    rooms: set[str]
    edges: list[Edge] = field(default_factory=list)
    levels: Mapping[str, int | None] = field(default_factory=dict)

    def _neighbours(self, node: str) -> Iterable[Edge]:
        for edge in self.edges:
            if edge.open and node in (edge.a, edge.b):
                yield edge

    def _transfer(self, edge: Edge, src: str, dst: str, heating: bool) -> float:
        if edge.kind is not EdgeKind.STAIRS:
            return TRANSFER[edge.kind] if edge.transfer is None else edge.transfer
        # A user value on stairs is the share with the flow; against the flow
        # keeps the default ratio.
        with_flow = STAIRS_WITH_FLOW if edge.transfer is None else edge.transfer
        against = with_flow * STAIRS_AGAINST_FLOW / STAIRS_WITH_FLOW
        low, high = self.levels.get(src), self.levels.get(dst)
        if low is None or high is None or low == high:
            return (with_flow + against) / 2
        upwards = high > low
        return with_flow if upwards == heating else against

    def reach(self, source: str, *, heating: bool) -> dict[str, float]:
        """Share of the source's output reaching every other room (best path)."""
        return {
            node: share for node, (share, _) in self.reach_paths(source, heating=heating).items()
        }

    def reach_paths(self, source: str, *, heating: bool) -> dict[str, tuple[float, str]]:
        """Like ``reach``, with the room each share arrives from (best path)."""
        best: dict[str, float] = {source: 1.0}
        parent: dict[str, str] = {}
        queue: list[tuple[float, int, str]] = [(-1.0, 0, source)]
        while queue:
            neg, hops, node = heapq.heappop(queue)
            share = -neg
            if share < best.get(node, 0.0) or hops >= MAX_HOPS:
                continue
            for edge in self._neighbours(node):
                nxt = edge.other(node)
                if nxt == OUTSIDE:
                    continue
                value = share * self._transfer(edge, node, nxt, heating)
                if value >= MIN_COVERAGE and value > best.get(nxt, 0.0):
                    best[nxt] = value
                    parent[nxt] = node
                    heapq.heappush(queue, (-value, hops + 1, nxt))
        best.pop(source, None)
        return {node: (share, parent[node]) for node, share in best.items()}

    def components(self) -> list[set[str]]:
        """Rooms joined through open edges (the outside does not join rooms)."""
        seen: set[str] = set()
        parts: list[set[str]] = []
        for room in sorted(self.rooms):
            if room in seen:
                continue
            part, stack = set(), [room]
            while stack:
                node = stack.pop()
                if node in part:
                    continue
                part.add(node)
                for edge in self._neighbours(node):
                    nxt = edge.other(node)
                    if nxt != OUTSIDE and nxt in self.rooms:
                        stack.append(nxt)
            seen |= part
            parts.append(part)
        return parts

    def open_to_outside(self) -> set[str]:
        """Rooms with an open edge to the outside (exterior door modelled as edge)."""
        return {
            edge.a if edge.b == OUTSIDE else edge.b
            for edge in self.edges
            if edge.open and OUTSIDE in (edge.a, edge.b)
        }

    def draught(self, rooms_with_open_windows: set[str]) -> set[str]:
        """Rooms on a draught path."""
        openings = rooms_with_open_windows | self.open_to_outside()
        out: set[str] = set()
        for part in self.components():
            if len(part & openings) >= 2:
                out |= part
        return out
