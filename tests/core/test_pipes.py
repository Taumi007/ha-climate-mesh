"""Heat of the heating pipes."""

from __future__ import annotations

import pytest

from custom_components.climate_mesh.core import heat_load as hl
from custom_components.climate_mesh.core import pipes


def _run(**kw):
    return pipes.parse([{"id": "p", "room": "keller", "length": 10, "diameter": 26.9, **kw}])[0]


def test_loss_and_time_constant_of_a_bare_dn20() -> None:
    k = pipes.loss_per_metre(26.9)
    assert 0.8 < k < 0.9  # W/(m·K)
    assert pipes.loss_per_metre(26.9, "good") < 0.25 * k
    assert 25 * 60 < pipes.time_constant(26.9) < 45 * 60


def test_a_flowing_pair_gives_both_lines() -> None:
    run = _run()
    state: dict = {}
    lines = pipes.step(run, state, supply=50, ret=40, ambient=20, is_moving=True, dt=60)
    k = pipes.loss_per_metre(26.9)
    assert sum(line.heat for line in lines) == pytest.approx(k * 10 * (30 + 20), abs=0.5)


def test_a_shut_branch_cools_down_instead_of_counting_the_flow() -> None:
    run = _run(feeds=["bad"])
    assert not pipes.moving(run, pump_on=True, open_rooms={"kueche"})
    assert pipes.moving(run, pump_on=True, open_rooms={"bad"})
    state: dict = {}
    hot = pipes.step(run, state, supply=50, ret=40, ambient=20, is_moving=True, dt=60)
    tau = pipes.time_constant(26.9)
    cooled = pipes.step(run, state, supply=50, ret=40, ambient=20, is_moving=False, dt=2 * tau)
    assert sum(x.heat for x in cooled) < 0.15 * sum(x.heat for x in hot)
    assert cooled[0].water < 25


def test_main_line_stands_without_any_open_radiator_and_pump_off() -> None:
    run = _run()
    assert not pipes.moving(run, pump_on=True, open_rooms=set())
    assert pipes.moving(run, pump_on=True, open_rooms={"x"})
    assert not pipes.moving(run, pump_on=False, open_rooms={"x"})
    assert pipes.moving(_run(always=True), pump_on=False, open_rooms=set())


def test_primary_is_always_hot_and_dhw_return_is_estimated() -> None:
    primary = _run(circuit="primary", supply_entity="sensor.a", return_entity="sensor.b")
    assert primary["always"] is True
    dhw = _run(circuit="dhw", lines="both", always=True)
    lines = pipes.step(dhw, {}, supply=55, ret=None, ambient=20, is_moving=True, dt=0)
    assert [x.water for x in lines] == [55, 50]


def test_house_data_keeps_valid_pipes_and_refuses_bad_ones() -> None:
    house = hl.parse_house({"pipes": [{"id": "p1", "length": 4, "ambient": 18}]})
    assert house["pipes"][0]["ambient"] == 18 and house["pipes"][0]["room"] == ""
    with pytest.raises(hl.HeatLoadError):
        hl.parse_house({"pipes": [{"id": "p1", "length": 0}]})
    with pytest.raises(hl.HeatLoadError):
        hl.parse_house({"pipes": [{"id": "p1", "length": 3, "circuit": "steam"}]})
