"""Is a neighbour's split enough for a room it heats through a door?"""

import pytest

from custom_components.climate_mesh.core import assist as ast


def test_arriving_prefers_the_learned_connection() -> None:
    kw = dict(room_open=130.0, single=True, delta=1.0, assumed=900.0)
    assert ast.arriving(edge_h=80.0, **kw) == (80.0, ast.LEARNED)
    assert ast.arriving(edge_h=None, **kw) == (130.0, ast.ROOM_MODEL)
    # Several open connections: the room model's sum says nothing about this one.
    assert ast.arriving(edge_h=None, **{**kw, "single": False}) == (900.0, ast.ASSUMED)
    assert ast.arriving(edge_h=None, room_open=None, single=True, delta=None, assumed=None) == (
        None,
        None,
    )


def test_need_scales_to_the_setpoint() -> None:
    # 809 W at 21 °C and 1.5 °C outside → at 21.5 °C about 830 W.
    assert ast.need(809.0, 21.0, 1.5, 21.5) == pytest.approx(829.7, abs=0.5)
    assert ast.need(None, 21.0, 1.5, 21.5) is None


def test_short_supply_lets_the_radiator_help() -> None:
    out = ast.check(
        helper="Gang EG",
        arriving_w=130.0,
        basis=ast.ROOM_MODEL,
        need_w=830.0,
        temperature=21.0,
        setpoint=21.5,
        behind_since=None,
        now=0.0,
    )
    assert out.short and "130 W of 830 W" in out.reason and "radiator helps" in out.reason
    enough = ast.check(
        helper="Gang EG",
        arriving_w=800.0,
        basis=ast.LEARNED,
        need_w=830.0,
        temperature=21.0,
        setpoint=21.5,
        behind_since=None,
        now=0.0,
    )
    assert not enough.short


def test_safety_net_after_an_hour_behind() -> None:
    kw = dict(helper="Gang EG", arriving_w=None, basis=None, need_w=None, setpoint=21.5)
    first = ast.check(temperature=21.0, behind_since=None, now=0.0, **kw)
    assert not first.short and first.behind_since == 0.0
    later = ast.check(temperature=21.1, behind_since=first.behind_since, now=3600.0, **kw)
    assert later.short and "60 min" in later.reason
    # Reached: the clock stops and the radiator goes back to backup.
    reached = ast.check(temperature=21.45, behind_since=later.behind_since, now=4000.0, **kw)
    assert not reached.short and reached.behind_since is None
