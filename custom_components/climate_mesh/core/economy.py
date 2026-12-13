"""Cost of a kilowatt-hour of heat from each source.

The dispatcher compares *marginal* costs: what one more kWh of heat in this
room costs right now.

* Split unit: electricity price / COP. Electricity that would otherwise be
  exported (PV surplus) only costs the feed-in tariff that is not earned.
* District heating: the energy price of the tariff (the fixed fee does not
  change with use).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True, frozen=True)
class Tariffs:
    electricity_price: float  # €/kWh drawn from the grid
    feed_in_tariff: float  # €/kWh paid for export
    district_heat_price: float  # €/kWh of heat


def marginal_electricity_price(
    tariffs: Tariffs, grid_power: float | None, extra_load: float
) -> float:
    """€/kWh for ``extra_load`` W of additional consumption.

    ``grid_power`` is positive for import and negative for export. A load
    that fits entirely into the current export only costs the feed-in
    tariff; a partial fit is blended.
    """
    if grid_power is None or grid_power >= 0 or extra_load <= 0:
        return tariffs.electricity_price
    surplus = -grid_power
    covered = min(surplus, extra_load) / extra_load
    return covered * tariffs.feed_in_tariff + (1 - covered) * tariffs.electricity_price


def heat_pump_heat_cost(electricity_price: float, cop: float) -> float:
    """€/kWh of heat from the split."""
    return electricity_price / max(cop, 0.1)
