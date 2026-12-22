"""Planning device settings from a room decision."""

from custom_components.climate_mesh.core.actuation import (
    PurifierInputs,
    SplitCapabilities,
    SplitInputs,
    fan_mode,
    plan_heater,
    plan_humidifier,
    plan_purifier,
    plan_radiator,
    plan_split,
    update_trim,
)
from custom_components.climate_mesh.core.dispatch import Source
from custom_components.climate_mesh.core.hvac_mode import Demand

TCL_FANS = ("auto", "low", "medium", "high", "middle", "focus", "diffuse", "quiet")
CAPS = SplitCapabilities(
    hvac_modes=("off", "heat_cool", "cool", "heat", "fan_only", "dry"),
    fan_modes=TCL_FANS,
)


def _inputs(**kw) -> SplitInputs:
    base = dict(
        demand=Demand.HEAT,
        source=Source.HEAT_PUMP,
        room=20.0,
        outdoor=2.0,
        heat_setpoint=21.0,
        cool_setpoint=25.0,
        trim=0.0,
        window_open=False,
        quiet_hours=False,
        pv_export=False,
        dehumidify=False,
        previous_mode="off",
    )
    base.update(kw)
    return SplitInputs(**base)


def test_fan_follows_error() -> None:
    kw = dict(quiet_hours=False, pv_export=False, available=TCL_FANS)
    assert fan_mode(0.1, **kw) == "quiet"
    assert fan_mode(0.5, **kw) == "low"
    assert fan_mode(1.2, **kw) == "medium"
    assert fan_mode(2.5, **kw) == "high"


def test_fan_quiet_hours_and_pv() -> None:
    assert fan_mode(3.0, quiet_hours=True, pv_export=True, available=TCL_FANS) == "quiet"
    assert fan_mode(0.5, quiet_hours=False, pv_export=True, available=TCL_FANS) == "medium"
    assert fan_mode(2.5, quiet_hours=False, pv_export=True, available=TCL_FANS) == "high"


def test_fan_without_ladder() -> None:
    assert fan_mode(1.0, quiet_hours=False, pv_export=False, available=("auto",)) == "auto"
    assert fan_mode(1.0, quiet_hours=False, pv_export=False, available=()) is None
    # Missing steps map to the next lower one the unit has
    assert fan_mode(2.5, quiet_hours=False, pv_export=False, available=("low", "medium")) == (
        "medium"
    )


def test_split_heats_with_trim_and_rounding() -> None:
    cmd = plan_split(_inputs(trim=1.4), CAPS)
    assert cmd.hvac_mode == "heat"
    assert cmd.temperature == 22.0  # 21 + 1.4 rounded to the 1 K step
    assert cmd.fan_mode == "medium"


def test_split_quiet_hours_reason() -> None:
    cmd = plan_split(_inputs(quiet_hours=True), CAPS)
    assert cmd.fan_mode == "quiet"
    assert "quiet hours" in cmd.reason


def test_split_holds_then_stops() -> None:
    idle = dict(demand=Demand.IDLE, source=Source.NONE, previous_mode="heat")
    assert plan_split(_inputs(room=21.5, **idle), CAPS).hvac_mode == "heat"
    assert plan_split(_inputs(room=22.2, **idle), CAPS).hvac_mode == "off"


def test_split_off_for_window_and_radiator() -> None:
    assert plan_split(_inputs(window_open=True), CAPS).hvac_mode == "off"
    cmd = plan_split(_inputs(source=Source.RADIATOR), CAPS)
    assert cmd.hvac_mode == "off" and "district heating" in cmd.reason


def test_split_cools_and_dries() -> None:
    cmd = plan_split(_inputs(demand=Demand.COOL, room=27.0, outdoor=30.0), CAPS)
    assert cmd.hvac_mode == "cool" and cmd.temperature == 25.0 and cmd.fan_mode == "high"
    idle = dict(demand=Demand.IDLE, source=Source.NONE, dehumidify=True)
    assert plan_split(_inputs(outdoor=18.0, **idle), CAPS).hvac_mode == "dry"
    assert plan_split(_inputs(outdoor=5.0, **idle), CAPS).hvac_mode == "off"
    # A sunny winter noon: warm for an hour, cold over the day.
    noon = _inputs(outdoor=12.5, outdoor_slow=4.0, **idle)
    assert plan_split(noon, CAPS).hvac_mode == "off"
    assert plan_split(_inputs(outdoor=18.0, outdoor_slow=16.0, **idle), CAPS).hvac_mode == "dry"


