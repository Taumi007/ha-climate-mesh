"""Heat-loss measurements: the running ones and the results per room.

Stored in ``.storage`` so a measurement carries on after a restart: its
phase, timers and sums are saved often (and at once on a phase change);
the time Home Assistant was down is simply not counted. The logic lives in
``core/calibration.py``.
"""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .core import calibration as cal

STORAGE_VERSION = 1
SAVE_DELAY = 60.0  # s while measuring: a restart loses at most a minute
MAX_RESULTS = 6


class MeasurementError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class MeasurementStore:
    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.measurement"
        )
        self.runs: dict[str, dict[str, Any]] = {}
        self.results: dict[str, list[dict[str, Any]]] = {}

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.runs = dict(data.get("runs") or {})
        self.results = {k: list(v) for k, v in (data.get("results") or {}).items()}

    async def async_flush(self) -> None:
        """Write at once (unload): a reload must find the running measurement."""
        await self._store.async_save({"runs": self.runs, "results": self.results})

    def _save(self, now: bool = False) -> None:
        self._store.async_delay_save(
            lambda: {"runs": self.runs, "results": self.results}, 1.0 if now else SAVE_DELAY
        )

    def running(self, room_id: str) -> dict[str, Any] | None:
        run = self.runs.get(room_id)
        return run if run is not None and run["phase"] in cal.RUNNING else None

    def start(
        self,
        room_id: str,
        target: float,
        now: float,
        settle_h: float,
        measure_h: float,
        night_only: bool,
        cool_h: float = 0.0,
        auto_stop: bool = False,
    ) -> None:
        if self.running(room_id):
            raise MeasurementError("already_running")
        self.runs[room_id] = cal.new(
            target, now, settle_h, measure_h, night_only, cool_h, auto_stop
        )
        self._save(now=True)

    def dismiss(self, room_id: str) -> None:
        if self.runs.pop(room_id, None) is not None:
            self._save(now=True)

    def forget_room(self, room_id: str) -> None:
        if self.runs.pop(room_id, None) is not None or self.results.pop(room_id, None):
            self._save(now=True)

    def stepped(self, room_id: str, phase_before: str, calc: dict | None) -> None:
        """After a step: save, at once if the phase changed."""
        run = self.runs[room_id]
        if run["phase"] != phase_before and run["phase"] not in cal.RUNNING:
            self.ended(room_id, calc)
        else:
            self._save(now=run["phase"] != phase_before)

    def ended(self, room_id: str, calc: dict | None) -> None:
        """Keep the result, compared with the calculation of that moment."""
        run = self.runs[room_id]
        result = run.get("result")
        if result is not None:
            result = {**result, "ended": run["phase_since"], **compare(result, calc)}
            run["result"] = result
            history = self.results.setdefault(room_id, [])
            history.insert(0, result)
            del history[MAX_RESULTS:]
        self._save(now=True)


def compare(result: dict, calc: dict | None) -> dict[str, Any]:
    """Measured against calculated loss to outdoors, and the air change it implies."""
    if not calc:
        return {}
    h_calc = calc["h_outside"] + calc["h_ventilation"]
    out: dict[str, Any] = {"h_calc": round(h_calc, 1)}
    if h_calc > 0:
        out["ratio"] = round(result["h_outside"] / h_calc, 2)
    volume = calc.get("volume")
    if volume:
        # Ventilation that would explain the difference, transmission as calculated.
        n = (result["h_outside"] - calc["h_outside"]) / (0.34 * volume)
        out["air_change"] = round(max(n, 0.0), 2)
    return out
