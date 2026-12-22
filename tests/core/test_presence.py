"""Away when everyone's phone is gone; heat up on the way home."""

from custom_components.climate_mesh.core import presence as pres

P = pres.Person


def test_someone_home_is_not_away():
    st = pres.new_state()
    out = pres.step(st, 0, [P("Michael", True), P("Rosi", False)])
    assert not out.away and out.home == ("Michael",)


def test_away_after_the_delay():
    st = pres.new_state()
    gone = [P("Michael", False, 20.0), P("Rosi", False, 25.0)]
    assert not pres.step(st, 0, gone, leave_after=15).away
    assert not pres.step(st, 10 * 60, gone, leave_after=15).away
    out = pres.step(st, 16 * 60, gone, leave_after=15)
    assert out.away and "everyone away" in out.reason
    # Back home: not away at once.
    assert not pres.step(st, 20 * 60, [P("Michael", True), P("Rosi", False)]).away


def test_return_starts_on_the_way_home():
    st = pres.new_state()
    pres.step(st, 0, [P("Rosi", False, 30.0)])
    assert pres.step(st, 3600, [P("Rosi", False, 12.0)]).away
    # Within 10 km and closer than before: on the way back.
    out = pres.step(st, 3700, [P("Rosi", False, 8.0)])
    assert not out.away and out.returning == "Rosi"
    # Stays a return while driving, also without a new position.
    assert not pres.step(st, 3800, [P("Rosi", False, 8.0)]).away
    # Turned around and stayed out: away again after the hold.
    assert pres.step(st, 3700 + 2 * 3600, [P("Rosi", False, 9.0)]).away


def test_staying_near_home_is_no_return():
    st = pres.new_state()
    pres.step(st, 0, [P("Günter", False, 3.0)])
    assert pres.step(st, 3600, [P("Günter", False, 3.0)]).away
    assert pres.step(st, 7200, [P("Günter", False, 3.1)]).away


def test_unknown_is_not_away():
    st = pres.new_state()
    assert not pres.step(st, 0, [P("Michael", None)]).away
    assert not pres.step(st, 9999, []).away


def test_distance():
    # One degree of latitude is about 111 km.
    assert abs(pres.distance_km(47.0, 9.7, 48.0, 9.7) - 111.2) < 0.5
