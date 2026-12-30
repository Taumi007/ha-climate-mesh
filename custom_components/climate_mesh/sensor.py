"""Sensors: what ClimateMesh measures, estimates and would decide."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import ClimateMeshConfigEntry
from .const import CONF_DH_CONTROLLER
from .coordinator import Circuit, ClimateMeshHub, HubSnapshot, RoomController, RoomSnapshot
from .core import circuits as cm
from .core import coupling as cpl
from .core.air_quality import AirQualityLevel
from .core.dispatch import Source
from .core.hvac_mode import Demand
from .entity import HubEntity, RoomEntity

COST_UNIT = "€/kWh"
ABS_HUMIDITY_UNIT = "g/m³"


@dataclass(frozen=True, kw_only=True)
class RoomSensorDescription(SensorEntityDescription):
    value_fn: Callable[[RoomSnapshot], Any]
    attrs_fn: Callable[[RoomSnapshot], dict[str, Any]] | None = None
    exists_fn: Callable[[RoomController], bool] = lambda room: True


def _defrost_attrs(summary: dict[str, Any] | None) -> dict[str, Any]:
    """Defrost summary with times as ISO strings."""
    if not summary:
        return {}

    def iso(ts: float | None) -> str | None:
        return dt_util.utc_from_timestamp(ts).isoformat() if ts else None

    return {
        **summary,
        "last": iso(summary["last"]),
        "events": [{**e, "start": iso(e["start"])} for e in summary["events"]],
    }


def _round(value: float | None, digits: int = 1) -> float | None:
    return None if value is None else round(value, digits)


def _load(value: float | None) -> int | None:
    return None if value is None else round(value * 100)


def _heat_sources(s: RoomSnapshot) -> dict[str, Any]:
    """Heat per source (W), its share of the total and its utilisation (%)."""
    parts = {
        "heat_pump": (s.heat_pump_thermal_power, s.heat_pump_load),
        "radiator": (s.radiator_power, s.radiator_load),
        "heater": (s.heater_power, s.heater_load),
        "fuel_heater": (s.fuel_heater_power, s.fuel_heater_load),
        "ventilation_unit": (s.vent_unit_power, None),
    }
    total = sum(abs(w) for w, _ in parts.values() if w)
    return {
        "sources": {
            key: {
                "power": _round(w, 0),
                "share": round(abs(w) / total * 100) if total and w else 0,
                "load": _load(load),
            }
            for key, (w, load) in parts.items()
            if w is not None
        },
        "radiator_method": s.radiator_method,
        "neighbour": s.neighbour_heat,
        **(
            {
                "ventilation_unit": {
                    "airflow": _round(s.vent_unit_airflow, 0),
                    "supply": _round(s.vent_unit_supply),
                    "running": s.vent_unit_running,
                    "electric": _round(s.vent_unit_electric, 0),
                }
            }
            if s.vent_unit_airflow is not None or s.vent_unit_power is not None
            else {}
        ),
    }


def _summary(result: dict[str, Any] | None) -> dict[str, Any] | None:
    if result is None:
        return None
    keys = ("total", "transmission", "ventilation", "inside", "outdoor")
    return {k: result[k] for k in keys}


def _heat_loss(s: RoomSnapshot) -> dict[str, Any]:
    """Calculated loss now and at design conditions, and how well supply covers it."""
    now = s.heat_loss_now
    return {
        "design": _summary(s.heat_loss_design),
        "now": _summary(now),
        # W/K, to compare with a measurement
        "h_outside": now["h_outside"] if now else None,
        "h_ventilation": now["h_ventilation"] if now else None,
        "coverage": (
            round(s.heat_supply / s.heat_loss * 100)
            if s.heat_supply is not None and s.heat_loss and s.heat_loss > 0
            else None
        ),
        # Heat-loss measurement: the running (or last) one and the latest result
        "measurement": s.measurement,
        "measured": s.measured,
        # Learned RC model (UA, heat capacity, time constant), see core/rc_model.py
        "learned": s.learned,
    }


ROOM_SENSORS: tuple[RoomSensorDescription, ...] = (
    RoomSensorDescription(
        key="served_by",
        icon="mdi:arrow-decision",
        value_fn=lambda s: s.serving_room or "none",
        attrs_fn=lambda s: {"reach": s.served_by},
        exists_fn=lambda r: r.hub.has_network,
    ),
    RoomSensorDescription(
        key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda s: s.temperature,
        attrs_fn=lambda s: {"source": s.temperature_source},
    ),
    RoomSensorDescription(
        key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        value_fn=lambda s: s.humidity,
        exists_fn=lambda r: bool(r.sensors.get("humidity")),
    ),
    RoomSensorDescription(
        key="dew_point",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda s: _round(s.dew_point, 2),
        exists_fn=lambda r: bool(r.sensors.get("humidity")),
    ),
    RoomSensorDescription(
        key="absolute_humidity",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=ABS_HUMIDITY_UNIT,
        suggested_display_precision=1,
        value_fn=lambda s: _round(s.absolute_humidity, 2),
        exists_fn=lambda r: bool(r.sensors.get("humidity")),
    ),
    RoomSensorDescription(
        key="wall_surface_humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        value_fn=lambda s: _round(s.wall_surface_humidity),
        exists_fn=lambda r: bool(r.sensors.get("humidity")),
    ),
    RoomSensorDescription(
        key="max_humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        value_fn=lambda s: _round(s.max_humidity),
        exists_fn=lambda r: bool(r.sensors.get("humidity")),
    ),
    RoomSensorDescription(
        key="humidity_action",
        device_class=SensorDeviceClass.ENUM,
        options=["humidify", "dehumidify", "idle", "off"],
        value_fn=lambda s: s.humidity_action,
        exists_fn=lambda r: bool(r.sensors.get("humidity")),
    ),
    RoomSensorDescription(
        key="heat_pump_thermal_power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
        value_fn=lambda s: _round(s.heat_pump_thermal_power, 0),
        attrs_fn=lambda s: {
            "electric_power": s.heat_pump_electric_power,
            "unit_state": s.heat_pump_state,
        },
        exists_fn=lambda r: r.has_heat_pump,
    ),
    RoomSensorDescription(
        key="heat_pump_cop",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda s: _round(s.heat_pump_cop, 2),
        # "learned" once the split's efficiency is sure (core/cop_model.py)
        attrs_fn=lambda s: {
            "source": s.heat_pump_cop_source,
            "learned": s.cop_learned,
            "defrost_factor": s.defrost_factor,
        },
        exists_fn=lambda r: r.has_heat_pump,
    ),
    RoomSensorDescription(
        key="defrosts",
        icon="mdi:snowflake-melt",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.defrost["count_24h"] if s.defrost else None,
        attrs_fn=lambda s: _defrost_attrs(s.defrost),
        exists_fn=lambda r: bool(r.heat_pump_heats and r.heat_pump.get("power")),
    ),
    RoomSensorDescription(
        key="thermostat_offset",
        icon="mdi:thermometer-lines",
        native_unit_of_measurement="K",  # a difference, not a temperature
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda s: s.thermostat_offset["offset"] if s.thermostat_offset else None,
        attrs_fn=lambda s: s.thermostat_offset or {},
        exists_fn=lambda r: bool(r.radiator_conf.get("climate")),
    ),
    RoomSensorDescription(
        key="heat_pump_heat_cost",
        native_unit_of_measurement=COST_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=3,
        value_fn=lambda s: _round(s.heat_pump_heat_cost, 4),
        exists_fn=lambda r: r.has_heat_pump,
    ),
    RoomSensorDescription(
        key="radiator_power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
        value_fn=lambda s: _round(s.radiator_power, 0),
        attrs_fn=lambda s: {
            "method": s.radiator_method,
            "valve": None if s.radiator_valve is None else round(s.radiator_valve * 100),
            "valve_set_by_hand": s.radiator_valve_by_hand,
            "head_setpoint": _round(s.radiator_head_setpoint, 1),
        },
        exists_fn=lambda r: r.radiator is not None,
    ),
    RoomSensorDescription(
        key="floor_power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
        value_fn=lambda s: _round(s.floor_power, 0),
        attrs_fn=lambda s: {
            "duty": None if s.floor_duty is None else round(s.floor_duty * 100),
            **(s.floor_control or {}),
            # Floor and ceiling in one room: each circuit on its own.
            **({"circuits": s.surfaces} if len(s.surfaces) > 1 else {}),
        },
        exists_fn=lambda r: r.floor is not None,
    ),
    RoomSensorDescription(
        key="solar_gain",
        icon="mdi:weather-sunny",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
        value_fn=lambda s: s.solar_gain,
        attrs_fn=lambda s: s.solar or {},
        exists_fn=lambda r: r.has_sun,
    ),
    RoomSensorDescription(
        key="heat_supply",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
        value_fn=lambda s: _round(s.heat_supply, 0),
        attrs_fn=_heat_sources,
        # Every room: one without own heating still gets heat from a neighbour.
    ),
    RoomSensorDescription(
        key="heat_loss",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
        value_fn=lambda s: s.heat_loss,
        attrs_fn=_heat_loss,
        # Every room: the envelope is entered in the panel without a reload.
    ),
    RoomSensorDescription(
        key="demand",
        device_class=SensorDeviceClass.ENUM,
        options=[d.value for d in Demand],
        value_fn=lambda s: s.decision.demand.value if s.decision else None,
        attrs_fn=lambda s: {
            "reason": s.decision.reason if s.decision else None,
            "quiet_hours": s.quiet_hours,
        },
    ),
    RoomSensorDescription(
        key="recommended_source",
        device_class=SensorDeviceClass.ENUM,
        options=[src.value for src in Source],
        value_fn=lambda s: s.dispatch.source.value if s.dispatch else None,
        attrs_fn=lambda s: {
            "reason": s.dispatch.reason if s.dispatch else None,
            "options": [
                {
                    "source": o.source.value,
                    "cost": round(o.cost, 4),
                    "available": o.available,
                    "note": o.note,
                }
                for o in (s.dispatch.options if s.dispatch else [])
            ],
        },
    ),
    RoomSensorDescription(
        key="air_quality",
        device_class=SensorDeviceClass.ENUM,
        options=[lvl.key for lvl in AirQualityLevel],
        value_fn=lambda s: s.air_quality.level.key if s.air_quality else None,
        attrs_fn=lambda s: {
            "pollutants": {name: lvl.key for name, lvl in s.air_quality.by_pollutant.items()}
            if s.air_quality
            else {},
            "worst": s.air_quality.worst_pollutants if s.air_quality else [],
            "pm25_ignored_humidifier": s.pm25_ignored,
        },
        exists_fn=lambda r: any(r.sensors.get(k) for k in ("co2", "pm25", "voc", "radon")),
    ),
)


@dataclass(frozen=True, kw_only=True)
class HubSensorDescription(SensorEntityDescription):
    value_fn: Callable[[HubSnapshot], Any]
    attrs_fn: Callable[[HubSnapshot], dict[str, Any]] | None = None
    exists_fn: Callable[[ClimateMeshHub], bool] = lambda hub: True


def _tariff(key: str) -> Callable[[HubSnapshot], Any]:
    return lambda s: None if s.tariffs is None else round(getattr(s.tariffs, key), 4)


def _price_source(key: str) -> Callable[[HubSnapshot], dict[str, Any]]:
    return lambda s: {"source": s.price_sources.get(key)}


def _price_sensor(key: str, icon: str) -> HubSensorDescription:
    """The price ClimateMesh uses right now; attribute ``source``: entity or fixed."""
    return HubSensorDescription(
        key=key,
        icon=icon,
        native_unit_of_measurement=COST_UNIT,
        suggested_display_precision=3,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_tariff(key),
        attrs_fn=_price_source(key),
    )


HUB_SENSORS: tuple[HubSensorDescription, ...] = (
    HubSensorDescription(
        key="radiator_model_total",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: _round(s.radiator_model_total, 0),
        exists_fn=lambda hub: hub.radiator_temperatures_known,
    ),
    HubSensorDescription(
        key="pipe_heat",
        icon="mdi:pipe",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
        value_fn=lambda s: (s.pipes or {}).get("total"),
        attrs_fn=lambda s: s.pipes or {},
        exists_fn=lambda hub: (
            hub.radiator_temperatures_known or bool(hub.heat_load.house.get("pipes"))
        ),
    ),
    HubSensorDescription(
        key="radiator_model_coverage",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: _round(s.radiator_model_coverage, 1),
        exists_fn=lambda hub: (
            hub.radiator_temperatures_known and bool(hub.district.get("district_heating_power"))
        ),
    ),
    HubSensorDescription(
        key="heat_demand_forecast",
        icon="mdi:weather-snowy-heavy",
        native_unit_of_measurement="kWh",
        suggested_display_precision=1,
        value_fn=lambda s: s.forecast["total_kwh"] if s.forecast and s.forecast["hours"] else None,
        attrs_fn=lambda s: s.forecast or {},
        exists_fn=lambda hub: bool(hub.outdoor.get("weather")),
    ),
    HubSensorDescription(
        key="required_flow_temperature",
        icon="mdi:thermometer-water",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda s: s.hydraulics["required_flow"] if s.hydraulics else None,
        attrs_fn=lambda s: s.hydraulics or {},
        exists_fn=lambda hub: hub.has_hydraulics,
    ),
    HubSensorDescription(
        key="heat_balance",
        icon="mdi:scale-balance",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
        value_fn=lambda s: s.balance["balance"] if s.balance else None,
        attrs_fn=lambda s: s.balance or {},
    ),
    HubSensorDescription(
        key="air_balance",
        icon="mdi:weather-windy",
        native_unit_of_measurement="m³/h",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda s: s.air["net"] if s.air else None,
        attrs_fn=lambda s: (
            {k: s.air[k] for k in ("moved", "unknown", "leakage", "relative", "balance", "targets")}
            | {
                "pressures": {
                    rid: r["measured"] if r["measured"] is not None else r["pressure"]
                    for rid, r in s.air["rooms"].items()
                }
            }
            if s.air
            else {}
        ),
    ),
    HubSensorDescription(
        key="heating_curve",
        icon="mdi:chart-bell-curve-cumulative",
        suggested_display_precision=1,
        value_fn=lambda s: s.heat_curve["candidate"] if s.heat_curve else None,
        attrs_fn=lambda s: s.heat_curve or {},
        exists_fn=lambda hub: hub.has_controller,
    ),
    HubSensorDescription(
        key="central_heat_pump_cop",
        icon="mdi:heat-pump-outline",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda s: (s.central_hp or {}).get("cop"),
        attrs_fn=lambda s: s.central_hp or {},
        exists_fn=lambda hub: hub.has_central_heat_pump,
    ),
    HubSensorDescription(
        key="buffer_charge",
        icon="mdi:storage-tank-outline",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        value_fn=lambda s: None if not s.buffer else round(s.buffer["charge"] * 100, 1),
        attrs_fn=lambda s: s.buffer or {},
        exists_fn=lambda hub: hub.has_buffer,
    ),
    HubSensorDescription(
        key="solar_thermal_power",
        icon="mdi:solar-panel",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
        value_fn=lambda s: (s.solar_thermal or {}).get("power"),
        attrs_fn=lambda s: s.solar_thermal or {},
        exists_fn=lambda hub: hub.has_solar_thermal,
    ),
    HubSensorDescription(
        key="return_index",
        icon="mdi:thermometer-chevron-down",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda s: (s.return_index or {}).get("return"),
        attrs_fn=lambda s: s.return_index or {},
        exists_fn=lambda hub: (
            hub.radiator_temperatures_known or bool(hub.district.get("primary_return_temperature"))
        ),
    ),
    HubSensorDescription(
        key="hot_water_heat_today",
        icon="mdi:water-boiler",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value_fn=lambda s: (s.meters_today or {}).get("hot_water"),
        attrs_fn=lambda s: s.meters_today or {},
        exists_fn=lambda hub: bool(hub.district.get("hot_water_energy")),
    ),
    HubSensorDescription(
        key="return_limit",
        icon="mdi:valve",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda s: (s.return_limit or {}).get("share"),
        attrs_fn=lambda s: s.return_limit or {},
        exists_fn=lambda hub: bool(hub.district.get("return_limit_active")),
    ),
    HubSensorDescription(
        key="advice",
        icon="mdi:lightbulb-on-outline",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: len(s.advice),
        attrs_fn=lambda s: {
            "urgent": sum(1 for i in s.advice if i["urgency"] >= 3),
            "items": s.advice,
        },
    ),
    _price_sensor("electricity_price", "mdi:transmission-tower-import"),
    _price_sensor("feed_in_tariff", "mdi:transmission-tower-export"),
    _price_sensor("district_heat_price", "mdi:radiator"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ClimateMeshConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    hub = entry.runtime_data
    async_add_entities(HubSensor(hub, desc) for desc in HUB_SENSORS if desc.exists_fn(hub))
    # Further heating circuits: their curve and required flow (core/circuits.py).
    for c in hub.circuits[1:]:
        if c.conf.get(CONF_DH_CONTROLLER):
            async_add_entities([CircuitSensor(hub, c, "heating_curve")])
        if any(
            (r.radiator is not None and r.radiator_circuit == c.id)
            or any(sf.circuit_id == c.id for sf in r.surfaces)
            for r in hub.rooms.values()
        ):
            async_add_entities([CircuitSensor(hub, c, "required_flow_temperature")])
    if hub.has_network:
        async_add_entities([RoomNetworkSensor(hub)])
    async_add_entities([HeatingCostSensor(hub)])
    for subentry_id, room in hub.rooms.items():
        async_add_entities(
            (RoomSensor(room, desc) for desc in ROOM_SENSORS if desc.exists_fn(room)),
            config_subentry_id=subentry_id,
        )


def _coupling(state: dict[str, Any] | None) -> dict[str, Any]:
    out = cpl.summary(state)
    if out["last"] is not None:
        out["last"] = dt_util.utc_from_timestamp(out["last"]).isoformat()
    return out


class RoomSensor(RoomEntity, SensorEntity):
    entity_description: RoomSensorDescription

    def __init__(self, room: RoomController, description: RoomSensorDescription) -> None:
        super().__init__(room, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.room.snapshot)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.room.snapshot)


class HubSensor(HubEntity, SensorEntity):
    entity_description: HubSensorDescription

    def __init__(self, hub: ClimateMeshHub, description: HubSensorDescription) -> None:
        super().__init__(hub, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.hub.snapshot)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.hub.snapshot)


class CircuitSensor(HubEntity, SensorEntity):
    """Curve or required flow of a further heating circuit."""

    def __init__(self, hub: ClimateMeshHub, circuit: Circuit, key: str) -> None:
        super().__init__(hub, f"{key}{cm.suffix(circuit.id)}")
        self.circuit = circuit
        self.key = key
        self._attr_translation_key = f"{key}_circuit"
        self._attr_translation_placeholders = {"circuit": circuit.name}
        self._attr_suggested_display_precision = 1
        if key == "heating_curve":
            self._attr_icon = "mdi:chart-bell-curve-cumulative"
        else:
            self._attr_icon = "mdi:thermometer-water"
            self._attr_device_class = SensorDeviceClass.TEMPERATURE
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    @property
    def _data(self) -> dict[str, Any]:
        c = self.circuit
        return (c.heat_curve if self.key == "heating_curve" else c.hydraulics) or {}

    @property
    def native_value(self) -> Any:
        return self._data.get("candidate" if self.key == "heating_curve" else "required_flow")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {**self._data, "circuit": self.circuit.id}


class RoomNetworkSensor(HubEntity, SensorEntity):
    """The room network: open connections, plus nodes and edges for a map card."""

    _attr_icon = "mdi:graph-outline"
    _attr_native_unit_of_measurement = None

    def __init__(self, hub: ClimateMeshHub) -> None:
        super().__init__(hub, "room_network")

    @property
    def native_value(self) -> int | None:
        graph = self.hub.graph
        return None if graph is None else sum(1 for e in graph.edges if e.open)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        hub, graph = self.hub, self.hub.graph
        nodes = [
            {
                "id": rid,
                "name": room.name,
                "level": hub.levels.get(rid),
                "temperature": room.snapshot.temperature,
                "draught": room.snapshot.draught,
                "has_split": "split" in room.controls,
            }
            for rid, room in hub.rooms.items()
        ]
        edges = (
            [
                {
                    "a": e.a,
                    "b": e.b,
                    "kind": e.kind.value,
                    "open": e.open,
                    "name": e.name,
                    "transfer": e.transfer,
                    "id": e.id,
                    # Learned air exchange while open (core/coupling.py).
                    "learned": _coupling(hub.learning.coupling.get(e.id)),
                }
                for e in graph.edges
            ]
            if graph is not None
            else []
        )
        return {"nodes": nodes, "edges": edges, "flows": hub.flows}


class HeatingCostSensor(HubEntity, SensorEntity):
    """Heat and cost this month; the weekly and monthly report as attributes
    (core/ledger.py). Recomputed at most once a minute."""

    _attr_icon = "mdi:cash-multiple"
    _attr_native_unit_of_measurement = "EUR"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_suggested_display_precision = 2

    def __init__(self, hub: ClimateMeshHub) -> None:
        super().__init__(hub, "heating_cost")
        self._report: dict[str, Any] = {}
        self._at = 0.0

    def _handle_update(self) -> None:
        now = time.monotonic()
        if now - self._at >= 60 or not self._report:
            self._at = now
            self._report = self.hub.report()
            self.async_write_ha_state()

    @property
    def native_value(self) -> float | None:
        if not self._report:
            self._report = self.hub.report()
        return self._report.get("this_month", {}).get("cost")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._report
