"""Runtime model: the hub and one controller per room.

Everything is push based: state changes of the configured entities trigger
a re-evaluation, plus a periodic tick for time-dependent rules (quiet hours,
stale sensors). Every room computes a plan for its devices. In shadow mode
(the default) the plan is only shown; in active mode the executor in
``control.py`` brings the devices there.
"""

from __future__ import annotations

import logging
import math
import time as _time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import (
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfPower,
)
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import floor_registry as fr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.util import dt as dt_util

from .airflow_store import AirflowStore
from .const import (
    CONF_AREA,
    CONF_AWNINGS,
    CONF_BUF_LAYERS,
    CONF_BUF_MAX,
    CONF_BUF_PV_AUTO,
    CONF_BUF_PV_BOOST,
    CONF_BUF_PV_ENTITY,
    CONF_BUF_PV_NORMAL,
    CONF_BUF_VOLUME,
    CONF_CHP_BRINE,
    CONF_CHP_ELECTRIC,
    CONF_CHP_FLOW,
    CONF_CHP_HOT_WATER,
    CONF_CHP_KIND,
    CONF_CHP_LOCK,
    CONF_CHP_THERMAL,
    CONF_CO2,
    CONF_CONTACT,
    CONF_COVERS,
    CONF_CURTAIN,
    CONF_CURTAIN_DRAWN,
    CONF_DH_ASSIST_AUTO,
    CONF_DH_ASSIST_COLD,
    CONF_DH_ASSIST_LIMIT,
    CONF_DH_ASSIST_LOWER,
    CONF_DH_ASSIST_RAISE,
    CONF_DH_BASE_CONTROL,
    CONF_DH_COAST_AUTO,
    CONF_DH_COAST_LEAD,
    CONF_DH_COAST_PRESET,
    CONF_DH_COMFORT_ENTITY,
    CONF_DH_CONTROLLER,
    CONF_DH_CURVE_AUTO,
    CONF_DH_CURVE_DESIGN_FLOW,
    CONF_DH_CURVE_DESIGN_OUTDOOR,
    CONF_DH_CURVE_ENTITY,
    CONF_DH_CURVE_FOOT,
    CONF_DH_CURVE_FOOT_OUTDOOR,
    CONF_DH_CURVE_FORMAT,
    CONF_DH_CURVE_POINTS,
    CONF_DH_FLOW_TEMP,
    CONF_DH_HEATING_ENERGY,
    CONF_DH_HOT_WATER_ACTIVE,
    CONF_DH_HOT_WATER_ENERGY,
    CONF_DH_HOT_WATER_TEMP,
    CONF_DH_MASTER_FLOW,
    CONF_DH_MASTER_RETURN,
    CONF_DH_POWER,
    CONF_DH_PRIMARY_FLOW,
    CONF_DH_PRIMARY_RETURN,
    CONF_DH_PUMP,
    CONF_DH_RETURN_LIMIT,
    CONF_DH_RETURN_TEMP,
    CONF_DH_SETBACK_ENTITY,
    CONF_DH_SHIFT_AUTO,
    CONF_DH_SUMMER_AUTO,
    CONF_DH_SUMMER_LIMIT,
    CONF_DISTRICT_HEAT_PRICE,
    CONF_DISTRICT_HEAT_PRICE_ENTITY,
    CONF_DOORS,
    CONF_ELECTRICITY_PRICE,
    CONF_ELECTRICITY_PRICE_ENTITY,
    CONF_EXTERIOR_DOORS,
    CONF_FEED_IN_TARIFF,
    CONF_FEED_IN_TARIFF_ENTITY,
    CONF_FLOOR_ACTUATOR,
    CONF_FLOOR_COOLING,
    CONF_FLOOR_COVERING,
    CONF_FLOOR_DUTY,
    CONF_FLOOR_DUTY_STATE,
    CONF_FLOOR_FLOW,
    CONF_FLOOR_MAX_SURFACE,
    CONF_FLOOR_RETURN,
    CONF_FLOOR_SCREED,
    CONF_FLOOR_SURFACE,
    CONF_FUEL_CLIMATE,
    CONF_FUEL_RATE,
    CONF_FUEL_RATED,
    CONF_GRID_POWER,
    CONF_HEATER,
    CONF_HEATER_CONTROL,
    CONF_HEATER_MIN_CYCLE,
    CONF_HEATER_PERIOD,
    CONF_HEATER_PLUG,
    CONF_HEATER_POWER,
    CONF_HEATER_RATED,
    CONF_HEATER_START,
    CONF_HP_CAPACITY,
    CONF_HP_CLIMATE,
    CONF_HP_KIND,
    CONF_HP_MIN_OUTDOOR,
    CONF_HP_POWER,
    CONF_HP_SCOP,
    CONF_HUMIDIFIER,
    CONF_HUMIDIFIER_WATER_LOW,
    CONF_HUMIDITY,
    CONF_HUMIDITY_FALLBACKS,
    CONF_ILLUMINANCE,
    CONF_KIND,
    CONF_LOW_TARIFF_END,
    CONF_LOW_TARIFF_MONTHS,
    CONF_LOW_TARIFF_PRICE,
    CONF_LOW_TARIFF_START,
    CONF_NOTIFY_DATA,
    CONF_NOTIFY_SERVICE,
    CONF_OUTDOOR_HUMIDITY,
    CONF_OUTDOOR_PM25,
    CONF_OUTDOOR_TEMPERATURE,
    CONF_PM25,
    CONF_PREHEAT,
    CONF_PREHEAT_MAX,
    CONF_PRESENCE,
    CONF_PRESENCE_AWAY,
    CONF_PRESENCE_LEAVE,
    CONF_PRESENCE_PERSONS,
    CONF_PRESENCE_RETURN_KM,
    CONF_PURIFIER,
    CONF_PV_BONUS,
    CONF_PV_EXPORT_THRESHOLD,
    CONF_PV_POWER,
    CONF_QUIET_END,
    CONF_QUIET_START,
    CONF_RAD_CLIMATE,
    CONF_RAD_EXPONENT,
    CONF_RAD_KP,
    CONF_RAD_MANUAL,
    CONF_RAD_MANUAL_MODE,
    CONF_RAD_MORE,
    CONF_RAD_NOMINAL_POWER,
    CONF_RAD_OFFSET,
    CONF_RAD_POSITION,
    CONF_RAD_PUMP_OFF,
    CONF_RAD_TI,
    CONF_RAD_VALVE,
    CONF_RAD_WIRELESS,
    CONF_RADON,
    CONF_RADON_FAN,
    CONF_REMINDER_INTERVAL,
    CONF_REMINDER_LEVEL,
    CONF_REPORT,
    CONF_ROOM_A,
    CONF_ROOM_B,
    CONF_SCHEDULE_ENTITY,
    CONF_SETBACK_PRESET,
    CONF_SHADE_POSITION,
    CONF_SOLAR_RADIATION,
    CONF_ST_AREA,
    CONF_ST_COLLECTOR,
    CONF_ST_FLOW,
    CONF_ST_PUMP,
    CONF_ST_RETURN,
    CONF_ST_TANK,
    CONF_TEMPERATURE,
    CONF_TEMPERATURE_FALLBACKS,
    CONF_TRANSFER,
    CONF_VENT_ABS_START,
    CONF_VENT_AFTER_RUN,
    CONF_VENT_HUMIDITY,
    CONF_VENT_INTERVAL,
    CONF_VENT_INTERVAL_RUN,
    CONF_VENT_PURPOSE,
    CONF_VENT_SUPPLY,
    CONF_VENTILATION,
    CONF_VOC,
    CONF_VU_AIRFLOW,
    CONF_VU_CLIMATE,
    CONF_VU_HEAT_POWER,
    CONF_VU_IDLE,
    CONF_VU_RUNNING,
    CONF_VU_SUPPLY_TEMP,
    CONF_WEATHER,
    CONF_WIND_SPEED,
    CONF_WINDOWS,
    CONTROL_ACTIVE,
    CONTROL_SHADOW,
    DEFAULT_BUF_MAX,
    DEFAULT_COOL_SETPOINT,
    DEFAULT_DISTRICT_HEAT_PRICE,
    DEFAULT_ELECTRICITY_PRICE,
    DEFAULT_FEED_IN_TARIFF,
    DEFAULT_FOOT_OUTDOOR,
    DEFAULT_HEAT_SETPOINT,
    DEFAULT_HEATER_START,
    DEFAULT_PURIFIER_NIGHT_LEVEL,
    DEFAULT_PV_BONUS,
    DEFAULT_PV_EXPORT_THRESHOLD,
    DEFAULT_QUIET_END,
    DEFAULT_QUIET_START,
    DEFAULT_RAD_EXPONENT,
    DEFAULT_REMINDER_INTERVAL,
    DEFAULT_REMINDER_LEVEL,
    DEFAULT_REPORT,
    DEFAULT_SETBACK_PRESET,
    DEFAULT_TARGET_HUMIDITY,
    DOMAIN,
    EVENT_MEASUREMENT_DONE,
    EVENT_VENTILATION_REMINDER,
    FUEL_HEAT_PER_LITRE,
    HP_KIND_COOL_ONLY,
    HUMIDIFIER_DROPLET_SECONDS,
    MANUAL_HEAD,
    MANUAL_VALVE,
    MIN_CYCLE_SECONDS,
    OUTSIDE,
    PUMP_OFF_CLOSE,
    PUMP_OFF_HOLD,
    PUMP_OFF_OPEN,
    REPORT_HOUR,
    SECTION_AIR,
    SECTION_BUFFER,
    SECTION_CEILING,
    SECTION_CENTRAL_HP,
    SECTION_DISTRICT_HEATING,
    SECTION_ENERGY,
    SECTION_FLOOR,
    SECTION_FUEL_HEATER,
    SECTION_HEAT_PUMP,
    SECTION_HEATER,
    SECTION_NOTIFICATIONS,
    SECTION_OPENINGS,
    SECTION_OUTDOOR,
    SECTION_PRESENCE,
    SECTION_RADIATOR,
    SECTION_SCHEDULE,
    SECTION_SENSORS,
    SECTION_SHADING,
    SECTION_SOLAR_THERMAL,
    SECTION_VENT_UNIT,
    STALE_AFTER_SECONDS,
    UPDATE_INTERVAL_SECONDS,
    WIRELESS_AUTO,
    WIRELESS_YES,
)
from .control import (
    Desired,
    DeviceControl,
    climate_calls,
    cover_calls,
    fan_calls,
    humidifier_calls,
    number_calls,
    switch_calls,
)
from .core import actuation, air_quality, cop_model, faults, mould, occupancy, psychro
from .core import advice as adv
from .core import air_schedule as asch
from .core import airflow as af
from .core import assist as ast
from .core import balance as bal
from .core import bivalence as biv
from .core import buffer_tank as buf
from .core import calibration as cal
from .core import central_heat_pump as chp
from .core import circuits as cm
from .core import coupling as cpl
from .core import decision_log as dlog
from .core import defrost as df
from .core import floor_heating as fh
from .core import forecast as fc
from .core import heat_flow as hf
from .core import heater_pid as hpid
from .core import heating_curve as hc
from .core import hydraulics as hyd
from .core import ledger as ldg
from .core import meters as mtr
from .core import pipes as pipe_model
from .core import preheat as ph
from .core import presence as pres
from .core import rc_model as rc
from .core import return_index as rix
from .core import return_limit as rlim
from .core import shading as shade
from .core import solar as sun_model
from .core import solar_coast as coast
from .core import solar_thermal as sol
from .core import split_assist as sa
from .core import sun_control as sunc
from .core import thermostat_offset as tof
from .core import valve_control as vctl
from .core import vent_unit as vu
from .core import ventilation as vent
from .core.dispatch import DispatchResult, DispatchSettings, Source, dispatch
from .core.economy import Tariffs, heat_pump_heat_cost, marginal_electricity_price
from .core.graph import Edge, EdgeKind, RoomGraph
from .core.heat_load import calculate, design_load
from .core.heat_pump import PORTABLE_EFFICIENCY, HeatPumpModel, thermal_power
from .core.heat_share import share_heat
from .core.hvac_mode import Demand, ModeDecision, ModeInputs, decide
from .core.radiator import (
    Advice,
    Radiator,
    advise_head,
    advise_valve,
    head_opening,
    head_setpoint,
    share_of_meter,
)
from .core.radiator import combined as combined_radiators
from .core.reminder import Reminder
from .core.schedule import LowTariff, electricity_price, in_window, schedule_state
from .decision_log import DecisionLogStore
from .heat_load import HeatLoadStore
from .learning import LearningStore
from .measurement import MeasurementStore
from .plan_images import PlanImages
from .presets import COMFORT, MANUAL, PresetStore
from .schedules import ScheduleStore

_LOGGER = logging.getLogger(__name__)

# A sensor change asks for an evaluation; changes within this many seconds are
# taken together, so a house of fast power and temperature sensors does not
# re-evaluate every room many times a second.
EVAL_DEBOUNCE_SECONDS = 5.0
# An evaluation slower than this is logged (once at warning level).
EVAL_SLOW_SECONDS = 0.5

FORECAST_INTERVAL = timedelta(minutes=30)

# Device keys that bring heat of their own into a room.
HEAT_SOURCES = ("split", "radiator", "heater")

# A running split below this electrical power is idle: no air flow drawn.
FLOW_MIN_POWER = 60.0
# A split stops when a room it reaches this well has an open window.
BLOCK_SHARE = 0.4

# Electrical draw assumed for a split that is not running yet, to judge
# whether it would fit into the PV surplus.
ASSUMED_HEAT_PUMP_LOAD_W = 800.0

# Relative humidity at the wall surface that the hygrostat keeps below.
SURFACE_RH_TARGET = 75.0
HUMIDITY_BAND = 5.0


class MasterMode:
    """Operating modes of the master thermostat (mirrors HVACMode values)."""

    OFF = "off"
    HEAT = "heat"
    COOL = "cool"
    AUTO = "heat_cool"


@dataclass(slots=True)
@dataclass
class _Surface:
    """One surface heating circuit of a room (floor or ceiling)."""

    key: str  # control key: "floor" or "ceiling"
    conf: Mapping[str, Any]
    circuit: fh.Circuit
    lag: dict[str, float] = field(default_factory=dict)
    circuit_id: str = cm.MAIN  # heating circuit of the substation (core/circuits.py)
    assigned: bool = False  # the circuit was chosen, not the default


class RoomTargets:
    """What the user asked for via the master thermostat and hygrostat."""

    mode: str = MasterMode.AUTO
    heat_setpoint: float = DEFAULT_HEAT_SETPOINT
    cool_setpoint: float = DEFAULT_COOL_SETPOINT
    preset: str = "comfort"
    humidity_on: bool = True
    target_humidity: float = DEFAULT_TARGET_HUMIDITY

    # The setpoints are those of the active preset (see PresetStore), or set
    # by hand with the preset "manual".
    @property
    def effective_heat_setpoint(self) -> float:
        return self.heat_setpoint

    @property
    def effective_cool_setpoint(self) -> float:
        return self.cool_setpoint


@dataclass(slots=True)
class RoomSnapshot:
    """Result of one evaluation of a room. ``None`` means unknown."""

    temperature: float | None = None
    temperature_source: str | None = None
    humidity: float | None = None
    dew_point: float | None = None
    absolute_humidity: float | None = None
    wall_surface_humidity: float | None = None
    mould_risk: bool | None = None
    # Every cold surface of the envelope (core/mould.py), None without one.
    mould: dict[str, Any] | None = None
    max_humidity: float | None = None
    humidity_action: str | None = None

    window_open: bool = False
    exterior_door_open: bool = False
    open_openings: list[str] = field(default_factory=list)

    heat_pump_state: str | None = None
    heat_pump_electric_power: float | None = None
    heat_pump_cop: float | None = None
    heat_pump_thermal_power: float | None = None
    heat_pump_heat_cost: float | None = None

    radiator_valve: float | None = None
    radiator_valve_by_hand: bool = False
    radiator_head_setpoint: float | None = None
    radiator_advice: Advice | None = None
    radiator_power: float | None = None
    radiator_method: str | None = None
    radiator_weight: float = 0.0

    heat_supply: float | None = None
    heater_power: float | None = None  # W, electric = heat
    # Fuel heater (diesel): heat from its fuel rate; never switched.
    fuel_heater_power: float | None = None
    # Heat of the heating pipes in the room (core/pipes.py); part of the
    # district meter's heat, not of the radiator's.
    pipe_power: float | None = None
    fuel_heater_load: float | None = None
    fuel_heater_on: bool | None = None
    # Central ventilation unit (core/vent_unit.py): heat of its supply air
    # (negative: it cools), the airflow and supply temperature, and its
    # heater's electricity shared by airflow (set by the hub).
    vent_unit_power: float | None = None
    vent_unit_airflow: float | None = None
    vent_unit_supply: float | None = None
    vent_unit_running: bool | None = None
    vent_unit_electric: float | None = None
    # Utilisation 0..1 of each source: split output / its capacity, radiator
    # valve (share of what it gives at the current flow temperature), heater
    # power / its rating.
    heat_pump_load: float | None = None
    radiator_load: float | None = None
    heater_load: float | None = None
    # Estimated heat (W, negative when cooling) a neighbour's split brings in,
    # by room name. Not part of heat_supply.
    neighbour_heat: dict[str, float] = field(default_factory=dict)
    # Calculated heat loss (core/heat_load.py): now and at design conditions.
    heat_loss: float | None = None
    heat_loss_design: dict[str, Any] | None = None
    heat_loss_now: dict[str, Any] | None = None
    # Heat-loss measurement: the current or last run, and the latest result.
    measurement: dict[str, Any] | None = None
    measured: dict[str, Any] | None = None
    # Learned RC model of the room (rc_model.summary).
    learned: dict[str, Any] | None = None
    # Learned efficiency of the split (core/cop_model.py) and where the COP
    # in use comes from: "learned", "datasheet" (SCOP) or "estimated".
    cop_learned: dict[str, Any] | None = None
    # Someone in the room (core/occupancy.py): None when there is no signal.
    occupied: bool | None = None
    forecast_source: str | None = None  # "learned" or "calculated" UA in the forecast
    # Sun through the windows now, W (core/solar.py), and how it was found.
    solar_gain: float | None = None
    solar: dict[str, Any] | None = None
    # Waiting for the sun instead of starting a split or heater (core/sun_control.py)
    sun_control: dict[str, Any] | None = None
    occupancy_source: str | None = None
    co2_slope: float | None = None
    heat_pump_cop_source: str | None = None
    # Defrost of the split (core/defrost.py): now, and what was seen so far.
    defrosting: bool | None = None
    defrost: dict[str, Any] | None = None
    defrost_factor: float | None = None
    # Split against district heating by outdoor temperature (core/bivalence.py).
    bivalence: dict[str, Any] | None = None
    # Radiator thermostat against the room sensor (core/thermostat_offset.py).
    thermostat_offset: dict[str, Any] | None = None
    # Faults found in the room (core/faults.py): {code, reason, since}.
    faults: list[dict[str, Any]] = field(default_factory=list)

    air_quality: air_quality.AirQualityResult | None = None
    pm25_ignored: bool = False
    pm25_raw_level: int | None = None  # level of the ignored PM2.5 reading
    ventilation_recommended: bool = False

    quiet_hours: bool = False
    heat_setpoint: float | None = None  # effective, incl. PV bonus
    cool_setpoint: float | None = None
    pv_export: bool = False
    pv_bonus_active: bool = False
    # Everyone gone: the away preset caps the setpoints (core/presence.py)
    away: str | None = None
    schedule_on: bool | None = None
    plan: str | None = None  # name of the weekly plan the room follows
    next_switch: datetime | None = None
    next_preset: str | None = None
    # Preheat for the next warmer block (core/preheat.py)
    preheat: dict[str, Any] | None = None
    heater_control: dict[str, Any] | None = None
    # Surface heating (core/floor_heating.py): W given (+) or taken (−), the
    # valve's open share now (0-1) and the controller's state.
    floor_power: float | None = None
    floor_duty: float | None = None
    floor_control: dict[str, Any] | None = None
    # Every surface circuit of the room (a floor and a ceiling can share one):
    # [{kind, power, duty, control}]; floor_* above add up / show the first.
    surfaces: list[dict[str, Any]] = field(default_factory=list)
    # Outdoor air would cool the room (windows shut): the reason, else None
    free_cooling: str | None = None
    # Blinds and awnings (core/shading.py): mode and reason
    shading: dict[str, Any] | None = None
    preferred_source: str | None = None
    decision: ModeDecision | None = None
    dispatch: DispatchResult | None = None
    heat_pump_allowed: bool = True

    # Room network
    draught: bool = False
    served_by: dict[str, float] = field(default_factory=dict)  # room name -> share
    serving_room: str | None = None  # name of the neighbour whose split serves this room
    serving_id: str | None = None  # its room id
    # Whether that split is enough, see core/assist.py (Supply.as_dict()).
    neighbour_supply: dict[str, Any] | None = None
    split_blocked: str | None = None  # why this room's split must not run
    assists: list[tuple[str, Demand, float]] = field(default_factory=list)


# --- State helpers ------------------------------------------------------------


def _usable(state: State | None, now: datetime) -> bool:
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN, ""):
        return False
    return (now - state.last_reported).total_seconds() <= STALE_AFTER_SECONDS


def _float(hass: HomeAssistant, entity_id: str | None, now: datetime) -> float | None:
    if not entity_id:
        return None
    state = hass.states.get(entity_id)
    if not _usable(state, now):
        return None
    try:
        return float(state.state)  # type: ignore[union-attr]
    except ValueError:
        return None


def _valve_share(hass: HomeAssistant, entity_id: str, now: datetime) -> float | None:
    """Share 0 … 1 a valve gets: an on/off state, or a value in %.

    A switch, relay state or duty number only reports on change, so only a
    measured sensor has to be fresh.
    """
    state = hass.states.get(entity_id)
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN, ""):
        return None
    if state.state in (STATE_ON, STATE_OFF):
        return 1.0 if state.state == STATE_ON else 0.0
    if state.domain == "sensor" and not _usable(state, now):
        return None
    try:
        pct = float(state.state)
    except ValueError:
        return None
    return min(max(pct / 100.0, 0.0), 1.0)


_WIND_FACTOR = {"km/h": 1.0, "m/s": 3.6, "mph": 1.609, "kn": 1.852, "ft/s": 1.097}


def _wind_kmh(hass: HomeAssistant, entity_id: str | None, now: datetime) -> float | None:
    value = _float(hass, entity_id, now)
    if value is None:
        return None
    unit = hass.states.get(entity_id).attributes.get("unit_of_measurement")  # type: ignore[union-attr]
    return value * _WIND_FACTOR.get(unit, 1.0)


# Wall units a tado valve regulates on instead of its own sensor (the
# Smart Thermostat with its wireless receiver SU02; older RU01/RU02).
WIRELESS_THERMOSTAT_MODELS = frozenset({"SU02", "ST01", "RU01", "RU02"})


def find_wireless_thermostat(hass: HomeAssistant, area_id: str | None) -> bool:
    """A wireless room thermostat among the devices of the area."""
    if not area_id:
        return False
    for device in dr.async_entries_for_area(dr.async_get(hass), area_id):
        if hasattr(device, "parent_device_id"):
            continue  # a child device has no manufacturer or model of its own
        maker = (device.manufacturer or "").lower()
        if "tado" in maker and (device.model or "").upper() in WIRELESS_THERMOSTAT_MODELS:
            return True
    return False


def _device_settings(state: State | None, fields: Mapping[str, Any] | None) -> dict[str, Any]:
    """The device's current values of the fields ClimateMesh last sent."""
    if state is None:
        return {}
    return {
        k: state.state if k == "state" else state.attributes.get(k)
        for k in (fields or {"state": None})
    }


def _setting(state: State | None) -> float | None:
    """A setting (number entity, or a climate's target): no staleness."""
    if state is None:
        return None
    try:
        if state.domain == "climate":
            return float(state.attributes["temperature"])
        return float(state.state)
    except (KeyError, TypeError, ValueError):
        return None


def _setpoint_limits(state: State | None) -> dict[str, Any]:
    """min, max and step of a setpoint entity: a number or a climate."""
    attrs = dict(getattr(state, "attributes", {}) or {})
    if state is not None and state.domain == "climate":
        return {
            "min": attrs.get("min_temp", 5.0),
            "max": attrs.get("max_temp", 30.0),
            "step": attrs.get("target_temp_step"),
        }
    return attrs


def _setpoint_service(entity_id: str, value: float) -> tuple[str, str, dict[str, Any]]:
    """The call that writes a setpoint: number.set_value or climate.set_temperature."""
    domain = entity_id.split(".", 1)[0]
    if domain == "climate":
        return "climate", "set_temperature", {"temperature": value}
    return (
        domain if domain in ("number", "input_number") else "number",
        "set_value",
        {"value": value},
    )


# s: walls follow the outdoor temperature with about a day's delay.
OUTDOOR_SLOW_TAU = 24 * 3600.0
SHIFT_HELP_MIN = 50.0  # W of split or heater help that leave a room out of the comfort shift
VALVE_WINDOW = 3 * 3600.0  # s the hydraulic check averages the valves over

# A change of a thermostat's offset setting this soon after our command is ours
# (cloud integrations such as Tado confirm it late).
OFFSET_CONFIRM_SECONDS = 900


def _num_attr(state: State, name: str) -> float | None:
    try:
        return float(state.attributes[name])
    except (KeyError, TypeError, ValueError):
        return None


def _price(hass: HomeAssistant, entity_id: str | None) -> float | None:
    """A price entity in €/kWh; ct/kWh and €/MWh are converted.

    Prices change rarely, so unlike measurements they never go stale.
    """
    if not entity_id:
        return None
    state = hass.states.get(entity_id)
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN, ""):
        return None
    try:
        value = float(state.state)
    except ValueError:
        return None
    unit = str(state.attributes.get("unit_of_measurement") or "").lower().replace(" ", "")
    if unit.startswith(("ct", "cent", "c/")):
        value /= 100
    elif "mwh" in unit:
        value /= 1000
    return value


def _power_w(hass: HomeAssistant, entity_id: str | None, now: datetime) -> float | None:
    """Read a power sensor and normalise it to W."""
    value = _float(hass, entity_id, now)
    if value is None or entity_id is None:
        return None
    unit = hass.states.get(entity_id).attributes.get("unit_of_measurement")  # type: ignore[union-attr]
    if unit == UnitOfPower.KILO_WATT:
        return value * 1000.0
    if unit == UnitOfPower.MEGA_WATT:
        return value * 1_000_000.0
    return value


def _is_on(hass: HomeAssistant, entity_id: str) -> bool:
    state = hass.states.get(entity_id)
    return state is not None and state.state == STATE_ON


def _parse_time(value: str) -> time:
    return time.fromisoformat(value)


def _low_tariff(energy: Mapping[str, Any]) -> LowTariff | None:
    price = energy.get(CONF_LOW_TARIFF_PRICE)
    start, end = energy.get(CONF_LOW_TARIFF_START), energy.get(CONF_LOW_TARIFF_END)
    if price is None or not start or not end:
        return None
    months = frozenset(int(m) for m in energy.get(CONF_LOW_TARIFF_MONTHS) or ())
    return LowTariff(float(price), _parse_time(start), _parse_time(end), months)


_LEVEL_TEXT = {
    "de": {"moderate": "mäßig", "poor": "schlecht", "critical": "kritisch"},
    "en": {"moderate": "moderate", "poor": "poor", "critical": "critical"},
}
_POLLUTANT_TEXT = {"co2": "CO₂", "pm25": "PM2.5", "voc": "VOC", "radon": "Radon"}


def _reminder_text(language: str, room: str, level: str, pollutants: list[str]) -> tuple[str, str]:
    lang = "de" if language.lower().startswith("de") else "en"
    what = ", ".join(_POLLUTANT_TEXT.get(p, p) for p in pollutants)
    level_text = _LEVEL_TEXT[lang].get(level, level)
    if lang == "de":
        return room, f"Luft {level_text} ({what}) – bitte lüften."
    return room, f"Air quality {level_text} ({what}) – please open a window."


SOURCE_NAMES = {
    "de": {
        "split": "Split",
        "radiator": "Heizkörper",
        "floor": "Fußbodenheizung",
        "heater": "Heizlüfter",
        "fuel": "Dieselheizung",
    },
    "en": {
        "split": "split",
        "radiator": "radiators",
        "floor": "floor heating",
        "heater": "heater",
        "fuel": "diesel heater",
    },
}


def _report_text(language: str, period: str, s: dict[str, Any]) -> tuple[str, str]:
    """Title and message of the weekly or monthly report."""
    de = language.startswith("de")
    names = SOURCE_NAMES["de" if de else "en"]

    def num(v: float, digits: int = 0) -> str:
        text = f"{v:,.{digits}f}"
        return text.replace(",", "_").replace(".", ",").replace("_", ".") if de else text

    start = date.fromisoformat(s["start"])
    end = date.fromisoformat(s["end"])
    if de:
        title = (
            f"Heizung: Woche {start:%d.%m.}–{end:%d.%m.}"
            if period == "last_week"
            else f"Heizung: {start:%m/%Y}"
        )
    else:
        title = (
            f"Heating: week {start:%b %d}–{end:%b %d}"
            if period == "last_week"
            else f"Heating: {start:%B %Y}"
        )
    parts = [
        f"{names.get(k, k)} {num(v['heat'])} kWh"
        for k, v in sorted(s["sources"].items(), key=lambda kv: -kv[1]["heat"])
        if v["heat"] >= 0.5
    ]
    rooms = list(s["rooms"].items())[:3]
    if de:
        lines = [
            f"Wärme {num(s['heat'])} kWh, Kosten {num(s['cost'], 2)} €.",
            ", ".join(parts) + "." if parts else "",
            (
                f"Gegenüber nur Fernwärme gespart: {num(s['saved'], 2)} €."
                if s["saved"] >= 0
                else f"Gegenüber nur Fernwärme teurer: {num(-s['saved'], 2)} €."
            ),
            "Teuerste Räume: " + ", ".join(f"{n} {num(r['cost'], 2)} €" for n, r in rooms) + "."
            if rooms
            else "",
        ]
    else:
        lines = [
            f"Heat {num(s['heat'])} kWh, cost {num(s['cost'], 2)} €.",
            ", ".join(parts) + "." if parts else "",
            (
                f"Saved against district heating only: {num(s['saved'], 2)} €."
                if s["saved"] >= 0
                else f"More than district heating only: {num(-s['saved'], 2)} €."
            ),
            "Most expensive rooms: "
            + ", ".join(f"{n} {num(r['cost'], 2)} €" for n, r in rooms)
            + "."
            if rooms
            else "",
        ]
    m = s.get("meters") or {}
    if m.get("hot_water") is not None:
        share = m.get("hot_water_share")
        tail = f" ({num(share)} %)" if share is not None else ""
        if de:
            lines.append(
                f"Laut Zähler: Heizung {num(m.get('heating') or 0)} kWh, "
                f"Warmwasser {num(m['hot_water'])} kWh{tail}."
            )
        else:
            lines.append(
                f"By the meter: heating {num(m.get('heating') or 0)} kWh, "
                f"warm water {num(m['hot_water'])} kWh{tail}."
            )
    return title, "\n".join(line for line in lines if line)


