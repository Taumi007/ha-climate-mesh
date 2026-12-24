"""Setting the circuit back ahead of a sunny spell."""

from custom_components.climate_mesh.core import solar_coast as sc

# Hour 0 = now: loses 500 W until the sun comes in 2 h, then 4 h of surplus.
SUNNY = (-500.0, -500.0, 800.0, 1200.0, 1200.0, 600.0, -400.0, -500.0)


def room(net=SUNNY, temp=22.0, sp=22.0, name="Wohnzimmer"):
    return sc.Room(name, temp, sp, tuple(net))


def test_sets_back_when_the_sun_comes_within_the_inertia():
    a = sc.plan([room()], lead=3.0)
    assert a.coast and a.rooms == ("Wohnzimmer",) and (a.start, a.end) == (2, 6)


def test_too_far_ahead_or_too_short_or_too_weak():
    far = (-500.0,) * 5 + (900.0,) * 4
    assert not sc.plan([room(far)], lead=3.0).coast
    short = (-500.0, 2000.0, -500.0)
    assert not sc.plan([room(short)], lead=3.0).coast
    weak = (-900.0, -900.0, 100.0, 100.0, 100.0)
    assert not sc.plan([room(weak)], lead=3.0).coast


def test_heats_again_in_time_for_the_evening():
    # Spell ends in 3 h: the floor needs those 3 h to warm up again.
    ending = (700.0, 700.0, 700.0, -500.0)
    assert not sc.plan([room(ending)], lead=3.0, active=True).coast
    assert sc.plan([room((700.0,) * 4 + (-500.0,))], lead=3.0, active=True).coast


def test_a_cold_room_stops_or_prevents_it():
    other = sc.Room("Esszimmer", 21.2, 22.0)
    assert not sc.plan([room(), other], lead=3.0).coast  # 0.8 K: safety
    cool = sc.Room("Esszimmer", 21.6, 22.0)
    assert not sc.plan([room(), cool], lead=3.0).coast  # 0.4 K: does not start
    assert sc.plan([room(), cool], lead=3.0, active=True).coast  # but keeps going


def test_grey_day_or_no_windows():
    assert not sc.plan([room((-500.0,) * 8)], lead=3.0).coast
    a = sc.plan([sc.Room("Wohnzimmer", 22.0, 22.0)], lead=3.0)
    assert not a.coast and "windows" in a.reason


def test_forecast_may_drift_an_hour_once_coasting():
    later = (-300.0,) * 4 + (1500.0,) * 4
    assert not sc.plan([room(later)], lead=3.0).coast
    assert sc.plan([room(later)], lead=3.0, active=True).coast
