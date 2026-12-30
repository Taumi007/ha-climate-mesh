"""Air volume flows, pressure sensors and the pressure balance, in ``.storage``.

Edited in the panel (Settings → Air & pressure). ``core/airflow.py`` does the
sums; this module only checks and keeps the configuration and the learned
state (barometer offsets, the learned leakage of the house).

* ``devices``: entity id -> flow settings. Fans of a room's ventilation
  (exhaust) and supply lists need no room or direction; any other device
  (a cooker hood, a ventilation unit's extract) is measured only and names
  its room and direction.
* ``rooms``: room id -> {"barometer": sensor}.
* ``diffs``: differential pressure sensors (Pa) between a room and another
  room or outside.
* ``house``: n50 (air changes at 50 Pa) and an outdoor barometer.
* ``balance``: the pressure balance (supply fans, the unit's flow setpoint or
  preset); it only switches anything with ``active`` on.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .core import airflow as af

STORAGE_VERSION = 1
SAVE_DELAY = 10.0
MAX_DEVICES = 64
MAX_DIFFS = 16


class AirflowError(ValueError):
    """A configuration the store refuses; the message says why."""


def _entity(value: Any, domains: tuple[str, ...]) -> str | None:
    if not value:
        return None
    value = str(value)
    if value.split(".", 1)[0] not in domains:
        raise AirflowError(f"{value} is not a {' / '.join(domains)} entity")
    return value


def _number(value: Any, low: float, high: float, what: str) -> float | None:
    if value in (None, ""):
        return None
    v = float(value)
    if not low <= v <= high:
        raise AirflowError(f"{what}: {low:g} … {high:g}")
    return v


class AirflowStore:
    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.airflow"
        )
        self.config: dict[str, Any] = self.empty()
        self.zeroing = af.Zeroing()
        self.learned_k: float | None = None  # house leakage, m³/h at 1 Pa
        self.balancing = False
        self._listeners: list[Callable[[], None]] = []

    @staticmethod
    def empty() -> dict[str, Any]:
        return {"devices": {}, "rooms": {}, "diffs": [], "house": {}, "balance": {}}

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.config = {**self.empty(), **(data.get("config") or {})}
        self.zeroing = af.Zeroing.from_dict(data.get("zeroing"))
        self.learned_k = data.get("learned_k")
        self.balancing = bool(data.get("balancing"))

    def save_state(self) -> None:
        self._store.async_delay_save(self._data, SAVE_DELAY)

    def _data(self) -> dict[str, Any]:
        return {
            "config": self.config,
            "zeroing": self.zeroing.as_dict(),
            "learned_k": self.learned_k,
            "balancing": self.balancing,
        }

    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def reset_learning(self) -> None:
        self.zeroing = af.Zeroing()
        self.learned_k = None
        self.save_state()
        for listener in list(self._listeners):
            listener()

    def save(self, raw: dict[str, Any], rooms: set[str]) -> None:
        """Check and keep a whole configuration from the panel."""
        try:
            config = self._clean(raw, rooms)
        except (TypeError, ValueError, KeyError) as err:
            raise AirflowError(str(err)) from err
        old_sensors = self.sensor_ids()
        self.config = config
        if self.sensor_ids() != old_sensors:
            # Other pressure sensors: their offsets start again.
            keep = self.sensor_ids()
            self.zeroing.offsets = {k: v for k, v in self.zeroing.offsets.items() if k in keep}
        self.save_state()
        for listener in list(self._listeners):
            listener()

    def sensor_ids(self) -> set[str]:
        ids = {r["barometer"] for r in self.config["rooms"].values() if r.get("barometer")}
        ids |= {d["sensor"] for d in self.config["diffs"]}
        if out := self.config["house"].get("outdoor_pressure"):
            ids.add(out)
        return ids

    @staticmethod
    def _clean(raw: dict[str, Any], rooms: set[str]) -> dict[str, Any]:
        devices: dict[str, Any] = {}
        for entity, conf in (raw.get("devices") or {}).items():
            if not isinstance(conf, dict):
                continue
            dev = af.clean_device(conf)
            if dev.get("room") and dev["room"] not in rooms:
                raise AirflowError(f"unknown room for {entity}")
            devices[str(entity)] = dev
        if len(devices) > MAX_DEVICES:
            raise AirflowError(f"at most {MAX_DEVICES} devices")
        room_conf: dict[str, Any] = {}
        for room_id, conf in (raw.get("rooms") or {}).items():
            if room_id not in rooms or not isinstance(conf, dict):
                continue
            baro = _entity(conf.get("barometer"), ("sensor",))
            if baro:
                room_conf[room_id] = {"barometer": baro}
        diffs = []
        for d in raw.get("diffs") or []:
            sensor = _entity(d.get("sensor"), ("sensor",))
            room, other = d.get("room"), d.get("other") or "outside"
            if not sensor or room not in rooms or (other != "outside" and other not in rooms):
                raise AirflowError("a differential sensor needs a sensor and two sides")
            if room == other:
                raise AirflowError("a differential sensor needs two different sides")
            diffs.append({"sensor": sensor, "room": room, "other": other})
        if len(diffs) > MAX_DIFFS:
            raise AirflowError(f"at most {MAX_DIFFS} differential sensors")
        h = raw.get("house") or {}
        house: dict[str, Any] = {}
        if (n50 := _number(h.get("n50"), 0.3, 30, "n50")) is not None:
            house["n50"] = n50
        if out := _entity(h.get("outdoor_pressure"), ("sensor",)):
            house["outdoor_pressure"] = out
        b = raw.get("balance") or {}
        balance: dict[str, Any] = {
            "enabled": bool(b.get("enabled")),
            "active": bool(b.get("active")),
            "threshold": _number(b.get("threshold"), 10, 2000, "threshold") or 50.0,
            "fans": [str(f) for f in b.get("fans") or []],
        }
        if unit := _entity(b.get("unit_entity"), ("number", "input_number")):
            balance["unit_entity"] = unit
            for key in ("unit_base", "unit_min", "unit_max"):
                if (v := _number(b.get(key), 0, 20000, key)) is not None:
                    balance[key] = v
            if "unit_base" not in balance:
                raise AirflowError("the unit's setpoint needs a base flow")
        if preset_entity := _entity(b.get("preset_entity"), ("climate", "fan", "select")):
            if not b.get("preset"):
                raise AirflowError("a preset entity needs a preset")
            balance["preset_entity"] = preset_entity
            balance["preset"] = str(b["preset"])
        return {
            "devices": devices,
            "rooms": room_conf,
            "diffs": diffs,
            "house": house,
            "balance": balance,
        }
