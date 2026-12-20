"""Blinds and awnings as a solar actuator."""

from custom_components.climate_mesh.core import shading as sh


def _inp(**kw):
    base = dict(
        temperature=24.5,
        heat_setpoint=21.0,
        cool_setpoint=25.0,
        radiation=500.0,
        outdoor=24.0,
    )
    return sh.ShadeInputs(**{**base, **kw})


def test_shades_warm_room_in_strong_sun():
    cmd = sh.plan_shading(_inp())
    assert cmd.mode == sh.SHADE
    assert sh.blind_position(cmd, 20) == 20 and sh.awning_position(cmd) == 100
    # weaker sun: keeps shading, does not start
    assert sh.plan_shading(_inp(radiation=200.0, shading=True)).mode == sh.SHADE
    assert sh.plan_shading(_inp(radiation=200.0)).mode == sh.LEAVE


def test_hot_day_shades_early():
    cmd = sh.plan_shading(_inp(temperature=22.5, forecast_max=29.0))
    assert cmd.mode == sh.SHADE and "hot day" in cmd.reason


def test_lets_sun_into_cool_room():
    cmd = sh.plan_shading(_inp(temperature=20.5, outdoor=5.0, radiation=300.0))
    assert cmd.mode == sh.OPEN
    assert sh.blind_position(cmd, 20) == 100 and sh.awning_position(cmd) == 0
    # mild outside: left alone
    assert sh.plan_shading(_inp(temperature=20.5, outdoor=20.0)).mode == sh.LEAVE


def test_leaves_at_night_and_retracts_awnings_in_wind():
    assert sh.plan_shading(_inp(radiation=0.0)).mode == sh.LEAVE
    assert sh.plan_shading(_inp(radiation=None)).mode == sh.LEAVE
    cmd = sh.plan_shading(_inp(wind=45.0))
    assert cmd.mode == sh.SHADE and cmd.wind
    assert sh.awning_position(cmd) == 0 and sh.blind_position(cmd, 20) == 20
