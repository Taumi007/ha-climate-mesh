"""Heating circuits of the district heating substation.

The first circuit keeps its keys at the top of the district heating
section (as before there were several); further circuits are dicts with the
same keys plus ``id`` and ``name`` in its ``circuits`` list. A radiator, an
underfloor or a ceiling heating names its circuit by id in the field
``heating_circuit``; without one (or with an id that no longer exists) it is
on the first circuit.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

MAIN = "main"
CIRCUITS = "circuits"
FIELD = "heating_circuit"  # a radiator's or a surface's circuit id
NAME = "circuit_name"  # the first circuit's name, at the top of the section


def circuits(dh: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """Every circuit as one dict: id, name and the circuit's own keys."""
    dh = dh or {}
    first = {k: v for k, v in dh.items() if k != CIRCUITS}
    out = [{**first, "id": MAIN, "name": dh.get(NAME) or ""}]
    seen = {MAIN}
    for i, c in enumerate(dh.get(CIRCUITS) or ()):
        if not isinstance(c, Mapping):
            continue
        cid = str(c.get("id") or f"c{i + 2}")
        if cid in seen:
            cid = f"{cid}_{i + 2}"
        seen.add(cid)
        out.append({**c, "id": cid, "name": str(c.get("name") or "")})
    return out


def circuit_of(section: Mapping[str, Any] | None, ids: set[str] | list[str]) -> str:
    """The circuit a radiator or surface is on (the first one by default)."""
    cid = (section or {}).get(FIELD)
    return cid if cid and cid in ids else MAIN


def state_key(base: str, cid: str) -> str:
    """Learned state of a circuit: the first keeps the old key."""
    return base if cid == MAIN else f"{base}#{cid}"


def suffix(cid: str) -> str:
    """Entity key suffix of a circuit: none for the first."""
    return "" if cid == MAIN else f"_{cid}"


def label(c: Mapping[str, Any], index: int) -> str:
    """Name of a circuit for reasons and entity names."""
    return str(c.get("name") or f"circuit {index + 1}")
