"""Config flow: one hub entry for the house, one subentry per room."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector

from .const import (
    CHP_KINDS,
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
    CONF_DH_CIRCUITS,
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
    CONF_DH_HOT_WATER_SETPOINT,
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
    CONF_FLOOR_KP,
    CONF_FLOOR_MAX_SURFACE,
    CONF_FLOOR_MIN_CYCLE,
    CONF_FLOOR_PERIOD,
    CONF_FLOOR_RETURN,
    CONF_FLOOR_SCREED,
    CONF_FLOOR_SURFACE,
    CONF_FLOOR_TI,
    CONF_FUEL_CLIMATE,
    CONF_FUEL_RATE,
    CONF_FUEL_RATED,
    CONF_GRID_POWER,
    CONF_HEATER,
    CONF_HEATER_CONTROL,
    CONF_HEATER_MIN_CYCLE,
    CONF_HEATER_MOBILE,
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
    CONF_MODULES,
    CONF_NAME,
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
    CONF_RAD_HEIGHT,
    CONF_RAD_KP,
    CONF_RAD_LENGTH,
    CONF_RAD_MANUAL,
    CONF_RAD_MANUAL_MODE,
    CONF_RAD_MORE,
    CONF_RAD_NOMINAL_POWER,
    CONF_RAD_OFFSET,
    CONF_RAD_POSITION,
    CONF_RAD_PUMP_OFF,
    CONF_RAD_TI,
    CONF_RAD_TYPE,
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
    CONNECTION_KINDS,
    CURVE_FORMATS,
    DEFAULT_BUF_MAX,
    DEFAULT_DISTRICT_HEAT_PRICE,
    DEFAULT_ELECTRICITY_PRICE,
    DEFAULT_FEED_IN_TARIFF,
    DEFAULT_HEATER_START,
    DEFAULT_PV_BONUS,
    DEFAULT_PV_EXPORT_THRESHOLD,
    DEFAULT_QUIET_END,
    DEFAULT_QUIET_START,
    DEFAULT_RAD_EXPONENT,
    DEFAULT_REMINDER_INTERVAL,
    DEFAULT_REMINDER_LEVEL,
    DEFAULT_REPORT,
    DEFAULT_SETBACK_PRESET,
    DOMAIN,
    FLOOR_COVERINGS,
    HP_KIND_SPLIT,
    HP_KINDS,
    MANUAL_HEAD,
    MANUAL_VALVE,
    MAX_MORE_RADIATORS,
    NAME,
    OUTSIDE,
    PUMP_OFF_CHOICES,
    PUMP_OFF_HOLD,
    RADIATOR_TYPES,
    REPORT_CHOICES,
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
    SECTION_MODULES,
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
    SETBACK_PRESETS,
    SUBENTRY_CONNECTION,
    SUBENTRY_ROOM,
    WIRELESS_AUTO,
    WIRELESS_CHOICES,
)
from .core import circuits as cm
from .core import floor_heating as fh
from .core import heater_pid, presence
from .core import split_assist as sa
from .core import vent_unit as vu
from .core.heating_curve import DEFAULT_SUMMER_LIMIT
from .core.modules import MODULES, effective
from .core.preheat import DEFAULT_MAX_LEAD as DEFAULT_PREHEAT_MAX
from .core.solar import CURTAINS
from .core.solar_coast import DEFAULT_LEAD as DEFAULT_COAST_LEAD
from .core.solar_coast import DEFAULT_PRESET as DEFAULT_COAST_PRESET
from .core.ventilation import PURPOSES as VENT_PURPOSES


def _sensor(device_class: str | list[str] | None = None, multiple: bool = False):
    config = selector.EntitySelectorConfig(domain="sensor", multiple=multiple)
    if device_class is not None:
        config["device_class"] = device_class
    return selector.EntitySelector(config)


def _entity(domain: str | list[str], multiple: bool = False, device_class=None):
    config = selector.EntitySelectorConfig(domain=domain, multiple=multiple)
    if device_class is not None:
        config["device_class"] = device_class
    return selector.EntitySelector(config)


def _price() -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=0,
            max=2,
            step="any",
            unit_of_measurement="€/kWh",
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def _number(
    minimum: float, maximum: float, step: float | str, unit: str | None = None
) -> selector.NumberSelector:
    config = selector.NumberSelectorConfig(
        min=minimum, max=maximum, step=step, mode=selector.NumberSelectorMode.BOX
    )
    if unit is not None:  # the selector wants a string or nothing
        config["unit_of_measurement"] = unit
    return selector.NumberSelector(config)


def _choice(options: list[str], key: str, multiple: bool = False) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options,
            multiple=multiple,
            translation_key=key,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


SERVICE_PATTERN = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")


def validate_hub(data: Mapping[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    service = data.get(SECTION_NOTIFICATIONS, {}).get(CONF_NOTIFY_SERVICE)
    if service and not SERVICE_PATTERN.match(service.strip()):
        errors[SECTION_NOTIFICATIONS] = "invalid_service"
    buf = data.get(SECTION_BUFFER) or {}
    if buf.get(CONF_BUF_PV_AUTO) and not (
        buf.get(CONF_BUF_PV_ENTITY)
        and buf.get(CONF_BUF_PV_NORMAL) is not None
        and buf.get(CONF_BUF_PV_BOOST) is not None
    ):
        errors[SECTION_BUFFER] = "pv_charge_incomplete"
    return errors


def _mm() -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=100,
            max=4000,
            step=10,
            unit_of_measurement="mm",
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def _opt(key: str, defaults: Mapping[str, Any]) -> vol.Optional:
    """Optional key that pre-fills the current value when there is one."""
    if key in defaults and defaults[key] not in (None, "", []):
        return vol.Optional(key, description={"suggested_value": defaults[key]})
    return vol.Optional(key)


# --- Hub ------------------------------------------------------------------------


def hub_schema(current: Mapping[str, Any]) -> vol.Schema:
    outdoor = current.get(SECTION_OUTDOOR, {})
    dh = current.get(SECTION_DISTRICT_HEATING, {})
    energy = current.get(SECTION_ENERGY, {})
    notify = current.get(SECTION_NOTIFICATIONS, {})
    modules = current.get(SECTION_MODULES, {})
    chp = current.get(SECTION_CENTRAL_HP, {})
    buf = current.get(SECTION_BUFFER, {})
    sol = current.get(SECTION_SOLAR_THERMAL, {})
    pres = current.get(SECTION_PRESENCE, {})
    return vol.Schema(
        {
            # Which systems the house has (core/modules.py): only what the
            # settings panel offers. Optional, so older options stay valid.
            vol.Optional(SECTION_MODULES, default={}): section(
                vol.Schema(
                    {_opt(CONF_MODULES, modules): _choice(list(MODULES), "module", multiple=True)}
                ),
                {"collapsed": False},
            ),
            vol.Required(SECTION_OUTDOOR): section(
                vol.Schema(
                    {
                        vol.Required(
                            CONF_OUTDOOR_TEMPERATURE,
                            default=outdoor.get(CONF_OUTDOOR_TEMPERATURE, vol.UNDEFINED),
                        ): _sensor("temperature"),
                        _opt(CONF_OUTDOOR_HUMIDITY, outdoor): _sensor("humidity"),
                        _opt(CONF_OUTDOOR_PM25, outdoor): _sensor("pm25"),
                        _opt(CONF_WEATHER, outdoor): _entity("weather"),
                        _opt(CONF_SOLAR_RADIATION, outdoor): _sensor("irradiance"),
                        _opt(CONF_WIND_SPEED, outdoor): _sensor("wind_speed"),
                    }
                ),
                {"collapsed": False},
            ),
            vol.Required(SECTION_DISTRICT_HEATING): section(
                vol.Schema(
                    {
                        _opt(CONF_DH_POWER, dh): _sensor("power"),
                        _opt(CONF_DH_PUMP, dh): _entity("binary_sensor"),
                        _opt(CONF_DH_FLOW_TEMP, dh): _sensor("temperature"),
                        _opt(CONF_DH_RETURN_TEMP, dh): _sensor("temperature"),
                        _opt(CONF_DH_CONTROLLER, dh): _entity("climate"),
                        _opt(CONF_DH_CURVE_ENTITY, dh): _entity("number"),
                        vol.Optional(
                            CONF_DH_CURVE_FORMAT,
                            default=dh.get(CONF_DH_CURVE_FORMAT, CURVE_FORMATS[0]),
                        ): _choice(CURVE_FORMATS, "curve_format"),
                        _opt(CONF_DH_CURVE_POINTS, dh): selector.EntitySelector(
                            selector.EntitySelectorConfig(
                                domain=["number", "input_number"], multiple=True
                            )
                        ),
                        _opt(CONF_DH_CURVE_DESIGN_FLOW, dh): _entity(["number", "input_number"]),
                        _opt(CONF_DH_CURVE_FOOT, dh): _entity(["number", "input_number"]),
                        _opt(CONF_DH_CURVE_DESIGN_OUTDOOR, dh): _number(-30, 5, 1, "°C"),
                        _opt(CONF_DH_CURVE_FOOT_OUTDOOR, dh): _number(5, 25, 1, "°C"),
                        vol.Optional(
                            CONF_DH_CURVE_AUTO, default=dh.get(CONF_DH_CURVE_AUTO, False)
                        ): selector.BooleanSelector(),
                        _opt(CONF_DH_COMFORT_ENTITY, dh): _entity(
                            ["number", "input_number", "climate"]
                        ),
                        vol.Optional(
                            CONF_DH_SHIFT_AUTO, default=dh.get(CONF_DH_SHIFT_AUTO, False)
                        ): selector.BooleanSelector(),
                        _opt(CONF_DH_SETBACK_ENTITY, dh): _entity(
                            ["number", "input_number", "climate"]
                        ),
                        vol.Optional(
                            CONF_DH_BASE_CONTROL, default=dh.get(CONF_DH_BASE_CONTROL, False)
                        ): selector.BooleanSelector(),
                        _opt(cm.NAME, dh): selector.TextSelector(),
                        # Further heating circuits: the same keys as above per circuit.
                        vol.Optional(
                            CONF_DH_CIRCUITS, default=dh.get(CONF_DH_CIRCUITS, [])
                        ): selector.ObjectSelector(),
                        _opt(CONF_DH_HOT_WATER_ACTIVE, dh): _entity(
                            ["binary_sensor", "switch", "input_boolean"]
                        ),
                        _opt(CONF_DH_HOT_WATER_TEMP, dh): _sensor("temperature"),
                        _opt(CONF_DH_PRIMARY_FLOW, dh): _sensor("temperature"),
                        _opt(CONF_DH_PRIMARY_RETURN, dh): _sensor("temperature"),
                        _opt(CONF_DH_MASTER_FLOW, dh): _sensor("temperature"),
                        _opt(CONF_DH_MASTER_RETURN, dh): _sensor("temperature"),
                        _opt(CONF_DH_HOT_WATER_SETPOINT, dh): _entity(
                            ["number", "input_number", "climate", "water_heater"]
                        ),
                        _opt(CONF_DH_HEATING_ENERGY, dh): _sensor("energy"),
                        _opt(CONF_DH_HOT_WATER_ENERGY, dh): _sensor("energy"),
                        _opt(CONF_DH_RETURN_LIMIT, dh): _entity(["binary_sensor", "input_boolean"]),
                        vol.Optional(
                            CONF_DH_SUMMER_LIMIT,
                            default=dh.get(CONF_DH_SUMMER_LIMIT, DEFAULT_SUMMER_LIMIT),
                        ): _number(10, 22, 0.5, "°C"),
                        vol.Optional(
                            CONF_DH_SUMMER_AUTO, default=dh.get(CONF_DH_SUMMER_AUTO, False)
                        ): selector.BooleanSelector(),
                        vol.Optional(
                            CONF_DH_COAST_AUTO, default=dh.get(CONF_DH_COAST_AUTO, False)
                        ): selector.BooleanSelector(),
                        vol.Optional(
                            CONF_DH_COAST_LEAD,
                            default=dh.get(CONF_DH_COAST_LEAD, DEFAULT_COAST_LEAD),
                        ): _number(1, 8, 0.5, "h"),
                        vol.Optional(
                            CONF_DH_COAST_PRESET,
                            default=dh.get(CONF_DH_COAST_PRESET, DEFAULT_COAST_PRESET),
                        ): selector.TextSelector(),
                        vol.Optional(
                            CONF_DH_ASSIST_AUTO, default=dh.get(CONF_DH_ASSIST_AUTO, False)
                        ): selector.BooleanSelector(),
                        vol.Optional(
                            CONF_DH_ASSIST_LIMIT,
                            default=dh.get(CONF_DH_ASSIST_LIMIT, sa.DEFAULT_LIMIT),
                        ): _number(1, 15, 0.5, "K"),
                        vol.Optional(
                            CONF_DH_ASSIST_LOWER,
                            default=dh.get(CONF_DH_ASSIST_LOWER, sa.DEFAULT_LOWER_HOLD),
                        ): _number(10, 240, 5, "min"),
                        vol.Optional(
                            CONF_DH_ASSIST_RAISE,
                            default=dh.get(CONF_DH_ASSIST_RAISE, sa.DEFAULT_RAISE_HOLD),
                        ): _number(5, 120, 5, "min"),
                        vol.Optional(
                            CONF_DH_ASSIST_COLD,
                            default=dh.get(CONF_DH_ASSIST_COLD, sa.DEFAULT_COLD),
                        ): _number(0.2, 2, 0.1, "K"),
                    }
                ),
                {"collapsed": False},
            ),
            # Central generators (phase 13); optional, older options stay valid.
            vol.Optional(SECTION_CENTRAL_HP, default={}): section(
                vol.Schema(
                    {
                        vol.Optional(
                            CONF_CHP_KIND, default=chp.get(CONF_CHP_KIND, CHP_KINDS[0])
                        ): _choice(CHP_KINDS, "central_heat_pump_kind"),
                        _opt(CONF_CHP_ELECTRIC, chp): _sensor("power"),
                        _opt(CONF_CHP_THERMAL, chp): _sensor("power"),
                        _opt(CONF_CHP_FLOW, chp): _sensor("temperature"),
                        _opt(CONF_CHP_BRINE, chp): _sensor("temperature"),
                        _opt(CONF_CHP_LOCK, chp): _entity(["binary_sensor", "switch"]),
                        _opt(CONF_CHP_HOT_WATER, chp): _entity(
                            ["binary_sensor", "switch", "input_boolean"]
                        ),
                    }
                ),
                {"collapsed": True},
            ),
            vol.Optional(SECTION_BUFFER, default={}): section(
                vol.Schema(
                    {
                        _opt(CONF_BUF_VOLUME, buf): _number(50, 10000, 10, "L"),
                        _opt(CONF_BUF_LAYERS, buf): _sensor("temperature", multiple=True),
                        vol.Optional(
                            CONF_BUF_MAX, default=buf.get(CONF_BUF_MAX, DEFAULT_BUF_MAX)
                        ): _number(35, 95, 1, "°C"),
                        _opt(CONF_BUF_PV_ENTITY, buf): _entity(["number", "input_number"]),
                        _opt(CONF_BUF_PV_NORMAL, buf): _number(20, 80, 0.5, "°C"),
                        _opt(CONF_BUF_PV_BOOST, buf): _number(20, 95, 0.5, "°C"),
                        vol.Optional(
                            CONF_BUF_PV_AUTO, default=buf.get(CONF_BUF_PV_AUTO, False)
                        ): selector.BooleanSelector(),
                    }
                ),
                {"collapsed": True},
            ),
            vol.Optional(SECTION_SOLAR_THERMAL, default={}): section(
                vol.Schema(
                    {
                        _opt(CONF_ST_COLLECTOR, sol): _sensor("temperature"),
                        _opt(CONF_ST_TANK, sol): _sensor("temperature"),
                        _opt(CONF_ST_PUMP, sol): _entity(["binary_sensor", "switch"]),
                        _opt(CONF_ST_AREA, sol): _number(1, 100, 0.1, "m²"),
                        _opt(CONF_ST_FLOW, sol): _sensor(),
                        _opt(CONF_ST_RETURN, sol): _sensor("temperature"),
                    }
                ),
                {"collapsed": True},
            ),
            vol.Required(SECTION_ENERGY): section(
                vol.Schema(
                    {
                        _opt(CONF_GRID_POWER, energy): _sensor("power"),
                        _opt(CONF_PV_POWER, energy): _sensor("power"),
                        vol.Required(
                            CONF_ELECTRICITY_PRICE,
                            default=energy.get(CONF_ELECTRICITY_PRICE, DEFAULT_ELECTRICITY_PRICE),
                        ): _price(),
                        vol.Required(
                            CONF_FEED_IN_TARIFF,
                            default=energy.get(CONF_FEED_IN_TARIFF, DEFAULT_FEED_IN_TARIFF),
                        ): _price(),
                        vol.Required(
                            CONF_DISTRICT_HEAT_PRICE,
                            default=energy.get(
                                CONF_DISTRICT_HEAT_PRICE, DEFAULT_DISTRICT_HEAT_PRICE
                            ),
                        ): _price(),
                        _opt(CONF_ELECTRICITY_PRICE_ENTITY, energy): _entity(
                            ["sensor", "input_number", "number"]
                        ),
                        _opt(CONF_FEED_IN_TARIFF_ENTITY, energy): _entity(
                            ["sensor", "input_number", "number"]
                        ),
                        _opt(CONF_DISTRICT_HEAT_PRICE_ENTITY, energy): _entity(
                            ["sensor", "input_number", "number"]
                        ),
                        _opt(CONF_LOW_TARIFF_PRICE, energy): _price(),
                        _opt(CONF_LOW_TARIFF_START, energy): selector.TimeSelector(),
                        _opt(CONF_LOW_TARIFF_END, energy): selector.TimeSelector(),
                        _opt(CONF_LOW_TARIFF_MONTHS, energy): _choice(
                            [str(m) for m in range(1, 13)], "month", multiple=True
                        ),
                        vol.Optional(
                            CONF_PV_BONUS, default=energy.get(CONF_PV_BONUS, DEFAULT_PV_BONUS)
                        ): _number(0, 3, 0.5, "K"),
                        vol.Optional(
                            CONF_PV_EXPORT_THRESHOLD,
                            default=energy.get(
                                CONF_PV_EXPORT_THRESHOLD, DEFAULT_PV_EXPORT_THRESHOLD
                            ),
                        ): _number(0, 10000, 50, "W"),
                    }
                ),
                {"collapsed": False},
            ),
            # Away when everyone's phone is gone; optional, older options stay valid.
            vol.Optional(SECTION_PRESENCE, default={}): section(
                vol.Schema(
                    {
                        _opt(CONF_PRESENCE_PERSONS, pres): _entity(
                            ["person", "device_tracker"], multiple=True
                        ),
                        _opt(CONF_PRESENCE_AWAY, pres): _entity(
                            ["input_boolean", "binary_sensor", "schedule"]
                        ),
                        vol.Optional(
                            CONF_PRESENCE_LEAVE,
                            default=pres.get(CONF_PRESENCE_LEAVE, presence.DEFAULT_LEAVE_AFTER),
                        ): _number(0, 240, 5, "min"),
                        vol.Optional(
                            CONF_PRESENCE_RETURN_KM,
                            default=pres.get(CONF_PRESENCE_RETURN_KM, presence.DEFAULT_RETURN_KM),
                        ): _number(0, 100, 1, "km"),
                    }
                ),
                {"collapsed": True},
            ),
            vol.Required(SECTION_NOTIFICATIONS): section(
                vol.Schema(
                    {
                        _opt(CONF_NOTIFY_SERVICE, notify): selector.TextSelector(),
                        _opt(CONF_NOTIFY_DATA, notify): selector.ObjectSelector(),
                        vol.Optional(
                            CONF_REMINDER_LEVEL,
                            default=notify.get(CONF_REMINDER_LEVEL, DEFAULT_REMINDER_LEVEL),
                        ): _choice(["poor", "critical"], "reminder_level"),
                        vol.Optional(
                            CONF_REMINDER_INTERVAL,
                            default=notify.get(CONF_REMINDER_INTERVAL, DEFAULT_REMINDER_INTERVAL),
                        ): _number(10, 1440, 5, "min"),
                        vol.Optional(
                            CONF_REPORT, default=notify.get(CONF_REPORT, DEFAULT_REPORT)
                        ): _choice(list(REPORT_CHOICES), "report"),
                    }
                ),
                {"collapsed": True},
            ),
        }
    )


class ClimateMeshConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create the single ClimateMesh hub."""

    VERSION = 1
    # 2: underfloor and ceiling heating as two room sections (__init__.py).
    MINOR_VERSION = 2

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = validate_hub(user_input)
            if not errors:
                return self.async_create_entry(title=NAME, data={}, options=user_input)
        return self.async_show_form(
            step_id="user", data_schema=hub_schema(user_input or {}), errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> HubOptionsFlow:
        return HubOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_ROOM: RoomSubentryFlow, SUBENTRY_CONNECTION: ConnectionSubentryFlow}


