"""Constants for ClimateMesh."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "climate_mesh"
NAME: Final = "ClimateMesh"

SUBENTRY_ROOM: Final = "room"
SUBENTRY_CONNECTION: Final = "connection"

# --- Connection subentry (an edge of the room network) -----------------------
CONF_ROOM_A: Final = "room_a"
CONF_ROOM_B: Final = "room_b"
CONF_KIND: Final = "kind"
CONF_CONTACT: Final = "contact"
CONNECTION_KINDS: Final = ("door", "passage", "stairs")
CONF_TRANSFER: Final = "transfer"  # % of warm/cold air passing a connection
OUTSIDE: Final = "outside"

# --- Hub options (house-wide) -------------------------------------------------
CONF_OUTDOOR_TEMPERATURE: Final = "outdoor_temperature"
CONF_OUTDOOR_HUMIDITY: Final = "outdoor_humidity"
CONF_OUTDOOR_PM25: Final = "outdoor_pm25"
CONF_WEATHER: Final = "weather"
CONF_SOLAR_RADIATION: Final = "solar_radiation"  # W/m², e.g. a weather station
CONF_WIND_SPEED: Final = "wind_speed"  # awnings come in above 30 km/h

CONF_DH_POWER: Final = "district_heating_power"  # kW or W, meter of the substation
CONF_DH_PUMP: Final = "heating_circuit_pump"
CONF_DH_FLOW_TEMP: Final = "heating_circuit_flow_temperature"
CONF_DH_RETURN_TEMP: Final = "heating_circuit_return_temperature"
# Heating controller (ECL310 climate entity: heat_curve, flow_target, preset)
CONF_DH_CONTROLLER: Final = "heating_controller"
CONF_DH_CURVE_ENTITY: Final = "heating_curve_entity"  # number entity of the slope
CONF_DH_CURVE_AUTO: Final = "heating_curve_auto"
# Parallel shift of the curve through the controller's comfort setpoint
# (a number entity, ECL310 "Komfort-Temperatur"), from the valve openings.
CONF_DH_COMFORT_ENTITY: Final = "comfort_entity"
CONF_DH_SHIFT_AUTO: Final = "curve_shift_auto"
CONF_DH_SUMMER_LIMIT: Final = "summer_limit"
CONF_DH_SUMMER_AUTO: Final = "summer_auto"
CONF_DH_COAST_AUTO: Final = "sun_ahead_auto"  # set back ahead of a sunny spell
CONF_DH_COAST_LEAD: Final = "sun_ahead_lead"  # h, the floor's inertia
CONF_DH_COAST_PRESET: Final = "sun_ahead_preset"
CONF_DH_SETBACK_ENTITY: Final = "setback_entity"  # number entity of the setback setpoint
CONF_DH_BASE_CONTROL: Final = "base_control"  # ClimateMesh owns the controller's setpoints
CONF_DH_ASSIST_AUTO: Final = "split_assist_auto"  # lower the curve while splits help
CONF_DH_ASSIST_LIMIT: Final = "split_assist_limit"  # K of flow at most
CONF_DH_ASSIST_LOWER: Final = "split_assist_lower_hold"  # min help before a step down
CONF_DH_ASSIST_RAISE: Final = "split_assist_raise_hold"  # min without help before a step up
CONF_DH_ASSIST_COLD: Final = "split_assist_cold"  # K below setpoint: back up at once
# How the controller takes its curve: one slope (decimal) or the flow
# temperatures at six outdoor points (Danfoss ECL Y1-Y6).
CONF_DH_CURVE_FORMAT: Final = "heating_curve_format"
CONF_DH_CURVE_POINTS: Final = "heating_curve_points"  # six number entities, Y1..Y6
CURVE_FORMATS: Final = ["decimal", "points", "design"]
# Design format (e.g. Hoval): the flow at the design outdoor temperature and
# the foot point, the flow at the foot point's outdoor temperature.
CONF_DH_CURVE_DESIGN_FLOW: Final = "heating_curve_design_flow"
CONF_DH_CURVE_DESIGN_OUTDOOR: Final = "heating_curve_design_outdoor"
CONF_DH_CURVE_FOOT: Final = "heating_curve_foot"
CONF_DH_CURVE_FOOT_OUTDOOR: Final = "heating_curve_foot_outdoor"
DEFAULT_FOOT_OUTDOOR: Final = 20.0
# Heating circuits after the first: a list of dicts with the same keys as
# the first circuit's fields (name, controller, setpoints, flow, return,
# pump, curve). The automatics run the first circuit.
CONF_DH_CIRCUITS: Final = "circuits"
# Warm water from the same substation: while it charges, the meter's heat
# is no room heat (balance, hydraulics and calibration wait).
CONF_DH_HOT_WATER_ACTIVE: Final = "hot_water_active"
# Energy counters (kWh) of the substation: rooms and warm water (core/meters.py).
CONF_DH_HEATING_ENERGY: Final = "heating_energy"
CONF_DH_HOT_WATER_ENERGY: Final = "hot_water_energy"
# The substation's return limit is active (core/return_limit.py).
CONF_DH_RETURN_LIMIT: Final = "return_limit_active"
CONF_DH_HOT_WATER_TEMP: Final = "hot_water_temperature"
# Substation: the primary side (from the heating plant) and the secondary
# "master" circuit that feeds the heating circuits and the hot water boiler.
CONF_DH_PRIMARY_FLOW: Final = "primary_flow_temperature"
CONF_DH_PRIMARY_RETURN: Final = "primary_return_temperature"
CONF_DH_MASTER_FLOW: Final = "master_flow_temperature"
CONF_DH_MASTER_RETURN: Final = "master_return_temperature"
CONF_DH_HOT_WATER_SETPOINT: Final = "hot_water_setpoint"

CONF_GRID_POWER: Final = "grid_power"  # + import / - export
CONF_PV_POWER: Final = "pv_power"

CONF_ELECTRICITY_PRICE: Final = "electricity_price"
CONF_FEED_IN_TARIFF: Final = "feed_in_tariff"
CONF_DISTRICT_HEAT_PRICE: Final = "district_heat_price"

CONF_ELECTRICITY_PRICE_ENTITY: Final = "electricity_price_entity"
CONF_FEED_IN_TARIFF_ENTITY: Final = "feed_in_tariff_entity"
CONF_DISTRICT_HEAT_PRICE_ENTITY: Final = "district_heat_price_entity"
CONF_LOW_TARIFF_PRICE: Final = "low_tariff_price"
CONF_LOW_TARIFF_START: Final = "low_tariff_start"
CONF_LOW_TARIFF_END: Final = "low_tariff_end"
CONF_LOW_TARIFF_MONTHS: Final = "low_tariff_months"
CONF_PV_BONUS: Final = "pv_bonus"
CONF_PV_EXPORT_THRESHOLD: Final = "pv_export_threshold"

CONF_NOTIFY_SERVICE: Final = "notify_service"
CONF_NOTIFY_DATA: Final = "notify_data"
CONF_REMINDER_LEVEL: Final = "reminder_level"
CONF_REMINDER_INTERVAL: Final = "reminder_interval"

EVENT_VENTILATION_REMINDER: Final = "climate_mesh_ventilation_reminder"
EVENT_MEASUREMENT_DONE: Final = "climate_mesh_measurement_done"

# Hub option sections (config flow UI grouping)
SECTION_OUTDOOR: Final = "outdoor"
SECTION_DISTRICT_HEATING: Final = "district_heating"
SECTION_ENERGY: Final = "energy"
SECTION_NOTIFICATIONS: Final = "notifications"
# Who lives here: away when all their phones are gone (core/presence.py)
SECTION_PRESENCE: Final = "presence"
CONF_PRESENCE_PERSONS: Final = "persons"
CONF_PRESENCE_LEAVE: Final = "leave_after"  # min
CONF_PRESENCE_RETURN_KM: Final = "return_distance"  # km
# On (e.g. a company holiday switch): the whole house is away, whoever is home
CONF_PRESENCE_AWAY: Final = "away_entity"
SECTION_MODULES: Final = "modules"
CONF_MODULES: Final = "enabled"

# --- Room subentry ------------------------------------------------------------
CONF_NAME: Final = "name"
CONF_AREA: Final = "area"

SECTION_SENSORS: Final = "sensors"
CONF_TEMPERATURE: Final = "temperature"
CONF_TEMPERATURE_FALLBACKS: Final = "temperature_fallbacks"
CONF_HUMIDITY: Final = "humidity"
CONF_HUMIDITY_FALLBACKS: Final = "humidity_fallbacks"
CONF_CO2: Final = "co2"
CONF_PM25: Final = "pm25"
CONF_VOC: Final = "voc"
CONF_RADON: Final = "radon"
CONF_ILLUMINANCE: Final = "illuminance"
CONF_PRESENCE: Final = "presence"

SECTION_OPENINGS: Final = "openings"
CONF_WINDOWS: Final = "windows"
CONF_DOORS: Final = "doors"
CONF_EXTERIOR_DOORS: Final = "exterior_doors"

SECTION_HEAT_PUMP: Final = "heat_pump"
CONF_HP_CLIMATE: Final = "climate"
CONF_HP_POWER: Final = "power"
CONF_HP_MIN_OUTDOOR: Final = "min_outdoor_temperature"
CONF_HP_CAPACITY: Final = "capacity"  # W, maximum heating output
CONF_HP_SCOP: Final = "scop"  # seasonal COP from the data sheet (EN 14825)
# What the unit can do: a split heats and cools, a portable unit only cools
# (its climate entity may still offer "heat").
CONF_HP_KIND: Final = "kind"
HP_KIND_SPLIT: Final = "split"
HP_KIND_COOL_ONLY: Final = "cool_only"
HP_KINDS: Final = [HP_KIND_SPLIT, HP_KIND_COOL_ONLY]

SECTION_RADIATOR: Final = "radiator"
CONF_RAD_CLIMATE: Final = "climate"
CONF_RAD_VALVE: Final = "valve"
CONF_RAD_NOMINAL_POWER: Final = "nominal_power"
CONF_RAD_EXPONENT: Final = "exponent"
CONF_RAD_MANUAL: Final = "manual_valve"
# The thermostat's own temperature offset (a number entity, e.g. Tado's): a
# settled learned offset is moved into it (core/thermostat_offset.py).
CONF_RAD_OFFSET: Final = "offset_entity"
# Direct valve position (a number in %, e.g. Zigbee2MQTT's valve_position of a
# Shelly BLU TRV): in active mode ClimateMesh's PI drives the valve instead of
# a setpoint (core/valve_control.py). The switch puts the valve in manual mode.
CONF_RAD_POSITION: Final = "position_entity"
CONF_RAD_MANUAL_MODE: Final = "manual_mode_entity"
CONF_RAD_KP: Final = "position_kp"  # valve share per K
CONF_RAD_TI: Final = "position_ti"  # h
# What a positioned valve does while the circuit's pump is off: nothing flows,
# so by default it keeps its position (no write, the PI frozen).
CONF_RAD_PUMP_OFF: Final = "pump_off"
PUMP_OFF_HOLD: Final = "hold"
PUMP_OFF_CLOSE: Final = "close"
PUMP_OFF_OPEN: Final = "open"
PUMP_OFF_CHOICES: Final = [PUMP_OFF_HOLD, PUMP_OFF_CLOSE, PUMP_OFF_OPEN]
# Does the thermostat regulate on a wireless room thermostat (tado Smart
# Thermostat, a wall unit)? Then its own reading is not the valve's and the
# offset is not moved into the valve. auto: found from the room's devices.
CONF_RAD_WIRELESS: Final = "wireless_thermostat"
WIRELESS_AUTO: Final = "auto"
WIRELESS_YES: Final = "yes"
WIRELESS_NO: Final = "no"
WIRELESS_CHOICES: Final = [WIRELESS_AUTO, WIRELESS_YES, WIRELESS_NO]
# Type and size, as the radiator assistant took them (shown in the panel's list)
CONF_RAD_TYPE: Final = "type"
CONF_RAD_HEIGHT: Final = "height"
CONF_RAD_LENGTH: Final = "length"
# Further radiators of the room on the same valve or thermostat: a list of
# {nominal_power, exponent, type, height, length} (radiator table only).
CONF_RAD_MORE: Final = "more"
MAX_MORE_RADIATORS: Final = 6
RADIATOR_TYPES: Final = ["10", "11", "20", "21", "22", "33", "sections", "towel"]
MANUAL_VALVE: Final = "valve"
MANUAL_HEAD: Final = "thermostat_head"

SECTION_AIR: Final = "air"
SECTION_HEATER: Final = "electric_heater"
CONF_HEATER: Final = "heater"
CONF_HEATER_PLUG: Final = "plug"
CONF_HEATER_POWER: Final = "power"
CONF_HEATER_START: Final = "start_below"
CONF_HEATER_RATED: Final = "rated_power"  # W, nameplate
DEFAULT_HEATER_START: Final = 2.0
CONF_HEATER_CONTROL: Final = "control"  # hysteresis | pid_pwm | pid_sigma_delta
CONF_HEATER_PERIOD: Final = "pwm_period"  # min
CONF_HEATER_MIN_CYCLE: Final = "min_cycle"  # min
CONF_HEATER_MOBILE: Final = "mobile"  # moved between rooms: offered in every room sheet
CONF_HUMIDIFIER: Final = "humidifier"
CONF_PURIFIER: Final = "purifier"
CONF_VENTILATION: Final = "ventilation"
CONF_HUMIDIFIER_WATER_LOW: Final = "humidifier_water_low"
# Ventilation (core/ventilation.py)
CONF_VENT_SUPPLY: Final = "ventilation_supply"  # supply fans that run with the exhaust
CONF_VENT_PURPOSE: Final = "ventilation_purpose"  # humidity, presence, air_quality, radon
CONF_VENT_HUMIDITY: Final = "ventilation_humidity"  # % relative humidity limit
CONF_VENT_AFTER_RUN: Final = "ventilation_after_run"  # min after presence
CONF_RADON_FAN: Final = "radon_fan"  # radon suction under the floor
CONF_VENT_ABS_START: Final = "ventilation_abs_start"  # g/m³ drier outside: run
CONF_VENT_INTERVAL: Final = "ventilation_interval"  # h between interval runs
CONF_VENT_INTERVAL_RUN: Final = "ventilation_interval_run"  # min per interval run
SERVICE_FAN_TIMER: Final = "fan_timer"

# Fuel heater (diesel or petroleum): observed as a heat source, never switched.
SECTION_FUEL_HEATER: Final = "fuel_heater"
CONF_FUEL_CLIMATE: Final = "climate"
CONF_FUEL_RATE: Final = "fuel_rate"  # sensor, L/h
CONF_FUEL_RATED: Final = "rated_power"  # W, nameplate heat output
# Useful heat per litre of diesel: ~9.9 kWh/L lower heating value, ~90 %
# of it reaches the room (the exhaust leaves outside).
FUEL_HEAT_PER_LITRE: Final = 8900.0  # Wh/L

# Central ventilation unit feeding the room as a zone (core/vent_unit.py).
SECTION_VENT_UNIT: Final = "ventilation_unit"
CONF_VU_CLIMATE: Final = "climate"  # the zone's climate entity
CONF_VU_SUPPLY_TEMP: Final = "supply_temperature"  # sensor, °C
CONF_VU_AIRFLOW: Final = "airflow"  # sensor, m³/h into this zone
CONF_VU_HEAT_POWER: Final = "heating_power"  # sensor, W of the unit's heater
CONF_VU_RUNNING: Final = "running"  # binary sensor: fans run
CONF_VU_IDLE: Final = "idle"  # outside plan blocks: "off" or "eco"

# Central generators of the water circuit (phase 13), hub options.
SECTION_CENTRAL_HP: Final = "central_heat_pump"
CONF_CHP_KIND: Final = "kind"  # air_water | brine_water
CONF_CHP_ELECTRIC: Final = "electric_power"
CONF_CHP_THERMAL: Final = "thermal_power"
CONF_CHP_FLOW: Final = "flow_temperature"
CONF_CHP_BRINE: Final = "brine_temperature"
CONF_CHP_LOCK: Final = "lock"  # utility lock (EVU-Sperre)
CONF_CHP_HOT_WATER: Final = "hot_water"  # on while it makes hot water
CHP_KINDS: Final = ["air_water", "brine_water"]
SECTION_BUFFER: Final = "buffer"
CONF_BUF_VOLUME: Final = "volume"  # L
CONF_BUF_LAYERS: Final = "layers"  # temperature sensors, top to bottom
CONF_BUF_MAX: Final = "max_temperature"  # °C
CONF_BUF_PV_ENTITY: Final = "pv_charge_entity"  # number: the tank setpoint
CONF_BUF_PV_NORMAL: Final = "pv_charge_normal"  # °C
CONF_BUF_PV_BOOST: Final = "pv_charge_boost"  # °C
CONF_BUF_PV_AUTO: Final = "pv_charge_auto"
DEFAULT_BUF_MAX: Final = 60.0
SECTION_SOLAR_THERMAL: Final = "solar_thermal"
CONF_ST_COLLECTOR: Final = "collector_temperature"
CONF_ST_TANK: Final = "tank_temperature"
CONF_ST_PUMP: Final = "pump"
CONF_ST_AREA: Final = "area"  # m² aperture
CONF_ST_FLOW: Final = "flow_rate"  # L/min
CONF_ST_RETURN: Final = "return_temperature"

# Surface heating/cooling (core/floor_heating.py): underfloor and ceiling
# heating are two systems, each with its own room section and settings.
SECTION_FLOOR: Final = "floor_heating"
SECTION_CEILING: Final = "ceiling_heating"
CONF_FLOOR_SURFACE: Final = "surface"  # m² laid
CONF_FLOOR_COVERING: Final = "covering"
CONF_FLOOR_SCREED: Final = "screed"  # mm
CONF_FLOOR_ACTUATOR: Final = "actuator"  # switch: HA does the SlowPWM
CONF_FLOOR_DUTY: Final = "duty_entity"  # number in %: the ESP does the timing
# What the valve really gets (sensor in % or an on/off relay state): the ESP's
# own controller may drive it while the room is in shadow mode.
CONF_FLOOR_DUTY_STATE: Final = "duty_state"
CONF_FLOOR_FLOW: Final = "flow_temperature"
CONF_FLOOR_RETURN: Final = "return_temperature"
CONF_FLOOR_COOLING: Final = "cooling"
CONF_FLOOR_MAX_SURFACE: Final = "max_surface"  # °C
CONF_FLOOR_PERIOD: Final = "pwm_period"  # min
CONF_FLOOR_MIN_CYCLE: Final = "min_cycle"  # min
CONF_FLOOR_KP: Final = "kp"  # duty per K
CONF_FLOOR_TI: Final = "integral_time"  # h
FLOOR_COVERINGS: Final = ["tiles", "stone", "vinyl", "laminate", "parquet", "carpet"]

SECTION_SHADING: Final = "shading"
CONF_COVERS: Final = "covers"  # blinds and shutters (100 = open)
CONF_AWNINGS: Final = "awnings"  # awnings (100 = out)
CONF_SHADE_POSITION: Final = "shade_position"  # % open while shading
CONF_CURTAIN: Final = "curtain"  # none, sheer, light, dark (core/solar.CURTAINS)
CONF_CURTAIN_DRAWN: Final = "curtain_drawn"  # entity: on/closed = drawn

SECTION_SCHEDULE: Final = "schedule"
CONF_QUIET_START: Final = "quiet_start"
CONF_QUIET_END: Final = "quiet_end"
CONF_SCHEDULE_ENTITY: Final = "schedule_entity"
CONF_SETBACK_PRESET: Final = "setback_preset"
SETBACK_PRESETS: Final = ("eco", "sleep", "away")
CONF_PREHEAT: Final = "preheat"  # start the next warmer block early (default on)
CONF_PREHEAT_MAX: Final = "preheat_max"  # h, longest lead

# --- Defaults -----------------------------------------------------------------
DEFAULT_ELECTRICITY_PRICE: Final = 0.30
DEFAULT_FEED_IN_TARIFF: Final = 0.07
DEFAULT_DISTRICT_HEAT_PRICE: Final = 0.13
DEFAULT_RAD_EXPONENT: Final = 1.3
DEFAULT_QUIET_START: Final = "22:00:00"
DEFAULT_QUIET_END: Final = "07:00:00"

DEFAULT_PV_BONUS: Final = 1.0  # K
DEFAULT_PV_EXPORT_THRESHOLD: Final = 500  # W
DEFAULT_REMINDER_LEVEL: Final = "critical"
DEFAULT_REMINDER_INTERVAL: Final = 60  # min
# Weekly / monthly report of heat and cost (core/ledger.py)
CONF_REPORT: Final = "report"
REPORT_CHOICES: Final = ("off", "weekly", "monthly", "both")
DEFAULT_REPORT: Final = "both"
REPORT_HOUR: Final = 8  # local hour from which the report is sent
DEFAULT_SETBACK_PRESET: Final = "eco"

DEFAULT_HEAT_SETPOINT: Final = 21.0
DEFAULT_COOL_SETPOINT: Final = 25.0
DEFAULT_TARGET_HUMIDITY: Final = 45

# --- Active control -----------------------------------------------------------
CONTROL_SHADOW: Final = "shadow"
CONTROL_ACTIVE: Final = "active"
CONTROL_MODES: Final = (CONTROL_SHADOW, CONTROL_ACTIVE)

# A device is switched on or off at most once in this time.
MIN_CYCLE_SECONDS: Final = 10 * 60
# A manual change of a controlled device pauses control of it this long.
OVERRIDE_SECONDS: Final = 60 * 60
# State changes this soon after a command are the device confirming it.
COMMAND_GRACE_SECONDS: Final = 120
# Humidifier droplets read as PM2.5: ignore PM2.5 while the humidifier runs
# and this long after it stopped.
HUMIDIFIER_DROPLET_SECONDS: Final = 15 * 60
# Air purifier speed limit during quiet hours, in device steps (1-10).
DEFAULT_PURIFIER_NIGHT_LEVEL: Final = 2

# A device that refused a command is retried after this long.
ERROR_BACKOFF_SECONDS: Final = 15 * 60
# A device that falls back right after being switched never ran: retry it
# (no minimum cycle time) a few times before pausing.
FALLBACK_RETRY_SECONDS: Final = 60
MAX_FALLBACK_RETRIES: Final = 3
# Further settings after a switch wait until the device has settled.
FOLLOW_UP_SECONDS: Final = 15

# A sensor that has not reported for this long is treated as missing.
STALE_AFTER_SECONDS: Final = 3 * 3600

# Seconds between periodic re-evaluations (state changes also trigger one).
UPDATE_INTERVAL_SECONDS: Final = 60