def test_trim_integrates_and_clamps() -> None:
    trim = update_trim(0.0, setpoint=21.0, room=20.0, minutes=60)
    assert abs(trim - 1.8) < 1e-9
    assert update_trim(5.9, setpoint=21.0, room=18.0, minutes=60) == 6.0


def test_radiator_backup_and_source() -> None:
    kw = dict(master_off=False, window_open=False, heat_setpoint=21.0)
    backup = plan_radiator(demand=Demand.HEAT, source=Source.HEAT_PUMP, split_heating=True, **kw)
    assert backup.hvac_mode == "heat" and backup.temperature == 19.0
    main = plan_radiator(demand=Demand.HEAT, source=Source.RADIATOR, split_heating=False, **kw)
    assert main.temperature == 21.0
    cooling = plan_radiator(demand=Demand.COOL, source=Source.HEAT_PUMP, split_heating=False, **kw)
    assert cooling.hvac_mode == "off"
    # A head that reads 0.6 K high gets a setpoint that much higher.
    shifted = plan_radiator(
        demand=Demand.HEAT, source=Source.RADIATOR, split_heating=False, offset=0.6, **kw
    )
    assert shifted.temperature == 21.5 and "+0.6 K" in shifted.reason
    # A neighbour's split that is not enough: the radiator heats to the setpoint.
    helped = plan_radiator(
        demand=Demand.HEAT,
        source=Source.NEIGHBOUR_SPLIT,
        split_heating=True,
        assist_short="Gang EG brings about 130 W of 830 W, radiator helps",
        **kw,
    )
    assert helped.temperature == 21.0 and "radiator helps" in helped.reason


def test_humidifier_hysteresis_and_wall_limit() -> None:
    kw = dict(enabled=True, target=45, window_open=False, modes=("auto", "normal", "sleep"))
    on = plan_humidifier(
        humidity=40, max_humidity=None, quiet_hours=False, currently_on=False, **kw
    )
    assert on.on and on.humidity == 45 and on.mode == "auto"
    # between start threshold and target: keep the current state
    assert plan_humidifier(
        humidity=44, max_humidity=None, quiet_hours=False, currently_on=True, **kw
    ).on
    assert not plan_humidifier(
        humidity=44, max_humidity=None, quiet_hours=False, currently_on=False, **kw
    ).on
    limited = plan_humidifier(
        humidity=35, max_humidity=40.4, quiet_hours=True, currently_on=False, **kw
    )
    assert limited.humidity == 40 and limited.mode == "sleep" and "walls" in limited.reason


def test_humidifier_water_low() -> None:
    cmd = plan_humidifier(
        enabled=True,
        humidity=30,
        target=45,
        max_humidity=None,
        window_open=False,
        quiet_hours=False,
        currently_on=False,
        water_low=True,
    )
    assert not cmd.on and "water" in cmd.reason


def test_purifier() -> None:
    presets = ("Auto", "Normal")
    assert not plan_purifier(PurifierInputs({"pm25": 0, "co2": 2}, presets=presets)).on
    raised = plan_purifier(PurifierInputs({"pm25": 1}, presets=presets))
    assert raised.on and raised.preset == "Auto"
    night = plan_purifier(PurifierInputs({"voc": 2}, quiet_hours=True, presets=presets))
    assert night.percentage == 20
    critical = PurifierInputs({"pm25": 3}, quiet_hours=True, night_max_percentage=10)
    assert plan_purifier(critical).percentage == 10
    assert plan_purifier(PurifierInputs({"pm25": 2}, presets=presets)).percentage == 70
    # Probably droplets: limited even in daytime, instead of Auto or 70 %
    wet = plan_purifier(
        PurifierInputs({"pm25": 3}, presets=presets, droplets=True, night_max_percentage=20)
    )
    assert wet.on and wet.percentage == 20 and wet.preset is None
    # Throttled while the humidifier runs, whatever the pollutant
    both = PurifierInputs(
        {"pm25": 3, "voc": 3}, presets=presets, droplets=True, night_max_percentage=20
    )
    assert plan_purifier(both).percentage == 20