def _measurement_text(language: str, room: str, run: dict[str, Any]) -> tuple[str, str]:
    """Title and text of the message when a heat-loss measurement ended."""
    de = language.lower().startswith("de")
    r = run.get("result")
    if run["phase"] != cal.DONE or not r:
        reason = run.get("reason") or "?"
        if de:
            return f"Wärmeverlust {room}", f"Messung abgebrochen ({reason}), kein Ergebnis."
        return f"Heat loss {room}", f"Measurement aborted ({reason}), no result."

    def num(v: float, d: int = 1) -> str:
        text = f"{v:.{d}f}"
        return text.replace(".", ",") if de else text

    parts = [f"{num(r['h_outside'])} W/K"]
    if r.get("h_calc"):
        parts.append(
            f"{'berechnet' if de else 'calculated'} {num(r['h_calc'])} W/K"
            f" ({round(r['h_outside'] / r['h_calc'] * 100)} %)"
        )
    cool = r.get("cool_down") or {}
    if cool.get("capacity"):
        parts.append(
            f"{'Wärmespeicher' if de else 'heat capacity'} {num(cool['capacity'], 2)} kWh/K, "
            f"τ {num(cool['tau'])} h"
        )
    hours = num(r["hours"])
    if de:
        how = "stabil, automatisch beendet" if r.get("stable") else "fertig"
        return f"Wärmeverlust {room}", f"Messung {how} nach {hours} h: " + " · ".join(parts)
    how = "stable, stopped automatically" if r.get("stable") else "done"
    return f"Heat loss {room}", f"Measurement {how} after {hours} h: " + " · ".join(parts)


def _flatten(values: Iterable[Any]) -> list[str]:
    out: list[str] = []
    for value in values:
        if not value:
            continue
        if isinstance(value, str):
            out.append(value)
        else:
            out.extend(v for v in value if v)
    return out


def measurement_summary(run: dict[str, Any]) -> dict[str, Any]:
    """What the panel shows of a measurement (attribute of the loss sensor)."""
    return {
        "phase": run["phase"],
        "target": run["target"],
        "started": dt_util.utc_from_timestamp(run["started"]).isoformat(),
        "since": dt_util.utc_from_timestamp(run["phase_since"]).isoformat(),
        "settle_h": run["settle_h"],
        "measure_h": run["measure_h"],
        "night_only": run["night_only"],
        "hours": round(run["sums"]["seconds"] / 3600, 2),
        "progress": round(cal.progress(run) * 100),
        "pause": run.get("pause"),
        "reason": run.get("reason"),
        "heater_on": run["heater_on"],
        "result": run.get("result"),
        "cool_h": run.get("cool_h", 0.0),
        "auto_stop": run.get("auto_stop", False),
        # W/K of each counted hour on its own and of the run so far
        "blocks": run.get("blocks") or [],
        "cool": _cool_summary(run.get("cool")),
    }


def _cool_summary(cool: dict[str, Any] | None) -> dict[str, Any] | None:
    """The running cool-down: hours since the heater went off, drop so far."""
    if not cool:
        return None
    return {
        "hours": round(cool["elapsed"] / 3600, 2),
        "start": cool["start"],
        "inside": cool["inside"],
        "drop": round(cool["start"] - cool["inside"], 2),
    }


# --- Hub ----------------------------------------------------------------------


# Outdoor temperatures of a surface circuit's flow curve (°C).
SURFACE_CURVE_OUTDOOR = (-15.0, -10.0, -5.0, 0.0, 5.0, 10.0)


@dataclass
class Circuit:
    """One heating circuit of the substation and what it did this round."""

    id: str
    index: int
    name: str
    conf: Mapping[str, Any]
    base: dict[str, float | None] = field(
        default_factory=lambda: {"comfort": None, "setback": None}
    )
    flow: float | None = None
    ret: float | None = None
    pump_on: bool | None = None
    hydraulics: dict[str, Any] | None = None
    heat_curve: dict[str, Any] | None = None
    # Prefix of reasons and log entries when the house has several circuits.
    tag: str = ""

    @property
    def is_main(self) -> bool:
        return self.id == cm.MAIN


@dataclass(slots=True)
class HubSnapshot:
    @property
    def space_heating_power(self) -> float | None:
        """The meter while it heats rooms: None while warm water charges."""
        return None if self.hot_water_on else self.district_heating_power

    # Central generators (phase 13): see _central_heat_pump / _generation_pass.
    central_hp: dict[str, Any] | None = None
    buffer: dict[str, Any] | None = None
    solar_thermal: dict[str, Any] | None = None
    return_index: dict[str, Any] | None = None  # district heating return (day)
    # Substation counters today (kWh, core/meters.py) and the return limit.
    meters_today: dict[str, Any] | None = None
    return_limit: dict[str, Any] | None = None
    outdoor_temperature: float | None = None
    outdoor_humidity: float | None = None
    outdoor_pm25: float | None = None
    # Outdoor temperature smoothed over a day: walls follow it, not the
    # night's low (mould risk, core/mould.py).
    outdoor_slow: float | None = None
    solar_radiation: float | None = None  # W/m²
    wind_speed: float | None = None  # km/h
    grid_power: float | None = None
    pv_power: float | None = None
    district_heating_power: float | None = None
    hot_water_on: bool = False  # the substation charges warm water now
    heating_pump_on: bool | None = None
    flow_temperature: float | None = None
    return_temperature: float | None = None
    # Substation (core/circuits.py docstring): primary and master side.
    primary_flow: float | None = None
    primary_return: float | None = None
    master_flow: float | None = None
    master_return: float | None = None
    radiator_model_total: float | None = None
    radiator_model_coverage: float | None = None
    pipes: dict[str, Any] | None = None  # heat of the heating pipes (core/pipes.py)
    heat_flow: dict[str, Any] | None = None  # Sankey of the heat (core/heat_flow.py)
    # Air volume flows, room pressures, pressure balance (core/airflow.py).
    air: dict[str, Any] | None = None
    tariffs: Tariffs | None = None
    price_sources: dict[str, str] = field(default_factory=dict)
    # Heat demand of the next 24 h from the weather forecast (core/forecast.py)
    forecast: dict[str, Any] | None = None
    # Hydraulic check of the radiator circuit (core/hydraulics.py)
    hydraulics: dict[str, Any] | None = None
    # Faults of the radiator circuit (core/faults.py).
    faults: list[dict[str, Any]] = field(default_factory=list)
    # Heat sources against the house's heat loss (core/balance.py).
    balance: dict[str, Any] | None = None
    # Heating controller: curve suggestion and summer mode (core/heating_curve.py)
    heat_curve: dict[str, Any] | None = None
    # Anyone home? From the people's phones (core/presence.py); None: not set up
    presence: dict[str, Any] | None = None
    # Recommendations, most urgent first (core/advice.py).
    advice: list[dict[str, Any]] = field(default_factory=list)