class HubOptionsFlow(OptionsFlow):
    """Edit house-wide settings."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = validate_hub(user_input)
            if not errors:
                return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=hub_schema(user_input or _with_modules(self.config_entry)),
            errors=errors,
        )


def _with_modules(entry: ConfigEntry) -> dict[str, Any]:
    """Options with the module choice filled in (derived if never saved)."""
    rooms = [
        dict(sub.data) for sub in entry.subentries.values() if sub.subentry_type == SUBENTRY_ROOM
    ]
    return {
        **entry.options,
        SECTION_MODULES: {CONF_MODULES: effective(entry.options, rooms)},
    }


# --- Rooms ----------------------------------------------------------------------


def _surface_schema(floor: Mapping[str, Any], kind: str) -> vol.Schema:
    """Fields of one surface heating system (underfloor or ceiling)."""
    covering: dict[Any, Any] = (
        {
            _opt(CONF_FLOOR_COVERING, floor): _choice(FLOOR_COVERINGS, "floor_covering"),
            _opt(CONF_FLOOR_SCREED, floor): _number(20, 150, 5, "mm"),
        }
        if kind == fh.FLOOR
        else {}
    )
    return vol.Schema(
        {
            _opt(CONF_FLOOR_SURFACE, floor): _number(1, 500, 0.5, "m²"),
            **covering,
            _opt(CONF_FLOOR_ACTUATOR, floor): _entity(["switch", "input_boolean"]),
            _opt(CONF_FLOOR_DUTY, floor): _entity(["number", "input_number"]),
            _opt(CONF_FLOOR_DUTY_STATE, floor): _entity(
                ["sensor", "binary_sensor", "switch", "input_number"]
            ),
            _opt(CONF_FLOOR_FLOW, floor): _sensor("temperature"),
            _opt(CONF_FLOOR_RETURN, floor): _sensor("temperature"),
            _opt(cm.FIELD, floor): selector.TextSelector(),
            vol.Optional(
                CONF_FLOOR_COOLING, default=floor.get(CONF_FLOOR_COOLING, False)
            ): selector.BooleanSelector(),
            _opt(CONF_FLOOR_MAX_SURFACE, floor): _number(24, 35, 0.5, "°C"),
            _opt(CONF_FLOOR_PERIOD, floor): _number(10, 120, 5, "min"),
            _opt(CONF_FLOOR_MIN_CYCLE, floor): _number(1, 30, 1, "min"),
            _opt(CONF_FLOOR_KP, floor): _number(0.05, 1.0, 0.05),
            _opt(CONF_FLOOR_TI, floor): _number(1, 24, 0.5, "h"),
        }
    )


def room_schema(current: Mapping[str, Any], *, include_name: bool) -> vol.Schema:
    current = fh.split_sections(current) or current
    sensors = current.get(SECTION_SENSORS, {})
    openings = current.get(SECTION_OPENINGS, {})
    hp = current.get(SECTION_HEAT_PUMP, {})
    rad = current.get(SECTION_RADIATOR, {})
    air = current.get(SECTION_AIR, {})
    heater = current.get(SECTION_HEATER, {})
    fuel = current.get(SECTION_FUEL_HEATER, {})
    vunit = current.get(SECTION_VENT_UNIT, {})
    floor = current.get(SECTION_FLOOR, {})
    sched = current.get(SECTION_SCHEDULE, {})

    fields: dict[Any, Any] = {}
    if include_name:
        fields[vol.Required(CONF_NAME)] = selector.TextSelector()
    fields[_opt(CONF_AREA, current)] = selector.AreaSelector()

    fields[vol.Required(SECTION_SENSORS)] = section(
        vol.Schema(
            {
                vol.Required(
                    CONF_TEMPERATURE,
                    default=sensors.get(CONF_TEMPERATURE, vol.UNDEFINED),
                ): _sensor("temperature"),
                _opt(CONF_TEMPERATURE_FALLBACKS, sensors): _sensor("temperature", multiple=True),
                _opt(CONF_HUMIDITY, sensors): _sensor("humidity"),
                _opt(CONF_HUMIDITY_FALLBACKS, sensors): _sensor("humidity", multiple=True),
                _opt(CONF_CO2, sensors): _sensor("carbon_dioxide"),
                _opt(CONF_PRESENCE, sensors): _entity("binary_sensor"),
                _opt(CONF_PM25, sensors): _sensor("pm25"),
                _opt(CONF_VOC, sensors): _sensor(),
                _opt(CONF_RADON, sensors): _sensor(),
                _opt(CONF_ILLUMINANCE, sensors): _sensor("illuminance"),
            }
        ),
        {"collapsed": False},
    )
    fields[vol.Required(SECTION_OPENINGS)] = section(
        vol.Schema(
            {
                _opt(CONF_WINDOWS, openings): _entity("binary_sensor", multiple=True),
                _opt(CONF_EXTERIOR_DOORS, openings): _entity("binary_sensor", multiple=True),
                _opt(CONF_DOORS, openings): _entity("binary_sensor", multiple=True),
            }
        ),
        {"collapsed": True},
    )
    fields[vol.Required(SECTION_HEAT_PUMP)] = section(
        vol.Schema(
            {
                _opt(CONF_HP_CLIMATE, hp): _entity("climate"),
                vol.Optional(
                    CONF_HP_KIND, default=hp.get(CONF_HP_KIND, HP_KIND_SPLIT)
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=HP_KINDS,
                        translation_key="heat_pump_kind",
                        mode=selector.SelectSelectorMode.LIST,
                    )
                ),
                _opt(CONF_HP_POWER, hp): _sensor("power"),
                _opt(CONF_HP_CAPACITY, hp): _number(500, 20000, 50, "W"),
                _opt(CONF_HP_SCOP, hp): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=2, max=7, step=0.1, mode=selector.NumberSelectorMode.BOX
                    )
                ),
                _opt(CONF_HP_MIN_OUTDOOR, hp): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=-30,
                        max=20,
                        step=0.5,
                        unit_of_measurement="°C",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
            }
        ),
        {"collapsed": True},
    )
    fields[vol.Required(SECTION_RADIATOR)] = section(
        vol.Schema(
            {
                _opt(CONF_RAD_CLIMATE, rad): _entity("climate"),
                _opt(CONF_RAD_VALVE, rad): _sensor(),
                _opt(CONF_RAD_OFFSET, rad): _entity("number"),
                _opt(CONF_RAD_POSITION, rad): _entity(["number", "input_number"]),
                _opt(CONF_RAD_MANUAL_MODE, rad): _entity(["switch", "input_boolean"]),
                _opt(CONF_RAD_KP, rad): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0.05, max=3, step=0.05, mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Optional(
                    CONF_RAD_PUMP_OFF, default=rad.get(CONF_RAD_PUMP_OFF, PUMP_OFF_HOLD)
                ): _choice(PUMP_OFF_CHOICES, CONF_RAD_PUMP_OFF),
                _opt(CONF_RAD_TI, rad): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0.1,
                        max=10,
                        step=0.1,
                        unit_of_measurement="h",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                _opt(cm.FIELD, rad): selector.TextSelector(),
                vol.Optional(
                    CONF_RAD_WIRELESS, default=rad.get(CONF_RAD_WIRELESS, WIRELESS_AUTO)
                ): _choice(WIRELESS_CHOICES, CONF_RAD_WIRELESS),
                _opt(CONF_RAD_NOMINAL_POWER, rad): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0,
                        max=10000,
                        step=10,
                        unit_of_measurement="W",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Optional(
                    CONF_RAD_EXPONENT,
                    default=rad.get(CONF_RAD_EXPONENT, DEFAULT_RAD_EXPONENT),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1.0, max=1.6, step=0.01, mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Optional(
                    CONF_RAD_MANUAL, default=rad.get(CONF_RAD_MANUAL, MANUAL_VALVE)
                ): _choice([MANUAL_VALVE, MANUAL_HEAD], CONF_RAD_MANUAL),
                _opt(CONF_RAD_TYPE, rad): _choice(RADIATOR_TYPES, "radiator_type"),
                _opt(CONF_RAD_HEIGHT, rad): _mm(),
                _opt(CONF_RAD_LENGTH, rad): _mm(),
            },
            # Further radiators (CONF_RAD_MORE) are kept, not shown in the form.
            extra=vol.ALLOW_EXTRA,
        ),
        {"collapsed": True},
    )
    # Optional: rooms created before it existed have no such section.
    fields[vol.Optional(SECTION_HEATER, default={})] = section(
        vol.Schema(
            {
                _opt(CONF_HEATER, heater): _entity(["climate", "switch", "input_boolean"]),
                _opt(CONF_HEATER_PLUG, heater): _entity("switch"),
                _opt(CONF_HEATER_POWER, heater): _sensor("power"),
                _opt(CONF_HEATER_RATED, heater): _number(100, 10000, 50, "W"),
                vol.Optional(
                    CONF_HEATER_MOBILE, default=heater.get(CONF_HEATER_MOBILE, False)
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_HEATER_START,
                    default=heater.get(CONF_HEATER_START, DEFAULT_HEATER_START),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0.5,
                        max=10,
                        step=0.5,
                        unit_of_measurement="K",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Optional(
                    CONF_HEATER_CONTROL,
                    default=heater.get(CONF_HEATER_CONTROL, heater_pid.HYSTERESIS),
                ): _choice(list(heater_pid.MODES), "heater_control"),
                vol.Optional(
                    CONF_HEATER_PERIOD,
                    default=heater.get(CONF_HEATER_PERIOD, heater_pid.DEFAULT_PERIOD),
                ): _number(5, 60, 1, "min"),
                vol.Optional(
                    CONF_HEATER_MIN_CYCLE,
                    default=heater.get(CONF_HEATER_MIN_CYCLE, heater_pid.DEFAULT_MIN_CYCLE),
                ): _number(1, 30, 1, "min"),
            }
        ),
        {"collapsed": True},
    )
    # Optional: rooms created before it existed have no such section.
    fields[vol.Optional(SECTION_FUEL_HEATER, default={})] = section(
        vol.Schema(
            {
                _opt(CONF_FUEL_CLIMATE, fuel): _entity(["climate", "switch", "binary_sensor"]),
                _opt(CONF_FUEL_RATE, fuel): _sensor(),
                _opt(CONF_FUEL_RATED, fuel): _number(100, 20000, 50, "W"),
            }
        ),
        {"collapsed": True},
    )
    fields[vol.Optional(SECTION_VENT_UNIT, default={})] = section(
        vol.Schema(
            {
                _opt(CONF_VU_CLIMATE, vunit): _entity("climate"),
                _opt(CONF_VU_SUPPLY_TEMP, vunit): _sensor("temperature"),
                _opt(CONF_VU_AIRFLOW, vunit): _sensor(),
                _opt(CONF_VU_HEAT_POWER, vunit): _sensor("power"),
                _opt(CONF_VU_RUNNING, vunit): _entity(["binary_sensor", "switch", "fan"]),
                vol.Optional(CONF_VU_IDLE, default=vunit.get(CONF_VU_IDLE, vu.IDLE_OFF)): _choice(
                    list(vu.IDLE_CHOICES), "vent_unit_idle"
                ),
            }
        ),
        {"collapsed": True},
    )
    fields[vol.Optional(SECTION_FLOOR, default={})] = section(
        _surface_schema(floor, fh.FLOOR), {"collapsed": True}
    )
    fields[vol.Optional(SECTION_CEILING, default={})] = section(
        _surface_schema(current.get(SECTION_CEILING, {}), fh.CEILING), {"collapsed": True}
    )
    fields[vol.Required(SECTION_AIR)] = section(
        vol.Schema(
            {
                _opt(CONF_HUMIDIFIER, air): _entity("humidifier"),
                _opt(CONF_HUMIDIFIER_WATER_LOW, air): _entity("binary_sensor"),
                _opt(CONF_PURIFIER, air): _entity("fan"),
                _opt(CONF_VENTILATION, air): _entity(["fan", "switch"], multiple=True),
                _opt(CONF_VENT_SUPPLY, air): _entity(["fan", "switch"], multiple=True),
                _opt(CONF_VENT_PURPOSE, air): _choice(
                    list(VENT_PURPOSES), "ventilation_purpose", multiple=True
                ),
                _opt(CONF_VENT_HUMIDITY, air): _number(40, 90, 1, "%"),
                _opt(CONF_VENT_AFTER_RUN, air): _number(0, 120, 1, "min"),
                _opt(CONF_VENT_ABS_START, air): _number(0.5, 10, 0.1, "g/m³"),
                _opt(CONF_VENT_INTERVAL, air): _number(0.5, 24, 0.5, "h"),
                _opt(CONF_VENT_INTERVAL_RUN, air): _number(1, 120, 1, "min"),
                _opt(CONF_RADON_FAN, air): _entity(["fan", "switch"]),
            }
        ),
        {"collapsed": True},
    )
    shading = current.get(SECTION_SHADING, {})
    fields[vol.Optional(SECTION_SHADING, default={})] = section(
        vol.Schema(
            {
                _opt(CONF_COVERS, shading): _entity("cover", multiple=True),
                _opt(CONF_AWNINGS, shading): _entity("cover", multiple=True),
                _opt(CONF_SHADE_POSITION, shading): _number(0, 100, 5, "%"),
                _opt(CONF_CURTAIN, shading): _choice(["none", *CURTAINS], "curtain"),
                _opt(CONF_CURTAIN_DRAWN, shading): _entity(
                    ["binary_sensor", "input_boolean", "switch", "cover"]
                ),
            }
        ),
        {"collapsed": True},
    )
    fields[vol.Required(SECTION_SCHEDULE)] = section(
        vol.Schema(
            {
                vol.Optional(
                    CONF_QUIET_START,
                    default=sched.get(CONF_QUIET_START, DEFAULT_QUIET_START),
                ): selector.TimeSelector(),
                vol.Optional(
                    CONF_QUIET_END,
                    default=sched.get(CONF_QUIET_END, DEFAULT_QUIET_END),
                ): selector.TimeSelector(),
                _opt(CONF_SCHEDULE_ENTITY, sched): _entity(
                    ["schedule", "input_boolean", "binary_sensor"]
                ),
                vol.Optional(
                    CONF_SETBACK_PRESET,
                    default=sched.get(CONF_SETBACK_PRESET, DEFAULT_SETBACK_PRESET),
                ): _choice(list(SETBACK_PRESETS), "setback_preset"),
                vol.Optional(
                    CONF_PREHEAT, default=sched.get(CONF_PREHEAT, True)
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_PREHEAT_MAX,
                    default=sched.get(CONF_PREHEAT_MAX, DEFAULT_PREHEAT_MAX),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0.5,
                        max=6,
                        step=0.5,
                        unit_of_measurement="h",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
            }
        ),
        {"collapsed": True},
    )
    return vol.Schema(fields)


class RoomSubentryFlow(ConfigSubentryFlow):
    """Add or reconfigure a room."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = validate_room(user_input)
            if not errors:
                name = user_input.pop(CONF_NAME).strip()
                return self.async_create_entry(title=name, data=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                room_schema({}, include_name=True), user_input or {}
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        subentry = self._get_reconfigure_subentry()
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = keep_more_radiators(user_input, subentry.data)
            errors = validate_room(user_input)
            if not errors:
                return self.async_update_and_abort(self._get_entry(), subentry, data=user_input)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=room_schema(subentry.data, include_name=False),
            errors=errors,
            description_placeholders={"room": subentry.title},
        )


