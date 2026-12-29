"""Direct radiator valve position: PI plus feed-forward, sparing writes."""

from custom_components.climate_mesh.core import valve_control as vc


def _plan(state, now, temperature, **kw):
    args = {"setpoint": 21.0, "blocked": None, "loss": 400.0, "full": 1600.0} | kw
    return vc.plan(state, now=now, temperature=temperature, **args)


def test_feed_forward_and_pi_open_the_valve():
    state = vc.new_state()
    # At the setpoint the valve covers the loss: 400 of 1600 W
    assert _plan(state, 0.0, 21.0).position == 25
    # 1 K below: plus 50 % from the proportional part
    state = vc.new_state()
    p = _plan(state, 0.0, 20.0)
    assert p.position == 75
    assert "loss 25%" in p.reason and "+1.0 K" in p.reason


def test_blocked_closes_at_once_and_freezes_the_integral():
    state = vc.new_state()
    assert _plan(state, 0.0, 20.0).position == 75
    p = _plan(state, 60.0, 20.0, blocked="window open")
    assert p.position == 0 and p.reason == "closed: window open"
    assert state["pid"].get("i", 0.0) == 0.0


def test_small_changes_wait_to_spare_the_battery():
    state = vc.new_state()
    assert _plan(state, 0.0, 21.0).position == 25
    # 0.04 K colder: wanted 27 %, kept at 25 % for now
    p = _plan(state, 60.0, 20.96, learn=False)
    assert p.position == 25 and "keeps 25 %" in p.reason
    # Still off target half an hour later: sent
    assert _plan(state, 60.0 + vc.SETTLE_S, 20.96, learn=False).position == 27
    # A large change goes through at once
    assert _plan(state, 4000.0, 20.5, learn=False).position == 50


def test_nearly_closed_is_closed():
    state = vc.new_state()
    assert _plan(state, 0.0, 22.0, loss=0.0).position == 0
    assert vc.feed_forward(None, 1000.0) == 0.0
    assert vc.feed_forward(3000.0, 1000.0) == 1.0


def test_pump_off_holds_or_opens_without_learning():
    state = vc.new_state()
    assert _plan(state, 0.0, 20.0).position == 75
    i_before = state["pid"].get("i", 0.0)
    held = _plan(state, 600.0, 19.0, hold="circulation pump off")
    assert held.position is None
    assert held.reason == "holds the valve at 75 %: circulation pump off"
    assert state["pid"].get("i", 0.0) == i_before
    opened = _plan(state, 1200.0, 19.0, open_fully="circulation pump off")
    assert opened.position == 100 and opened.reason == "open: circulation pump off"
    # A blocked reason (window) still closes, even with the pump off
    assert _plan(state, 1800.0, 19.0, blocked="window open", hold="x").position == 0


def test_lasting_integral_moves_into_a_learned_feed_forward():
    # A room that stays warm with the valve mostly shut: the loss estimate is
    # too high, so the feed-forward scale shrinks and the integral unwinds.
    state = vc.new_state()
    assert _plan(state, 0.0, 21.2, loss=1600.0).position == 90
    t = 0.0
    for _ in range(int(12 * 3600 / 300)):
        t += 300.0
        p = _plan(state, t, 21.2, loss=1600.0)
    assert state["ff_scale"] < 0.5
    assert abs(state["pid"]["i"]) < 0.3
    assert "learned ×" in p.reason
    assert p.position <= 5
