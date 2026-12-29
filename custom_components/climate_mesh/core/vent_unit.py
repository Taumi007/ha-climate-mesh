"""A central ventilation unit (air handling unit) feeding a room as a zone.

The unit blows supply air into the room. Its heat (or cooling) is

    P = 0.34 Wh/(m³·K) × airflow (m³/h) × (T_supply − T_room)

positive when the supply air is warmer than the room. It counts as a heat
source of its own in the balance, the ledger and the room model. When the
unit's heating power (electric heater register) is known, its electricity is
divided between the zones by their airflow.

Control (active mode only): a weekly plan's ventilation block sets the zone's
preset (its ``preset`` field); outside blocks the zone is switched off or
held at eco, as configured. The unit's own outdoor-air sensor is never used
as the house's outdoor temperature (it reads warm next to the unit).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

AIR_HEAT = 0.34  # Wh/(m³·K): density × heat capacity of air
IDLE_OFF = "off"
IDLE_ECO = "eco"
IDLE_CHOICES = (IDLE_OFF, IDLE_ECO)
# Modes that switch a zone on, in the order they are preferred.
ON_MODES = ("fan_only", "auto", "heat_cool", "heat", "cool", "dry")


def heat(
    airflow: float | None,
    supply: float | None,
    room: float | None,
    running: bool | None = None,
) -> float | None:
    """W the supply air brings into the room (negative: it cools)."""
    if running is False:
        return 0.0
    if airflow is None or supply is None or room is None:
        return None
    return AIR_HEAT * max(airflow, 0.0) * (supply - room)


def shares(airflows: Mapping[str, float | None], power: float | None) -> dict[str, float]:
    """``power`` (W) divided between the zones by their airflow."""
    if power is None or power <= 0:
        return {}
    flows = {k: max(v, 0.0) for k, v in airflows.items() if v is not None}
    total = sum(flows.values())
    if total <= 0:
        return {k: power / len(airflows) for k in airflows} if airflows else {}
    return {k: power * v / total for k, v in flows.items()}


@dataclass(frozen=True)
class ZoneCommand:
    state: str | None  # hvac mode to switch to, or None to leave it
    preset: str | None
    reason: str


def plan_zone(
    *,
    block_preset: str | None,
    in_block: bool,
    plan_name: str,
    idle: str,
    current: str | None,
    hvac_modes: Iterable[str],
    preset_modes: Iterable[str],
) -> ZoneCommand:
    """What the zone climate should do under a weekly plan's ventilation track."""
    presets = list(preset_modes)
    modes = [m for m in hvac_modes if m != "off"]

    def switch_on() -> str | None:
        if current not in (None, "off", "unavailable", "unknown"):
            return None  # already on: keep its mode
        return next((m for m in ON_MODES if m in modes), modes[0] if modes else None)

    if in_block:
        preset = block_preset if block_preset in presets else None
        reason = f"schedule {plan_name}: block"
        if block_preset and preset is None:
            reason += f", preset {block_preset} not offered by the zone"
        elif preset:
            reason += f", preset {preset}"
        return ZoneCommand(switch_on(), preset, reason)
    if idle == IDLE_ECO and "eco" in presets:
        return ZoneCommand(switch_on(), "eco", f"schedule {plan_name}: no block now, eco")
    reason = f"schedule {plan_name}: no block now, off"
    if idle == IDLE_ECO:
        reason += " (the zone offers no eco preset)"
    return ZoneCommand("off", None, reason)