# --- Connections ------------------------------------------------------------------


def connection_schema(
    rooms: Mapping[str, str], current: Mapping[str, Any], outside_label: str
) -> vol.Schema:
    """``rooms``: subentry id -> room name."""
    room_options = [selector.SelectOptionDict(value=k, label=v) for k, v in rooms.items()]
    return vol.Schema(
        {
            vol.Required(
                CONF_ROOM_A, default=current.get(CONF_ROOM_A, vol.UNDEFINED)
            ): selector.SelectSelector(selector.SelectSelectorConfig(options=room_options)),
            vol.Required(
                CONF_ROOM_B, default=current.get(CONF_ROOM_B, vol.UNDEFINED)
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        *room_options,
                        selector.SelectOptionDict(value=OUTSIDE, label=outside_label),
                    ]
                )
            ),
            vol.Required(CONF_KIND, default=current.get(CONF_KIND, "door")): _choice(
                list(CONNECTION_KINDS), "connection_kind"
            ),
            _opt(CONF_CONTACT, current): _entity("binary_sensor"),
            _opt(CONF_TRANSFER, current): _number(5, 100, 5, "%"),
        }
    )


def connection_title(rooms: Mapping[str, str], data: Mapping[str, Any], outside_label: str) -> str:
    b = data[CONF_ROOM_B]
    return f"{rooms.get(data[CONF_ROOM_A], '?')} ↔ " + (
        outside_label if b == OUTSIDE else rooms.get(b, "?")
    )