def test_purifier_filters_ahead_of_dusty_outdoor_air() -> None:
    dusty = plan_purifier(PurifierInputs({"pm25": 0}, outdoor_pm25=40))
    assert dusty.on and dusty.percentage == 20 and "outdoor" in dusty.reason
    # No room sensor at all: the outdoor reading alone is enough
    assert plan_purifier(PurifierInputs({}, outdoor_pm25=40)).on
    # Hysteresis: keeps running down to 15 µg/m³, starts only above 25
    assert not plan_purifier(PurifierInputs({}, outdoor_pm25=20)).on
    assert plan_purifier(PurifierInputs({}, outdoor_pm25=20, currently_on=True)).on
    assert not plan_purifier(PurifierInputs({}, outdoor_pm25=10, currently_on=True)).on
    # Night limit still applies
    night = PurifierInputs({}, outdoor_pm25=60, quiet_hours=True, night_max_percentage=10)
    assert plan_purifier(night).percentage == 10
    # A dirty room wins over the gentle outdoor run
    assert plan_purifier(PurifierInputs({"pm25": 2}, outdoor_pm25=60)).percentage == 70


def test_split_assists_neighbours_and_respects_own_room() -> None:
    idle = dict(demand=Demand.IDLE, source=Source.NONE, room=21.0)
    cmd = plan_split(_inputs(assists=(("Bad EG", Demand.HEAT, 1.5),), **idle), CAPS)
    assert cmd.assist and cmd.hvac_mode == "heat" and cmd.temperature == 22.0
    assert cmd.fan_mode == "medium" and "Bad EG" in cmd.reason
    # Own room already 2 K above its setpoint: no more help
    hot = dict(demand=Demand.IDLE, source=Source.NONE, room=23.0, previous_mode="off")
    assert plan_split(_inputs(assists=(("Bad EG", Demand.HEAT, 1.5),), **hot), CAPS).hvac_mode == (
        "off"
    )


def test_split_blocked_by_window_elsewhere() -> None:
    cmd = plan_split(_inputs(blocked="window open in Bad EG"), CAPS)
    assert cmd.hvac_mode == "off" and cmd.reason == "window open in Bad EG"


def _heater(**kw):
    args = dict(
        room=21.0,
        heat_setpoint=21.0,
        demand=Demand.HEAT,
        boost=False,
        running=False,
        start_below=2.0,
    )
    args.update(kw)
    return plan_heater(**args)


def test_heater_for_a_shower() -> None:
    # Setpoint raised to 25 °C for a shower: 4 K behind, the heater starts
    assert _heater(heat_setpoint=25.0).on
    # It keeps going until the setpoint is reached ...
    assert _heater(room=24.5, heat_setpoint=25.0, running=True).on
    # ... and stops there, or when the setpoint drops back after the shower
    assert not _heater(room=25.0, heat_setpoint=25.0, running=True).on
    assert not _heater(room=23.0, heat_setpoint=21.0, running=True).on


def test_heater_stays_off_for_small_gaps() -> None:
    cmd = _heater(room=20.0)
    assert not cmd.on
    assert "other heating is enough" in cmd.reason
    # The boost preset starts it right away
    assert _heater(room=20.0, boost=True).on


def test_heater_off_with_window_cooling_or_not_allowed() -> None:
    assert not _heater(heat_setpoint=25.0, window_open=True).on
    assert not _heater(heat_setpoint=25.0, demand=Demand.COOL).on
    assert not _heater(heat_setpoint=25.0, allowed=False).on
    assert not _heater(room=None, heat_setpoint=25.0).on