class ClimateMeshHub:
    """House-wide state and the set of room controllers."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        options = entry.options
        self.outdoor: Mapping[str, Any] = options.get(SECTION_OUTDOOR, {})
        self.district: Mapping[str, Any] = options.get(SECTION_DISTRICT_HEATING, {})
        self.central_hp: Mapping[str, Any] = options.get(SECTION_CENTRAL_HP) or {}
        self.buffer: Mapping[str, Any] = options.get(SECTION_BUFFER) or {}
        self.solar: Mapping[str, Any] = options.get(SECTION_SOLAR_THERMAL) or {}
        self.energy: Mapping[str, Any] = options.get(SECTION_ENERGY, {})
        self.notify: Mapping[str, Any] = options.get(SECTION_NOTIFICATIONS, {})
        self.presence_conf: Mapping[str, Any] = options.get(SECTION_PRESENCE) or {}
        self.presence_state: dict[str, Any] = pres.new_state()
        self.low_tariff = _low_tariff(self.energy)
        self.rooms: dict[str, RoomController] = {}
        self.connections: list[ConfigSubentry] = []
        self.levels: dict[str, int | None] = {}
        self.fault_state = faults.new_state()
        # Last time the sun was bright (core/rc_model.daylight_skip). Taken
        # as now at start, so a restart never learns right after the sun.
        self.bright_at: float | None = dt_util.utcnow().timestamp()
        self.graph: RoomGraph | None = None
        self.flows: list[dict[str, Any]] = []
        self.snapshot = HubSnapshot()
        self.heat_pump_model = HeatPumpModel()
        self.forecast_entries: list[dict[str, Any]] = []
        self.forecast_fetched: datetime | None = None
        self.forecast_error: str | None = None
        # Sun through each room's windows per forecast hour: [(hour start ts, W)]
        self.sun_series: dict[str, list[tuple[float, float]]] = {}
        self.sun_net: dict[str, tuple[float, ...]] = {}
        self.configuration: tuple = ()
        self.device_id: str | None = None
        self._listeners: list[Callable[[], None]] = []
        self._eval_pending: CALLBACK_TYPE | None = None
        self._slow_logged = False
        # Duration of the evaluations (s): last, slowest, count; see diagnostics.
        self.eval_stats: dict[str, Any] = {"last": None, "max": 0.0, "count": 0}
        self._unsubs: list[CALLBACK_TYPE] = []
        self.presets = PresetStore(hass, entry.entry_id)
        self._unsubs.append(self.presets.add_listener(self._presets_changed))
        self.schedules = ScheduleStore(hass, entry.entry_id)
        self._unsubs.append(self.schedules.add_listener(self._schedules_changed))
        self._condition_unsub: CALLBACK_TYPE | None = None
        self._condition_ids: tuple[str, ...] = ()
        self.heat_load = HeatLoadStore(hass, entry.entry_id)
        self.airflow = AirflowStore(hass, entry.entry_id)
        self._unsubs.append(self.airflow.add_listener(self._schedules_changed))
        self.air_balance: af.BalancePlan | None = None
        self.pressure_plan: dict[str, dict[str, Any]] = {}
        self._balance_sent: dict[str, Any] = {}
        self.plan_images = PlanImages(hass, entry.entry_id)
        self._unsubs.append(self.heat_load.add_listener(self.async_evaluate))
        self.measurement = MeasurementStore(hass, entry.entry_id)
        # Readings of the heat balance over the last hour (core/balance.py).
        self._balance_history: list = []
        self._advice_issue_ids: set[str] = set()
        # Split assist: each room's setpoint and when it was last raised.
        self._assist_setpoints: dict[str, tuple[float, float]] = {}
        # Heating pipes: each line's water temperature, and when last stepped.
        self._pipe_water: dict[str, dict[str, float | None]] = {}
        self._pipe_at: float | None = None
        self._flow_history: list = []  # the heat flow chart's last hour
        # Base comfort and setback setpoints of the district heating
        # controller, set on ClimateMesh's own number entities.
        # Heating circuits (core/circuits.py): the first one's keys are the
        # section's own; its base setpoints are self.dh_base.
        self.circuits: list[Circuit] = []
        found = cm.circuits(self.district)
        for i, c in enumerate(found):
            self.circuits.append(
                Circuit(
                    id=c["id"],
                    index=i,
                    name=cm.label(c, i),
                    conf=c if i else self.district,
                    tag=f"{cm.label(c, i)}: " if len(found) > 1 else "",
                )
            )
        self.circuit_by_id = {c.id: c for c in self.circuits}
        self.dh_base: dict[str, float | None] = self.circuits[0].base
        self._base_writes: dict[str, tuple[float, float]] = {}
        self.learning = LearningStore(hass, entry.entry_id)
        self.decisions = DecisionLogStore(hass, entry.entry_id)

    @callback
    def _presets_changed(self) -> None:
        """A preset value changed: rooms in that preset follow at once."""
        for room in self.rooms.values():
            room.sync_preset()
        self.async_evaluate()

    @property
    def tracked_entities(self) -> list[str]:
        return _flatten(
            [
                self.outdoor.get(CONF_OUTDOOR_TEMPERATURE),
                self.outdoor.get(CONF_OUTDOOR_HUMIDITY),
                self.outdoor.get(CONF_OUTDOOR_PM25),
                self.outdoor.get(CONF_SOLAR_RADIATION),
                self.district.get(CONF_DH_POWER),
                self.district.get(CONF_DH_PUMP),
                self.district.get(CONF_DH_FLOW_TEMP),
                self.district.get(CONF_DH_RETURN_TEMP),
                self.district.get(CONF_DH_CONTROLLER),
                *(
                    c.conf.get(k)
                    for c in self.circuits[1:]
                    for k in (
                        CONF_DH_PUMP,
                        CONF_DH_FLOW_TEMP,
                        CONF_DH_RETURN_TEMP,
                        CONF_DH_CONTROLLER,
                    )
                ),
                self.energy.get(CONF_GRID_POWER),
                self.energy.get(CONF_PV_POWER),
                self.energy.get(CONF_ELECTRICITY_PRICE_ENTITY),
                self.energy.get(CONF_FEED_IN_TARIFF_ENTITY),
                self.energy.get(CONF_DISTRICT_HEAT_PRICE_ENTITY),
                self.presence_conf.get(CONF_PRESENCE_PERSONS),
                self.presence_conf.get(CONF_PRESENCE_AWAY),
            ]
        )

    @property
    def radiator_temperatures_known(self) -> bool:
        return bool(self.district.get(CONF_DH_FLOW_TEMP) and self.district.get(CONF_DH_RETURN_TEMP))

    def add_connection(self, subentry: ConfigSubentry) -> None:
        self.connections.append(subentry)

    def add_room(self, subentry: ConfigSubentry) -> RoomController:
        room = RoomController(self, subentry)
        self.rooms[subentry.subentry_id] = room
        return room

    def _room_levels(self) -> dict[str, int | None]:
        """Floor level of each room, from the floor of its area."""
        areas, floors = ar.async_get(self.hass), fr.async_get(self.hass)
        levels: dict[str, int | None] = {}
        for room_id, room in self.rooms.items():
            area = areas.async_get_area(room.subentry.data.get(CONF_AREA) or "")
            floor = floors.async_get_floor(area.floor_id) if area and area.floor_id else None
            levels[room_id] = floor.level if floor is not None else None
        return levels

    @property
    def has_network(self) -> bool:
        return bool(self.connections)

    @callback
    def async_start(self) -> None:
        self.levels = self._room_levels()
        entities = list(self.tracked_entities)
        entities.extend(c for sub in self.connections if (c := sub.data.get(CONF_CONTACT)))
        for room in self.rooms.values():
            entities.extend(room.tracked_entities)
        if entities:
            self._unsubs.append(
                async_track_state_change_event(
                    self.hass, sorted(set(entities)), self._handle_state_change
                )
            )
        self._track_conditions()
        self._unsubs.append(lambda: self._condition_unsub and self._condition_unsub())
        self._unsubs.append(
            async_track_time_interval(
                self.hass,
                self._handle_tick,
                timedelta(seconds=UPDATE_INTERVAL_SECONDS),
            )
        )
        if self.outdoor.get(CONF_WEATHER):
            self._unsubs.append(
                async_track_time_interval(
                    self.hass, self._async_refresh_forecast, FORECAST_INTERVAL
                )
            )
            self.hass.async_create_background_task(
                self._async_refresh_forecast(), f"{DOMAIN} forecast"
            )
        self.async_evaluate()

    async def _async_refresh_forecast(self, _now: datetime | None = None) -> None:
        """Fetch the hourly forecast of the configured weather entity (read only)."""
        entity = self.outdoor.get(CONF_WEATHER)
        if not entity:
            return
        try:
            response = await self.hass.services.async_call(
                "weather",
                "get_forecasts",
                {"type": "hourly"},
                target={"entity_id": entity},
                blocking=True,
                return_response=True,
            )
        except HomeAssistantError as err:
            # Not every weather integration offers hourly forecasts.
            self.forecast_error = str(err) or type(err).__name__
            _LOGGER.debug("No hourly forecast from %s: %s", entity, err)
            return
        entries = ((response or {}).get(entity) or {}).get("forecast") or []
        self.forecast_entries = list(entries)
        self.forecast_fetched = dt_util.utcnow()
        self.forecast_error = None if entries else "empty"
        self.async_evaluate()

    def forecast_max(self, now: datetime, hours: int = 12) -> float | None:
        """Highest forecast outdoor temperature over the next hours."""
        temps = [h.outdoor for h in fc.parse(self.forecast_entries, now, hours)]
        return max(temps) if temps else None

    def outdoor_at(self, when: datetime, now: datetime) -> float | None:
        """Forecast outdoor temperature for ``when``; else the current one."""
        best = None
        for hour in fc.parse(self.forecast_entries, now):
            if hour.time <= when:
                best = hour.outdoor
            else:
                break
        return best if best is not None else self.snapshot.outdoor_temperature

    def sun_now(self, when: datetime) -> tuple[float, float]:
        """Elevation and azimuth of the sun over the house, degrees."""
        return sun_model.position(when, self.hass.config.latitude, self.hass.config.longitude)

    def _sun_pass(self, now: datetime) -> None:
        """Sun through every room's windows now: learned from its light sensor
        or calculated from the windows and the measured irradiance."""
        elevation, azimuth = self.sun_now(now)
        sun_up = elevation > 0
        irradiance = sun_model.facades(self.snapshot.solar_radiation, elevation, azimuth)
        store = self.heat_load
        ratios = self.learning.house.setdefault("sun_ratio", {})
        for rid, room in self.rooms.items():
            snap = room.snapshot
            data = store.rooms.get(rid)
            wins = sun_model.windows(data, store.house, store.insulated) if data else []
            lux = _float(self.hass, room.sensors.get(CONF_ILLUMINANCE), now)
            klx = sun_model.daylight_klx(lux, sun_up)
            shade = room.sun_factor()
            calculated = (
                sun_model.gain(wins, irradiance, shade)
                if wins and self.snapshot.solar_radiation is not None
                else None
            )
            learned = snap.learned or {}
            per_klx = learned.get("sun") if learned.get("status") == rc.LEARNED else None
            measured = per_klx * klx if per_klx is not None and lux is not None else None
            state = ratios.setdefault(rid, {})
            if measured is not None and calculated is not None and sun_up:
                sun_model.learn_ratio(state, measured, calculated)
            if measured is not None:
                gain, source = measured, "light_sensor"
            elif calculated is not None:
                gain, source = calculated * (state.get("ratio") or 1.0), "windows"
            else:
                gain, source = None, None
            snap.solar_gain = None if gain is None else round(gain)
            snap.solar = {
                "source": source,
                "illuminance": lux,
                "daylight_klx": round(klx, 2),
                "per_klx": per_klx,
                "calculated": None if calculated is None else round(calculated),
                "ratio": None if state.get("ratio") is None else round(state["ratio"], 2),
                "shade": round(shade, 2),
                "elevation": round(elevation, 1),
                "insulated": store.insulated,
                "windows": wins,
            }

    def _forecast_pass(self, now: datetime) -> None:
        """Heat demand of the next hours, room by room, from the forecast."""
        if not self.outdoor.get(CONF_WEATHER):
            return
        hours = fc.parse(self.forecast_entries, now)
        # The sun on the façades, hour by hour (mid-hour, cloud cover of the forecast).
        suns = []
        for hour in hours:
            elevation, azimuth = self.sun_now(hour.time + timedelta(minutes=30))
            ghi = sun_model.cloudy(elevation, hour.cloud)
            suns.append(sun_model.facades(ghi, elevation, azimuth))
        ratios = self.learning.house.get("sun_ratio", {})
        store = self.heat_load
        loads = []
        for rid, room in self.rooms.items():
            load = room.heat_loss_coefficient()
            setpoint = room.snapshot.heat_setpoint or room.targets.effective_heat_setpoint
            if load is None or setpoint is None:
                continue  # no envelope entered and nothing learned yet
            ua, gains, source = load
            data = store.rooms.get(rid)
            wins = sun_model.windows(data, store.house, store.insulated) if data else []
            share = (ratios.get(rid) or {}).get("ratio") or 1.0
            share *= room.sun_factor()
            sun = [round(sun_model.gain(wins, f, share)) for f in suns] if wins else []
            self.sun_series[rid] = [
                (h.time.timestamp(), float(w)) for h, w in zip(hours, sun, strict=False)
            ]
            loads.append(fc.RoomLoad(rid, ua, setpoint, gains, sun))
            room.snapshot.forecast_source = source
            # Sun minus loss per hour, for setting the circuit back ahead of the sun.
            self.sun_net[rid] = (
                tuple(
                    (sun[i] if i < len(sun) else 0.0)
                    - max(ua * (setpoint - h.outdoor) - gains, 0.0)
                    for i, h in enumerate(hours)
                )
                if sun
                else ()
            )
        out = fc.demand(hours, loads)
        out["updated"] = self.forecast_fetched.isoformat() if self.forecast_fetched else None
        out["error"] = self.forecast_error
        out["weather"] = self.outdoor.get(CONF_WEATHER)
        out["sources"] = {
            rid: r.snapshot.forecast_source for rid, r in self.rooms.items() if rid in out["rooms"]
        }
        self.snapshot.forecast = out

    @property
    def circuit_ids(self) -> set[str]:
        return set(self.circuit_by_id)

    def circuit(self, cid: str | None) -> Circuit:
        """A circuit by id; the first one for an unknown id."""
        return self.circuit_by_id.get(cid or cm.MAIN) or self.circuits[0]

    def served(self, c: Circuit) -> set[str] | None:
        """Rooms a circuit heats; None for a house with one circuit (all)."""
        if len(self.circuits) == 1:
            return None
        return {
            rid
            for rid, r in self.rooms.items()
            if (r.radiator is not None and r.radiator_circuit == c.id)
            or any(sf.circuit_id == c.id and sf.assigned for sf in r.surfaces)
        }

    @property
    def has_hydraulics(self) -> bool:
        return any(r.radiator is not None for r in self.rooms.values())

    def _hydraulics_pass(self) -> None:
        """Flow temperature and radiator sizes of the radiator circuit."""
        if not self.has_hydraulics:
            return
        snap = self.snapshot
        ts = dt_util.utcnow().timestamp()
        outdoor = snap.outdoor_temperature
        inputs = []
        own: dict[str, float] = {}  # W from split, heater, fuel heater (3 h)
        need: dict[str, float] = {}  # W the room needs now, before those
        for rid, room in self.rooms.items():
            rs = room.snapshot
            # The valve over the last hours: a thermostat opens and closes.
            # Heat from the room's split, heater and fuel heater meanwhile:
            # the radiator need not give it (averaged like the valve).
            parts = (
                max(rs.heat_pump_thermal_power or 0.0, 0.0),
                rs.heater_power or 0.0,
                rs.fuel_heater_power or 0.0,
                rs.pipe_power or 0.0,
                rs.vent_unit_power or 0.0,
            )
            mean, _ = bal.average(
                room.valve_history,
                ts,
                {"v": rs.radiator_valve, "o": sum(parts)},
                VALVE_WINDOW,
            )
            valve = mean.get("v") if rs.radiator_valve is not None else None
            other_heat = mean.get("o") or 0.0
            own[rid] = other_heat
            load = room.heat_loss_coefficient()
            setpoint = rs.heat_setpoint or room.targets.effective_heat_setpoint
            if load is None or setpoint is None:
                continue
            # Through the inner walls from the neighbours, at the setpoint.
            neighbours = 0.0
            for other_id, h in ((rs.heat_loss_now or {}).get("h_rooms") or {}).items():
                other = self.rooms.get(other_id)
                t = other.snapshot.temperature if other else None
                if t is not None:
                    neighbours += h * (t - setpoint)
            if outdoor is not None:
                need[rid] = max(load[0] * (setpoint - outdoor) - load[1] - neighbours, 0.0)
            if room.radiator is None:
                continue
            design = rs.heat_loss_design or {}
            head = (rs.thermostat_offset or {}).get("thermostat")
            inputs.append(
                hyd.RoomInput(
                    rid,
                    room.radiator,
                    load[0],
                    setpoint,
                    gains=load[1],
                    valve=valve,
                    design_setpoint=design.get("inside"),
                    neighbours=neighbours,
                    temperature=rs.temperature,
                    valve_now=rs.radiator_valve,
                    thermostat=head,
                )
            )
        # A split warms the rooms it opens into too: what its room does not
        # need goes through the open connections (core/heat_share.py).
        net = dict(own)
        if self.graph is not None and need:
            shared = share_heat(self.graph, own, need)
            net = {rid: r.net for rid, r in shared.rooms.items()}
        inputs = [
            replace(r, other_heat=max(net.get(r.room_id, own.get(r.room_id, 0.0)), 0.0))
            for r in inputs
        ]
        # Each circuit with radiators on its own water; the meter is the
        # substation's, so it only calibrates a house with one circuit.
        single = len(self.circuits) == 1
        for c in self.circuits:
            mine = [r for r in inputs if self.rooms[r.room_id].radiator_circuit == c.id]
            if not single and not any(
                r.radiator is not None and r.radiator_circuit == c.id for r in self.rooms.values()
            ):
                continue
            pump_off = c.pump_on is False
            out = hyd.check(
                mine,
                outdoor=snap.outdoor_temperature,
                flow=None if pump_off else c.flow,
                ret=None if pump_off else c.ret,
                design_outdoor=self.heat_load.house["design_outdoor"],
                power=None if pump_off or not single else snap.space_heating_power,
            )
            out["pump_off"] = pump_off
            out["missing"] = [
                rid
                for rid, r in self.rooms.items()
                if r.radiator is not None and r.radiator_circuit == c.id and rid not in out["rooms"]
            ]
            c.hydraulics = out
        snap.hydraulics = self.circuits[0].hydraulics

    def _surface_curve_pass(self) -> None:
        """Flow curve a circuit of only surface heating needs (core/floor_heating.py).

        Per outdoor temperature the flow at which the neediest room's surface,
        open all the time, covers the room's loss at its setpoint: the curve
        the heating curve is fitted to, as the radiators' check gives it.
        """
        snap = self.snapshot
        for c in self.circuits:
            if c.hydraulics is not None and c.hydraulics.get("rooms"):
                continue
            rooms = []
            for rid, room in self.rooms.items():
                surfaces = [sf for sf in room.surfaces if sf.circuit_id == c.id]
                load = room.heat_loss_coefficient()
                sp = room.snapshot.heat_setpoint or room.targets.effective_heat_setpoint
                if surfaces and load is not None and sp is not None:
                    rooms.append((rid, surfaces, load, sp))
            if not rooms:
                continue
            curve = []
            for o in SURFACE_CURVE_OUTDOOR:
                served = []
                for _rid, surfaces, load, sp in rooms:
                    # The room's surfaces share its need by their area.
                    total = sum(sf.circuit.area for sf in surfaces) or 1.0
                    need = max(load[0] * (sp - o) - load[1], 0.0)
                    flows = [
                        fh.required_flow(sf.circuit, need * sf.circuit.area / total, sp)
                        for sf in surfaces
                    ]
                    if all(f is not None for f in flows):
                        served.append(max(flows))
                curve.append({"outdoor": o, "served": max(served) if served else None})
            now_out = snap.outdoor_temperature
            required = None
            if now_out is not None:
                required = max(
                    (
                        f
                        for _rid, surfaces, load, sp in rooms
                        for sf in surfaces
                        if (
                            f := fh.required_flow(
                                sf.circuit,
                                max(load[0] * (sp - now_out) - load[1], 0.0)
                                * sf.circuit.area
                                / (sum(x.circuit.area for x in surfaces) or 1.0),
                                sp,
                            )
                        )
                        is not None
                    ),
                    default=None,
                )
            c.hydraulics = {
                **(c.hydraulics or {}),
                "kind": "surface",
                "curve": curve,
                "required_flow": required,
                "flow": c.flow,
                "rooms": {},
                "surface_rooms": [rid for rid, *_ in rooms],
                "pump_off": c.pump_on is False,
            }
        snap.hydraulics = self.circuits[0].hydraulics

    @property
    def has_controller(self) -> bool:
        return bool(self.district.get(CONF_DH_CONTROLLER))

    def _curve_pass(self, now: datetime) -> None:
        """Heating curve and summer mode of each circuit's controller."""
        for c in self.circuits:
            if c.conf.get(CONF_DH_CONTROLLER):
                self._curve_circuit(c, now)
        self.snapshot.heat_curve = self.circuits[0].heat_curve

    def _curve_circuit(self, c: Circuit, now: datetime) -> None:
        """Heating curve of one controller and summer mode (core/heating_curve.py)."""
        hass, snap = self.hass, self.snapshot
        ctrl = hass.states.get(c.conf[CONF_DH_CONTROLLER])
        attrs = ctrl.attributes if ctrl is not None else {}
        house = self.learning.house
        state = house.setdefault(cm.state_key("heat_curve", c.id), hc.new_state())
        t = now.timestamp()

        def num(key: str) -> float | None:
            try:
                return float(attrs[key])
            except (KeyError, TypeError, ValueError):
                return None

        slope = num("heat_curve")
        # Curve written as flow points: Y1..Y6 (ECL) or the design flow and
        # the foot point (Hoval); the automatic writes the new slope's flow.
        fmt = c.conf.get(CONF_DH_CURVE_FORMAT)
        targets: list[tuple[str, float]] = []
        if fmt == "points" and len(ids := list(c.conf.get(CONF_DH_CURVE_POINTS) or [])) == 6:
            targets = list(zip(ids, hc.ECL_POINTS, strict=True))
        elif fmt == "design" and c.conf.get(CONF_DH_CURVE_DESIGN_FLOW):
            design_out = c.conf.get(CONF_DH_CURVE_DESIGN_OUTDOOR)
            if design_out is None:
                design_out = self.heat_load.house["design_outdoor"]
            targets = [(c.conf[CONF_DH_CURVE_DESIGN_FLOW], float(design_out))]
            if c.conf.get(CONF_DH_CURVE_FOOT):
                foot_out = c.conf.get(CONF_DH_CURVE_FOOT_OUTDOOR)
                targets.append(
                    (c.conf[CONF_DH_CURVE_FOOT], float(foot_out or DEFAULT_FOOT_OUTDOOR))
                )
            design_flow = _setting(hass.states.get(c.conf[CONF_DH_CURVE_DESIGN_FLOW]))
            room_now = num("comfort_setpoint") or num("temperature")
            if room_now is None and c.conf.get(CONF_DH_COMFORT_ENTITY):
                room_now = _setting(hass.states.get(c.conf[CONF_DH_COMFORT_ENTITY]))
            if slope is None and design_flow is not None:
                slope = hc.design_slope(design_flow, room_now or 20.0, float(design_out))
        preset = attrs.get("preset_mode")
        outdoor = num("outdoor_temperature")
        if outdoor is None:
            outdoor = snap.outdoor_temperature
        running = ctrl is not None and ctrl.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN, "off")
        learned = running and hc.learn_gain(
            state,
            outdoor=outdoor,
            flow_target=num("flow_target"),
            room=num("temperature"),
            slope=slope,
        )
        if learned:
            self.learning.stepped()
        comfort = num("comfort_setpoint") or num("temperature")
        # The slope is fitted for the unshifted comfort setpoint: with the
        # shifted one it would undo the parallel shift.
        base = (state.get("shift") or {}).get("base")
        if base is not None and c.conf.get(CONF_DH_COMFORT_ENTITY):
            comfort = base
        hyd_out = c.hydraulics or {}
        by_points = bool(targets)
        auto = bool(c.conf.get(CONF_DH_CURVE_AUTO)) and (
            by_points or bool(c.conf.get(CONF_DH_CURVE_ENTITY))
        )
        advice = hc.advise(
            state,
            now=t,
            slope=slope,
            room=comfort,
            curve=None if hyd_out.get("pump_off") else hyd_out.get("curve"),
            auto=auto and preset != hc.SUMMER_PRESET,
        )
        served = self.served(c)
        heat_wanted = any(
            (r.radiator is not None if served is None else rid in served)
            and r.snapshot.temperature is not None
            and (sp := r.snapshot.heat_setpoint or r.targets.effective_heat_setpoint) is not None
            and r.snapshot.temperature < sp - 1.5
            for rid, r in self.rooms.items()
        )
        limit = float(c.conf.get(CONF_DH_SUMMER_LIMIT) or hc.DEFAULT_SUMMER_LIMIT)
        summer = hc.plan_summer(
            outdoor_slow=snap.outdoor_slow,
            preset=preset,
            limit=limit,
            heat_wanted=heat_wanted,
            by_us=bool(state.get("summer_by_us")),
        )
        if (
            preset is not None
            and preset != hc.SUMMER_PRESET
            and state.get("summer_by_us")
            and t - (state.get("summer_call_at") or 0.0) >= 600
        ):
            state["summer_by_us"] = False  # someone switched it back on
        c.heat_curve = {
            "current": advice.current,
            "suggested": advice.suggested,
            "candidate": advice.candidate,
            "reason": advice.reason,
            "points": list(advice.points),
            "gains": {b: v[0] for b, v in (state.get("gains") or {}).items()},
            "samples": {b: v[1] for b, v in (state.get("gains") or {}).items()},
            "automatic": auto,
            "preset": preset,
            "summer": summer.summer,
            "summer_preset": summer.preset,
            "summer_reason": summer.reason,
            "summer_limit": limit,
            "summer_automatic": bool(c.conf.get(CONF_DH_SUMMER_AUTO)),
            "outdoor_slow": snap.outdoor_slow,
        }

        shift = self._shift_pass(c, state, attrs, t, preset)
        if shift is not None:
            c.heat_curve["shift"] = shift

        # Automatic: only when the user turned it on (default off).
        if advice.auto_step is not None and by_points and comfort is not None:
            # Flow points: the flow of the new slope at each of the curve's points.
            state["auto_at"] = t
            self.learning.stepped()
            values = hc.curve_points(state, advice.auto_step, comfort, tuple(o for _, o in targets))
            for (entity_id, o), value in zip(targets, values, strict=True):
                old = _setting(self.hass.states.get(entity_id))
                if old is not None and abs(old - value) < 0.5:
                    continue
                domain, service, data = _setpoint_service(entity_id, value)
                self.hass.async_create_task(
                    self._controller_call(
                        domain,
                        service,
                        entity_id,
                        data,
                        area="heating_curve",
                        reason=c.tag
                        + f"slope {advice.auto_step:g} at {o:g} °C outdoor: {advice.reason}",
                        old=old,
                    )
                )
        elif advice.auto_step is not None and c.conf.get(CONF_DH_CURVE_ENTITY):
            state["auto_at"] = t
            self.learning.stepped()
            self.hass.async_create_task(
                self._controller_call(
                    "number",
                    "set_value",
                    c.conf[CONF_DH_CURVE_ENTITY],
                    {"value": advice.auto_step},
                    area="heating_curve",
                    reason=c.tag + advice.reason,
                )
            )
        if (
            summer.preset is not None
            and c.conf.get(CONF_DH_SUMMER_AUTO)
            and t - (state.get("summer_call_at") or 0.0) >= 600
        ):
            state["summer_call_at"] = t
            state["summer_by_us"] = summer.summer is True
            self.learning.stepped()
            self.hass.async_create_task(
                self._controller_call(
                    "climate",
                    "set_preset_mode",
                    c.conf[CONF_DH_CONTROLLER],
                    {"preset_mode": summer.preset},
                    area="summer",
                    reason=c.tag + summer.reason,
                )
            )
        self._coast_pass(c, state, t, preset, summer_by_us=bool(state.get("summer_by_us")))
        self._curve_issues(c, advice, summer, auto)

    def _coast_pass(
        self,
        c: Circuit,
        state: dict[str, Any],
        t: float,
        preset: str | None,
        *,
        summer_by_us: bool,
    ) -> None:
        """Set the circuit back ahead of a sunny spell (core/solar_coast.py)."""
        lead = float(c.conf.get(CONF_DH_COAST_LEAD) or coast.DEFAULT_LEAD)
        target = str(c.conf.get(CONF_DH_COAST_PRESET) or coast.DEFAULT_PRESET)
        auto = bool(c.conf.get(CONF_DH_COAST_AUTO))
        by_us = bool(state.get("coast_by_us"))
        served = self.served(c)
        last_call = state.get("coast_call_at") or 0.0
        if by_us and preset not in (None, target) and t - last_call >= coast.CALL_EVERY:
            by_us = state["coast_by_us"] = False  # someone chose another preset
        rooms = [
            coast.Room(
                r.name,
                r.snapshot.temperature,
                r.snapshot.heat_setpoint or r.targets.effective_heat_setpoint,
                self.sun_net.get(rid, ()),
            )
            for rid, r in self.rooms.items()
            if not r.snapshot.window_open and (served is None or rid in served)
        ]
        advice = coast.plan(rooms, lead=lead, active=by_us)
        c.heat_curve["coast"] = {
            "coast": advice.coast,
            "reason": advice.reason,
            "rooms": list(advice.rooms),
            "start": advice.start,
            "end": advice.end,
            "lead": lead,
            "preset": target,
            "active": by_us,
            "automatic": auto,
        }
        if not auto or summer_by_us or preset == hc.SUMMER_PRESET or preset is None:
            return
        if t - last_call < coast.CALL_EVERY:
            return
        new = None
        if advice.coast and not by_us and preset != target:
            state["coast_prev"] = preset
            state["coast_by_us"] = True
            new = target
        elif not advice.coast and by_us:
            state["coast_by_us"] = False
            new = state.get("coast_prev") or hc.WINTER_PRESET
        if new is None:
            return
        state["coast_call_at"] = t
        self.learning.stepped()
        _LOGGER.info("ClimateMesh sets the heating circuit to %s: %s", new, advice.reason)
        self.hass.async_create_task(
            self._controller_call(
                "climate",
                "set_preset_mode",
                c.conf[CONF_DH_CONTROLLER],
                {"preset_mode": new},
                area="sun_coast",
                reason=c.tag + advice.reason,
            )
        )

    def _assist_plan(
        self,
        c: Circuit,
        assist: dict[str, Any],
        t: float,
        hyd_out: Mapping[str, Any],
        preset: str | None,
        raw: float | None,
        active_raw: float | None,
        name: Mapping[str, str],
    ) -> sa.AssistAdvice:
        """Lower the curve while the splits help (core/split_assist.py)."""
        dh = c.conf
        help_w = 0.0
        served = self.served(c)
        for rid, room in self.rooms.items():
            if served is not None and rid not in served:
                continue
            rs = room.snapshot
            if rs.defrosting:
                help_w += room.help_before_defrost  # minutes: still counts as help
                continue
            room.help_before_defrost = max(rs.heat_pump_thermal_power or 0.0, 0.0)
            help_w += room.help_before_defrost
        cold_k = float(dh.get(CONF_DH_ASSIST_COLD) or sa.DEFAULT_COLD)
        cold, warming = [], []
        for rid, e in (hyd_out.get("rooms") or {}).items():
            room = self.rooms.get(rid)
            if e.get("undersized") or e.get("bottleneck") or room is None:
                continue
            if room.snapshot.window_open or self.measurement.running(rid):
                continue
            temp, sp = e.get("temperature"), e.get("setpoint")
            if sp is None:
                continue
            # A raised setpoint: the room heats up on purpose for a while.
            last = self._assist_setpoints.get(rid)
            if last is None or sp < last[0] - 0.05:
                self._assist_setpoints[rid] = (sp, last[1] if last else 0.0)
            elif sp > last[0] + 0.25:
                self._assist_setpoints[rid] = (sp, t)
            raised_at = self._assist_setpoints[rid][1]
            if temp is not None and temp < sp - cold_k:
                if t - raised_at < sa.HEATUP_GRACE:
                    warming.append(name.get(rid, rid))
                else:
                    cold.append((sp - temp, name.get(rid, rid)))
        slope = _setting(self.hass.states.get(dh.get(CONF_DH_CURVE_ENTITY) or ""))
        if slope is None:  # a curve given as points: the slope it stands for
            slope = (c.heat_curve or {}).get("current")
        advice = sa.plan(
            assist,
            now=t,
            auto=bool(dh.get(CONF_DH_ASSIST_AUTO)) and preset != hc.SUMMER_PRESET,
            help_w=help_w,
            flow=None if hyd_out.get("pump_off") else c.flow,
            required=hyd_out.get("required_flow"),
            slope=slope,
            cold=cold,
            warming=warming,
            pump_on=c.pump_on,
            setback=raw is not None and active_raw is not None and abs(active_raw - raw) > 0.05,
            limit=float(dh.get(CONF_DH_ASSIST_LIMIT) or sa.DEFAULT_LIMIT),
            lower_hold=float(dh.get(CONF_DH_ASSIST_LOWER) or sa.DEFAULT_LOWER_HOLD),
            raise_hold=float(dh.get(CONF_DH_ASSIST_RAISE) or sa.DEFAULT_RAISE_HOLD),
        )
        c.heat_curve["assist"] = {
            "offset": advice.offset,
            "flow_offset": advice.flow_offset,
            "direction": advice.direction,
            "reason": advice.reason,
            "excess": advice.excess,
            "help": advice.help,
            "cold_room": advice.cold_room,
            "automatic": bool(dh.get(CONF_DH_ASSIST_AUTO)),
            "limit": float(dh.get(CONF_DH_ASSIST_LIMIT) or sa.DEFAULT_LIMIT),
        }
        return advice

    def _shift_pass(
        self,
        c: Circuit,
        curve_state: dict[str, Any],
        attrs: Mapping[str, Any],
        t: float,
        preset: str | None,
    ) -> dict[str, Any] | None:
        """Parallel shift of the curve through the comfort setpoint (heating_curve.py)."""
        entity_id = c.conf.get(CONF_DH_COMFORT_ENTITY)
        if not entity_id:
            return None
        state = curve_state.setdefault("shift", hc.new_shift_state())
        assist = curve_state.setdefault("assist", sa.new_state())
        number = self.hass.states.get(entity_id)
        raw = _setting(number)
        try:
            active_raw = float(attrs["temperature"])
        except (KeyError, TypeError, ValueError):
            active_raw = None
        # The split-assist offset sits on top of the comfort shift; set by
        # hand since our last write, the value is the new base without it.
        owned = bool(c.conf.get(CONF_DH_BASE_CONTROL))
        offset = float(assist.get("offset") or 0.0)
        if owned:
            # ClimateMesh owns the setpoint: it is our base plus the comfort
            # shift plus the split's lowering; a change at the controller is
            # written over.
            if c.base["comfort"] is None and raw is not None:
                c.base["comfort"] = state.get("base") or raw - offset
            base_c = c.base["comfort"]
            if base_c is not None:
                state["base"] = base_c
                comfort = base_c + float(state.get("owned_shift") or 0.0)
                state["written"] = comfort
            else:
                comfort = None
            active = (
                comfort + (active_raw - raw)
                if comfort is not None and raw is not None and active_raw is not None
                else None
            )
        else:
            written = assist.get("written")
            if raw is not None and written is not None and abs(raw - written) > 0.05:
                assist.update(offset=0.0, written=None)
                offset = 0.0
            comfort = raw - offset if raw is not None else None
            active = active_raw - offset if active_raw is not None else None
        exclude = set()
        hyd_rooms = (c.hydraulics or {}).get("rooms") or {}
        for rid, r in self.rooms.items():
            s = r.snapshot
            if (
                (s.heat_pump_thermal_power or 0) > 0  # the split heats it
                # or one next door through an open connection: its valve
                # closes because of the split, not because the water is warm
                or ((hyd_rooms.get(rid) or {}).get("other_heat") or 0) >= SHIFT_HELP_MIN
                or s.radiator_valve_by_hand  # a hand valve is not a measured opening
                or s.window_open
                or self.measurement.running(rid)
            ):
                exclude.add(rid)
        hyd_out = c.hydraulics or {}
        auto = bool(c.conf.get(CONF_DH_SHIFT_AUTO))
        n_attrs = _setpoint_limits(number)
        advice = hc.plan_shift(
            state,
            now=t,
            comfort=comfort,
            active=active,
            rooms=hyd_out.get("rooms"),
            exclude=exclude,
            auto=auto and preset != hc.SUMMER_PRESET,
            pump_on=c.pump_on,
            min_value=float(n_attrs.get("min", 10.0)),
            max_value=float(n_attrs.get("max", 30.0)),
            step=max(float(n_attrs.get("step", hc.SHIFT_STEP)), hc.SHIFT_STEP),
        )
        name = {rid: r.name for rid, r in self.rooms.items()}
        aid = self._assist_plan(c, assist, t, hyd_out, preset, raw, active_raw, name)
        base_value = advice.target if advice.target is not None else comfort
        if owned and advice.target is not None and c.base["comfort"] is not None:
            state["owned_shift"] = round(advice.target - c.base["comfort"], 2)
            self.learning.stepped()
        if raw is not None and base_value is not None:
            n_min, n_max = float(n_attrs.get("min", 10.0)), float(n_attrs.get("max", 30.0))
            value = hc.setpoint_value(
                base_value + aid.offset,
                min_value=n_min,
                max_value=n_max,
                step=float(n_attrs.get("step") or 0) or None,
            )
            why = f"{advice.reason}; split help: {aid.reason}"
            area = "split_assist" if aid.offset != offset else "comfort_shift"
            if owned:
                why = (
                    f"base {c.base['comfort']:g} °C, shift "
                    f"{float(state.get('owned_shift') or 0.0):+g} K, split {aid.offset:+g} K: {why}"
                )
                self._own_write(entity_id, value, raw, t, area=area, reason=c.tag + why)
            elif abs(value - raw) > 0.05 and (advice.target is not None or aid.offset != offset):
                assist["written"] = value
                self.learning.stepped()
                domain, service, data = _setpoint_service(entity_id, value)
                self.hass.async_create_task(
                    self._controller_call(
                        domain,
                        service,
                        entity_id,
                        data,
                        area=area,
                        reason=c.tag + why,
                        old=raw,
                    )
                )
        setback_id = c.conf.get(CONF_DH_SETBACK_ENTITY)
        setback_raw = _setting(self.hass.states.get(setback_id)) if setback_id else None
        if owned and setback_id:
            if c.base["setback"] is None and setback_raw is not None:
                c.base["setback"] = setback_raw
            sb_attrs = _setpoint_limits(self.hass.states.get(setback_id))
            if c.base["setback"] is not None and setback_raw is not None:
                self._own_write(
                    setback_id,
                    hc.setpoint_value(
                        c.base["setback"],
                        min_value=float(sb_attrs.get("min", 5.0)),
                        max_value=float(sb_attrs.get("max", 30.0)),
                        step=float(sb_attrs.get("step") or 0) or None,
                    ),
                    setback_raw,
                    t,
                    area="base_setpoints",
                    reason=c.tag + f"base setback {c.base['setback']:g} °C, set on ClimateMesh",
                )
        c.heat_curve["base"] = {
            "owned": owned,
            "comfort": c.base["comfort"],
            "setback": c.base["setback"],
            "shift": float(state.get("owned_shift") or 0.0) if owned else None,
            "split": aid.offset,
            "written": raw,
            "setback_written": setback_raw,
        }
        reason = advice.reason
        for rid, room_name in name.items():
            reason = reason.replace(rid, room_name)
        return {
            "current": advice.current,
            "base": advice.base,
            "shift": None
            if advice.current is None or advice.base is None
            else round(advice.current - advice.base, 1),
            "direction": advice.direction,
            "reason": reason,
            "rooms": [name.get(r, r) for r in advice.rooms],
            "left_out": [name.get(r, r) for r in advice.left_out],
            "lead": name.get(advice.lead, advice.lead) if advice.lead else None,
            "automatic": auto,
            "limit": hc.SHIFT_LIMIT,
        }

    # --- Air volume flows and pressures (core/airflow.py) --------------------

    def air_devices(self) -> list[dict[str, Any]]:
        """Every fan with its room, direction and flow settings (or none yet)."""
        conf = self.airflow.config["devices"]
        out: list[dict[str, Any]] = []
        seen: set[str] = set()
        for rid, room in self.rooms.items():
            for key, direction in ((CONF_VENTILATION, "exhaust"), (CONF_VENT_SUPPLY, "supply")):
                for entity_id in _flatten([room.air.get(key)]):
                    if entity_id in seen:
                        continue
                    seen.add(entity_id)
                    out.append(
                        {
                            "entity_id": entity_id,
                            "room": rid,
                            "direction": direction,
                            "controlled": True,
                            "conf": conf.get(entity_id),
                        }
                    )
        for entity_id, dev in conf.items():
            if entity_id in seen or dev.get("room") not in self.rooms:
                continue
            out.append(
                {
                    "entity_id": entity_id,
                    "room": dev["room"],
                    "direction": dev.get("direction", "exhaust"),
                    "controlled": False,
                    "conf": dev,
                }
            )
        return out

    def _device_on(self, entity_id: str, conf: Mapping[str, Any]) -> bool | None:
        st = self.hass.states.get(conf.get("on_entity") or entity_id)
        if st is None or st.state in ("unavailable", "unknown"):
            return None
        if st.domain in ("sensor", "number", "input_number"):
            try:
                return float(st.state) > 0
            except ValueError:
                return None
        return st.state not in (STATE_OFF, "idle", "closed")

    def _flow_m3h(self, entity_id: str | None, now: datetime) -> float | None:
        """A volume flow sensor in m³/h (l/s, l/min and m³/s converted)."""
        value = _float(self.hass, entity_id, now)
        if value is None or entity_id is None:
            return None
        st = self.hass.states.get(entity_id)
        unit = str(st.attributes.get("unit_of_measurement") or "") if st else ""
        unit = unit.replace(" ", "").lower()
        factor = {"l/s": 3.6, "l/min": 0.06, "m³/s": 3600.0, "m3/s": 3600.0, "m³/min": 60.0}.get(
            unit, 1.0
        )
        return value * factor

    def _pressure_hpa(self, entity_id: str | None, now: datetime) -> float | None:
        if not entity_id or (st := self.hass.states.get(entity_id)) is None:
            return None
        value = _float(self.hass, entity_id, now)
        if value is None:
            return None
        unit = str(st.attributes.get("unit_of_measurement") or "hPa")
        return value * {"Pa": 0.01, "kPa": 10.0, "inHg": 33.8639, "psi": 68.9476}.get(unit, 1.0)

    def _air_pass(self, now: datetime) -> None:
        """Flows of every fan, the air balance and the pressure of every room."""
        store = self.airflow
        cfg = store.config
        hass = self.hass
        devices = []
        room_net: dict[str, float] = dict.fromkeys(self.rooms, 0.0)
        net = 0.0
        moved = 0.0
        unknown: list[str] = []
        surplus = 0.0  # net without the unit and the balancing fans
        helpers = set((cfg.get("balance") or {}).get("fans") or [])
        for dev in self.air_devices():
            entity_id, conf = dev["entity_id"], dev["conf"] or {}
            st = hass.states.get(entity_id)
            on = self._device_on(entity_id, conf)
            flow, how = (None, "no flow set") if not dev["conf"] else (None, "")
            if dev["conf"]:
                level = st.attributes.get("percentage") if st is not None else None
                flow, how = af.device_flow(
                    conf,
                    on=on,
                    sensor=self._flow_m3h(conf.get("sensor"), now),
                    power=_power_w(hass, conf.get("power"), now),
                    level=float(level) if level is not None else None,
                )
            sign = 1.0 if dev["direction"] == "supply" else -1.0
            if flow is None:
                if on:
                    unknown.append(entity_id)
            else:
                room_net[dev["room"]] += sign * flow
                net += sign * flow
                moved += flow
                if not conf.get("unit") and entity_id not in helpers:
                    surplus += sign * flow
            devices.append(
                {
                    "entity_id": entity_id,
                    "name": conf.get("name") or (st.name if st is not None else entity_id),
                    "room": dev["room"],
                    "direction": dev["direction"],
                    "controlled": dev["controlled"],
                    "on": on,
                    "flow": None if flow is None else round(flow),
                    "how": how,
                }
            )
        if not devices and not cfg["rooms"] and not cfg["diffs"]:
            self.snapshot.air = None
            self.air_balance = None
            self.pressure_plan = {}
            return

        # Leakage network: envelope by volume, doors, stairs and open windows.
        n50 = float(cfg["house"].get("n50") or af.DEFAULT_N50)
        volumes = {}
        for rid, room in self.rooms.items():
            calc = room.snapshot.heat_loss_now or room.snapshot.heat_loss_design or {}
            volumes[rid] = float(calc.get("volume") or af.DEFAULT_VOLUME)
        estimate = sum(af.envelope_k(n50, v) for v in volumes.values())
        scale = store.learned_k / estimate if store.learned_k and estimate else 1.0
        links = [
            af.Link(rid, "outside", af.envelope_k(n50, v) * scale, af.N_ENVELOPE)
            for rid, v in volumes.items()
        ]
        for rid, room in self.rooms.items():
            if room.snapshot.window_open or room.snapshot.exterior_door_open:
                links.append(af.Link(rid, "outside", af.opening_k(af.AREA_WINDOW_OPEN), 0.5))
        for edge in self.graph.edges if self.graph else ():
            if edge.kind is EdgeKind.DOOR:
                area = af.AREA_DOOR_OPEN if edge.open else af.AREA_DOOR_GAP
            elif edge.kind is EdgeKind.STAIRS:
                area = af.AREA_STAIRS if edge.open else af.AREA_DOOR_GAP
            else:
                area = af.AREA_PASSAGE if edge.open else af.AREA_DOOR_GAP
            links.append(af.Link(edge.a, edge.b, af.opening_k(area), af.N_OPENING))
        pressures = af.solve(list(self.rooms), room_net, links)

        # Measured: barometers (zeroed while calm) and differential sensors.
        ts = now.timestamp()
        outdoor = self._pressure_hpa(cfg["house"].get("outdoor_pressure"), now)
        baro = {
            rid: self._pressure_hpa(r.get("barometer"), now)
            for rid, r in cfg["rooms"].items()
            if rid in self.rooms
        }
        diffs = {d["sensor"]: _float(hass, d["sensor"], now) for d in cfg["diffs"]}
        windows = any(
            r.snapshot.window_open or r.snapshot.exterior_door_open for r in self.rooms.values()
        )
        calm = moved < af.CALM_FLOW and not unknown and not windows
        keyed = {cfg["rooms"][rid]["barometer"]: v for rid, v in baro.items()}
        if af.zero(store.zeroing, ts, calm, keyed, outdoor, diffs):
            store.save_state()
        by_sensor = af.measured(store.zeroing, keyed, outdoor)
        measured: dict[str, float] = {}
        for rid, r in cfg["rooms"].items():
            if r.get("barometer") in by_sensor:
                measured[rid] = by_sensor[r["barometer"]]
        diff_out = []
        for d in cfg["diffs"]:
            value = diffs.get(d["sensor"])
            if value is None:
                continue
            value -= store.zeroing.offsets.get(d["sensor"], 0.0)
            diff_out.append({**d, "pa": round(value, 1)})
            if d["other"] == "outside":
                measured.setdefault(d["room"], value)
        relative = outdoor is None and not any(d["other"] == "outside" for d in cfg["diffs"])
        if not relative and measured:
            mean = sum(measured.values()) / len(measured)
            learned = af.learn_leakage(store.learned_k, estimate, net, mean)
            if learned != store.learned_k:
                store.learned_k = learned
                store.save_state()

        self.pressure_plan = self._pressure_targets(
            now, devices, room_net, links, volumes, measured, diff_out, relative
        )

        # Pressure balance.
        bal_conf = cfg.get("balance") or {}
        plan = None
        if bal_conf.get("enabled"):
            flows = {d["entity_id"]: d for d in devices}
            help_list = []
            for entity_id in bal_conf.get("fans") or []:
                dconf = cfg["devices"].get(entity_id) or {}
                flow = dconf.get("flow")
                if flow is None and dconf.get("points"):
                    flow = max(p[1] for p in dconf["points"])
                if flow is None and (d := flows.get(entity_id)) is not None:
                    flow = d["flow"]
                if flow:
                    help_list.append((entity_id, float(flow)))
            plan = af.plan_balance(
                net=None if unknown else surplus,
                helpers=help_list,
                threshold=float(bal_conf.get("threshold") or 50),
                was_active=store.balancing,
                unit_base=bal_conf.get("unit_base"),
                unit_min=bal_conf.get("unit_min"),
                unit_max=bal_conf.get("unit_max"),
                preset=bal_conf.get("preset"),
            )
            if unknown and not plan.active:
                plan = af.BalancePlan(
                    False,
                    0.0,
                    (),
                    bal_conf.get("unit_base"),
                    None,
                    f"flow unknown: {', '.join(unknown)}",
                )
            if plan.active != store.balancing:
                store.balancing = plan.active
                store.save_state()
                self.log_decision(
                    area="air_balance",
                    action="on" if plan.active else "off",
                    reason=plan.reason,
                    mode="active" if bal_conf.get("active") else "shadow",
                )
            if bal_conf.get("active"):
                self._apply_balance(plan, bal_conf)
        self.air_balance = plan

        self.snapshot.air = {
            "net": round(net),
            "moved": round(moved),
            "unknown": unknown,
            "calm": calm,
            "n50": n50,
            "leakage": round(estimate * scale, 1),
            "leakage_learned": store.learned_k is not None,
            "relative": relative,
            "devices": devices,
            "rooms": {
                rid: {
                    "net": round(room_net[rid]),
                    "pressure": round(pressures.get(rid, 0.0), 1),
                    "measured": None if rid not in measured else round(measured[rid], 1),
                }
                for rid in self.rooms
            },
            "links": af.link_flows(pressures, links),
            "targets": self.pressure_plan,
            "diffs": diff_out,
            "balance": None
            if plan is None
            else {
                "active": plan.active,
                "deficit": round(plan.deficit),
                "fans": list(plan.fans),
                "unit_setpoint": None if plan.unit_setpoint is None else round(plan.unit_setpoint),
                "preset": plan.preset,
                "reason": plan.reason,
                "control": bool(bal_conf.get("active")),
            },
        }

    def _pressure_targets(
        self,
        now: datetime,
        devices: list[dict[str, Any]],
        room_net: dict[str, float],
        links: list[af.Link],
        volumes: dict[str, float],
        measured: dict[str, float],
        diffs: list[dict[str, Any]],
        relative: bool,
    ) -> dict[str, dict[str, Any]]:
        """Fans a room's weekly pressure target needs (a "pressure" block)."""
        cfg = self.airflow.config["devices"]
        previous = self.pressure_plan or {}
        out: dict[str, dict[str, Any]] = {}
        for rid, room in self.rooms.items():
            track = room.air_track("pressure", now)
            block = track.block if track is not None else None
            if not block:
                continue
            target, ref = float(block["target"]), block.get("ref", "house")
            direction = "exhaust" if target < 0 else "supply"
            sign = -1.0 if direction == "exhaust" else 1.0
            fans = []
            current = 0.0
            for d in devices:
                if d["room"] != rid or not d["controlled"] or d["direction"] != direction:
                    continue
                conf = cfg.get(d["entity_id"]) or {}
                cap = conf.get("flow")
                if cap is None and conf.get("points"):
                    cap = max(p[1] for p in conf["points"])
                if cap:
                    fans.append((d["entity_id"], float(cap)))
                    current += d["flow"] or 0.0
            base = room_net[rid] - sign * current

            def dp(
                extra: float, rid: str = rid, base: float = base, sign: float = sign, ref: str = ref
            ) -> float:
                nets = dict(room_net)
                nets[rid] = base + sign * extra
                p = af.solve(list(self.rooms), nets, links)
                if ref == "outside":
                    return p[rid]
                others = [(p[r], volumes[r]) for r in self.rooms if r != rid]
                weight = sum(v for _, v in others)
                return p[rid] - (sum(x * v for x, v in others) / weight if weight else 0.0)

            model_now = dp(current)
            meas = None
            for d in diffs:
                other_ok = d["other"] == "outside" if ref == "outside" else d["other"] != "outside"
                if d["room"] == rid and other_ok:
                    meas = d["pa"]
                elif d["other"] == rid and ref == "house" and d["room"] != "outside":
                    meas = -d["pa"]
            if meas is None and rid in measured:
                if ref == "outside" and not relative:
                    meas = measured[rid]
                elif ref == "house":
                    rest = [v for r, v in measured.items() if r != rid]
                    if rest:
                        meas = measured[rid] - sum(rest) / len(rest)
            error = (meas - model_now) if meas is not None else 0.0
            capacity = sum(c for _, c in fans)

            # Hysteresis: fans that already run for this target stay on until
            # the room is past the target by a dead band, so noisy readings
            # near the target do not toggle them.
            prev = previous.get(rid)
            holding = bool(prev and prev["fans"] and prev["target"] == target)
            goal = af.pressure_goal(target, holding)

            def short(
                extra: float, error: float = error, goal: float = goal
            ) -> bool:  # target not reached yet
                value = dp(extra) + error
                return value > goal if goal < 0 else value < goal

            if not fans:
                need, reason = 0.0, "no fan with a flow for this direction"
            elif short(capacity):
                need, reason = capacity, "target out of reach with all fans"
            else:
                lo, hi = 0.0, capacity
                for _ in range(20):
                    mid = (lo + hi) / 2
                    lo, hi = (mid, hi) if short(mid) else (lo, mid)
                need = hi if short(0.0) else 0.0
                reason = ""
            chosen: list[str] = []
            got = 0.0
            for entity_id, cap in sorted(fans, key=lambda f: -f[1]):
                if got >= need - 1:
                    break
                chosen.append(entity_id)
                got += cap
            ref_name = "outside" if ref == "outside" else "the house"
            now_value = meas if meas is not None else model_now
            text = (
                f"schedule {track.plan}: {target:+.0f} Pa against {ref_name} until {track.until}, "
                f"now {now_value:+.1f} Pa ({'measured' if meas is not None else 'estimated'})"
            )
            if reason:
                text += f"; {reason}"
            out[rid] = {
                "target": target,
                "ref": ref,
                "now": round(now_value, 1),
                "measured": meas is not None,
                "fans": chosen,
                "need": round(need),
                "reason": text,
            }
        return out

    def pressure_wants(self, entity_id: str) -> str | None:
        """Why a room's pressure target runs this fan, or None."""
        for target in (self.pressure_plan or {}).values():
            if entity_id in target["fans"]:
                return target["reason"]
        return None

    def balance_wants(self, entity_id: str) -> str | None:
        """Why the pressure balance runs this supply fan, or None."""
        plan = self.air_balance
        if plan is None or not plan.active or entity_id not in plan.fans:
            return None
        return f"pressure balance: {plan.reason}"

    def _apply_balance(self, plan: af.BalancePlan, conf: Mapping[str, Any]) -> None:
        """The unit's flow setpoint and preset (opt-in ``active``)."""
        sent = self._balance_sent
        if (unit := conf.get("unit_entity")) and plan.unit_setpoint is not None:
            st = self.hass.states.get(unit)
            try:
                current = float(st.state) if st is not None else None
            except ValueError:
                current = None
            target = round(plan.unit_setpoint)
            if current is not None and abs(current - target) >= 5 and sent.get(unit) != target:
                sent[unit] = target
                self.spawn(
                    self._controller_call(
                        unit.split(".", 1)[0],
                        "set_value",
                        unit,
                        {"value": target},
                        area="air_balance",
                        reason=plan.reason,
                        old=current,
                    ),
                    "climate_mesh air balance",
                )
            elif current is not None and abs(current - target) < 5:
                sent.pop(unit, None)
        entity = conf.get("preset_entity")
        if not entity or (st := self.hass.states.get(entity)) is None:
            return
        domain = entity.split(".", 1)[0]
        current = st.state if domain == "select" else st.attributes.get("preset_mode")
        if plan.active:
            target = conf.get("preset")
            sent.setdefault("restore", current if current != target else None)
        else:
            target = sent.pop("restore", None)
        if not target or current == target:
            return
        service, data = (
            ("select_option", {"option": target})
            if domain == "select"
            else ("set_preset_mode", {"preset_mode": target})
        )
        self.spawn(
            self._controller_call(
                domain, service, entity, data, area="air_balance", reason=plan.reason, old=current
            ),
            "climate_mesh air balance",
        )

    def _vent_unit_pass(self, now: datetime) -> None:
        """A ventilation unit's heater electricity, divided by airflow."""
        by_meter: dict[str, dict[str, float | None]] = {}
        for rid, room in self.rooms.items():
            room.snapshot.vent_unit_electric = None
            meter = room.vent_unit_conf.get(CONF_VU_HEAT_POWER)
            if meter and room.vent_unit_conf.get(CONF_VU_AIRFLOW):
                flow = room.snapshot.vent_unit_airflow
                if room.snapshot.vent_unit_running is False:
                    flow = 0.0
                by_meter.setdefault(meter, {})[rid] = flow
        for meter, flows in by_meter.items():
            power = _power_w(self.hass, meter, now)
            for rid, share in vu.shares(flows, power).items():
                self.rooms[rid].snapshot.vent_unit_electric = round(share, 1)

    def _pipe_pass(self, now: datetime) -> None:
        """Heat the heating pipes give off, into their rooms (core/pipes.py)."""
        snap = self.snapshot
        runs = self.heat_load.house.get("pipes") or []
        for room in self.rooms.values():
            if room.snapshot.pipe_power is not None:
                room.snapshot.pipe_power = None
                room.finish_heat_supply()
        if not runs:
            snap.pipes = None
            self._pipe_water.clear()
            return
        t = now.timestamp()
        dt = 0.0 if self._pipe_at is None else min(t - self._pipe_at, 3600.0)
        self._pipe_at = t
        # Rooms whose radiator takes water now: a valve a little open, or a
        # radiator without a valve reading that gives heat.
        open_rooms = set()
        for rid, room in self.rooms.items():
            rs = room.snapshot
            if rs.radiator_valve is not None:
                if rs.radiator_valve * 100.0 >= pipe_model.OPEN_VALVE:  # 0..1
                    open_rooms.add(rid)
            elif (rs.radiator_power or 0.0) > 20.0:
                open_rooms.add(rid)
        name = {rid: r.name for rid, r in self.rooms.items()}
        sources = {
            "heating": (snap.flow_temperature, snap.return_temperature),
            "primary": (snap.primary_flow, snap.primary_return),
            "master": (snap.master_flow, snap.master_return),
            "dhw": (_float(self.hass, self.district.get(CONF_DH_HOT_WATER_TEMP), now), None),
        }
        # The master side moves while a heating circuit's pump or the boiler runs.
        pumps = [c.pump_on for c in self.circuits]
        substation_on = (
            True
            if snap.hot_water_on or any(p is True for p in pumps)
            else (False if pumps and all(p is False for p in pumps) else None)
        )
        per_room: dict[str, float] = {}
        items, total = [], 0.0
        for run in runs:
            supply, ret = sources[run["circuit"]]
            if run.get("supply_entity"):
                supply = _float(self.hass, run["supply_entity"], now)
            if run.get("return_entity"):
                ret = _float(self.hass, run["return_entity"], now)
            room = self.rooms.get(run["room"]) if run["room"] else None
            if room is not None:
                ambient = room.snapshot.temperature
            elif run.get("ambient_entity"):
                ambient = _float(self.hass, run["ambient_entity"], now)
                if ambient is None:
                    ambient = run.get("ambient")
            else:
                ambient = run.get("ambient")
            fed_open = open_rooms & set(run["feeds"]) if run["feeds"] else open_rooms
            flows = pipe_model.moving(
                run,
                pump_on=substation_on if run["circuit"] == "master" else snap.heating_pump_on,
                open_rooms=open_rooms,
            )
            state = self._pipe_water.setdefault(run["id"], {})
            lines = pipe_model.step(
                run, state, supply=supply, ret=ret, ambient=ambient, is_moving=flows, dt=dt
            )
            heat = sum(line.heat for line in lines)
            total += heat
            if room is not None:
                per_room[run["room"]] = per_room.get(run["room"], 0.0) + heat
            items.append(
                {
                    "id": run["id"],
                    "name": run["name"] or run["id"],
                    "room": name.get(run["room"]) if run["room"] else None,
                    "heat": round(heat),
                    "moving": flows,
                    "water": {line.which: line.water for line in lines},
                    "ambient": None if ambient is None else round(ambient, 1),
                    "reason": pipe_model.reason(run, flows, [name.get(r, r) for r in fed_open])
                    if ambient is not None
                    else "temperature of the surroundings unknown",
                }
            )
        for rid, heat in per_room.items():
            self.rooms[rid].snapshot.pipe_power = round(heat, 1)
            self.rooms[rid].finish_heat_supply()
        meter = snap.space_heating_power
        radiators = snap.radiator_model_total
        snap.pipes = {
            "total": round(total),
            "in_rooms": round(sum(per_room.values())),
            "elsewhere": round(total - sum(per_room.values())),
            "unexplained": None
            if meter is None or radiators is None
            else round(meter - radiators - total),
            "items": items,
        }

    def _own_write(
        self,
        entity_id: str,
        value: float,
        current: float,
        t: float,
        *,
        area: str = "base_setpoints",
        reason: str = "",
    ) -> None:
        """Write a setpoint ClimateMesh owns, at most every 5 min for the same value."""
        if abs(value - current) <= 0.05:
            return
        last = self._base_writes.get(entity_id)
        if last is not None and abs(last[0] - value) <= 0.05 and t - last[1] < 300:
            return
        self._base_writes[entity_id] = (value, t)
        domain, service, data = _setpoint_service(entity_id, value)
        self.hass.async_create_task(
            self._controller_call(
                domain,
                service,
                entity_id,
                data,
                area=area,
                reason=reason or "ClimateMesh owns this setpoint",
                old=current,
            )
        )

    def set_base(self, kind: str, value: float, circuit: str = cm.MAIN) -> None:
        """A base setpoint set on ClimateMesh's number entity."""
        self.circuit(circuit).base[kind] = float(value)
        self.async_evaluate()

    @property
    def has_central_heat_pump(self) -> bool:
        return bool(self.central_hp.get(CONF_CHP_ELECTRIC) or self.central_hp.get(CONF_CHP_THERMAL))

    @property
    def has_buffer(self) -> bool:
        return bool(self.buffer.get(CONF_BUF_LAYERS) and self.buffer.get(CONF_BUF_VOLUME))

    @property
    def has_solar_thermal(self) -> bool:
        return bool(self.solar.get(CONF_ST_COLLECTOR))

    def _central_heat_pump(self, snap: HubSnapshot, now: datetime) -> None:
        """COP, lock and hot water of the central heat pump; its heat price for the water."""
        if not self.has_central_heat_pump:
            return
        hass, conf = self.hass, self.central_hp
        kind = conf.get(CONF_CHP_KIND) or chp.AIR
        flow = _float(hass, conf.get(CONF_CHP_FLOW), now)
        if flow is None:
            flow = snap.flow_temperature
        elif snap.flow_temperature is None:
            snap.flow_temperature = flow  # the circuit's flow for the radiators
        reading = chp.Reading(
            flow=flow,
            outdoor=snap.outdoor_temperature,
            brine=_float(hass, conf.get(CONF_CHP_BRINE), now),
            electric=_power_w(hass, conf.get(CONF_CHP_ELECTRIC), now),
            thermal=_power_w(hass, conf.get(CONF_CHP_THERMAL), now),
            locked=bool(conf.get(CONF_CHP_LOCK)) and _is_on(hass, conf[CONF_CHP_LOCK]),
            hot_water=bool(conf.get(CONF_CHP_HOT_WATER)) and _is_on(hass, conf[CONF_CHP_HOT_WATER]),
        )
        state = self.learning.house.setdefault("central_hp", chp.new_state())
        out = chp.step(state, kind, reading)
        if state.get("samples"):
            self.learning.stepped()
        tariffs = snap.tariffs
        price = chp.heat_price(tariffs.electricity_price, out["cop"]) if tariffs else None
        out["heat_price"] = None if price is None else round(price, 4)
        if price is not None and tariffs is not None:
            # The water's heat comes from the heat pump, not from a district network.
            snap.tariffs = Tariffs(
                electricity_price=tariffs.electricity_price,
                feed_in_tariff=tariffs.feed_in_tariff,
                district_heat_price=price,
            )
            snap.price_sources["district_heat_price"] = "central_heat_pump"
        snap.central_hp = out

    def _generation_pass(self, now: datetime) -> None:
        """Buffer charge (and PV surplus into it), solar thermal yield and priority."""
        hass, snap = self.hass, self.snapshot
        # The buffer must reach the warmest flow any circuit needs.
        needed = max(
            (
                c.hydraulics["required_flow"]
                for c in self.circuits
                if c.hydraulics and c.hydraulics.get("required_flow") is not None
            ),
            default=None,
        )
        layers: list[float] = []
        if self.has_buffer:
            conf = self.buffer
            for entity_id in _flatten([conf.get(CONF_BUF_LAYERS)]):
                if (t := _float(hass, entity_id, now)) is not None:
                    layers.append(t)
            t_min = max(buf.MIN_USEFUL, float(needed or 0.0))
            out = buf.charge(
                layers,
                float(conf[CONF_BUF_VOLUME]),
                t_min,
                float(conf.get(CONF_BUF_MAX) or DEFAULT_BUF_MAX),
            )
            if out is not None:
                export = -snap.grid_power if snap.grid_power is not None else None
                threshold = float(
                    self.energy.get(CONF_PV_EXPORT_THRESHOLD, DEFAULT_PV_EXPORT_THRESHOLD)
                )
                state = self.learning.house.setdefault("buffer_pv", {})
                plan = buf.plan_pv_charge(
                    state,
                    now=now.timestamp(),
                    export=export,
                    threshold=threshold,
                    charge_share=out["charge"],
                )
                out["pv_charge"] = plan.boost
                out["reason"] = plan.reason
                out["pv_automatic"] = bool(conf.get(CONF_BUF_PV_AUTO))
                self._buffer_setpoint(plan.boost)
            snap.buffer = out
        if self.has_solar_thermal:
            conf = self.solar
            collector = _float(hass, conf.get(CONF_ST_COLLECTOR), now)
            tank = _float(hass, conf.get(CONF_ST_TANK), now)
            if tank is None and layers:
                tank = layers[-1]
            pump = _is_on(hass, conf[CONF_ST_PUMP]) if conf.get(CONF_ST_PUMP) else None
            area = conf.get(CONF_ST_AREA)
            watts = sol.power(
                pump_on=pump,
                collector=collector,
                tank=tank,
                outdoor=snap.outdoor_temperature,
                radiation=snap.solar_radiation,
                area=float(area) if area else None,
                flow_lmin=_float(hass, conf.get(CONF_ST_FLOW), now),
                return_temp=_float(hass, conf.get(CONF_ST_RETURN), now),
            )
            state = self.learning.house.setdefault("solar_thermal", {})
            day = dt_util.as_local(now).date().isoformat()
            today = sol.integrate(state, now.timestamp(), watts, day)
            first, why = sol.priority(collector=collector, tank=tank, needed=needed, watts=watts)
            snap.solar_thermal = {
                "power": None if watts is None else round(watts),
                "today_kwh": today,
                "collector": collector,
                "tank": tank,
                "pump": pump,
                "priority": first,
                "reason": why,
            }
            self.learning.stepped()

    def _buffer_setpoint(self, boost: bool) -> None:
        """Opt-in: the tank setpoint for PV surplus, else the normal one."""
        conf = self.buffer
        entity_id = conf.get(CONF_BUF_PV_ENTITY)
        if not conf.get(CONF_BUF_PV_AUTO) or not entity_id:
            return
        value = conf.get(CONF_BUF_PV_BOOST if boost else CONF_BUF_PV_NORMAL)
        state = self.hass.states.get(entity_id)
        if value is None or state is None:
            return
        try:
            if abs(float(state.state) - float(value)) < 0.05:
                return
        except ValueError:
            pass
        last = self.learning.house.get("buffer_pv", {}).get("call_at") or 0.0
        t = dt_util.utcnow().timestamp()
        if t - last < 300:
            return  # give the device time to report back
        self.learning.house.setdefault("buffer_pv", {})["call_at"] = t
        domain = entity_id.split(".", 1)[0]
        self.hass.async_create_task(
            self._controller_call(
                domain,
                "set_value",
                entity_id,
                {"value": float(value)},
                area="buffer_pv",
                reason="PV surplus: charge the tank" if boost else "no PV surplus: normal setpoint",
                old=_setting(state),
            )
        )

    async def _controller_call(
        self,
        domain: str,
        service: str,
        entity_id: str,
        data: dict[str, Any],
        *,
        area: str = "heating_controller",
        reason: str = "",
        old: Any = None,
    ) -> None:
        if old is None and (st := self.hass.states.get(entity_id)) is not None:
            old = st.attributes.get("preset_mode") if "preset_mode" in data else _setting(st)
        status = "sent"
        try:
            await self.hass.services.async_call(
                domain, service, {"entity_id": entity_id, **data}, blocking=True
            )
        except (HomeAssistantError, ValueError) as err:
            status = f"error: {err}"
            _LOGGER.warning("Heating controller %s.%s failed: %s", domain, service, err)
        new = next(iter(data.values())) if len(data) == 1 else data
        self.log_decision(
            area=area,
            device=entity_id,
            action="set",
            old=old,
            new=new,
            reason=reason,
            mode="active",
            status=status,
        )

    def hub_values(self) -> dict[str, Any]:
        """House-wide measurements for a log entry."""
        s = self.snapshot
        return {
            "outdoor": s.outdoor_temperature,
            "flow": s.flow_temperature,
            "return": s.return_temperature,
            "primary_return": s.primary_return,
            "master_flow": s.master_flow,
            "district_power": s.district_heating_power,
        }

    def log_decision(self, room: RoomController | None = None, **fields: Any) -> None:
        """One entry in the decision log, with the measurements of the moment."""
        values = self.hub_values()
        if room is not None:
            values.update(room.log_values())
            fields.setdefault("room", room.room_id)
            fields.setdefault("room_name", room.name)
        self.decisions.log.add(dt_util.utcnow().timestamp(), values=values, **fields)
        self.decisions.save()

    def _log_plans(self, room: RoomController, now: datetime) -> None:
        """A room's device plan, when what it wants changed."""
        active = room.control_mode == CONTROL_ACTIVE
        values: dict[str, Any] | None = None
        for key, (desired, reason) in room.plan.items():
            control = room.controls.get(key)
            entry_key = f"{room.room_id}|{key}"
            if self.decisions.log.last.get(entry_key) == dlog.clean(desired):
                continue
            if values is None:
                values = {**self.hub_values(), **room.log_values()}
            self.decisions.log.track(
                entry_key,
                desired,
                now.timestamp(),
                room=room.room_id,
                room_name=room.name,
                area=dlog.area_of(key),
                device=control.entity_id if control is not None else None,
                reason=reason,
                mode="active" if active else "shadow",
                status=control.status if active and control is not None else None,
                values=values,
            )

    def _curve_issues(
        self, c: Circuit, advice: hc.CurveAdvice, summer: hc.SummerAdvice, auto: bool
    ) -> None:
        """Repair notices for a suggestion the user applies by hand."""
        hass = self.hass
        curve_id, summer_id = cm.state_key("heat_curve", c.id), cm.state_key("summer_mode", c.id)
        if advice.suggested is not None and not auto:
            ir.async_create_issue(
                hass,
                DOMAIN,
                curve_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="heat_curve",
                translation_placeholders={
                    "current": f"{advice.current:.1f}",
                    "suggested": f"{advice.suggested:.1f}",
                    "reason": c.tag + advice.reason,
                },
            )
        else:
            ir.async_delete_issue(hass, DOMAIN, curve_id)
        if summer.preset is not None and not c.conf.get(CONF_DH_SUMMER_AUTO):
            ir.async_create_issue(
                hass,
                DOMAIN,
                summer_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="summer_on" if summer.summer else "summer_off",
                translation_placeholders={
                    "reason": c.tag + summer.reason,
                    "preset": summer.preset,
                },
            )
        else:
            ir.async_delete_issue(hass, DOMAIN, summer_id)

    def _smooth_outdoor(self, value: float | None, now: datetime) -> float | None:
        """Outdoor temperature averaged with a time constant of a day."""
        t = now.timestamp()
        house = self.learning.house
        kept = house.get("outdoor_slow")  # [value, at], kept over restarts
        if value is None:
            return kept[0] if kept else None
        if not kept:
            house["outdoor_slow"] = [value, t]
            return value
        old, at = kept
        weight = 1.0 - math.exp(-max(t - at, 0.0) / OUTDOOR_SLOW_TAU)
        house["outdoor_slow"] = [round(old + (value - old) * weight, 3), t]
        return house["outdoor_slow"][0]

    def _balance_pass(self) -> None:
        """What the sources give against what the house loses."""
        snap = self.snapshot
        outdoor = snap.outdoor_temperature
        rooms = []
        losses: dict[str, float | None] = {}
        for rid, r in self.rooms.items():
            s = r.snapshot
            # Loss to outside from the learned room model where there is one
            # (the same as the forecast), else from the envelope; heat moving
            # between rooms stays in the house.
            load = r.heat_loss_coefficient()
            loss = source = None
            if load is not None and s.temperature is not None and outdoor is not None:
                loss = max(load[0] * (s.temperature - outdoor), 0.0)
                source = load[2]
            losses[rid] = loss
            rooms.append(
                bal.RoomHeat(
                    rid,
                    radiator=s.radiator_power,
                    heat_pump=s.heat_pump_thermal_power,
                    heat_pump_electric=s.heat_pump_electric_power,
                    heater=s.heater_power,
                    fuel=s.fuel_heater_power,
                    ventilation=s.vent_unit_power,
                    loss=loss,
                    loss_source=source,
                )
            )
        snap.balance = bal.balance(
            rooms,
            meter=snap.space_heating_power,
            pipes=(snap.pipes or {}).get("total"),
            history=self._balance_history,
            now=dt_util.utcnow().timestamp(),
        )
        self._heat_flow_pass(losses)

    def _heat_flow_pass(self, losses: Mapping[str, float | None]) -> None:
        """Sources, carriers, rooms and losses for the Sankey chart, over an hour."""
        snap = self.snapshot
        own: dict[str, dict[str, float]] = {}
        supply: dict[str, float] = {}
        demand: dict[str, float | None] = {}
        for rid, r in self.rooms.items():
            s = r.snapshot
            own[rid] = {
                "radiator": max(s.radiator_power or 0.0, 0.0),
                "pipe": max(s.pipe_power or 0.0, 0.0),
                "split": max(s.heat_pump_thermal_power or 0.0, 0.0),
                "heater": max(s.heater_power or 0.0, 0.0),
                "fuel": max(s.fuel_heater_power or 0.0, 0.0),
                "ventilation": max(s.vent_unit_power or 0.0, 0.0),
            }
            supply[rid] = (
                own[rid]["split"] + own[rid]["heater"] + own[rid]["fuel"] + own[rid]["ventilation"]
            )
            loss = losses.get(rid)
            demand[rid] = (
                None if loss is None else max(loss - own[rid]["radiator"] - own[rid]["pipe"], 0.0)
            )
        flows = (
            share_heat(self.graph, supply, demand).flows
            if self.graph is not None and any(supply.values())
            else []
        )
        per = hf.shared(own, flows)
        flat: dict[str, float | None] = {
            "meter": snap.space_heating_power,
            "elsewhere": (snap.pipes or {}).get("elsewhere"),
            "electric": sum(
                r.snapshot.heat_pump_electric_power or 0.0 for r in self.rooms.values()
            ),
        }
        for rid, kinds in per.items():
            for kind, value in kinds.items():
                flat[f"{rid}|{kind}"] = value
            flat[f"{rid}|loss"] = losses.get(rid)
        mean, covered = bal.average(self._flow_history, dt_util.utcnow().timestamp(), flat)
        rows = [
            hf.RoomFlow(
                rid,
                r.name,
                loss=mean.get(f"{rid}|loss"),
                **{k: mean.get(f"{rid}|{k}") or 0.0 for k in hf.CARRIERS},
            )
            for rid, r in self.rooms.items()
        ]
        flow = hf.build(
            rows,
            meter=mean.get("meter"),
            pipes_elsewhere=mean.get("elsewhere") or 0.0,
            split_electric=mean.get("electric"),
        )
        flow["averaged_min"] = round(covered / 60)
        snap.heat_flow = flow

    def _fault_pass(self, now: datetime) -> None:
        """Faults of every room and of the radiator circuit."""
        snap = self.snapshot
        t = now.timestamp()
        for room in self.rooms.values():
            water = self.circuit(room.radiator_circuit)
            room.find_faults(t, pump_on=water.pump_on, flow=water.flow)
        if self.district.get(CONF_DH_FLOW_TEMP) and self.district.get(CONF_DH_RETURN_TEMP):
            faults.record(
                self.fault_state,
                t,
                {
                    "pump": snap.heating_pump_on is not False,
                    "flow": snap.flow_temperature,
                    "ret": snap.return_temperature,
                },
            )
            snap.faults = faults.hub_faults(
                self.fault_state,
                t,
                pump_on=snap.heating_pump_on is not False,
                outdoor=snap.outdoor_temperature,
            )
            # Return temperature figure of the day (core/return_index.py).
            state = self.learning.house.setdefault("return_index", rix.new_state())
            day = dt_util.as_local(now).date().isoformat()
            rix.record(
                state,
                t,
                day,
                pump_on=snap.heating_pump_on,
                flow=snap.flow_temperature,
                ret=snap.return_temperature,
                power=snap.space_heating_power,
                outdoor=snap.outdoor_temperature,
            )
            snap.return_index = rix.summary(state, day)
            self.learning.stepped()
        # The return the heating plant gets back: its own figure of the day.
        if snap.primary_flow is not None or self.district.get(CONF_DH_PRIMARY_RETURN):
            day = dt_util.as_local(now).date().isoformat()
            pstate = self.learning.house.setdefault("return_index_primary", rix.new_state())
            rix.record(
                pstate,
                t,
                day,
                pump_on=None,
                flow=snap.primary_flow,
                ret=snap.primary_return,
                power=snap.district_heating_power,
                outdoor=snap.outdoor_temperature,
            )
            primary = rix.summary(pstate, day)
            if primary is not None:
                snap.return_index = {**(snap.return_index or {}), "primary": primary}
            self.learning.stepped()

    def _substation_pass(self, now: datetime) -> None:
        """Counters of heating and warm water per day, the return limit's share."""
        snap, dh = self.snapshot, self.district
        readings: dict[str, float | None] = {}
        for name, key in (
            ("heating", CONF_DH_HEATING_ENERGY),
            ("hot_water", CONF_DH_HOT_WATER_ENERGY),
        ):
            state = self.hass.states.get(dh.get(key) or "")
            try:
                readings[name] = float(state.state) if state is not None else None
            except ValueError:
                readings[name] = None
        if any(v is not None for v in readings.values()):
            mstate = self.learning.house.setdefault("meters", mtr.new_state())
            today = dt_util.as_local(now).date()
            if mtr.count(mstate, today.isoformat(), readings):
                self.learning.stepped()
            t = mtr.totals(mstate, today, today)
            snap.meters_today = {
                "heating": t.get("heating", 0.0) if readings.get("heating") is not None else None,
                "hot_water": t.get("hot_water", 0.0)
                if readings.get("hot_water") is not None
                else None,
                "hot_water_share": mtr.hot_water_share(t),
            }
        limit_id = dh.get(CONF_DH_RETURN_LIMIT)
        if limit_id:
            state = self.hass.states.get(limit_id)
            active = (
                None
                if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN)
                else state.state == STATE_ON
            )
            heating = any(c.pump_on for c in self.circuits) or snap.hot_water_on
            lstate = self.learning.house.setdefault("return_limit", rlim.new_state())
            rlim.record(lstate, now.timestamp(), heating=heating, active=active)
            snap.return_limit = {"active": active, "share": rlim.share(lstate)}

    def _advice_pass(self, now: datetime) -> None:
        """Collect the recommendations; urgent ones become repair notices."""
        snap = self.snapshot
        rooms = []
        for rid, room in self.rooms.items():
            rs = room.snapshot
            aq = rs.air_quality
            rooms.append(
                {
                    "id": rid,
                    "faults": rs.faults,
                    "mould": (rs.mould or {}).get("level"),
                    "mould_reason": mould.reason(rs.mould) if rs.mould else None,
                    "air": {k: int(v) for k, v in aq.by_pollutant.items()} if aq else {},
                    "radon_value": _float(self.hass, room.sensors.get(CONF_RADON), now),
                }
            )
        hub = {
            "faults": snap.faults,
            "heat_curve": snap.heat_curve,
            "return_index": snap.return_index,
            "hydraulics": snap.hydraulics,
            "circuits": [
                {"id": c.id, "tag": c.tag, "heat_curve": c.heat_curve, "hydraulics": c.hydraulics}
                for c in self.circuits[1:]
            ],
            "return_limit": snap.return_limit,
        }
        state = self.learning.house.setdefault("advice", adv.new_state())
        before = dict(state.get("since") or {})
        items = adv.collect(state, now.timestamp(), hub, rooms)
        if state.get("since") != before:
            self.learning.stepped()
        for item in items:
            room = self.rooms.get(item["room"]) if item["room"] else None
            item["room_name"] = room.name if room else None
        snap.advice = items
        self._advice_issues(items)

    def _advice_issues(self, items: list[dict[str, Any]]) -> None:
        """One repair notice per urgent recommendation, gone once it is."""
        wanted: dict[str, dict[str, Any]] = {}
        for item in adv.urgent(items):
            issue_id = "advice_" + item["key"].replace(":", "_")
            wanted[issue_id] = item
        for issue_id in self._advice_issue_ids - wanted.keys():
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        for issue_id, item in wanted.items():
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                is_persistent=False,
                severity=ir.IssueSeverity.ERROR
                if item["code"] in ("mould_condensation", "fault")
                else ir.IssueSeverity.WARNING,
                translation_key="advice_" + item["code"],
                translation_placeholders={
                    "room": item.get("room_name") or "",
                    "reason": item["reason"],
                },
            )
        self._advice_issue_ids = set(wanted)

    @callback
    def async_stop(self) -> None:
        self._cancel_pending_eval()
        while self._unsubs:
            self._unsubs.pop()()

    @callback
    def async_add_listener(self, update: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.append(update)

        @callback
        def remove() -> None:
            self._listeners.remove(update)

        return remove

    @callback
    def _handle_state_change(self, event: Event[EventStateChangedData]) -> None:
        entity_id = event.data["entity_id"]
        now = dt_util.utcnow()
        for room in self.rooms.values():
            for key, control in room.controls.items():
                if control.entity_id == entity_id:
                    before = control.override_until
                    control.observe(event.data["old_state"], event.data["new_state"], now)
                    if control.override_until is not None and control.override_until != before:
                        until = dt_util.as_local(control.override_until).strftime("%H:%M")
                        self.log_decision(
                            room,
                            area=dlog.area_of(key),
                            device=entity_id,
                            action="override",
                            old=control.last_command,
                            new=_device_settings(event.data["new_state"], control.last_command),
                            reason=f"changed outside ClimateMesh; control paused until {until}",
                            mode="user",
                        )
        self._request_evaluate()

    @callback
    def _request_evaluate(self) -> None:
        """Evaluate soon, taking the sensor changes until then together."""
        if EVAL_DEBOUNCE_SECONDS <= 0:
            self.async_evaluate()
            return
        if self._eval_pending is not None:
            return

        @callback
        def _run(_now: datetime) -> None:
            self._eval_pending = None
            self.async_evaluate()

        self._eval_pending = async_call_later(self.hass, EVAL_DEBOUNCE_SECONDS, _run)

    @callback
    def _cancel_pending_eval(self) -> None:
        if self._eval_pending is not None:
            self._eval_pending()
            self._eval_pending = None

    @staticmethod
    def _flows(graph: RoomGraph, owners: list[RoomController]) -> list[dict[str, Any]]:
        """Warm or cold air of running splits: one entry per hop of its best paths."""
        flows = []
        for owner in owners:
            snap = owner.snapshot
            state = snap.heat_pump_state
            if state not in ("heat", "cool", "heat_cool", "auto"):
                continue
            power = snap.heat_pump_electric_power
            if power is not None and power < FLOW_MIN_POWER:
                continue  # on but idle
            heating = state != "cool" and (snap.heat_pump_thermal_power or 0) >= 0
            source = owner.subentry.subentry_id
            for node, (share, parent) in graph.reach_paths(source, heating=heating).items():
                flows.append(
                    {
                        "source": source,
                        "from": parent,
                        "to": node,
                        "share": round(share, 2),
                        "mode": "heat" if heating else "cool",
                    }
                )
        return flows

    def design_inside(self) -> dict[str, float]:
        """Design inside temperature of every room: its comfort setpoint."""
        return {rid: self.presets.get(rid, COMFORT)[0] for rid in self.rooms}

    def _heat_load_pass(self) -> None:
        """Calculated heat loss of every room with an envelope, now and at design."""
        store = self.heat_load
        if not store.rooms:
            return
        outdoor = self.snapshot.outdoor_temperature
        temps = {rid: r.snapshot.temperature for rid, r in self.rooms.items()}
        defaults = self.design_inside()
        for rid, room in self.rooms.items():
            data = store.rooms.get(rid)
            if data is None:
                continue
            snap = room.snapshot
            snap.heat_loss_design = design_load(rid, store.rooms, store.house, defaults).as_dict()
            if snap.temperature is None or outdoor is None:
                continue
            # Now: as the house is this season (window insulation in or out).
            now = calculate(data, store.active_house, snap.temperature, outdoor, temps)
            snap.heat_loss = round(now.total)
            snap.heat_loss_now = now.as_dict()

    def radon_through_doors(self, room_id: str, now: datetime) -> tuple[float | None, str | None]:
        """Highest radon of a neighbour whose door to this room is open."""
        best: tuple[float | None, str | None] = (None, None)
        for sub in self.connections:
            ends = (sub.data.get(CONF_ROOM_A), sub.data.get(CONF_ROOM_B))
            contact = sub.data.get(CONF_CONTACT)
            if room_id not in ends or not contact or not _is_on(self.hass, contact):
                continue
            other = self.rooms.get(ends[1] if ends[0] == room_id else ends[0])
            if other is None:
                continue
            value = _float(self.hass, other.sensors.get(CONF_RADON), now)
            if value is not None and (best[0] is None or value > best[0]):
                best = (value, other.name)
        return best

    def _open_doors(self, room_id: str) -> bool:
        """Whether a door of this room with a contact is open now."""
        for sub in self.connections:
            if room_id not in (sub.data.get(CONF_ROOM_A), sub.data.get(CONF_ROOM_B)):
                continue
            contact = sub.data.get(CONF_CONTACT)
            if contact and _is_on(self.hass, contact):
                return True
        return False

    def measurement_inputs(self, room: RoomController) -> cal.Inputs:
        snap = room.snapshot
        now_calc = snap.heat_loss_now or {}
        h_rooms = dict(now_calc.get("h_rooms") or {})
        heater_state = self.hass.states.get(room.heater_conf.get(CONF_HEATER, ""))
        other = (snap.heat_supply or 0.0) - (snap.heater_power or 0.0)
        other += sum(v for v in snap.neighbour_heat.values() if v > 0)
        sun = self.hass.states.get("sun.sun")
        rated = room.heater_conf.get(CONF_HEATER_RATED)
        return cal.Inputs(
            inside=snap.temperature,
            outdoor=self.snapshot.outdoor_temperature,
            heater_power=snap.heater_power,
            heater_rated=float(rated) if rated else None,
            other_heat=other,
            neighbours={
                rid: t
                for rid in h_rooms
                if rid in self.rooms and (t := self.rooms[rid].snapshot.temperature) is not None
            },
            window_open=snap.window_open or snap.exterior_door_open,
            door_open=self._open_doors(room.room_id),
            sun_up=sun is not None and sun.state == "above_horizon",
            occupied=bool(snap.occupied),
            heater_available=heater_state is not None
            and heater_state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN),
            h_rooms=h_rooms,
        )

    def _measurement_pass(self, now: datetime) -> None:
        """Advance every running heat-loss measurement (survives restarts)."""
        store = self.measurement
        ts = now.timestamp()
        for rid, room in self.rooms.items():
            room.measurement_cmd = None
            run = store.running(rid)
            if run is None:
                continue
            before = run["phase"]
            x = self.measurement_inputs(room)
            if "heater" not in room.controls:
                self.stop_measurement(room, "no_heater")
                continue
            if room.control_mode != CONTROL_ACTIVE:
                # Shadow mode never switches devices. Right after a restart the
                # mode is not restored yet: wait (switching to shadow ends it).
                continue
            room.measurement_cmd = cal.step(run, ts, x)
            store.stepped(rid, before, room.snapshot.heat_loss_now)
            if run["phase"] not in cal.RUNNING:
                room.measurement_cmd = None
                self.notify_measurement(room, run)
        for rid, room in self.rooms.items():
            run = store.runs.get(rid)
            room.snapshot.measurement = None if run is None else measurement_summary(run)
            history = store.results.get(rid)
            room.snapshot.measured = history[0] if history else None

    def learning_inputs(self, room: RoomController) -> rc.Inputs:
        """One reading for the room's learned model, or why it does not count."""
        snap = room.snapshot
        heat = snap.heat_supply
        if heat is None and not any(k in room.controls for k in HEAT_SOURCES):
            heat = 0.0  # no heat source of its own
        # Conduction through inner walls, as the heat-load calculation has it.
        h_rooms = (snap.heat_loss_now or {}).get("h_rooms") or {}
        neighbours = 0.0
        for rid, h in h_rooms.items():
            other = self.rooms.get(rid)
            t = other.snapshot.temperature if other else None
            if t is not None and snap.temperature is not None:
                neighbours += h * (t - snap.temperature)
        # Air exchange through open connections (doors, passages, stairs) is
        # learned as part of the model; it only needs the differences.
        open_drive = 0.0
        open_edges: dict[str, float] = {}
        for edge in self.graph.edges if self.graph else ():
            if not edge.open or room.room_id not in (edge.a, edge.b):
                continue
            other = self.rooms.get(edge.other(room.room_id))
            t = other.snapshot.temperature if other else None
            if t is not None and snap.temperature is not None:
                open_drive += t - snap.temperature
                if edge.id:
                    open_edges[edge.id] = t - snap.temperature
        sun = self.hass.states.get("sun.sun")
        sun_up = sun is not None and sun.state == "above_horizon"
        lux = _float(self.hass, room.sensors.get(CONF_ILLUMINANCE), dt_util.utcnow())
        # With a light sensor the model learns the sun by day as well; without
        # one, by day only on a dull one, when the weather station says so.
        skip = (
            None
            if lux is not None
            else rc.daylight_skip(
                sun_up,
                self.snapshot.solar_radiation,
                self.bright_at,
                dt_util.utcnow().timestamp(),
            )
        )
        if skip is not None:
            pass  # the sun's gain is unknown: nothing else matters
        elif snap.window_open or snap.exterior_door_open or snap.draught:
            skip = "window"
        elif any(v for v in snap.neighbour_heat.values()):
            skip = "neighbour_split"
        elif self.measurement.running(room.room_id):
            skip = "measurement"
        # The room's own split while heating: handed to the COP learner
        # once the room model is sure (see core/rc_model.py).
        split_electric = split_heat = split_ideal = 0.0
        thermal = snap.heat_pump_thermal_power
        outdoor = self.snapshot.outdoor_temperature
        if (
            room.has_heat_pump
            and thermal is not None
            and thermal > 0
            and snap.heat_pump_electric_power
            and snap.temperature is not None
            and outdoor is not None
        ):
            split_electric = snap.heat_pump_electric_power
            split_heat = thermal
            ideal = self.heat_pump_model.carnot_heating(snap.temperature, outdoor)
            split_ideal = split_electric * ideal
        return rc.Inputs(
            inside=snap.temperature,
            outdoor=outdoor,
            heat=heat,
            neighbours=neighbours,
            open_drive=open_drive,
            open_edges=open_edges,
            occupied=1.0 if snap.occupied else 0.0,
            daylight=sun_model.daylight_klx(lux, sun_up),
            split_electric=split_electric,
            split_heat=split_heat,
            split_ideal=split_ideal,
            skip=skip,
        )

    def cop_summary(self, room: RoomController) -> dict[str, Any]:
        """The split's learned efficiency, COP at the data-sheet points."""
        state = self.learning.cop.get(room.room_id) or cop_model.new(0.0)
        model = room.heat_pump_prior

        def cop_at(eta: float, room: float, outdoor: float) -> float:
            return model.with_efficiency(eta).cop_heating(room, outdoor)

        out = cop_model.summary(state, cop_at)
        out["since"] = (
            dt_util.utc_from_timestamp(out["since"]).isoformat() if out["samples"] else None
        )
        out["default_efficiency"] = model.carnot_efficiency
        out["default_source"] = "scop" if room.heat_pump.get(CONF_HP_SCOP) else "typical"
        return out

    def reset_cop(self, room: RoomController) -> None:
        """Forget the split's learned efficiency; the default η applies again."""
        self.learning.reset_cop(room.room_id)
        self._learning_pass(dt_util.utcnow(), only=room.room_id)

    def reset_learning(self, room: RoomController) -> None:
        """Forget what the room's model learned and start again from the prior."""
        self.learning.reset(room.room_id)
        self._learning_pass(dt_util.utcnow(), only=room.room_id)

    def _learning_pass(self, now: datetime, only: str | None = None) -> None:
        """Feed every room's learned model (no device is ever switched for it)."""
        ts = now.timestamp()
        store = self.learning
        for rid, room in self.rooms.items():
            if only is not None and rid != only:
                continue
            snap = room.snapshot
            design = snap.heat_loss_design
            prior = design["h_outside"] + design["h_ventilation"] if design else None
            # A heater measurement beats the calculation as the start value.
            measured = snap.measured or {}
            if measured.get("h_outside") and not measured.get("estimated"):
                prior = measured["h_outside"]
            # ... and its cool-down the heat capacity.
            capacity = (measured.get("cool_down") or {}).get("capacity")
            area = (self.heat_load.rooms.get(rid) or {}).get("area")
            state = store.learner(rid, prior, area, ts, capacity)
            rc.step(state, ts, self.learning_inputs(room))
            if (sample := rc.take_cop_sample(state)) is not None:
                store.add_cop_sample(rid, sample, ts)
            pair = rc.take_coupling_sample(state)
            if pair is not None and (found := cpl.sample(pair)) is not None:
                store.add_coupling_sample(found[0], found[1], ts)
            out = rc.summary(state)
            if out["since"] is not None:
                out["since"] = dt_util.utc_from_timestamp(out["since"]).isoformat()
            snap.learned = out
            snap.cop_learned = self.cop_summary(room) if room.heat_pump_heats else None
        store.stepped()

    def stop_measurement(self, room: RoomController, reason: str) -> None:
        """End a running measurement of ``room`` now (with a result if enough)."""
        run = self.measurement.running(room.room_id)
        if run is None:
            return
        now_calc = room.snapshot.heat_loss_now or {}
        cal.finish(run, dt_util.utcnow().timestamp(), reason, dict(now_calc.get("h_rooms") or {}))
        self.measurement.ended(room.room_id, room.snapshot.heat_loss_now)

    def _network_pass(self) -> None:
        """Draught, split reach into neighbouring rooms, and assisting splits."""
        if not self.connections:
            return
        edges = []
        for sub in self.connections:
            a, b = sub.data.get(CONF_ROOM_A), sub.data.get(CONF_ROOM_B)
            if a not in self.rooms or (b != OUTSIDE and b not in self.rooms):
                continue  # a room was removed
            kind = EdgeKind(sub.data.get(CONF_KIND, "door"))
            contact = sub.data.get(CONF_CONTACT)
            # A contact decides, also on stairs and passages with a door;
            # without one a door counts as closed, an opening as open.
            is_open = _is_on(self.hass, contact) if contact else kind is not EdgeKind.DOOR
            transfer = sub.data.get(CONF_TRANSFER)
            edges.append(
                Edge(
                    a,
                    b,
                    kind,
                    is_open,
                    sub.title,
                    None if transfer is None else float(transfer) / 100,
                    sub.subentry_id,
                )
            )
        graph = RoomGraph(set(self.rooms), edges, self.levels)
        self.graph = graph

        windows = {
            rid
            for rid, r in self.rooms.items()
            if r.snapshot.window_open or r.snapshot.exterior_door_open
        }
        draught = graph.draught(windows)
        for rid, room in self.rooms.items():
            room.snapshot.draught = rid in draught

        owners = [r for r in self.rooms.values() if "split" in r.controls]
        self.flows = self._flows(graph, owners)
        for flow in self.flows:
            source = self.rooms.get(flow["source"])
            target = self.rooms.get(flow["to"])
            thermal = source.snapshot.heat_pump_thermal_power if source else None
            if target is not None and thermal:
                target.snapshot.neighbour_heat[source.name] = round(thermal * flow["share"])
        reach = {
            o.subentry.subentry_id: (
                graph.reach(o.subentry.subentry_id, heating=True),
                graph.reach(o.subentry.subentry_id, heating=False),
            )
            for o in owners
        }
        # A split must not heat or cool through an open window it reaches well.
        for owner in owners:
            heat_reach, cool_reach = reach[owner.subentry.subentry_id]
            for rid in windows:
                share = max(heat_reach.get(rid, 0.0), cool_reach.get(rid, 0.0))
                if rid in self.rooms and share >= BLOCK_SHARE:
                    owner.snapshot.split_blocked = f"window open in {self.rooms[rid].name}"

        for rid, room in self.rooms.items():
            snap = room.snapshot
            for owner in owners:
                share = reach[owner.subentry.subentry_id][0].get(rid)
                if share:
                    snap.served_by[owner.name] = round(share, 2)
            demand = snap.decision.demand if snap.decision else Demand.IDLE
            if demand is Demand.IDLE or snap.window_open or snap.exterior_door_open:
                continue
            if self.measurement.running(rid):  # no help from neighbours while measuring
                continue
            best: tuple[float, RoomController, float] | None = None
            for owner in owners:
                if owner is room or not owner.can_assist(demand):
                    continue
                heat_reach, cool_reach = reach[owner.subentry.subentry_id]
                share = (heat_reach if demand is Demand.HEAT else cool_reach).get(rid)
                cost = owner.snapshot.heat_pump_heat_cost
                if not share or cost is None:
                    continue
                # Part of the output warms (or cools) the rooms in between.
                effective = cost / (0.5 + 0.5 * share)
                if best is None or effective < best[0]:
                    best = (effective, owner, share)
            if best is None:
                continue
            cost, owner, share = best
            room.run_dispatch(
                snap,
                neighbour_cost=cost,
                neighbour_note=f"{owner.name}, {share * 100:.0f} % reach",
            )
            if snap.dispatch and snap.dispatch.source is Source.NEIGHBOUR_SPLIT:
                snap.serving_room = owner.name
                snap.serving_id = owner.subentry.subentry_id
                target = (
                    (snap.heat_setpoint or room.targets.effective_heat_setpoint)
                    if demand is Demand.HEAT
                    else (snap.cool_setpoint or room.targets.effective_cool_setpoint)
                )
                error = abs(target - (snap.temperature or target))
                owner.snapshot.assists.append((room.name, demand, error))

    def _assist_pass(self, now: datetime) -> None:
        """Whether a neighbour's split is enough for each room it heats."""
        ts = now.timestamp()
        outdoor = self.snapshot.outdoor_temperature
        for rid, room in self.rooms.items():
            snap = room.snapshot
            owner = self.rooms.get(snap.serving_id or "")
            demand = snap.decision.demand if snap.decision else Demand.IDLE
            if owner is None or self.graph is None or demand is not Demand.HEAT:
                room.assist_behind_since = None
                continue
            path = self.graph.reach_paths(owner.room_id, heating=True).get(rid)
            parent = path[1] if path else None
            into = [e for e in self.graph.edges if e.open and {e.a, e.b} == {rid, parent}]
            open_edges = [e for e in self.graph.edges if e.open and rid in (e.a, e.b)]
            learned = [cpl.summary(self.learning.coupling.get(e.id)) for e in into]
            edge_h = (
                float(sum(s["h"] for s in learned))
                if learned and all(s["status"] == cpl.LEARNED for s in learned)
                else None
            )
            model = snap.learned or {}
            room_open = (
                model.get("open") if (model.get("samples") or 0) >= cpl.MIN_SAMPLES else None
            )
            source = self.rooms.get(parent or "")
            t_from = source.snapshot.temperature if source else None
            delta = (
                t_from - snap.temperature
                if t_from is not None and snap.temperature is not None
                else None
            )
            arriving_w, basis = ast.arriving(
                edge_h=edge_h,
                room_open=room_open,
                single=len(open_edges) == 1 and len(into) == 1,
                delta=delta,
                assumed=snap.neighbour_heat.get(owner.name),
            )
            setpoint = room.targets.effective_heat_setpoint
            supply = ast.check(
                helper=owner.name,
                arriving_w=arriving_w,
                basis=basis,
                need_w=ast.need(snap.heat_loss, snap.temperature, outdoor, setpoint),
                temperature=snap.temperature,
                setpoint=setpoint,
                behind_since=room.assist_behind_since,
                now=ts,
            )
            room.assist_behind_since = supply.behind_since
            snap.neighbour_supply = supply.as_dict()

    def _electricity_price(self, now: datetime) -> tuple[float, str]:
        """Current grid price: a price entity wins over the configured tariff."""
        entity_id = self.energy.get(CONF_ELECTRICITY_PRICE_ENTITY)
        live = _price(self.hass, entity_id)
        if live is not None:
            return live, entity_id
        base = self.energy.get(CONF_ELECTRICITY_PRICE, DEFAULT_ELECTRICITY_PRICE)
        local = dt_util.as_local(now)
        price = electricity_price(base, self.low_tariff, local)
        return price, ("low_tariff" if price != base else "fixed")

    def _fixed_or_live(self, entity_key: str, key: str, default: float) -> tuple[float, str]:
        entity_id = self.energy.get(entity_key)
        live = _price(self.hass, entity_id)
        if live is not None:
            return live, entity_id
        return float(self.energy.get(key, default)), "fixed"

    @property
    def pv_bonus(self) -> float:
        return float(self.energy.get(CONF_PV_BONUS, DEFAULT_PV_BONUS))

    @property
    def pv_export_threshold(self) -> float:
        return float(self.energy.get(CONF_PV_EXPORT_THRESHOLD, DEFAULT_PV_EXPORT_THRESHOLD))

    @property
    def reminder_level(self) -> air_quality.AirQualityLevel:
        key = self.notify.get(CONF_REMINDER_LEVEL, DEFAULT_REMINDER_LEVEL)
        return air_quality.AirQualityLevel[str(key).upper()]

    def send_reminder(self, room: RoomController) -> None:
        """Ventilation reminder: an event, plus the configured notification."""
        snap = room.snapshot
        result = snap.air_quality
        if result is None:
            return
        pollutants = result.worst_pollutants
        self.hass.bus.async_fire(
            EVENT_VENTILATION_REMINDER,
            {
                "room": room.name,
                "subentry_id": room.subentry.subentry_id,
                "level": result.level.key,
                "pollutants": pollutants,
            },
        )
        self.log_decision(
            room,
            area="ventilation",
            action="notify",
            new=result.level.key,
            reason=f"ventilation reminder: {', '.join(pollutants) or result.level.key}",
            mode="active",
            status="sent",
        )
        service = self.notify.get(CONF_NOTIFY_SERVICE)
        if not service:
            return
        title, message = _reminder_text(
            self.hass.config.language, room.name, result.level.key, pollutants
        )
        domain, name = service.strip().split(".", 1)
        data = {**(self.notify.get(CONF_NOTIFY_DATA) or {}), "title": title, "message": message}

        async def _send() -> None:
            try:
                await self.hass.services.async_call(domain, name, data, blocking=True)
            except (HomeAssistantError, ValueError) as err:
                _LOGGER.warning("ClimateMesh could not send the reminder via %s: %s", service, err)

        self.spawn(_send(), "climate_mesh reminder")

    def notify_measurement(self, room: RoomController, run: dict[str, Any]) -> None:
        """A heat-loss measurement ended: an event, a notification in Home
        Assistant and, when configured, the notify service."""
        title, message = _measurement_text(self.hass.config.language, room.name, run)
        self.hass.bus.async_fire(
            EVENT_MEASUREMENT_DONE,
            {
                "room": room.name,
                "subentry_id": room.subentry.subentry_id,
                "phase": run["phase"],
                "reason": run.get("reason"),
                "result": run.get("result"),
            },
        )
        persistent_notification.async_create(
            self.hass, message, title, f"{DOMAIN}_measurement_{room.room_id}"
        )
        self.log_decision(
            room,
            area="measurement",
            action="notify",
            new=run["phase"],
            reason=run.get("reason") or "heat-loss measurement ended",
            mode="active",
            status="sent",
        )
        service = self.notify.get(CONF_NOTIFY_SERVICE)
        if not service:
            return
        domain, name = service.strip().split(".", 1)
        data = {**(self.notify.get(CONF_NOTIFY_DATA) or {}), "title": title, "message": message}

        async def _send() -> None:
            try:
                await self.hass.services.async_call(domain, name, data, blocking=True)
            except (HomeAssistantError, ValueError) as err:
                _LOGGER.warning("ClimateMesh could not send the message via %s: %s", service, err)

        self.spawn(_send(), "climate_mesh measurement done")

    def spawn(self, coro: Any, name: str) -> None:
        """Run a device command in the background, tied to the entry."""
        self.entry.async_create_background_task(self.hass, coro, name)

    @callback
    def _schedules_changed(self) -> None:
        self._track_conditions()
        self.async_evaluate()

    @callback
    def _track_conditions(self) -> None:
        """Re-evaluate at once when a plan's condition entity changes."""
        ids_set = {c["entity"] for p in self.schedules.plans if (c := p.get("condition"))}
        # Devices the air balance only measures (a cooker hood): at once too.
        for entity_id, dev in self.airflow.config["devices"].items():
            if dev.get("room"):
                ids_set.add(dev.get("on_entity") or entity_id)
        ids = tuple(sorted(ids_set))
        if ids == self._condition_ids:
            return
        if self._condition_unsub is not None:
            self._condition_unsub()
            self._condition_unsub = None
        self._condition_ids = ids
        if ids:
            self._condition_unsub = async_track_state_change_event(
                self.hass, list(ids), self._condition_changed
            )

    @callback
    def _condition_changed(self, _event: Event[EventStateChangedData]) -> None:
        self.async_evaluate()

    @callback
    def _handle_tick(self, now: datetime) -> None:
        self.async_evaluate()

    @callback
    def _run_schedules(self, now: datetime) -> None:
        """Switch the rooms of every plan whose next switch point has come."""

        def state_of(entity_id: str) -> str | None:
            st = self.hass.states.get(entity_id)
            return st.state if st is not None else None

        self.schedules.update_conditions(state_of)
        for plan, switch in self.schedules.due(dt_util.as_local(now)):
            for room_id in plan.get("rooms", []):
                # A more specific plan of the room (its own) wins over this one.
                mine = self.schedules.plan_of(room_id)
                if mine is not None and mine.get("id") != plan.get("id"):
                    continue
                if (room := self.rooms.get(room_id)) is not None:
                    room.select_preset(switch.preset)

    def async_evaluate(self) -> None:
        """Re-evaluate the hub and every room, then notify entities."""
        self._cancel_pending_eval()  # this run covers the changes it waited for
        start = _time.perf_counter()
        self._evaluate()
        took = _time.perf_counter() - start
        stats = self.eval_stats
        stats["last"] = round(took, 3)
        stats["max"] = round(max(stats["max"], took), 3)
        stats["count"] += 1
        if took > EVAL_SLOW_SECONDS:
            level = logging.DEBUG if self._slow_logged else logging.WARNING
            self._slow_logged = True
            _LOGGER.log(level, "ClimateMesh evaluation took %.2f s", took)

    @property
    def ledger(self) -> dict[str, Any]:
        """Heat and cost by day, room and source (core/ledger.py), stored with learning."""
        return self.learning.house.setdefault("ledger", ldg.new_state())

    def _ledger_pass(self, now: datetime) -> None:
        """Book what every room's sources gave since the last evaluation."""
        book = self.ledger
        tariffs = self.snapshot.tariffs
        rooms: dict[str, dict[str, tuple[float | None, float | None]]] = {}
        for room_id, room in self.rooms.items():
            s = room.snapshot
            rooms[room_id] = {
                "split": (s.heat_pump_thermal_power, s.heat_pump_electric_power),
                "radiator": (s.radiator_power, None),
                "floor": (s.floor_power, None),
                "heater": (s.heater_power, None),
                "fuel": (s.fuel_heater_power, None),
                "ventilation": (s.vent_unit_power, s.vent_unit_electric),
            }
        # A split's heat counts where it arrives (the same reach as the
        # rooms' "neighbour" heat), not all in the split's own room.
        reach: dict[str, dict[str, float]] = {}
        for flow in self.flows:
            if flow.get("mode") == "heat":
                reach.setdefault(flow["source"], {})[flow["to"]] = flow["share"]
        ldg.spread_split(rooms, reach)
        local = dt_util.as_local(now)
        hour_before = book.get("last")
        ldg.add(
            book,
            now.timestamp(),
            local.date().isoformat(),
            rooms,
            electricity_price=tariffs.electricity_price if tariffs else None,
            heat_price=tariffs.district_heat_price if tariffs else None,
        )
        # Stored about once an hour (the learning store saves with a delay).
        if hour_before is None or int(hour_before // 3600) != int(now.timestamp() // 3600):
            self.learning.stepped()
        which = self.notify.get(CONF_REPORT, DEFAULT_REPORT)
        if local.hour >= REPORT_HOUR and (key := ldg.due(book, local.date(), which)):
            ldg.mark_sent(book, key)
            self.learning.stepped()
            self.notify_report(key, local.date())

    def report(self, today: date | None = None) -> dict[str, Any]:
        """This and last week and month, rooms by name (the report sensor)."""
        today = today or dt_util.as_local(dt_util.utcnow()).date()
        out: dict[str, Any] = {}
        for name, (start, end) in ldg.periods(today).items():
            s = ldg.summary(self.ledger, start, end)
            m = mtr.totals(self.learning.house.get("meters") or {}, start, end)
            if m:
                s["meters"] = {**m, "hot_water_share": mtr.hot_water_share(m)}
            s["rooms"] = {
                self.rooms[rid].name if rid in self.rooms else rid: v
                for rid, v in sorted(s["rooms"].items(), key=lambda kv: -kv[1]["cost"])
            }
            out[name] = s
        return out

    def notify_report(self, key: str, today: date) -> None:
        """The weekly or monthly report: a notification in Home Assistant and,
        when configured, the notify service."""
        period = "last_week" if key.startswith("week:") else "last_month"
        summary = self.report(today)[period]
        title, message = _report_text(self.hass.config.language, period, summary)
        persistent_notification.async_create(self.hass, message, title, f"{DOMAIN}_report")
        self.log_decision(
            area="report", action="notify", new=period, reason=title, mode="active", status="sent"
        )
        service = self.notify.get(CONF_NOTIFY_SERVICE)
        if not service:
            return
        domain, name = service.strip().split(".", 1)
        data = {**(self.notify.get(CONF_NOTIFY_DATA) or {}), "title": title, "message": message}

        async def _send() -> None:
            try:
                await self.hass.services.async_call(domain, name, data, blocking=True)
            except (HomeAssistantError, ValueError) as err:
                _LOGGER.warning("ClimateMesh could not send the report via %s: %s", service, err)

        self.spawn(_send(), "climate_mesh report")

    @property
    def away(self) -> bool:
        """Everyone is gone: rooms hold their away preset."""
        return bool(self.snapshot.presence and self.snapshot.presence["away"])

    def _presence(self, now: datetime) -> dict[str, Any] | None:
        """Anyone home, from person or device tracker entities (core/presence.py)."""
        ids = self.presence_conf.get(CONF_PRESENCE_PERSONS) or []
        hass = self.hass
        if (
            (away_id := self.presence_conf.get(CONF_PRESENCE_AWAY))
            and (st := hass.states.get(away_id)) is not None
            and st.state == STATE_ON
        ):
            name = str(st.attributes.get("friendly_name") or away_id)
            return {
                "away": True,
                "reason": f"{name} on: the house is away",
                "home": [],
                "returning": None,
                "away_since": st.last_changed.isoformat(),
                "people": {},
            }
        if not ids:
            return None
        home_zone = hass.states.get("zone.home")
        h_lat = home_zone.attributes.get("latitude") if home_zone else hass.config.latitude
        h_lon = home_zone.attributes.get("longitude") if home_zone else hass.config.longitude
        people: list[pres.Person] = []
        for entity_id in ids:
            state = hass.states.get(entity_id)
            if state is None:
                continue
            name = str(state.attributes.get("friendly_name") or entity_id)
            if state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
                people.append(pres.Person(name, None))
                continue
            lat, lon = state.attributes.get("latitude"), state.attributes.get("longitude")
            dist = None
            if None not in (lat, lon, h_lat, h_lon):
                try:
                    dist = pres.distance_km(float(lat), float(lon), float(h_lat), float(h_lon))
                except (TypeError, ValueError):
                    dist = None
            people.append(pres.Person(name, state.state == "home", dist))
        out = pres.step(
            self.presence_state,
            now.timestamp(),
            people,
            leave_after=float(
                self.presence_conf.get(CONF_PRESENCE_LEAVE, pres.DEFAULT_LEAVE_AFTER)
            ),
            return_km=float(
                self.presence_conf.get(CONF_PRESENCE_RETURN_KM, pres.DEFAULT_RETURN_KM)
            ),
        )
        since = self.presence_state.get("since")
        return {
            "away": out.away,
            "reason": out.reason,
            "home": list(out.home),
            "returning": out.returning,
            "away_since": dt_util.utc_from_timestamp(since).isoformat() if since else None,
            "people": {
                p.name: {
                    "home": p.home,
                    "distance": round(p.distance, 1) if p.distance is not None else None,
                }
                for p in people
            },
        }

    def _evaluate(self) -> None:
        now = dt_util.utcnow()
        hass = self.hass
        self._run_schedules(now)
        snap = HubSnapshot(
            outdoor_temperature=_float(hass, self.outdoor.get(CONF_OUTDOOR_TEMPERATURE), now),
            outdoor_humidity=_float(hass, self.outdoor.get(CONF_OUTDOOR_HUMIDITY), now),
            outdoor_pm25=_float(hass, self.outdoor.get(CONF_OUTDOOR_PM25), now),
            solar_radiation=_float(hass, self.outdoor.get(CONF_SOLAR_RADIATION), now),
            wind_speed=_wind_kmh(hass, self.outdoor.get(CONF_WIND_SPEED), now),
            grid_power=_power_w(hass, self.energy.get(CONF_GRID_POWER), now),
            pv_power=_power_w(hass, self.energy.get(CONF_PV_POWER), now),
            district_heating_power=_power_w(hass, self.district.get(CONF_DH_POWER), now),
            hot_water_on=bool(self.district.get(CONF_DH_HOT_WATER_ACTIVE))
            and _is_on(hass, self.district[CONF_DH_HOT_WATER_ACTIVE]),
            heating_pump_on=(
                _is_on(hass, self.district[CONF_DH_PUMP])
                if self.district.get(CONF_DH_PUMP)
                else None
            ),
            flow_temperature=_float(hass, self.district.get(CONF_DH_FLOW_TEMP), now),
            return_temperature=_float(hass, self.district.get(CONF_DH_RETURN_TEMP), now),
            primary_flow=_float(hass, self.district.get(CONF_DH_PRIMARY_FLOW), now),
            primary_return=_float(hass, self.district.get(CONF_DH_PRIMARY_RETURN), now),
            master_flow=_float(hass, self.district.get(CONF_DH_MASTER_FLOW), now),
            master_return=_float(hass, self.district.get(CONF_DH_MASTER_RETURN), now),
        )
        snap.outdoor_slow = self._smooth_outdoor(snap.outdoor_temperature, now)
        if snap.solar_radiation is not None and snap.solar_radiation >= rc.DULL_RADIATION:
            self.bright_at = now.timestamp()
        electricity, electricity_src = self._electricity_price(now)
        feed_in, feed_in_src = self._fixed_or_live(
            CONF_FEED_IN_TARIFF_ENTITY, CONF_FEED_IN_TARIFF, DEFAULT_FEED_IN_TARIFF
        )
        district, district_src = self._fixed_or_live(
            CONF_DISTRICT_HEAT_PRICE_ENTITY, CONF_DISTRICT_HEAT_PRICE, DEFAULT_DISTRICT_HEAT_PRICE
        )
        snap.tariffs = Tariffs(
            electricity_price=electricity,
            feed_in_tariff=feed_in,
            district_heat_price=district,
        )
        snap.price_sources = {
            "electricity_price": electricity_src,
            "feed_in_tariff": feed_in_src,
            "district_heat_price": district_src,
        }
        self._central_heat_pump(snap, now)
        for c in self.circuits:
            if c.is_main:
                c.flow, c.ret = snap.flow_temperature, snap.return_temperature
                c.pump_on = snap.heating_pump_on
            else:
                c.flow = _float(hass, c.conf.get(CONF_DH_FLOW_TEMP), now)
                c.ret = _float(hass, c.conf.get(CONF_DH_RETURN_TEMP), now)
                c.pump_on = _is_on(hass, c.conf[CONF_DH_PUMP]) if c.conf.get(CONF_DH_PUMP) else None
            c.hydraulics = c.heat_curve = None
        snap.presence = self._presence(now)
        self.snapshot = snap

        # First pass: every room on its own.
        for room in self.rooms.values():
            room.evaluate(now)

        # Second pass: radiator share of the meter when temperatures are unknown.
        total_weight = sum(r.snapshot.radiator_weight for r in self.rooms.values())
        if not self.radiator_temperatures_known and snap.space_heating_power:
            for room in self.rooms.values():
                if room.snapshot.radiator_weight > 0:
                    room.snapshot.radiator_power = share_of_meter(
                        room.snapshot.radiator_weight,
                        total_weight,
                        snap.space_heating_power,
                    )
                    room.snapshot.radiator_method = "meter_share"
                    room.finish_heat_supply()

        model_total = [
            r.snapshot.radiator_power
            for r in self.rooms.values()
            if r.snapshot.radiator_method == "en442" and r.snapshot.radiator_power is not None
        ]
        if model_total:
            snap.radiator_model_total = sum(model_total)
            if snap.space_heating_power:
                snap.radiator_model_coverage = (
                    snap.radiator_model_total / snap.space_heating_power * 100.0
                )

        self._vent_unit_pass(now)
        self._pipe_pass(now)
        self._network_pass()
        self._heat_load_pass()
        self._air_pass(now)
        self._sun_pass(now)
        self._measurement_pass(now)
        self._learning_pass(now)
        self._assist_pass(now)
        self._forecast_pass(now)
        self._hydraulics_pass()
        self._surface_curve_pass()
        self._curve_pass(now)
        self._fault_pass(now)
        self._balance_pass()
        self._generation_pass(now)
        self._ledger_pass(now)
        self._substation_pass(now)
        self._advice_pass(now)

        for room in self.rooms.values():
            room.advise_radiator()
            room.plan_devices(now)
            if room.control_mode == CONTROL_ACTIVE:
                room.apply(now)
            self._log_plans(room, now)
        self.decisions.save()

        for update in list(self._listeners):
            update()


# --- Room ---------------------------------------------------------------------


class RoomController:
    """Evaluates one room. Owned by the hub."""

    def __init__(self, hub: ClimateMeshHub, subentry: ConfigSubentry) -> None:
        self.hub = hub
        self.subentry = subentry
        data = subentry.data
        self.sensors: Mapping[str, Any] = data.get(SECTION_SENSORS, {})
        self.openings: Mapping[str, Any] = data.get(SECTION_OPENINGS, {})
        self.heat_pump: Mapping[str, Any] = data.get(SECTION_HEAT_PUMP, {})
        self.radiator_conf: Mapping[str, Any] = data.get(SECTION_RADIATOR, {})
        self.radiator_circuit = cm.circuit_of(self.radiator_conf, hub.circuit_ids)
        self._wireless: bool | None = None
        self.schedule: Mapping[str, Any] = data.get(SECTION_SCHEDULE, {})
        self.shading_conf: Mapping[str, Any] = data.get(SECTION_SHADING) or {}
        self.air: Mapping[str, Any] = data.get(SECTION_AIR, {})
        self.heater_conf: Mapping[str, Any] = data.get(SECTION_HEATER, {})
        self.fuel_conf: Mapping[str, Any] = data.get(SECTION_FUEL_HEATER, {})
        self.vent_unit_conf: Mapping[str, Any] = data.get(SECTION_VENT_UNIT) or {}
        # Surface heating: underfloor and ceiling heating, two systems with
        # their own sections and control settings (core/floor_heating.py).
        surface_data = fh.split_sections(data) or data
        self.surfaces: list[_Surface] = []
        for kind, sec in ((fh.FLOOR, SECTION_FLOOR), (fh.CEILING, SECTION_CEILING)):
            conf: Mapping[str, Any] = surface_data.get(sec) or {}
            if not (area := conf.get(CONF_FLOOR_SURFACE)):
                continue
            circuit = fh.Circuit(
                kind=kind,
                area=float(area),
                covering=conf.get(CONF_FLOOR_COVERING) if kind == fh.FLOOR else None,
                screed_mm=conf.get(CONF_FLOOR_SCREED) if kind == fh.FLOOR else None,
                max_surface=conf.get(CONF_FLOOR_MAX_SURFACE),
            )
            self.surfaces.append(
                _Surface(
                    kind,
                    conf,
                    circuit,
                    circuit_id=cm.circuit_of(conf, hub.circuit_ids),
                    assigned=bool(conf.get(cm.FIELD)),
                )
            )
        self.floor: fh.Circuit | None = self.surfaces[0].circuit if self.surfaces else None
        self.floor_conf: Mapping[str, Any] = self.surfaces[0].conf if self.surfaces else {}
        # Last time someone was seen, for the fan's after-run (timestamp).
        self.last_occupied: float | None = None
        # Fan timer (action, button, panel): the fans run until then (timestamp).
        self.fan_timer_until: float | None = None
        self.targets = RoomTargets()
        self.snapshot = RoomSnapshot()
        self._previous_demand = Demand.IDLE

        # Active control
        self.control_mode = CONTROL_SHADOW
        # Heater command of a running heat-loss measurement; overrides the plan.
        self.measurement_cmd: cal.Command | None = None
        # Radiator valve over the last hours, for the hydraulic check.
        self.valve_history: list = []
        self.help_before_defrost = 0.0  # W the split gave before a defrost
        self.occupancy_state = occupancy.new()
        self.defrost_state = df.new_machine()
        self.fault_state = faults.new_state()
        self.split_trim = 0.0
        self.split_assist = False
        # Since when the room is behind while a neighbour's split serves it.
        self.assist_behind_since: float | None = None
        self._pv_export = False
        self._schedule_key: tuple | None = None
        self._preheat_for: datetime | None = None  # switch time preheated for
        self._free_cooling = False
        self._shaded = False
        self.reminder = Reminder(
            interval=timedelta(
                minutes=float(hub.notify.get(CONF_REMINDER_INTERVAL, DEFAULT_REMINDER_INTERVAL))
            )
        )
        self.purifier_night_level = DEFAULT_PURIFIER_NIGHT_LEVEL
        # Opening of a hand-operated valve in % (no valve sensor): set by the user.
        self.manual_valve: float | None = None
        # Level 0-5 of a manual thermostatic head (0 = frost "*"): set by the user.
        self.head_level: float | None = None
        self._split_cheaper = False
        self._trim_at: datetime | None = None
        self.plan: dict[str, tuple[Desired, str]] = {}
        self.controls: dict[str, DeviceControl] = {}
        hass, spawn = hub.hass, hub.spawn
        # The thermostat's offset setting only goes with the thermostat.
        offset_id = self.radiator_conf.get(CONF_RAD_CLIMATE) and self.radiator_conf.get(
            CONF_RAD_OFFSET
        )
        for key, entity_id, builder in (
            ("split", self.heat_pump.get(CONF_HP_CLIMATE), climate_calls),
            ("radiator", self.radiator_conf.get(CONF_RAD_CLIMATE), climate_calls),
            ("radiator_offset", offset_id, number_calls),
            ("radiator_position", self.radiator_conf.get(CONF_RAD_POSITION), number_calls),
            ("radiator_manual", self.radiator_conf.get(CONF_RAD_MANUAL_MODE), switch_calls),
            ("humidifier", self.air.get(CONF_HUMIDIFIER), humidifier_calls),
            ("purifier", self.air.get(CONF_PURIFIER), fan_calls),
            ("heater", self.heater_conf.get(CONF_HEATER), None),
            ("heater_plug", self.heater_conf.get(CONF_HEATER_PLUG), switch_calls),
            ("vent_unit", self.vent_unit_conf.get(CONF_VU_CLIMATE), climate_calls),
            *(
                item
                for sf in self.surfaces
                for item in (
                    (sf.key, sf.conf.get(CONF_FLOOR_ACTUATOR), switch_calls),
                    (f"{sf.key}_duty", sf.conf.get(CONF_FLOOR_DUTY), number_calls),
                )
            ),
        ):
            if builder is None and entity_id:
                builder = climate_calls if entity_id.startswith("climate.") else switch_calls
            if entity_id:
                self.controls[key] = DeviceControl(hass, entity_id, builder, spawn)
        # Blinds and awnings: their position.
        for prefix, ids in (
            ("cover", _flatten([self.shading_conf.get(CONF_COVERS)])),
            ("awning", _flatten([self.shading_conf.get(CONF_AWNINGS)])),
        ):
            for entity_id in ids:
                self.controls[f"{prefix}:{entity_id}"] = DeviceControl(
                    hass, entity_id, cover_calls, spawn
                )
        # Fans: exhaust, supply of a pair, radon suction. On/off only.
        for prefix, ids in (
            ("fan", _flatten([self.air.get(CONF_VENTILATION)])),
            ("supply", _flatten([self.air.get(CONF_VENT_SUPPLY)])),
            ("radon_fan", _flatten([self.air.get(CONF_RADON_FAN)])),
        ):
            for entity_id in ids:
                builder = fan_calls if entity_id.startswith("fan.") else switch_calls
                key = prefix if prefix == "radon_fan" else f"{prefix}:{entity_id}"
                self.controls[key] = DeviceControl(hass, entity_id, builder, spawn)

        self.radiators: list[Radiator] = [
            Radiator(
                nominal_power=float(item[CONF_RAD_NOMINAL_POWER]),
                exponent=float(item.get(CONF_RAD_EXPONENT) or DEFAULT_RAD_EXPONENT),
            )
            for item in (self.radiator_conf, *(self.radiator_conf.get(CONF_RAD_MORE) or ()))
            if item.get(CONF_RAD_NOMINAL_POWER)
        ]
        # All radiators of the room hang on its one valve or thermostat (a
        # further one without the first is not a radiator of this room).
        self.radiator: Radiator | None = (
            combined_radiators(self.radiators)
            if self.radiator_conf.get(CONF_RAD_NOMINAL_POWER)
            else None
        )

    @property
    def name(self) -> str:
        return self.subentry.title

    @property
    def room_id(self) -> str:
        return self.subentry.subentry_id

    @callback
    def select_preset(self, preset: str) -> None:
        """Switch to a preset: its setpoints become the room's targets."""
        store = self.hub.presets
        if preset != MANUAL and preset not in store.names:
            preset = COMFORT
        self.targets.preset = preset
        self.sync_preset()

    @callback
    def sync_preset(self) -> None:
        """Take the setpoints of the active preset (after a change in the table)."""
        store, targets = self.hub.presets, self.targets
        if targets.preset == MANUAL:
            return
        if targets.preset not in store.names:
            targets.preset = COMFORT
        targets.heat_setpoint, targets.cool_setpoint = store.get(self.room_id, targets.preset)

    @property
    def has_heat_pump(self) -> bool:
        return bool(self.heat_pump.get(CONF_HP_CLIMATE) or self.heat_pump.get(CONF_HP_POWER))

    @property
    def heat_pump_heats(self) -> bool:
        """A unit that can heat: not a cooling-only portable."""
        return self.has_heat_pump and self.heat_pump.get(CONF_HP_KIND) != HP_KIND_COOL_ONLY

    def _bivalence(self, model: HeatPumpModel, tariffs: Tariffs) -> dict[str, Any] | None:
        """Below which outdoor temperature district heating should take over."""
        setpoint = self.targets.effective_heat_setpoint
        if setpoint is None:
            return None
        load = self.heat_loss_coefficient()
        limit = self.heat_pump.get(CONF_HP_MIN_OUTDOOR)
        capacity = self.heat_pump.get(CONF_HP_CAPACITY)
        out = biv.bivalence(
            model,
            setpoint=setpoint,
            electricity_price=tariffs.electricity_price,
            district_price=tariffs.district_heat_price,
            ua=load[0] if load else None,
            gains=load[1] if load else 0.0,
            capacity=float(capacity) if capacity else None,
            limit=float(limit) if limit is not None else None,
        ).as_dict()
        out["setpoint"] = setpoint
        out["ua_source"] = load[2] if load else None
        return out

    @property
    def heat_pump_prior(self) -> HeatPumpModel:
        """The COP model before anything is learned: data-sheet SCOP or typical.

        A cooling-only unit is a portable one, which cools much worse.
        """
        model = self.hub.heat_pump_model
        if not self.heat_pump_heats:
            return model.with_efficiency(PORTABLE_EFFICIENCY)
        return model.with_scop(self.heat_pump.get(CONF_HP_SCOP))

    @property
    def manual_kind(self) -> str | None:
        """How a radiator without a valve sensor is set: by hand or by its head."""
        conf = self.radiator_conf
        if self.radiator is None or conf.get(CONF_RAD_VALVE) or conf.get(CONF_RAD_POSITION):
            return None
        return self.radiator_conf.get(CONF_RAD_MANUAL, MANUAL_VALVE)

    @property
    def has_manual_valve(self) -> bool:
        """A radiator with known output whose valve is set by hand."""
        return self.manual_kind == MANUAL_VALVE

    @property
    def has_thermostat_head(self) -> bool:
        """A radiator with known output and a manual thermostatic head."""
        return self.manual_kind == MANUAL_HEAD

    @property
    def has_heater(self) -> bool:
        return bool(self.heater_conf.get(CONF_HEATER))

    @property
    def has_radiator(self) -> bool:
        return bool(self.radiator_conf.get(CONF_RAD_CLIMATE) or self.radiator)

    @property
    def has_heating(self) -> bool:
        """Any heat source in the room: airing it can cost heat."""
        return bool(
            self.heat_pump_heats
            or self.has_heater
            or self.has_radiator
            or self.floor is not None
            or self.fuel_conf.get(CONF_FUEL_CLIMATE)
            or self.fuel_conf.get(CONF_FUEL_RATE)
        )

    @property
    def tracked_entities(self) -> list[str]:
        return _flatten(
            [
                self.sensors.get(CONF_TEMPERATURE),
                self.sensors.get(CONF_TEMPERATURE_FALLBACKS),
                self.sensors.get(CONF_HUMIDITY),
                self.sensors.get(CONF_HUMIDITY_FALLBACKS),
                self.sensors.get(CONF_CO2),
                self.sensors.get(CONF_PM25),
                self.sensors.get(CONF_VOC),
                self.sensors.get(CONF_RADON),
                self.openings.get(CONF_WINDOWS),
                self.openings.get(CONF_EXTERIOR_DOORS),
                self.openings.get(CONF_DOORS),
                self.heat_pump.get(CONF_HP_CLIMATE),
                self.heat_pump.get(CONF_HP_POWER),
                self.radiator_conf.get(CONF_RAD_CLIMATE),
                self.radiator_conf.get(CONF_RAD_VALVE),
                self.radiator_conf.get(CONF_RAD_OFFSET),
                self.radiator_conf.get(CONF_RAD_POSITION),
                self.radiator_conf.get(CONF_RAD_MANUAL_MODE),
                self.air.get(CONF_HUMIDIFIER),
                self.air.get(CONF_HUMIDIFIER_WATER_LOW),
                self.air.get(CONF_PURIFIER),
                self.schedule.get(CONF_SCHEDULE_ENTITY),
                self.heater_conf.get(CONF_HEATER),
                self.heater_conf.get(CONF_HEATER_PLUG),
                self.heater_conf.get(CONF_HEATER_POWER),
                self.fuel_conf.get(CONF_FUEL_CLIMATE),
                self.fuel_conf.get(CONF_FUEL_RATE),
                self.air.get(CONF_VENTILATION),
                self.air.get(CONF_VENT_SUPPLY),
                self.air.get(CONF_RADON_FAN),
            ]
        )

    @callback
    def targets_changed(self) -> None:
        """Called by the master entities when the user changes a target."""
        self.hub.async_evaluate()

    def _temperature(self, now: datetime) -> tuple[float | None, str | None]:
        return self._first(now, CONF_TEMPERATURE, CONF_TEMPERATURE_FALLBACKS)

    def _first(self, now: datetime, main: str, fallbacks: str) -> tuple[float | None, str | None]:
        """The main sensor, else the first usable fallback."""
        hass = self.hub.hass
        for entity_id in _flatten([self.sensors.get(main), self.sensors.get(fallbacks)]):
            value = _float(hass, entity_id, now)
            if value is not None:
                return value, entity_id
        return None, None

    def evaluate(self, now: datetime) -> None:
        hass = self.hub.hass
        hub = self.hub.snapshot
        snap = RoomSnapshot()
        outdoor = hub.outdoor_temperature

        # --- Climate state ----------------------------------------------------
        snap.temperature, snap.temperature_source = self._temperature(now)
        snap.humidity, _ = self._first(now, CONF_HUMIDITY, CONF_HUMIDITY_FALLBACKS)
        if snap.temperature is not None and snap.humidity is not None:
            snap.dew_point = psychro.dew_point(snap.temperature, snap.humidity)
            snap.absolute_humidity = psychro.absolute_humidity(snap.temperature, snap.humidity)
            snap.mould = self._mould(snap.temperature, snap.humidity, hub.outdoor_slow)
            if snap.mould and snap.mould["wall_humidity"] is not None:
                # Each surface from its own U value and what lies behind it.
                snap.wall_surface_humidity = snap.mould["wall_humidity"]
                snap.mould_risk = snap.mould["level"] in (mould.RISK_LEVEL, mould.WET)
            elif hub.outdoor_slow is not None and hub.outdoor_slow < snap.temperature:
                snap.wall_surface_humidity = psychro.surface_relative_humidity(
                    snap.temperature, snap.humidity, hub.outdoor_slow
                )
                snap.mould_risk = snap.wall_surface_humidity >= psychro.MOULD_SURFACE_RH_LIMIT
            else:
                snap.mould_risk = False

        # The highest room humidity that keeps the coldest wall below target.
        slow = hub.outdoor_slow
        if snap.temperature is not None and slow is not None and slow < snap.temperature:
            factor = (snap.mould or {}).get("factor") or psychro.DEFAULT_F_RSI
            snap.max_humidity = psychro.max_room_humidity(
                snap.temperature, slow, SURFACE_RH_TARGET, f_rsi=factor
            )

        snap.humidity_action = self._humidity_action(snap)

        # --- Openings ---------------------------------------------------------
        windows = _flatten([self.openings.get(CONF_WINDOWS)])
        exterior = _flatten([self.openings.get(CONF_EXTERIOR_DOORS)])
        snap.open_openings = [e for e in windows + exterior if _is_on(hass, e)]
        snap.window_open = any(_is_on(hass, e) for e in windows)
        snap.exterior_door_open = any(_is_on(hass, e) for e in exterior)

        # --- Heat pump --------------------------------------------------------
        hp_climate = self.heat_pump.get(CONF_HP_CLIMATE)
        if hp_climate and (state := hass.states.get(hp_climate)) is not None:
            snap.heat_pump_state = state.state
        snap.heat_pump_electric_power = _power_w(hass, self.heat_pump.get(CONF_HP_POWER), now)
        heating = self.heat_pump_heats and snap.heat_pump_state in ("heat", "heat_cool", "auto")
        defrost_stats = None
        if self.heat_pump_heats and self.heat_pump.get(CONF_HP_POWER):
            defrost_stats = self.hub.learning.defrost_stats(self.room_id)
            if df.step(
                self.defrost_state,
                defrost_stats,
                now.timestamp(),
                snap.heat_pump_electric_power,
                heating,
                outdoor,
            ):
                self.hub.learning.stepped()
            snap.defrosting = df.defrosting(self.defrost_state)
            snap.defrost = df.summary(defrost_stats, now.timestamp())
        if self.has_heat_pump and snap.temperature is not None and outdoor is not None:
            eta = cop_model.efficiency(self.hub.learning.cop.get(self.room_id))
            model = self.heat_pump_prior.with_efficiency(eta)
            snap.heat_pump_cop_source = (
                "learned"
                if eta is not None
                else "datasheet"
                if self.heat_pump.get(CONF_HP_SCOP)
                else "estimated"
            )
            if snap.heat_pump_state == "cool" or not self.heat_pump_heats:
                snap.heat_pump_cop = model.cop_cooling(snap.temperature, outdoor)
            else:
                snap.heat_pump_cop = model.cop_heating(snap.temperature, outdoor)
                # A learned efficiency has the defrosts in it already.
                if eta is None and defrost_stats is not None:
                    snap.defrost_factor = df.cop_factor(defrost_stats, outdoor)
                    snap.heat_pump_cop *= snap.defrost_factor
            if snap.heat_pump_electric_power is not None:
                thermal = thermal_power(snap.heat_pump_electric_power, snap.heat_pump_cop)
                if snap.heat_pump_state == "cool":
                    thermal = -thermal
                elif not heating or snap.defrosting:
                    thermal = 0.0  # fan, dry, off or melting the ice: no useful heat
                snap.heat_pump_thermal_power = thermal
                capacity = self.heat_pump.get(CONF_HP_CAPACITY)
                if capacity:
                    snap.heat_pump_load = min(abs(thermal) / float(capacity), 1.0)

            tariffs = hub.tariffs
            if tariffs is not None:
                load = (
                    snap.heat_pump_electric_power
                    if snap.heat_pump_electric_power and snap.heat_pump_electric_power > 100
                    else ASSUMED_HEAT_PUMP_LOAD_W
                )
                # A running split is part of the measured grid power already.
                grid = hub.grid_power
                if grid is not None and snap.heat_pump_electric_power:
                    grid -= snap.heat_pump_electric_power
                price = marginal_electricity_price(tariffs, grid, load)
                snap.heat_pump_heat_cost = heat_pump_heat_cost(price, snap.heat_pump_cop)
                if self.heat_pump_heats and self.radiator is not None:
                    snap.bivalence = self._bivalence(model, tariffs)

        # --- Radiator ---------------------------------------------------------
        if self.has_thermostat_head:
            valve_pct = None
            if self.head_level is not None:
                snap.radiator_head_setpoint = head_setpoint(self.head_level)
                if snap.temperature is not None:
                    valve_pct = head_opening(self.head_level, snap.temperature) * 100.0
        elif self.has_manual_valve:
            valve_pct = self.manual_valve
        else:
            # A valve that takes its position reports it on the same number.
            valve_pct = _float(
                hass,
                self.radiator_conf.get(CONF_RAD_VALVE) or self.radiator_conf.get(CONF_RAD_POSITION),
                now,
            )
        if valve_pct is not None:
            snap.radiator_valve = min(max(valve_pct / 100.0, 0.0), 1.0)
            snap.radiator_valve_by_hand = self.manual_kind is not None
        if self.radiator is not None and snap.radiator_valve is not None:
            water = self.hub.circuit(self.radiator_circuit)
            if water.pump_on is False:
                snap.radiator_power = 0.0
                snap.radiator_method = "pump_off"
            elif water.flow is not None and water.ret is not None and snap.temperature is not None:
                snap.radiator_power = self.radiator.output(
                    snap.radiator_valve,
                    water.flow,
                    water.ret,
                    snap.temperature,
                )
                snap.radiator_method = "en442"
            else:
                snap.radiator_weight = self.radiator.weight(snap.radiator_valve)

        if self.radiator is not None and snap.radiator_valve is not None:
            snap.radiator_load = snap.radiator_valve
        # A thermostat switched off gives no heat, whatever else is unknown.
        rad_climate = hass.states.get(self.radiator_conf.get(CONF_RAD_CLIMATE) or "")
        if snap.radiator_power is None and rad_climate is not None and rad_climate.state == "off":
            snap.radiator_power = 0.0
            snap.radiator_method = "off"
            snap.radiator_weight = 0.0

        self._thermostat_pass(snap, rad_climate, now)

        # --- Electric heater ----------------------------------------------------
        snap.heater_power = _power_w(hass, self.heater_conf.get(CONF_HEATER_POWER), now)
        rated = self.heater_conf.get(CONF_HEATER_RATED)
        if rated and snap.heater_power is not None:
            snap.heater_load = min(max(snap.heater_power / float(rated), 0.0), 1.0)
        self._fuel_heater(snap, now)
        self._vent_unit(snap, now)
        self._floor_heating(snap, now)

        # --- Air quality ------------------------------------------------------
        pm25 = _float(hass, self.sensors.get(CONF_PM25), now)
        if pm25 is not None and self._humidifier_droplets(now):
            # Water droplets of the humidifier read as fine dust: they are no
            # reason to air the room; the purifier still sees them (limited).
            snap.pm25_raw_level = int(air_quality.PM25.level(pm25))
            snap.pm25_ignored = True
            pm25 = None
        co2 = _float(hass, self.sensors.get(CONF_CO2), now)
        pst = hass.states.get(self.sensors.get(CONF_PRESENCE) or "")
        presence = pst.state == STATE_ON if pst and pst.state in (STATE_ON, STATE_OFF) else None
        occ = occupancy.step(self.occupancy_state, now.timestamp(), co2, presence)
        snap.occupied, snap.occupancy_source = occ.occupied, occ.source
        if snap.occupied:
            self.last_occupied = now.timestamp()
        snap.co2_slope = None if occ.slope is None else round(occ.slope)
        snap.air_quality = air_quality.assess(
            co2=co2,
            pm25=pm25,
            voc=_float(hass, self.sensors.get(CONF_VOC), now),
            radon=_float(hass, self.sensors.get(CONF_RADON), now),
        )
        snap.ventilation_recommended = air_quality.ventilation_recommended(
            snap.air_quality,
            window_open=snap.window_open or snap.exterior_door_open,
            outdoor_pm25=hub.outdoor_pm25,
        )

        # --- Decision (shadow) ------------------------------------------------
        local_now = dt_util.as_local(now).time()
        snap.quiet_hours = in_window(
            local_now,
            _parse_time(self.schedule.get(CONF_QUIET_START, DEFAULT_QUIET_START)),
            _parse_time(self.schedule.get(CONF_QUIET_END, DEFAULT_QUIET_END)),
        )
        self._apply_schedule(snap)
        self._preheat(snap, now, outdoor)
        self._setpoints(snap, outdoor)
        self._sun_hold(snap, now, outdoor)
        if not (snap.window_open or snap.exterior_door_open):
            hub_snap = hub
            abs_out = (
                psychro.absolute_humidity(hub_snap.outdoor_temperature, hub_snap.outdoor_humidity)
                if hub_snap.outdoor_temperature is not None
                and hub_snap.outdoor_humidity is not None
                else None
            )
            cools, why = vent.free_cooling(
                temperature=snap.temperature,
                outdoor=outdoor,
                limit=snap.cool_setpoint or self.targets.effective_cool_setpoint,
                abs_inside=snap.absolute_humidity,
                abs_outside=abs_out,
                outdoor_pm25=hub.outdoor_pm25,
                running=self._free_cooling,
            )
            self._free_cooling = cools
            snap.free_cooling = why if cools else None
        snap.decision = self._decide(snap, outdoor)
        self._previous_demand = snap.decision.demand if snap.decision else Demand.IDLE
        self.run_dispatch(snap)
        settings = self._dispatch_settings(snap)
        snap.heat_pump_allowed = not (
            (
                settings.min_outdoor is not None
                and outdoor is not None
                and outdoor < settings.min_outdoor
            )
            or (snap.heat_pump_cop is not None and snap.heat_pump_cop < settings.min_cop)
        )

        self.snapshot = snap
        self.finish_heat_supply()

        level = snap.air_quality.level if snap.air_quality else None
        needed = (
            snap.ventilation_recommended and level is not None and level >= self.hub.reminder_level
        )
        if self.reminder.update(needed, snap.quiet_hours, now):
            self.hub.send_reminder(self)

    def _vent_unit(self, snap: RoomSnapshot, now: datetime) -> None:
        """Heat the central ventilation unit's supply air brings in."""
        conf = self.vent_unit_conf
        if not conf.get(CONF_VU_AIRFLOW):
            return
        hass = self.hub.hass
        running: bool | None = None
        st = hass.states.get(conf.get(CONF_VU_RUNNING) or "")
        if st is not None and st.state not in ("unavailable", "unknown"):
            running = st.state == STATE_ON
        if running is None and (cid := conf.get(CONF_VU_CLIMATE)):
            st = hass.states.get(cid)
            if st is not None and st.state == STATE_OFF:
                running = False
        snap.vent_unit_running = running
        snap.vent_unit_airflow = _float(hass, conf.get(CONF_VU_AIRFLOW), now)
        snap.vent_unit_supply = _float(hass, conf.get(CONF_VU_SUPPLY_TEMP), now)
        power = vu.heat(snap.vent_unit_airflow, snap.vent_unit_supply, snap.temperature, running)
        snap.vent_unit_power = None if power is None else round(power, 1)

    def _fuel_heater(self, snap: RoomSnapshot, now: datetime) -> None:
        """Heat of a fuel heater from its fuel rate (or its rating while it burns)."""
        if not self.fuel_conf:
            return
        hass = self.hub.hass
        rated = self.fuel_conf.get(CONF_FUEL_RATED)
        state = hass.states.get(self.fuel_conf.get(CONF_FUEL_CLIMATE) or "")
        on: bool | None = None
        if state is not None and state.state not in ("unavailable", "unknown"):
            action = state.attributes.get("hvac_action")
            on = action == "heating" if action is not None else state.state in ("on", "heat")
        rate = _float(hass, self.fuel_conf.get(CONF_FUEL_RATE), now)
        if rate is not None:
            snap.fuel_heater_power = max(rate, 0.0) * FUEL_HEAT_PER_LITRE
        elif on is not None:
            snap.fuel_heater_power = (float(rated) if rated else None) if on else 0.0
        if snap.fuel_heater_power is not None and on is None:
            on = snap.fuel_heater_power > 0
        snap.fuel_heater_on = on
        if rated and snap.fuel_heater_power is not None:
            snap.fuel_heater_load = min(max(snap.fuel_heater_power / float(rated), 0.0), 1.0)

    def _floor_temperatures(
        self, now: datetime, conf: Mapping[str, Any] | None = None
    ) -> tuple[float | None, float | None]:
        """Flow and return of a surface circuit: its own sensors, else the house's."""
        hass = self.hub.hass
        conf = self.floor_conf if conf is None else conf
        flow = _float(hass, conf.get(CONF_FLOOR_FLOW), now)
        ret = _float(hass, conf.get(CONF_FLOOR_RETURN), now)
        if flow is None:
            water = self.hub.circuit(cm.circuit_of(conf, self.hub.circuit_ids))
            flow = water.flow
            if ret is None:
                ret = water.ret
        return flow, ret

    def _floor_heating(self, snap: RoomSnapshot, now: datetime) -> None:
        """Heat (or cold) the surfaces give now, through each one's lag."""
        snap.surfaces = []
        powers: list[float] = []
        for sf in self.surfaces:
            power, duty = self._surface_power(sf, snap, now)
            snap.surfaces.append(
                {
                    "key": sf.key,
                    "kind": sf.circuit.kind,
                    "area": sf.circuit.area,
                    "power": power,
                    "duty": duty,
                }
            )
            if power is not None:
                powers.append(power)
            if snap.floor_duty is None:
                snap.floor_duty = duty
        if powers:
            snap.floor_power = round(sum(powers))

    def _surface_power(
        self, sf: _Surface, snap: RoomSnapshot, now: datetime
    ) -> tuple[float | None, float | None]:
        """Power (W) and valve share of one surface circuit."""
        hass, conf, circuit = self.hub.hass, sf.conf, sf.circuit
        duty: float | None = None
        # What the valve really gets comes first: in shadow mode the ESP's
        # own controller may drive it while our duty number stays put.
        if measured := conf.get(CONF_FLOOR_DUTY_STATE):
            duty = _valve_share(hass, measured, now)
        elif duty_id := conf.get(CONF_FLOOR_DUTY):
            duty = _valve_share(hass, duty_id, now)
        elif actuator := conf.get(CONF_FLOOR_ACTUATOR):
            duty = _valve_share(hass, actuator, now)
        flow, ret = self._floor_temperatures(now, conf)
        if duty is None or flow is None or snap.temperature is None:
            return None, duty
        if self.hub.circuit(cm.circuit_of(conf, self.hub.circuit_ids)).pump_on is False:
            target = 0.0
        elif flow >= snap.temperature:
            target = duty * circuit.full_heat(flow, ret, snap.temperature)
        else:
            target = -duty * circuit.full_cool(flow, ret, snap.temperature)
        ts = now.timestamp()
        if not sf.lag:
            sf.lag.update({"t": ts, "out": target})  # start settled
        return float(round(fh.lag(sf.lag, ts, target, circuit.tau_h))), duty

    def floor_state(self, key: str = "floor") -> dict[str, Any]:
        """PI and SlowPWM state of a surface circuit (kept with the learning)."""
        room = self.room_id if key == "floor" else f"{self.room_id}#{key}"
        states = self.hub.learning.house.setdefault("floor_pid", {})
        # Saved before the split, the ceiling was the second circuit.
        if key == "ceiling" and room not in states and f"{self.room_id}#floor2" in states:
            states[room] = states.pop(f"{self.room_id}#floor2")
        return states.setdefault(room, hpid.new_state())

    def _plan_floor(
        self, demand: Demand, master_off: bool, window: bool
    ) -> dict[str, tuple[Desired, str]]:
        """Duty of every surface circuit of the room."""
        plan: dict[str, tuple[Desired, str]] = {}
        # Two circuits share the loss: each feeds forward its part of it.
        share = 1.0 / len(self.surfaces) if self.surfaces else 1.0
        for i, sf in enumerate(self.surfaces):
            plan.update(self._plan_surface(sf, i, share, demand, master_off, window))
        return plan

    def _plan_surface(
        self,
        sf: _Surface,
        index: int,
        share: float,
        demand: Demand,
        master_off: bool,
        window: bool,
    ) -> dict[str, tuple[Desired, str]]:
        """Duty of one surface circuit: slow PI plus feed-forward, then SlowPWM or %."""
        circuit, conf, key = sf.circuit, sf.conf, sf.key
        duty_key = f"{key}_duty"
        keys = [k for k in (key, duty_key) if k in self.controls]
        if not keys:
            return {}
        snap, targets = self.snapshot, self.targets
        now = dt_util.utcnow()
        ts = now.timestamp()
        state = self.floor_state(key)
        flow, ret = self._floor_temperatures(now, conf)
        cooling = demand is Demand.COOL and bool(conf.get(CONF_FLOOR_COOLING))
        mode = "cool" if cooling else "heat"
        if state.get("mode") != mode:
            hpid.reset_pid(state)  # heating and cooling do not share an integral
            state["mode"] = mode
        blocked = (
            "master thermostat off"
            if master_off
            else "window open"
            if window
            else "room temperature unknown"
            if snap.temperature is None
            else None
        )
        if blocked is None and cooling:
            blocked = fh.cooling_blocked(flow, snap.dew_point)
        elif blocked is None and demand is Demand.COOL:
            blocked = "cooling wanted, the circuit only heats"
        tune = fh.tuning(circuit.kind, conf)
        gains = hpid.Gains(tune.kp, tune.ti_h * 3600.0, 0.0)
        active = self.control_mode == CONTROL_ACTIVE
        if blocked is not None or snap.temperature is None:
            hpid.hold(state, now=ts, temperature=snap.temperature)
            duty, reason = 0.0, blocked or "room temperature unknown"
        elif cooling:
            setpoint = snap.cool_setpoint or targets.effective_cool_setpoint
            # The same PI on the mirrored temperature: warmer than wanted opens.
            pid = hpid.pid_step(
                state,
                now=ts,
                temperature=-snap.temperature,
                setpoint=-setpoint,
                gains=gains,
                learn=active,
            )
            duty = hpid.clamp(pid)
            reason = (
                f"cooling {duty:.0%}, {snap.temperature - setpoint:+.1f} K above "
                f"{setpoint:g} °C, dew point {snap.dew_point:.1f} °C"
            )
        else:
            setpoint = snap.heat_setpoint or targets.effective_heat_setpoint
            full = circuit.full_heat(flow, ret, snap.temperature) if flow is not None else None
            loss = None if snap.heat_loss is None else snap.heat_loss * share
            ff = fh.feed_forward(loss, full)
            # The PI may go negative: a room above its setpoint takes back
            # part of the feed-forward instead of heating on at the full loss.
            pid = hpid.pid_step(
                state,
                now=ts,
                temperature=snap.temperature,
                setpoint=setpoint,
                gains=gains,
                learn=active,
                low=-1.0,
                bias=ff,
            )
            duty = hpid.clamp(pid + ff)
            reason = (
                f"heating {duty:.0%} (loss {ff:.0%} + PI {pid:.0%}), "
                f"{setpoint - snap.temperature:+.1f} K to {setpoint:g} °C"
            )
        if len(self.surfaces) > 1:
            reason = f"{'ceiling' if circuit.kind == fh.CEILING else 'floor'}: {reason}"
        plan: dict[str, tuple[Desired, str]] = {}
        if duty_key in keys:
            plan[duty_key] = ({"state": fh.percent(duty)}, f"{reason}; ESP times the valve")
            how = "percent"
        else:
            period = tune.period
            min_cycle = tune.min_cycle
            on = hpid.slow_pwm(
                state.setdefault("mod", {}),
                now=ts,
                duty=duty,
                period=period,
                min_cycle=min_cycle,
            )
            self.controls[key].min_cycle_s = min_cycle * 60
            plan[key] = ({"state": STATE_ON if on else STATE_OFF}, f"{reason}; SlowPWM")
            how = "pwm"
        self.hub.learning.stepped()
        control = {
            "mode": mode,
            "output": how,
            "duty": round(duty, 3),
            "blocked": blocked,
            "reason": reason,
            "flow": flow,
            "return": ret,
        }
        if index == 0:
            snap.floor_control = control
        if index < len(snap.surfaces):
            snap.surfaces[index]["control"] = control
        return plan

    def _humidifier_droplets(self, now: datetime) -> bool:
        """True while the humidifier runs and shortly after."""
        entity_id = self.air.get(CONF_HUMIDIFIER)
        if not entity_id or (state := self.hub.hass.states.get(entity_id)) is None:
            return False
        if state.state == STATE_ON:
            return True
        return (
            state.state == "off"
            and (now - state.last_changed).total_seconds() < HUMIDIFIER_DROPLET_SECONDS
        )

    @property
    def has_sun(self) -> bool:
        """A light sensor, or windows to outside in the heat-load data."""
        if self.sensors.get(CONF_ILLUMINANCE):
            return True
        store = self.hub.heat_load
        data = store.rooms.get(self.room_id)
        return bool(data) and any("side" in w for w in sun_model.windows(data, store.house, False))

    def sun_factor(self) -> float:
        """Share of the sun the shutters, awnings and curtains let in."""
        conf = self.shading_conf
        drawn = None
        if conf.get(CONF_CURTAIN_DRAWN):
            state = self.hub.hass.states.get(conf[CONF_CURTAIN_DRAWN])
            drawn = state is not None and state.state in (STATE_ON, "closed", "closing")
        return sun_model.shade_factor(self.shade_openness()) * sun_model.curtain_factor(
            conf.get(CONF_CURTAIN), drawn
        )

    def shade_openness(self) -> float | None:
        """How much sun the shutters and awnings let in (1 open … 0 closed), or None.

        A shutter at 100 % is open; an awning at 100 % is out, so it shades.
        """
        values = []
        for prefix, ids in (
            ("cover", _flatten([self.shading_conf.get(CONF_COVERS)])),
            ("awning", _flatten([self.shading_conf.get(CONF_AWNINGS)])),
        ):
            for entity_id in ids:
                state = self.hub.hass.states.get(entity_id)
                pos = state.attributes.get("current_position") if state else None
                if pos is None:
                    continue
                share = float(pos) / 100.0
                values.append(1.0 - share if prefix == "awning" else share)
        return min(values) if values else None

    def can_assist(self, demand: Demand) -> bool:
        """Whether this room's split may heat (cool) a neighbouring room now."""
        snap, mode = self.snapshot, self.targets.mode
        if mode == MasterMode.OFF or snap.split_blocked or snap.temperature is None:
            return False
        if self.measurement_cmd is not None:
            return False
        if snap.window_open or snap.exterior_door_open:
            return False
        own = snap.decision.demand if snap.decision else Demand.IDLE
        if demand is Demand.HEAT:
            return (
                self.heat_pump_heats
                and mode != MasterMode.COOL
                and own is not Demand.COOL
                and snap.heat_pump_allowed
                and snap.temperature
                < (snap.heat_setpoint or self.targets.effective_heat_setpoint)
                + actuation.ASSIST_MAX_OVER
            )
        return (
            mode != MasterMode.HEAT
            and own is not Demand.HEAT
            and snap.temperature
            > (snap.cool_setpoint or self.targets.effective_cool_setpoint)
            - actuation.ASSIST_MAX_OVER
        )

    def run_dispatch(
        self,
        snap: RoomSnapshot,
        neighbour_cost: float | None = None,
        neighbour_note: str = "",
    ) -> None:
        """Choose the source; again with a neighbour's split once the network is known."""
        if snap.decision is None:
            return
        hub = self.hub.snapshot
        snap.dispatch = dispatch(
            snap.decision.demand,
            window_open=snap.window_open or snap.exterior_door_open,
            heat_pump_cost=(
                snap.heat_pump_heat_cost
                if self.heat_pump_heats
                or (self.has_heat_pump and snap.decision.demand is not Demand.HEAT)
                else None
            ),
            heat_pump_cop=snap.heat_pump_cop,
            radiator_cost=(
                hub.tariffs.district_heat_price
                if self.has_radiator and hub.tariffs is not None
                else None
            ),
            radiator_available=self.has_radiator,
            settings=self._dispatch_settings(snap),
            outdoor=hub.outdoor_temperature,
            neighbour_cost=neighbour_cost,
            neighbour_note=neighbour_note,
            sun_hold=self._sun_hold_reason(snap),
        )

    def _sun_hold_reason(self, snap: RoomSnapshot | None = None) -> str | None:
        sc = (snap or self.snapshot).sun_control
        return sc["reason"] if sc and sc.get("hold") else None

    def _dispatch_settings(self, snap: RoomSnapshot) -> DispatchSettings:
        min_outdoor = self.heat_pump.get(CONF_HP_MIN_OUTDOOR)
        return DispatchSettings(
            quiet_hours_active=snap.quiet_hours,
            min_outdoor=float(min_outdoor) if min_outdoor is not None else None,
            preferred=Source(snap.preferred_source) if snap.preferred_source else None,
        )

    def _apply_schedule(self, snap: RoomSnapshot) -> None:
        """Follow the schedule entity; a new schedule state sets the preset.

        A weekly plan from the panel wins over the schedule entity.
        """
        if (plan := self.hub.schedules.plan_of(self.room_id)) is not None:
            upcoming = self.hub.schedules.upcoming(plan, dt_util.now())
            snap.plan = plan["name"]
            snap.next_switch = upcoming.at if upcoming else None
            snap.next_preset = upcoming.preset if upcoming else None
            return
        entity_id = self.schedule.get(CONF_SCHEDULE_ENTITY)
        if not entity_id or (state := self.hub.hass.states.get(entity_id)) is None:
            return
        if state.state not in (STATE_ON, "off"):
            return  # unavailable: keep what we have
        sched = schedule_state(
            state.state == STATE_ON,
            state.attributes,
            setback_preset=self.schedule.get(CONF_SETBACK_PRESET, DEFAULT_SETBACK_PRESET),
            presets=self.hub.presets.names,
        )
        snap.schedule_on = sched.on
        snap.preferred_source = sched.preferred_source
        if not sched.on:
            # A schedule helper names its next switch; off -> on means comfort.
            nxt = dt_util.parse_datetime(str(state.attributes.get("next_event") or ""))
            snap.next_switch = nxt
            snap.next_preset = COMFORT if nxt else None
        if sched.key != self._schedule_key:
            self._schedule_key = sched.key
            self.select_preset(sched.preset)

    def _preheat(self, snap: RoomSnapshot, now: datetime, outdoor: float | None) -> None:
        """Start the next warmer block early; learn how fast the room warms."""
        state = self.hub.learning.house.setdefault("preheat", {}).setdefault(
            self.room_id, ph.new_state()
        )
        if (
            ph.watch(
                state,
                now=now.timestamp(),
                target=self.targets.effective_heat_setpoint,
                temperature=snap.temperature,
                outdoor=outdoor,
                window_open=snap.window_open or snap.exterior_door_open,
            )
            is not None
        ):
            self.hub.learning.stepped()
        if not self.schedule.get(CONF_PREHEAT, True):
            snap.preheat = {"enabled": False, "rates": state.get("rates", {})}
            return
        at = snap.next_switch
        target = None
        if at is not None and snap.next_preset and snap.next_preset in self.hub.presets.names:
            target = self.hub.presets.get(self.room_id, snap.next_preset)[0]
        heating = self.targets.mode not in (MasterMode.COOL, MasterMode.OFF)
        out_at = self.hub.outdoor_at(at, now) if at else outdoor
        kwargs = {
            "now": now.timestamp(),
            "at": at.timestamp() if at and heating and self.targets.preset != MANUAL else None,
            "target": target,
            "current_target": self.targets.effective_heat_setpoint,
            "temperature": snap.temperature,
            "outdoor": out_at,
            "max_lead": float(self.schedule.get(CONF_PREHEAT_MAX, ph.DEFAULT_MAX_LEAD)),
        }
        advice = ph.advise(state, **kwargs)
        if advice.lead and at is not None and target is not None:
            # The sun expected over the warm-up shortens it (core/sun_control.py).
            end = at.timestamp()
            sun = sunc.mean_ahead(
                self.hub.sun_series.get(self.room_id, []), end - advice.lead * 3600.0, end
            )
            extra = sunc.sun_rate(sun, self._loss_at(target, out_at), self._capacity())
            if extra >= 0.05:
                advice = ph.advise(state, **kwargs, extra_rate=round(extra, 2))
        started = False
        if advice.start and at is not None and self._preheat_for != at:
            self._preheat_for = at
            self.select_preset(snap.next_preset)
            started = True
        snap.preheat = {
            "enabled": True,
            "active": at is not None and (started or self._preheat_for == at),
            "lead": advice.lead,
            "rate": advice.rate,
            "learned": advice.learned,
            "reason": advice.reason,
            "rates": state.get("rates", {}),
        }

    def _setpoints(self, snap: RoomSnapshot, outdoor: float | None) -> None:
        """Effective setpoints, raised (heating) or lowered (cooling) on PV export."""
        hub = self.hub
        heat_sp = self.targets.effective_heat_setpoint
        cool_sp = self.targets.effective_cool_setpoint
        snap.away = None
        if hub.away and self.targets.preset not in ("away", "boost"):
            away_heat, away_cool = hub.presets.get(self.room_id, "away")
            if heat_sp is not None and away_heat is not None and away_heat < heat_sp:
                heat_sp = away_heat
            if cool_sp is not None and away_cool is not None and away_cool > cool_sp:
                cool_sp = away_cool
            snap.away = hub.snapshot.presence["reason"]
        grid = hub.snapshot.grid_power
        if grid is not None and snap.heat_pump_electric_power:
            grid -= snap.heat_pump_electric_power  # what the house exports without the split
        threshold = hub.pv_export_threshold
        if grid is None:
            self._pv_export = False
        elif self._pv_export:
            self._pv_export = grid <= -threshold / 2  # hysteresis
        else:
            self._pv_export = grid <= -threshold
        snap.pv_export = self._pv_export
        bonus = hub.pv_bonus
        min_outdoor = self.heat_pump.get(CONF_HP_MIN_OUTDOOR)
        if self._pv_export and bonus > 0 and self.has_heat_pump and outdoor is not None:
            if (
                outdoor < heat_sp
                and self.heat_pump_heats
                and (min_outdoor is None or outdoor >= float(min_outdoor))
            ):
                heat_sp += bonus
                snap.pv_bonus_active = True
            elif outdoor > cool_sp - 2.0:
                cool_sp -= bonus
                snap.pv_bonus_active = True
        snap.heat_setpoint, snap.cool_setpoint = heat_sp, cool_sp

    def _mould(
        self, inside: float, humidity: float, outdoor: float | None
    ) -> dict[str, Any] | None:
        """Mould risk of every cold surface, when the room's envelope is known."""
        store = self.hub.heat_load
        data = store.rooms.get(self.room_id)
        if data is None or outdoor is None or outdoor >= inside:
            return None
        temps = {rid: r.snapshot.temperature for rid, r in self.hub.rooms.items()}
        temps[self.room_id] = inside
        try:
            return mould.assess(data, store.active_house, inside, humidity, outdoor, temps)
        except (KeyError, ValueError, ZeroDivisionError):
            return None

    def _capacity(self) -> float | None:
        """Learned heat capacity of the room (kWh/K), None until learned."""
        learned = self.snapshot.learned or {}
        if learned.get("status") != rc.LEARNED:
            return None
        return learned.get("capacity")

    def _loss_at(self, setpoint: float | None, outdoor: float | None) -> float | None:
        """Heat loss to outside (W) at this setpoint, internal gains taken off."""
        load = self.heat_loss_coefficient()
        if load is None or setpoint is None or outdoor is None:
            return None
        ua, gains, _ = load
        return ua * (setpoint - outdoor) - gains

    def _sun_hold(self, snap: RoomSnapshot, now: datetime, outdoor: float | None) -> None:
        """Leave a small gap to the sun instead of a split or heater.

        The sun figures come from the last hub pass (the previous snapshot).
        """
        prev = self.snapshot
        setpoint = snap.heat_setpoint or self.targets.effective_heat_setpoint
        heating = self.targets.mode not in (MasterMode.COOL, MasterMode.OFF)
        if (
            not heating
            or snap.temperature is None
            or self.targets.preset == "boost"
            or (prev.solar or {}).get("elevation", 0) <= 0
        ):
            snap.sun_control = None
            return
        t = now.timestamp()
        ahead = sunc.mean_ahead(
            self.hub.sun_series.get(self.room_id, []), t, t + sunc.HORIZON * 3600.0
        )
        loss = self._loss_at(setpoint, outdoor)
        verdict = sunc.hold(
            behind=setpoint - snap.temperature,
            sun_now=prev.solar_gain,
            sun_ahead=ahead,
            loss=loss,
            capacity=self._capacity(),
        )
        snap.sun_control = {
            "hold": verdict.active,
            "reason": verdict.reason,
            "minutes": verdict.minutes,
            "sun_now": prev.solar_gain,
            "sun_ahead": None if ahead is None else round(ahead),
            "loss": None if loss is None else round(loss),
        }

    def heat_loss_coefficient(self) -> tuple[float, float, str] | None:
        """UA to outside (W/K), internal gains (W) and where they come from."""
        snap = self.snapshot
        learned = snap.learned or {}
        if learned.get("status") == rc.LEARNED:
            return learned["ua"], max(learned.get("gains") or 0.0, 0.0), "learned"
        calc = snap.heat_loss_now or snap.heat_loss_design
        if calc:
            return calc["h_outside"] + calc["h_ventilation"], 0.0, "calculated"
        return None

    def find_faults(self, t: float, *, pump_on: bool | None, flow: float | None) -> None:
        """Record this evaluation and find the room's faults (core/faults.py)."""
        snap = self.snapshot
        faults.record(
            self.fault_state,
            t,
            {
                "temp": snap.temperature,
                "setpoint": snap.heat_setpoint or self.targets.effective_heat_setpoint,
                "valve": snap.radiator_valve,
                "window": snap.window_open or snap.exterior_door_open,
                "cooling": snap.heat_pump_state == "cool",
            },
        )
        main = _flatten([self.sensors.get(CONF_TEMPERATURE)])
        snap.faults = faults.room_faults(
            self.fault_state,
            t,
            pump_on=pump_on,
            flow=flow,
            main_sensor=main[0] if main else None,
            source=snap.temperature_source,
            has_radiator=self.radiator is not None and snap.radiator_valve is not None,
        )

    def advise_radiator(self) -> None:
        """What to set a hand-operated valve or thermostatic head to."""
        snap = self.snapshot
        if self.manual_kind is None:
            return
        # A head cannot follow the schedule: aim at the comfort target. A
        # split (here or next door) that heats more cheaply makes the
        # radiator the backup.
        comfort = self.hub.presets.get(self.room_id, COMFORT)[0]
        options = snap.dispatch.options if snap.dispatch is not None else []
        radiator = next((o.cost for o in options if o.source is Source.RADIATOR), None)
        if radiator is not None:
            # Costs are only known while the room asks for heat: keep the last answer.
            self._split_cheaper = any(
                o.available
                and o.source in (Source.HEAT_PUMP, Source.NEIGHBOUR_SPLIT)
                and o.cost < radiator
                for o in options
            )
        backup = self._split_cheaper
        if self.has_thermostat_head:
            snap.radiator_advice = advise_head(comfort, backup=backup)
        else:
            snap.radiator_advice = advise_valve(
                self.manual_valve, snap.temperature, comfort, backup=backup
            )

    # --- Active control ---------------------------------------------------------

    @callback
    def set_control_mode(self, mode: str) -> None:
        if mode != CONTROL_ACTIVE and self.control_mode == CONTROL_ACTIVE:
            self.hub.stop_measurement(self, "not_active")
        self.control_mode = mode
        for control in self.controls.values():
            control.clear_override()
        self.hub.async_evaluate()

    def plan_devices(self, now: datetime) -> None:
        """Compute the wanted state of every controlled device."""
        hass = self.hub.hass
        snap = self.snapshot
        targets = self.targets
        demand = snap.decision.demand if snap.decision else Demand.IDLE
        source = snap.dispatch.source if snap.dispatch else Source.NONE
        master_off = targets.mode == MasterMode.OFF
        window = snap.window_open or snap.exterior_door_open
        plan: dict[str, tuple[Desired, str]] = {}

        split_heating = False
        if (control := self.controls.get("split")) is not None:
            state = hass.states.get(control.entity_id)
            attrs = state.attributes if state is not None else {}
            caps = actuation.SplitCapabilities(
                hvac_modes=tuple(
                    m
                    for m in attrs.get("hvac_modes", ())
                    if self.heat_pump_heats or m not in ("heat", "heat_cool", "auto")
                ),
                fan_modes=tuple(attrs.get("fan_modes", ())),
                min_temp=float(attrs.get("min_temp", 16)),
                max_temp=float(attrs.get("max_temp", 31)),
                step=float(attrs.get("target_temp_step", 1) or 1),
            )
            previous = (
                control.last_command.get("state")
                if control.last_command
                else (state.state if state is not None else None)
            )
            if master_off:
                cmd = actuation.SplitCommand("off", reason="master thermostat off")
            else:
                cmd = actuation.plan_split(
                    actuation.SplitInputs(
                        demand=demand,
                        source=source,
                        room=snap.temperature,
                        outdoor=self.hub.snapshot.outdoor_temperature,
                        heat_setpoint=snap.heat_setpoint or targets.effective_heat_setpoint,
                        cool_setpoint=snap.cool_setpoint or targets.effective_cool_setpoint,
                        trim=self.split_trim,
                        window_open=window,
                        quiet_hours=snap.quiet_hours,
                        pv_export=snap.pv_export,
                        dehumidify=snap.humidity_action == "dehumidify",
                        previous_mode=previous if snap.heat_pump_allowed else None,
                        blocked=snap.split_blocked,
                        assists=tuple(snap.assists),
                        outdoor_slow=self.hub.snapshot.outdoor_slow,
                    ),
                    caps,
                )
            self._update_trim(cmd, state, now)
            split_heating = cmd.hvac_mode == "heat"
            self.split_assist = cmd.assist
            plan["split"] = (
                {"state": cmd.hvac_mode, "temperature": cmd.temperature, "fan_mode": cmd.fan_mode},
                cmd.reason,
            )

        if "radiator_position" in self.controls:
            plan.update(self._plan_valve(demand, source, master_off, window, split_heating))
        elif (control := self.controls.get("radiator")) is not None:
            state = hass.states.get(control.entity_id)
            attrs = state.attributes if state is not None else {}
            rad = actuation.plan_radiator(
                demand=demand,
                source=source,
                master_off=master_off,
                window_open=window,
                # Without the PV bonus; everyone away: the away preset.
                heat_setpoint=(
                    self.snapshot.heat_setpoint
                    if self.snapshot.away and self.snapshot.heat_setpoint is not None
                    else targets.effective_heat_setpoint
                ),
                split_heating=split_heating or source is Source.NEIGHBOUR_SPLIT,
                assist_short=(
                    supply["reason"]
                    if source is Source.NEIGHBOUR_SPLIT
                    and not split_heating
                    and (supply := self.snapshot.neighbour_supply)
                    and supply["short"]
                    else None
                ),
                offset=tof.correction(self.hub.learning.thermostat.get(self.room_id)),
                min_temp=float(attrs.get("min_temp", 5)),
                max_temp=float(attrs.get("max_temp", 25)),
            )
            plan["radiator"] = (
                {"state": rad.hvac_mode, "temperature": rad.temperature},
                rad.reason,
            )

        if (control := self.controls.get("radiator_offset")) is not None:
            plan.update(self._plan_offset(control, now))

        if (control := self.controls.get("heater")) is not None:
            plan.update(self._plan_heater(control, demand, master_off, window))

        plan.update(self._plan_floor(demand, master_off, window))

        fan_drying = self._plan_fans(plan, now, window)
        self._plan_shading(plan, now)

        hum_track = self.air_track("humidity", now)
        hum_target = (
            float(hum_track.block["target"])
            if hum_track is not None and hum_track.block is not None
            else None
        )
        if (control := self.controls.get("humidifier")) is not None and self.dehumidifier:
            state = hass.states.get(control.entity_id)
            attrs = state.attributes if state is not None else {}
            limit = self.humidity_limit
            if hum_target is not None:
                limit = min(limit, hum_target)
            dry = vent.plan_dehumidifier(
                enabled=targets.humidity_on
                and (hum_track is None or hum_target is not None or hum_track.demand),
                humidity=snap.humidity,
                limit=limit,
                window_open=window,
                currently_on=state is not None and state.state == STATE_ON,
                fan_drying=fan_drying,
                min_humidity=int(attrs.get("min_humidity", 30)),
                max_humidity_device=int(attrs.get("max_humidity", 80)),
            )
            reason = dry.reason
            if hum_track is not None:
                reason = (
                    f"schedule {hum_track.plan}: {hum_target:.0f} % until {hum_track.until}; "
                    if hum_target is not None
                    else f"schedule {hum_track.plan}: no block, only the wall limit; "
                    if hum_track.demand
                    else f"schedule {hum_track.plan}: no block now, off; "
                ) + reason
            plan["humidifier"] = (
                {"state": "on" if dry.on else "off", "humidity": dry.humidity},
                reason,
            )
        elif (control := self.controls.get("humidifier")) is not None:
            state = hass.states.get(control.entity_id)
            attrs = state.attributes if state is not None else {}
            hum = actuation.plan_humidifier(
                enabled=targets.humidity_on and (hum_track is None or hum_target is not None),
                humidity=snap.humidity,
                target=hum_target if hum_target is not None else targets.target_humidity,
                max_humidity=snap.max_humidity,
                window_open=window,
                quiet_hours=snap.quiet_hours,
                currently_on=state is not None and state.state == STATE_ON,
                modes=tuple(attrs.get("available_modes") or ()),
                min_humidity=int(attrs.get("min_humidity", 30)),
                max_humidity_device=int(attrs.get("max_humidity", 80)),
                water_low=bool(
                    self.air.get(CONF_HUMIDIFIER_WATER_LOW)
                    and _is_on(hass, self.air[CONF_HUMIDIFIER_WATER_LOW])
                ),
            )
            reason = hum.reason
            if hum_track is not None:
                reason = (
                    f"schedule {hum_track.plan}: until {hum_track.until}; {reason}"
                    if hum_target is not None
                    else f"schedule {hum_track.plan}: no block now, off"
                )
            plan["humidifier"] = (
                {
                    "state": "on" if hum.on else "off",
                    "humidity": hum.humidity,
                    "mode": hum.mode,
                },
                reason,
            )

        humidifying = (
            not self.dehumidifier and plan.get("humidifier", ({}, ""))[0].get("state") == "on"
        )
        pur_track = self.air_track("purifier", now)
        if (control := self.controls.get("purifier")) is not None and pur_track is not None:
            plan.update(self._plan_scheduled_purifier(control, pur_track, humidifying))
        elif (control := self.controls.get("purifier")) is not None and (
            snap.air_quality
            or snap.pm25_raw_level is not None
            or self.hub.snapshot.outdoor_pm25 is not None
        ):
            state = hass.states.get(control.entity_id)
            attrs = state.attributes if state is not None else {}
            pur = actuation.plan_purifier(
                actuation.PurifierInputs(
                    levels={
                        **(
                            {k: int(v) for k, v in snap.air_quality.by_pollutant.items()}
                            if snap.air_quality
                            else {}
                        ),
                        **(
                            {"pm25": snap.pm25_raw_level} if snap.pm25_raw_level is not None else {}
                        ),
                    },
                    droplets=snap.pm25_ignored or humidifying,
                    outdoor_pm25=self.hub.snapshot.outdoor_pm25,
                    quiet_hours=snap.quiet_hours,
                    currently_on=state is not None and state.state == STATE_ON,
                    presets=tuple(attrs.get("preset_modes") or ()),
                    night_max_percentage=min(
                        100,
                        int(self.purifier_night_level * float(attrs.get("percentage_step") or 10)),
                    ),
                )
            )
            plan["purifier"] = (
                {
                    "state": "on" if pur.on else "off",
                    "percentage": pur.percentage,
                    "preset_mode": pur.preset,
                },
                pur.reason,
            )

        if (control := self.controls.get("vent_unit")) is not None and (
            vent_track := self.air_track("ventilation", now)
        ) is not None:
            plan["vent_unit"] = self._plan_vent_unit(control, vent_track)

        if (m := self.measurement_cmd) is not None:
            # Heat-loss measurement: only the heater, held at the target.
            if "split" in plan:
                plan["split"] = ({"state": "off", "temperature": None, "fan_mode": None}, m.reason)
            if "radiator" in plan:
                plan["radiator"] = ({"state": "off", "temperature": None}, m.reason)
            if (control := self.controls.get("heater")) is not None:
                plan.update(self._plan_heater(control, demand, master_off, window, force=m))
        self.plan = plan

    def _plan_vent_unit(
        self, control: DeviceControl, track: asch.TrackState
    ) -> tuple[Desired, str]:
        """The ventilation unit's zone: preset from the plan's ventilation block."""
        state = self.hub.hass.states.get(control.entity_id)
        attrs = state.attributes if state is not None else {}
        cmd = vu.plan_zone(
            block_preset=(track.block or {}).get("preset"),
            in_block=track.block is not None,
            plan_name=track.plan,
            idle=self.vent_unit_conf.get(CONF_VU_IDLE) or vu.IDLE_OFF,
            current=state.state if state is not None else None,
            hvac_modes=attrs.get("hvac_modes") or (),
            preset_modes=attrs.get("preset_modes") or (),
        )
        reason = cmd.reason
        if track.block is not None and track.until:
            reason = reason.replace(": block", f": block until {track.until}", 1)
        return {"state": cmd.state, "preset_mode": cmd.preset}, reason

    def _purifier_inputs(self, state: Any, humidifying: bool) -> actuation.PurifierInputs:
        snap = self.snapshot
        attrs = state.attributes if state is not None else {}
        levels = (
            {k: int(v) for k, v in snap.air_quality.by_pollutant.items()}
            if snap.air_quality
            else {}
        )
        if snap.pm25_raw_level is not None:
            levels["pm25"] = snap.pm25_raw_level
        return actuation.PurifierInputs(
            levels=levels,
            droplets=snap.pm25_ignored or humidifying,
            outdoor_pm25=self.hub.snapshot.outdoor_pm25,
            quiet_hours=snap.quiet_hours,
            currently_on=state is not None and state.state == STATE_ON,
            presets=tuple(attrs.get("preset_modes") or ()),
            night_max_percentage=self._night_percentage(attrs),
        )

    def _night_percentage(self, attrs: Any) -> int:
        return min(100, int(self.purifier_night_level * float(attrs.get("percentage_step") or 10)))

    def _plan_scheduled_purifier(
        self, control: DeviceControl, track: asch.TrackState, humidifying: bool
    ) -> dict[str, tuple[Desired, str]]:
        """The purifier under a weekly plan; the humidifier wins a conflict."""
        state = self.hub.hass.states.get(control.entity_id)
        attrs = state.attributes if state is not None else {}
        night = self._night_percentage(attrs)
        sched = asch.scheduled_purifier(
            track, night_percentage=night, presets=tuple(attrs.get("preset_modes") or ())
        )
        if sched.use_auto:
            pur = actuation.plan_purifier(self._purifier_inputs(state, humidifying))
            on, pct, preset = pur.on, pur.percentage, pur.preset
            reason = f"{sched.reason}; {pur.reason}"
        else:
            on, pct, preset, reason = sched.on, sched.percentage, sched.preset, sched.reason
        if on and humidifying:
            # Humidifier first: the purifier would filter its droplets away.
            capped = min(pct if pct is not None else night, night)
            if pct != capped or preset is not None:
                reason += f"; humidifier running, max {capped} %"
            pct, preset = capped, None
        desired: Desired = {
            "state": "on" if on else "off",
            "percentage": pct if on else None,
            "preset_mode": preset if on else None,
        }
        if on and sched.oscillate is not None and "oscillating" in attrs:
            desired["oscillating"] = sched.oscillate
        return {"purifier": (desired, reason)}

    @property
    def dehumidifier(self) -> bool:
        """The room's humidifier entity is a dehumidifier."""
        entity_id = self.air.get(CONF_HUMIDIFIER)
        state = self.hub.hass.states.get(entity_id) if entity_id else None
        return state is not None and state.attributes.get("device_class") == "dehumidifier"

    @property
    def humidity_limit(self) -> float:
        """Highest room humidity for fans and dehumidifier, lower for cold walls."""
        limit = float(self.air.get(CONF_VENT_HUMIDITY) or vent.DEFAULT_HUMIDITY_LIMIT)
        return vent.effective_limit(limit, self.snapshot.max_humidity)

    def _plan_shading(self, plan: dict[str, tuple[Desired, str]], now: datetime) -> None:
        """Blinds and awnings as a solar actuator (core/shading.py)."""
        keys = [k for k in self.controls if k.startswith(("cover:", "awning:"))]
        if not keys:
            return
        snap, hub = self.snapshot, self.hub
        cmd = shade.plan_shading(
            shade.ShadeInputs(
                temperature=snap.temperature,
                heat_setpoint=snap.heat_setpoint or self.targets.effective_heat_setpoint,
                cool_setpoint=snap.cool_setpoint or self.targets.effective_cool_setpoint,
                radiation=hub.snapshot.solar_radiation,
                outdoor=hub.snapshot.outdoor_temperature,
                forecast_max=hub.forecast_max(now),
                shading=self._shaded,
                wind=hub.snapshot.wind_speed,
            )
        )
        if cmd.mode != shade.LEAVE:
            self._shaded = cmd.mode == shade.SHADE
        snap.shading = {"mode": cmd.mode, "reason": cmd.reason, "wind": cmd.wind}
        position = int(self.shading_conf.get(CONF_SHADE_POSITION, shade.DEFAULT_SHADE_POSITION))
        for key in keys:
            if key.startswith("cover:"):
                pos = shade.blind_position(cmd, position)
            else:
                pos = shade.awning_position(cmd)
            if pos is not None:
                plan[key] = ({"current_position": pos}, cmd.reason)

    def _plan_fans(self, plan: dict[str, tuple[Desired, str]], now: datetime, window: bool) -> bool:
        """Plan the room's fans; the pressure balance and target come on top."""
        drying = self._plan_room_fans(plan, now, window)
        if window:
            return drying
        for key, control in self.controls.items():
            if key.startswith(("supply:", "fan:")):
                why = self.hub.pressure_wants(control.entity_id) or (
                    self.hub.balance_wants(control.entity_id) if key.startswith("supply:") else None
                )
            else:
                continue
            if why and plan.get(key, ({}, ""))[0].get("state") != "on":
                desired = dict(plan.get(key, ({}, ""))[0])
                desired["state"] = "on"
                plan[key] = (desired, why)
        return drying

    def _plan_room_fans(
        self, plan: dict[str, tuple[Desired, str]], now: datetime, window: bool
    ) -> bool:
        """Plan the room's fans; True when they run to dry the room."""
        hass, snap, targets = self.hub.hass, self.snapshot, self.targets
        exhaust = [k for k in self.controls if k.startswith("fan:")]
        supply = [k for k in self.controls if k.startswith("supply:")]
        radon, radon_from = _float(hass, self.sensors.get(CONF_RADON), now), None
        if radon is None:
            radon, radon_from = self.hub.radon_through_doors(self.room_id, now)
        if "radon_fan" in self.controls:
            cmd = vent.plan_radon_suction(radon=radon)
            plan["radon_fan"] = ({"state": "on" if cmd.on else "off"}, cmd.reason)
        if not exhaust:
            return False
        outdoor = self.hub.snapshot
        abs_out = (
            psychro.absolute_humidity(outdoor.outdoor_temperature, outdoor.outdoor_humidity)
            if outdoor.outdoor_temperature is not None and outdoor.outdoor_humidity is not None
            else None
        )
        heat_sp = snap.heat_setpoint or targets.effective_heat_setpoint
        levels = snap.air_quality.by_pollutant if snap.air_quality else {}
        air = [int(levels[p]) for p in ("co2", "voc") if p in levels]
        purposes = self.air.get(CONF_VENT_PURPOSE) or vent.DEFAULT_PURPOSES
        missing = []
        for key in supply:
            st = hass.states.get(self.controls[key].entity_id)
            if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
                missing.append(st.name if st is not None else self.controls[key].entity_id)
        on_now = any(
            (st := hass.states.get(self.controls[k].entity_id)) is not None and st.state == STATE_ON
            for k in exhaust
        )
        after_run = self.air.get(CONF_VENT_AFTER_RUN)
        local = dt_util.as_local(now)
        interval = self.air.get(CONF_VENT_INTERVAL)
        interval_run = self.air.get(CONF_VENT_INTERVAL_RUN)
        track = self.air_track("ventilation", now)
        if track is not None:
            # The schedule sets the interval; demand still counts.
            purposes = [p for p in purposes if p != "interval"]
        cmd = vent.plan_fan(
            vent.FanInputs(
                purposes=frozenset(purposes),
                now=now.timestamp(),
                currently_on=on_now,
                window_open=window,
                humidity=snap.humidity,
                abs_inside=snap.absolute_humidity,
                abs_outside=abs_out,
                humidity_limit=self.humidity_limit,
                abs_start=(
                    float(self.air[CONF_VENT_ABS_START])
                    if self.air.get(CONF_VENT_ABS_START) is not None
                    else None
                ),
                # An unheated room (garage, shed) is never too cold to air:
                # there is no heat to lose and cold dry air dries it best.
                too_cold=self.has_heating
                and snap.temperature is not None
                and targets.mode != MasterMode.COOL
                and snap.temperature < heat_sp - vent.COLD_MARGIN,
                occupied=snap.occupied,
                last_occupied=self.last_occupied,
                after_run=float(after_run if after_run is not None else vent.DEFAULT_AFTER_RUN),
                air_level=max(air) if air else None,
                radon=radon,
                radon_from=radon_from,
                supply_missing=tuple(missing),
                timer_until=self.fan_timer_until,
                local_seconds=local.hour * 3600 + local.minute * 60 + local.second,
                interval=float(interval if interval is not None else vent.DEFAULT_INTERVAL),
                interval_run=float(
                    interval_run if interval_run is not None else vent.DEFAULT_INTERVAL_RUN
                ),
                outdoor_pm25=outdoor.outdoor_pm25,
                temperature=snap.temperature,
                outdoor_temperature=outdoor.outdoor_temperature,
                cool_limit=snap.cool_setpoint or targets.effective_cool_setpoint,
            )
        )
        if track is not None:
            sched = asch.scheduled_fans(
                track,
                demand_on=cmd.on,
                demand_reason=cmd.reason,
                demand_purposes=cmd.purposes,
                window_open=window,
                has_supply=bool(supply),
                supply_missing=tuple(missing),
            )
            for keys, on in ((exhaust, sched.exhaust), (supply, sched.supply)):
                for key in keys:
                    st = hass.states.get(self.controls[key].entity_id)
                    extras = (
                        asch.fan_extras(st.attributes, sched, on)
                        if st is not None and key.split(":", 1)[1].startswith("fan.")
                        else {}
                    )
                    plan[key] = ({"state": "on" if on else "off", **extras}, sched.reason)
            return sched.exhaust and cmd.on and "humidity" in cmd.purposes
        desired = {"state": "on" if cmd.on else "off"}
        for key in exhaust + supply:
            plan[key] = (dict(desired), cmd.reason)
        return cmd.on and "humidity" in cmd.purposes

    def air_track(self, track: str, now: datetime) -> asch.TrackState | None:
        """The weekly plan's block for a ventilation, humidity or purifier track."""
        plan = self.hub.schedules.plan_of(self.room_id, track)
        if plan is None:
            return None
        return asch.track_state(plan, track, dt_util.as_local(now))

    @property
    def has_fans(self) -> bool:
        return any(k.startswith("fan:") for k in self.controls)

    @callback
    def start_fan_timer(self, minutes: float, *, toggle: bool = False) -> None:
        """Run the room's fans for ``minutes`` (0 stops); ``toggle`` stops a running timer."""
        now = dt_util.utcnow().timestamp()
        running = self.fan_timer_until is not None and self.fan_timer_until > now
        if minutes <= 0 or (toggle and running):
            self.fan_timer_until = None
        else:
            self.fan_timer_until = now + minutes * 60
        self.hub.async_evaluate()

    def _plan_heater(
        self,
        control: DeviceControl,
        demand: Demand,
        master_off: bool,
        window: bool,
        force: cal.Command | None = None,
    ) -> dict[str, tuple[Desired, str]]:
        snap, targets = self.snapshot, self.targets
        state = self.hub.hass.states.get(control.entity_id)
        attrs = state.attributes if state is not None else {}
        wanted = control.last_command.get("state") if control.last_command else None
        running = wanted in ("heat", STATE_ON) or (
            state is not None and state.state in ("heat", STATE_ON)
        )
        setpoint = snap.heat_setpoint or targets.effective_heat_setpoint
        if force is not None:
            run = self.hub.measurement.running(self.room_id)
            setpoint = run["target"] if run else setpoint
            cmd = actuation.HeaterCommand(force.heater_on, force.reason)
        elif self._sun_hold_reason():
            cmd = None  # plan_heater keeps it off while the sun closes the gap
        else:
            cmd = self._heater_pid(setpoint, demand, master_off, window)
        pulsed = cmd is not None and force is None
        control.min_cycle_s = (
            float(self.heater_conf.get(CONF_HEATER_MIN_CYCLE, hpid.DEFAULT_MIN_CYCLE)) * 60
            if pulsed
            else MIN_CYCLE_SECONDS
        )
        if cmd is None:
            cmd = actuation.plan_heater(
                room=snap.temperature,
                heat_setpoint=setpoint,
                demand=demand,
                boost=targets.preset == "boost",
                running=running,
                start_below=float(self.heater_conf.get(CONF_HEATER_START, DEFAULT_HEATER_START)),
                window_open=window,
                master_off=master_off,
                sun_hold=self._sun_hold_reason() if force is None else None,
            )
        desired: Desired
        if control.entity_id.startswith("climate."):
            # Its own thermostat sits on the device: aim above the room
            # setpoint so it keeps heating, ClimateMesh switches it off.
            low = float(attrs.get("min_temp", 5))
            high = float(attrs.get("max_temp", 30))
            step = float(attrs.get("target_temp_step", 1) or 1)
            target = min(max(round((setpoint + 2.0) / step) * step, low), high)
            desired = {"state": "heat", "temperature": target} if cmd.on else {"state": STATE_OFF}
        else:
            desired = {"state": STATE_ON if cmd.on else STATE_OFF}
        plan: dict[str, tuple[Desired, str]] = {"heater": (desired, cmd.reason)}
        if cmd.on and "heater_plug" in self.controls:
            # Only ever switched on: a fan heater needs its after-run.
            plan["heater_plug"] = ({"state": STATE_ON}, "power for the heater")
        return plan

    def heater_state(self) -> dict[str, Any]:
        """PID, modulator and autotune state of the room's electric heater."""
        return self.hub.learning.house.setdefault("heater_pid", {}).setdefault(
            self.room_id, hpid.new_state()
        )

    def _heater_pid(
        self, setpoint: float, demand: Demand, master_off: bool, window: bool
    ) -> actuation.HeaterCommand | None:
        """The heater under PID control or in an autotune; None for hysteresis."""
        snap = self.snapshot
        mode = self.heater_conf.get(CONF_HEATER_CONTROL, hpid.HYSTERESIS)
        if mode not in hpid.MODES:
            mode = hpid.HYSTERESIS
        state = self.heater_state()
        now = dt_util.utcnow().timestamp()
        active = self.control_mode == CONTROL_ACTIVE
        learning = self.hub.learning

        def summary(duty: float | None = None) -> None:
            g, learned = hpid.gains(state)
            snap.heater_control = {
                "mode": mode,
                "gains": g.as_dict(),
                "learned": learned,
                "tuned_at": (state.get("gains") or {}).get("at"),
                "duty": None if duty is None else round(duty, 3),
                "tune": hpid.tune_summary(state, now),
                "last_tune": state.get("last_tune"),
            }

        blocked = (
            "master thermostat off"
            if master_off
            else "window open"
            if window
            else "cooling"
            if demand is Demand.COOL
            else "room temperature unknown"
            if snap.temperature is None
            else None
        )
        if self.hub.measurement.running(self.room_id) is not None:
            if state.get("tune") is not None:
                hpid.stop_tune(state, "measurement", now)
                learning.stepped()
            summary()
            return None  # the measurement drives the heater
        if state.get("tune") is not None:
            if blocked or not active:
                reason = "not_active" if not active else "window_open" if window else "blocked"
                hpid.stop_tune(state, reason, now)
                learning.stepped()
            else:
                step = hpid.tune_step(
                    state, now=now, temperature=snap.temperature, setpoint=setpoint
                )
                learning.stepped()
                if step.done is None and step.failed is None:
                    summary()
                    tune = snap.heater_control["tune"] or {}
                    return actuation.HeaterCommand(
                        step.on,
                        f"autotune: {'on' if step.on else 'off'} around {setpoint:g} °C, "
                        f"swing {tune.get('cycles', 0)} of {hpid.TUNE_CYCLES}",
                    )
                hpid.force_off(state, now)
        if mode == hpid.HYSTERESIS:
            summary()
            return None
        if blocked is not None or snap.temperature is None:
            hpid.hold(state, now=now, temperature=snap.temperature)
            hpid.force_off(state, now)
            summary()
            return actuation.HeaterCommand(False, blocked or "room temperature unknown")
        gains, _learned = hpid.gains(state)
        duty = hpid.pid_step(
            state,
            now=now,
            temperature=snap.temperature,
            setpoint=setpoint,
            gains=gains,
            learn=active,
        )
        on = hpid.modulate(
            state,
            mode,
            now=now,
            duty=duty,
            period=float(self.heater_conf.get(CONF_HEATER_PERIOD, hpid.DEFAULT_PERIOD)),
            min_cycle=float(self.heater_conf.get(CONF_HEATER_MIN_CYCLE, hpid.DEFAULT_MIN_CYCLE)),
        )
        learning.stepped()
        summary(duty)
        how = "PWM" if mode == hpid.PID_PWM else "sigma-delta"
        return actuation.HeaterCommand(
            on,
            f"PID {duty:.0%} ({how}), {setpoint - snap.temperature:+.1f} K to {setpoint:g} °C",
        )

    @property
    def wireless_thermostat(self) -> bool:
        """The valve regulates on a wireless room thermostat (see const)."""
        choice = self.radiator_conf.get(CONF_RAD_WIRELESS, WIRELESS_AUTO)
        if choice != WIRELESS_AUTO:
            return choice == WIRELESS_YES
        if self._wireless is None:
            self._wireless = find_wireless_thermostat(
                self.hub.hass, self.subentry.data.get(CONF_AREA)
            )
        return self._wireless

    def _thermostat_pass(
        self, snap: RoomSnapshot, rad_climate: State | None, now: datetime
    ) -> None:
        """Learn the radiator thermostat's offset against the room sensor."""
        if rad_climate is None:
            snap.thermostat_offset = None
            return
        reading = _num_attr(rad_climate, "current_temperature")
        record = self._offset_record(now)
        settling = (
            record is not None
            and record.get("at") is not None
            and now.timestamp() - record["at"] < tof.SETTLE_S
        )
        state = self.hub.learning.thermostat_state(self.room_id, now.timestamp())
        own = snap.temperature_source != self.sensors.get(CONF_TEMPERATURE)
        skip = (
            own  # the room reading is a fallback, possibly the head itself
            or snap.window_open
            or snap.exterior_door_open
            or rad_climate.state in ("off", "unavailable", "unknown")
            or settling  # the head's offset setting just changed
        )
        if tof.step(
            state, now.timestamp(), reading, snap.temperature, snap.radiator_valve, skip=skip
        ):
            self.hub.learning.stepped()
        out = tof.summary(state)
        if out["since"] is not None:
            out["since"] = dt_util.utc_from_timestamp(out["since"]).isoformat()
        out["thermostat"] = reading
        snap.thermostat_offset = out

    def _offset_record(self, now: datetime) -> dict[str, Any] | None:
        """The thermostat's offset setting; a change by anyone else restarts learning."""
        entity_id = self.radiator_conf.get(CONF_RAD_OFFSET)
        if not entity_id or not self.radiator_conf.get(CONF_RAD_CLIMATE):
            return None
        learning = self.hub.learning
        current = _setting(self.hub.hass.states.get(entity_id))
        record = learning.offset_transfer.get(self.room_id)
        if current is None:
            return record
        if record is None:
            record = learning.offset_transfer[self.room_id] = tof.new_transfer(current)
            learning.stepped()
            return record
        if record["value"] is not None and abs(current - record["value"]) < 0.05:
            return record
        control = self.controls.get("radiator_offset")
        if (
            control is not None
            and control.last_command_at is not None
            and (now - control.last_command_at).total_seconds() < OFFSET_CONFIRM_SECONDS
        ):
            return record  # our own change, not confirmed yet
        # Changed by hand or by another integration (Tado's own calibration):
        # the offset learned so far was measured against the old setting.
        _LOGGER.info(
            "%s: offset setting of the thermostat changed to %s outside ClimateMesh; "
            "learning its offset again",
            self.name,
            current,
        )
        record.update(value=current, at=now.timestamp(), amount=None)
        learning.reset_thermostat(self.room_id)
        learning.stepped()
        return record

    def valve_state(self) -> dict[str, Any]:
        """PI state of the directly positioned radiator valve (kept with the learning)."""
        states = self.hub.learning.house.setdefault("radiator_pid", {})
        return states.setdefault(self.room_id, vctl.new_state())

    def _plan_valve(
        self,
        demand: Demand,
        source: Source,
        master_off: bool,
        window: bool,
        split_heating: bool,
    ) -> dict[str, tuple[Desired, str]]:
        """Radiator valve position from ClimateMesh's own PI (core/valve_control.py)."""
        snap, targets, conf = self.snapshot, self.targets, self.radiator_conf
        now = dt_util.utcnow()
        setpoint = (
            snap.heat_setpoint
            if snap.away and snap.heat_setpoint is not None
            else targets.effective_heat_setpoint
        )
        supply = snap.neighbour_supply
        backup = (split_heating or source is Source.NEIGHBOUR_SPLIT) and not (
            source is Source.NEIGHBOUR_SPLIT and not split_heating and supply and supply["short"]
        )
        water = self.hub.circuit(self.radiator_circuit)
        blocked = (
            "master thermostat off"
            if master_off
            else "window open"
            if window
            else "cooling"
            if demand is Demand.COOL
            else None
        )
        pump_off = "circulation pump off" if water.pump_on is False and blocked is None else None
        pump_action = conf.get(CONF_RAD_PUMP_OFF) or PUMP_OFF_HOLD
        if pump_off and pump_action == PUMP_OFF_CLOSE:
            blocked, pump_off = pump_off, None
        full = None
        if (
            self.radiator is not None
            and water.flow is not None
            and water.ret is not None
            and snap.temperature is not None
        ):
            full = self.radiator.full_output(water.flow, water.ret, snap.temperature)
        if backup:
            setpoint -= actuation.BACKUP_OFFSET
        result = vctl.plan(
            self.valve_state(),
            now=now.timestamp(),
            temperature=snap.temperature,
            setpoint=setpoint,
            blocked=blocked,
            # While the split heats it covers the loss; the valve only backs up.
            loss=None if backup else snap.heat_loss,
            full=full,
            kp=float(conf.get(CONF_RAD_KP) or vctl.DEFAULT_KP),
            ti_h=float(conf.get(CONF_RAD_TI) or vctl.DEFAULT_TI_H),
            learn=self.control_mode == CONTROL_ACTIVE,
            hold=pump_off if pump_action == PUMP_OFF_HOLD else None,
            open_fully=pump_off if pump_action == PUMP_OFF_OPEN else None,
        )
        reason = result.reason
        if backup and blocked is None and pump_off is None:
            off = actuation.BACKUP_OFFSET
            reason = f"backup {off:.0f} K below setpoint while the split heats: {reason}"
        # No position (pump off, hold): nothing is asked of the valve.
        desired: Desired = {} if result.position is None else {"state": result.position}
        plan: dict[str, tuple[Desired, str]] = {"radiator_position": (desired, reason)}
        if "radiator_manual" in self.controls:
            plan["radiator_manual"] = (
                {"state": STATE_ON},
                "manual mode, so the valve takes ClimateMesh's position",
            )
        return plan

    def _plan_offset(self, control: DeviceControl, now: datetime) -> dict[str, tuple[Desired, str]]:
        """Move a settled offset into the thermostat's own offset setting."""
        learning = self.hub.learning
        record = learning.offset_transfer.get(self.room_id)
        state = self.hub.hass.states.get(control.entity_id)
        if self.wireless_thermostat:
            # The valve regulates on the wall unit, not on its own reading:
            # its offset setting would change nothing (or the wrong reading).
            # The learned offset stays a setpoint correction; nothing is sent.
            if self.snapshot.thermostat_offset is not None:
                self.snapshot.thermostat_offset["setting"] = _setting(state)
                self.snapshot.thermostat_offset["wireless"] = True
                self.snapshot.thermostat_offset["transfer"] = (
                    "wireless room thermostat in the room: the valve regulates on it, "
                    "the offset is not moved into the valve"
                )
            return {}
        attrs = state.attributes if state is not None else {}
        base = record["value"] if record and record["value"] is not None else _setting(state)
        transfer = tof.plan_transfer(
            learning.thermostat.get(self.room_id),
            record,
            base,
            now.timestamp(),
            min_value=float(attrs.get("min", -10.0)),
            max_value=float(attrs.get("max", 10.0)),
            step=float(attrs.get("step", 0.1)),
        )
        reason = transfer.reason
        if self.control_mode == CONTROL_ACTIVE and record is not None:
            if transfer.checked:
                record["amount"] = None
                learning.stepped()
            if transfer.blocked:
                record.update(value=transfer.value, at=now.timestamp(), amount=None, blocked=True)
                learning.reset_thermostat(self.room_id)
                learning.stepped()
                _LOGGER.warning("%s: %s", self.name, reason)
            elif transfer.value is not None and base is not None:
                record.update(
                    value=transfer.value,
                    at=now.timestamp(),
                    amount=round(transfer.value - base, 3),
                    blocked=False,
                )
                # Learned against the old setting: start over from about zero.
                learning.reset_thermostat(self.room_id)
                learning.stepped()
                _LOGGER.info("%s: %s", self.name, reason)
        elif transfer.value is not None and not transfer.blocked:
            reason += " (only in active mode)"
        if self.snapshot.thermostat_offset is not None:
            self.snapshot.thermostat_offset["setting"] = _setting(state)
            self.snapshot.thermostat_offset["transfer"] = reason
            if record and record.get("at"):
                self.snapshot.thermostat_offset["setting_changed"] = dt_util.utc_from_timestamp(
                    record["at"]
                ).isoformat()
        if record is None or record["value"] is None:
            return {}
        return {"radiator_offset": ({"state": record["value"]}, reason)}

    def _update_trim(self, cmd: actuation.SplitCommand, state: State | None, now: datetime) -> None:
        """Learn the split's setpoint offset while it runs under our control."""
        snap = self.snapshot
        previous, self._trim_at = self._trim_at, now
        if (
            self.control_mode != CONTROL_ACTIVE
            or previous is None
            or snap.temperature is None
            or state is None
            or cmd.hvac_mode not in ("heat", "cool")
            or cmd.assist  # runs past its own setpoint on purpose
            or state.state != cmd.hvac_mode
        ):
            return
        setpoint = (
            snap.heat_setpoint or self.targets.effective_heat_setpoint
            if cmd.hvac_mode == "heat"
            else snap.cool_setpoint or self.targets.effective_cool_setpoint
        )
        minutes = min((now - previous).total_seconds() / 60.0, 5.0)
        self.split_trim = actuation.update_trim(
            self.split_trim, setpoint=setpoint, room=snap.temperature, minutes=minutes
        )

    def apply(self, now: datetime) -> None:
        snap = self.snapshot
        urgent = snap.window_open or snap.exterior_door_open or self.targets.mode == MasterMode.OFF
        for key, (desired, _reason) in self.plan.items():
            # On/off fans have no compressor to protect: a timer or button
            # switches them at once.
            fan = key.startswith(("fan:", "supply:")) or key == "radon_fan"
            # Awnings come in at once in wind; blinds move at most every few minutes.
            wind = key.startswith("awning:") and bool((snap.shading or {}).get("wind"))
            self.controls[key].apply(desired, now, urgent=urgent or fan or wind)

    def log_values(self) -> dict[str, Any]:
        """The room's measurements for a log entry."""
        s = self.snapshot
        return {
            "temperature": s.temperature,
            "heat_setpoint": s.heat_setpoint,
            "cool_setpoint": s.cool_setpoint,
            "humidity": s.humidity,
            "window_open": s.window_open or None,
            "valve": round(s.radiator_valve * 100.0) if s.radiator_valve is not None else None,
            "radiator_power": s.radiator_power,
            "split_power": s.heat_pump_thermal_power,
            "heater_power": s.heater_power,
            "heat_loss": s.heat_loss,
        }

    def finish_heat_supply(self) -> None:
        snap = self.snapshot
        parts = [
            p
            for p in (
                snap.heat_pump_thermal_power,
                snap.radiator_power,
                snap.heater_power,
                snap.fuel_heater_power,
                snap.floor_power,
                snap.pipe_power,
                snap.vent_unit_power,
            )
            if p is not None
        ]
        snap.heat_supply = sum(parts) if parts else None

    def _decide(self, snap: RoomSnapshot, outdoor: float | None) -> ModeDecision | None:
        mode = self.targets.mode
        if mode == MasterMode.OFF:
            return ModeDecision(Demand.IDLE, "master thermostat off")
        if snap.temperature is None:
            return None
        heat_sp = snap.heat_setpoint or self.targets.effective_heat_setpoint
        cool_sp = snap.cool_setpoint or self.targets.effective_cool_setpoint
        if mode == MasterMode.HEAT:
            cool_sp = 99.0
        elif mode == MasterMode.COOL:
            heat_sp = -99.0
        return decide(
            ModeInputs(
                room=snap.temperature,
                # Without an outdoor sensor assume the envelope cannot cool.
                outdoor=outdoor if outdoor is not None else snap.temperature,
                heat_setpoint=heat_sp,
                cool_setpoint=cool_sp,
            ),
            previous=self._previous_demand,
        )

    def _humidity_action(self, snap: RoomSnapshot) -> str | None:
        if snap.humidity is None:
            return None
        if not self.targets.humidity_on:
            return "off"
        target = self.targets.target_humidity
        if snap.max_humidity is not None:
            target = min(target, snap.max_humidity)
        if snap.humidity < target - HUMIDITY_BAND:
            return "humidify"
        if snap.humidity > target + HUMIDITY_BAND:
            return "dehumidify"
        return "idle"
