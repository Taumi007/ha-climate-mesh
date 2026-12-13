import pytest

from custom_components.climate_mesh.core.dispatch import (
    DispatchSettings,
    Source,
    dispatch,
)
from custom_components.climate_mesh.core.economy import (
    Tariffs,
    heat_pump_heat_cost,
    marginal_electricity_price,
)
from custom_components.climate_mesh.core.hvac_mode import Demand

TARIFFS = Tariffs(electricity_price=0.30, feed_in_tariff=0.07, district_heat_price=0.13)


def test_grid_import_costs_full_price():
    assert marginal_electricity_price(TARIFFS, 500, 800) == 0.30


def test_pv_surplus_costs_feed_in_tariff():
    assert marginal_electricity_price(TARIFFS, -2000, 800) == 0.07


def test_partial_surplus_is_blended():
    price = marginal_electricity_price(TARIFFS, -400, 800)
    assert price == pytest.approx(0.5 * 0.07 + 0.5 * 0.30)


def _dispatch(demand=Demand.HEAT, hp_cost=0.08, cop=3.5, quiet=False, window=False):
    return dispatch(
        demand,
        window_open=window,
        heat_pump_cost=hp_cost,
        heat_pump_cop=cop,
        radiator_cost=0.13,
        radiator_available=True,
        settings=DispatchSettings(quiet_hours_active=quiet),
    )


def test_cheaper_source_wins():
    assert _dispatch().source is Source.HEAT_PUMP
    assert _dispatch(hp_cost=0.15).source is Source.RADIATOR


def test_quiet_hours_penalty():
    # 0.10 * 1.5 = 0.15 > 0.13
    assert _dispatch(hp_cost=0.10, quiet=True).source is Source.RADIATOR


def test_low_cop_excludes_split():
    result = _dispatch(hp_cost=heat_pump_heat_cost(0.07, 1.5), cop=1.5)
    assert result.source is Source.RADIATOR
    assert "COP" in result.reason


def test_window_open_and_idle():
    assert _dispatch(window=True).source is Source.NONE
    assert _dispatch(demand=Demand.IDLE).source is Source.NONE


def test_cooling_only_by_split():
    assert _dispatch(demand=Demand.COOL).source is Source.HEAT_PUMP