def validate_connection(data: Mapping[str, Any]) -> dict[str, str]:
    if data[CONF_ROOM_A] == data[CONF_ROOM_B]:
        return {"base": "same_room"}
    if data[CONF_KIND] == "stairs" and data[CONF_ROOM_B] == OUTSIDE:
        return {"base": "stairs_outside"}
    return {}


def validate_room(data: Mapping[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    rad = data.get(SECTION_RADIATOR, {})
    if rad.get(CONF_RAD_VALVE) and not rad.get(CONF_RAD_NOMINAL_POWER):
        errors[SECTION_RADIATOR] = "nominal_power_required"
    more = rad.get(CONF_RAD_MORE)
    if more is not None and not _valid_more(more):
        errors[SECTION_RADIATOR] = "invalid_radiators"
    elif more and not rad.get(CONF_RAD_NOMINAL_POWER):
        errors[SECTION_RADIATOR] = "nominal_power_required"
    for sec in (SECTION_FLOOR, SECTION_CEILING):
        floor = data.get(sec) or {}
        if (floor.get(CONF_FLOOR_ACTUATOR) or floor.get(CONF_FLOOR_DUTY)) and not floor.get(
            CONF_FLOOR_SURFACE
        ):
            errors[sec] = "floor_surface_required"
        if floor.get(CONF_FLOOR_ACTUATOR) and floor.get(CONF_FLOOR_DUTY):
            errors[sec] = "floor_one_actuator"
    return errors


MORE_KEYS = {
    CONF_RAD_NOMINAL_POWER,
    CONF_RAD_EXPONENT,
    CONF_RAD_TYPE,
    CONF_RAD_HEIGHT,
    CONF_RAD_LENGTH,
}


def _valid_more(more: Any) -> bool:
    """Further radiators: a short list of sizes, each with its rated output."""
    if not isinstance(more, list) or len(more) > MAX_MORE_RADIATORS:
        return False
    for item in more:
        if not isinstance(item, Mapping) or set(item) - MORE_KEYS:
            return False
        power = item.get(CONF_RAD_NOMINAL_POWER)
        if not isinstance(power, int | float) or not 0 < power <= 10000:
            return False
        exponent = item.get(CONF_RAD_EXPONENT, DEFAULT_RAD_EXPONENT)
        if not isinstance(exponent, int | float) or not 1.0 <= exponent <= 1.6:
            return False
        if item.get(CONF_RAD_TYPE) not in (None, *RADIATOR_TYPES):
            return False
        for key in (CONF_RAD_HEIGHT, CONF_RAD_LENGTH):
            size = item.get(key)
            if size is not None and (not isinstance(size, int | float) or not 0 < size <= 10000):
                return False
    return True


def keep_more_radiators(new: Mapping[str, Any], current: Mapping[str, Any]) -> dict[str, Any]:
    """``new`` room data with the further radiators of ``current`` kept.

    The forms do not show them, so a form answer without the key keeps them.
    """
    data = dict(new)
    more = (current.get(SECTION_RADIATOR) or {}).get(CONF_RAD_MORE)
    rad = dict(data.get(SECTION_RADIATOR) or {})
    if more and CONF_RAD_MORE not in rad:
        rad[CONF_RAD_MORE] = more
        data[SECTION_RADIATOR] = rad
    return data


class ConnectionSubentryFlow(ConfigSubentryFlow):
    """A door, passage or stairwell between two rooms (or to the outside)."""

    def _rooms(self) -> dict[str, str]:
        return {
            sid: sub.title
            for sid, sub in self._get_entry().subentries.items()
            if sub.subentry_type == SUBENTRY_ROOM
        }

    def _outside_label(self) -> str:
        return "Draußen" if self.hass.config.language.startswith("de") else "Outside"

    def _title(self, data: Mapping[str, Any]) -> str:
        return connection_title(self._rooms(), data, self._outside_label())

    _validate = staticmethod(validate_connection)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        rooms = self._rooms()
        if len(rooms) < 1:
            return self.async_abort(reason="no_rooms")
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._validate(user_input)
            if not errors:
                return self.async_create_entry(title=self._title(user_input), data=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=connection_schema(rooms, user_input or {}, self._outside_label()),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        subentry = self._get_reconfigure_subentry()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._validate(user_input)
            if not errors:
                return self.async_update_and_abort(
                    self._get_entry(),
                    subentry,
                    title=self._title(user_input),
                    data=user_input,
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=connection_schema(
                self._rooms(), user_input or subentry.data, self._outside_label()
            ),
            errors=errors,
        )
