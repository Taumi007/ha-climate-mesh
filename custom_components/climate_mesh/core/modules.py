"""Which systems (modules) a house has, for the settings panel.

A module only decides what the panel offers: a house with district heating
sees its meter settings, one without does not. Control never depends on it.
New installations choose their modules; existing ones that never saved a
choice get it derived from what is configured.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from . import floor_heating as fh

# Supported modules, in the order the panel lists them.
MODULES: tuple[str, ...] = (
    "pv",
    "district_heating",
    "central_heat_pump",
    "buffer_tank",
    "solar_thermal",
    "split_ac",
    "electric_heaters",
    "fuel_heaters",
    "radiators",
    "floor_heating",
    "ceiling_heating",
    "fans",
    "radon",
    "shading",
)


def _set(section: Mapping[str, Any] | None) -> bool:
    return any(v not in (None, "", [], {}) for v in (section or {}).values())


def derive(options: Mapping[str, Any], rooms: Iterable[Mapping[str, Any]]) -> list[str]:
    """Modules implied by the configuration (no choice saved yet)."""
    found: set[str] = set()
    if (options.get("energy") or {}).get("pv_power"):
        found.add("pv")
    if _set(options.get("district_heating")):
        found.add("district_heating")
    for section, keys, module in (
        ("central_heat_pump", ("electric_power", "thermal_power"), "central_heat_pump"),
        ("buffer", ("layers",), "buffer_tank"),
        ("solar_thermal", ("collector_temperature",), "solar_thermal"),
    ):
        if any((options.get(section) or {}).get(k) for k in keys):
            found.add(module)
    for room in rooms:
        rad = room.get("radiator") or {}
        if rad.get("climate") or rad.get("valve") or rad.get("nominal_power"):
            found.add("radiators")
        surfaces = fh.split_sections(room) or room
        if (surfaces.get(fh.SECTIONS[fh.FLOOR]) or {}).get("surface"):
            found.add("floor_heating")
        if (surfaces.get(fh.SECTIONS[fh.CEILING]) or {}).get("surface"):
            found.add("ceiling_heating")
        if (room.get("heat_pump") or {}).get("climate"):
            found.add("split_ac")
        if (room.get("electric_heater") or {}).get("heater"):
            found.add("electric_heaters")
        fuel = room.get("fuel_heater") or {}
        if fuel.get("climate") or fuel.get("fuel_rate"):
            found.add("fuel_heaters")
        if (room.get("air") or {}).get("ventilation"):
            found.add("fans")
        if (room.get("ventilation_unit") or {}).get("climate"):
            found.add("fans")
        if (room.get("air") or {}).get("radon_fan"):
            found.add("radon")
        if (room.get("sensors") or {}).get("radon"):
            found.add("radon")
        shading = room.get("shading") or {}
        if shading.get("covers") or shading.get("awnings"):
            found.add("shading")
    return [m for m in MODULES if m in found]


def effective(options: Mapping[str, Any], rooms: Iterable[Mapping[str, Any]]) -> list[str]:
    """The saved choice, or the derived one when none (or nothing) was chosen."""
    section = options.get("modules")
    if isinstance(section, Mapping) and section.get("enabled"):
        chosen = set(section["enabled"])
        if "surface_heating" in chosen:  # one module before the split
            rooms = list(rooms)
            found = {m for m in derive(options, rooms) if m.endswith("_heating")}
            chosen |= (found & {"floor_heating", "ceiling_heating"}) or {"floor_heating"}
        return [m for m in MODULES if m in chosen]
    return derive(options, rooms)
