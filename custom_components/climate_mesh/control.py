"""Executor: bring devices to the planned state, carefully.

* Only differences between the plan and the device's actual state are sent.
* A device is switched on or off at most once per ``MIN_CYCLE_SECONDS``.
* A change made by someone else (app, remote, another automation) pauses
  control of that device for ``OVERRIDE_SECONDS``. Changes shortly after
  our own command are treated as the device confirming it.
* One command at a time per device: the next only once the device reported
  the last one (ESPHome units build each command from their last reported
  state, so a quick second command undoes the first).
* Commands run in the background; a failing device is logged, not fatal.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Context, HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .const import (
    COMMAND_GRACE_SECONDS,
    ERROR_BACKOFF_SECONDS,
    FALLBACK_RETRY_SECONDS,
    FOLLOW_UP_SECONDS,
    MAX_FALLBACK_RETRIES,
    MIN_CYCLE_SECONDS,
    OVERRIDE_SECONDS,
)

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True, frozen=True)
class ServiceCall:
    domain: str
    service: str
    data: Mapping[str, Any]


# Desired state: field -> value. ``state`` is the main state ("off", "heat",
# "on", ...); other keys are attributes. A value of None means "don't care".
Desired = dict[str, Any]


def _close(actual: Any, wanted: Any) -> bool:
    if isinstance(wanted, (int, float)) and not isinstance(wanted, bool):
        try:
            return abs(float(actual) - float(wanted)) < 0.05
        except (TypeError, ValueError):
            return False
    return actual == wanted


def differences(state: State, desired: Desired) -> dict[str, Any]:
    """Fields of ``desired`` that the device does not show yet."""
    diff: dict[str, Any] = {}
    for key, wanted in desired.items():
        if wanted is None:
            continue
        actual = state.state if key == "state" else state.attributes.get(key)
        if not _close(actual, wanted):
            diff[key] = wanted
    return diff


def _is_active(value: str) -> bool:
    return value not in (STATE_OFF, STATE_UNAVAILABLE, STATE_UNKNOWN)


class DeviceControl:
    """Controls one device on behalf of one room."""

    def __init__(
        self,
        hass: HomeAssistant,
        entity_id: str,
        build_calls: Callable[[str, State, Desired, dict[str, Any]], list[ServiceCall]],
        spawn: Callable[[Any, str], Any],
    ) -> None:
        self.hass = hass
        self.entity_id = entity_id
        self._build_calls = build_calls
        self._spawn = spawn
        self.last_command: Desired | None = None
        self.last_command_at: datetime | None = None
        self.last_switch_at: datetime | None = None
        self.override_until: datetime | None = None
        self.status: str = "idle"
        self._contexts: set[str] = set()
        self._busy = False
        self._retry_at: datetime | None = None
        self._last_diff: dict[str, Any] = {}
        self._awaiting: dict[str, Any] = {}
        self._switched_to: str | None = None
        self._fallbacks = 0
        # Shortest time between two switchings; the PID modulator of a heater
        # keeps its own minimum and lowers this one.
        self.min_cycle_s: float = MIN_CYCLE_SECONDS

    # --- Override detection -------------------------------------------------

    def observe(self, old: State | None, new: State | None, now: datetime) -> None:
        """Watch a state change of the device for manual intervention."""
        if new is None or old is None or self.last_command is None:
            return
        if new.context.id in self._contexts:
            return
        fields = [k for k, v in self.last_command.items() if v is not None]
        changed = [
            k
            for k in fields
            if (old.state if k == "state" else old.attributes.get(k))
            != (new.state if k == "state" else new.attributes.get(k))
        ]
        if not changed or new.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return
        by_user = new.context.user_id is not None
        in_grace = (
            self.last_command_at is not None
            and (now - self.last_command_at).total_seconds() < COMMAND_GRACE_SECONDS
        )
        if in_grace and not by_user:
            return  # the device reporting back on our command
        if not differences(new, self.last_command):
            return  # it now matches what we wanted anyway
        self.override_until = now + timedelta(seconds=OVERRIDE_SECONDS)
        _LOGGER.info(
            "%s changed outside ClimateMesh (%s); pausing control until %s",
            self.entity_id,
            ", ".join(changed),
            dt_util.as_local(self.override_until).strftime("%H:%M"),
        )

    def clear_override(self) -> None:
        self.override_until = None

    # --- Applying a plan ----------------------------------------------------

    def apply(self, desired: Desired, now: datetime, *, urgent: bool = False) -> None:
        """Send what differs. ``urgent`` (window open, master off) skips the cycle limit."""
        state = self.hass.states.get(self.entity_id)
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            self.status = "unavailable"
            return
        if self.override_until is not None:
            if now < self.override_until:
                local = dt_util.as_local(self.override_until).strftime("%H:%M")
                self.status = f"manual override until {local}"
                return
            self.override_until = None
        diff = differences(state, desired)
        if not diff:
            self.status = "in sync"
            if self._switched_to == state.state:
                self._fallbacks = 0
            return
        if self._busy:
            self.status = "sending"
            return
        if self._retry_at is not None and now < self._retry_at:
            return  # keep the error status until the retry
        self._retry_at = None
        if (
            self._awaiting
            and self.last_command_at is not None
            and (now - self.last_command_at).total_seconds() < COMMAND_GRACE_SECONDS
            and differences(state, self._awaiting)
        ):
            # Never send before the device confirmed the last command: an
            # ESPHome unit builds each command from its last reported state,
            # so a second one would undo a first that is still in flight.
            self.status = "waiting for the device"
            return
        switching = "state" in diff and _is_active(str(diff["state"])) != _is_active(state.state)
        since_command = (
            (now - self.last_command_at).total_seconds() if self.last_command_at else None
        )
        if (
            switching
            and not urgent
            and self.last_switch_at is not None
            and (now - self.last_switch_at).total_seconds() < self.min_cycle_s
        ):
            if self._switched_to != desired.get("state"):
                wait = self.min_cycle_s - (now - self.last_switch_at).total_seconds()
                self.status = f"minimum cycle time, {wait / 60:.0f} min left"
                return
            # We switched it to this state and it fell back on its own (a
            # user change would have started an override): it never ran, so
            # the cycle limit does not apply. Retry a few times, then pause.
            if since_command is not None and since_command < FALLBACK_RETRY_SECONDS:
                self.status = "device fell back, retrying shortly"
                return
            self._fallbacks += 1
            if self._fallbacks > MAX_FALLBACK_RETRIES:
                self._fallbacks = 0
                self._retry_at = now + timedelta(seconds=ERROR_BACKOFF_SECONDS)
                local = dt_util.as_local(self._retry_at).strftime("%H:%M")
                self.status = (
                    f"error: device did not keep {desired.get('state')} (retry at {local})"
                )
                _LOGGER.warning(
                    "%s keeps falling back after being switched to %s",
                    self.entity_id,
                    desired.get("state"),
                )
                return
        elif (
            not switching
            and since_command is not None
            and since_command < FOLLOW_UP_SECONDS
            and self._last_diff.get("state") is not None
        ):
            # Settings after a switch wait until the device has settled.
            self.status = "waiting for the device"
            return

        calls = self._build_calls(self.entity_id, state, desired, diff)
        if not calls:
            self.status = "in sync"
            return
        context = Context()
        self._contexts = {context.id}
        self.last_command = dict(desired)
        self.last_command_at = now
        self._last_diff = diff
        self._awaiting = sent_fields(calls)
        previous_switch = self.last_switch_at
        if switching:
            self.last_switch_at = now
            self._switched_to = str(desired.get("state"))
        self.status = "sent: " + ", ".join(f"{k}={v}" for k, v in diff.items())
        self._busy = True
        self._spawn(self._send(calls, context, previous_switch), f"climate_mesh {self.entity_id}")

    async def _send(
        self, calls: list[ServiceCall], context: Context, previous_switch: datetime | None
    ) -> None:
        try:
            for call in calls:
                await self.hass.services.async_call(
                    call.domain,
                    call.service,
                    {"entity_id": self.entity_id, **call.data},
                    blocking=True,
                    context=context,
                )
        except (HomeAssistantError, ValueError) as err:
            # A refused command did not switch the device.
            self.last_switch_at = previous_switch
            self._retry_at = dt_util.utcnow() + timedelta(seconds=ERROR_BACKOFF_SECONDS)
            local = dt_util.as_local(self._retry_at).strftime("%H:%M")
            self.status = f"error: {err} (retry at {local})"
            _LOGGER.warning("ClimateMesh could not control %s: %s", self.entity_id, err)
        finally:
            self._busy = False


# --- Service calls per device type ------------------------------------------


def sent_fields(calls: list[ServiceCall]) -> dict[str, Any]:
    """The device fields the calls set, to wait for their confirmation."""
    fields: dict[str, Any] = {}
    for call in calls:
        if call.service == "turn_off":
            fields["state"] = STATE_OFF
        elif call.service == "turn_on":
            fields["state"] = STATE_ON
        for key, value in call.data.items():
            fields["state" if key in ("hvac_mode", "value") else key] = value
    return fields


def climate_calls(
    entity_id: str, state: State, desired: Desired, diff: dict[str, Any]
) -> list[ServiceCall]:
    mode = desired.get("state")
    if "state" in diff:
        # Mode and setpoint in one command, the rest once the device follows:
        # some units (TCL over ESPHome) drop a mode change when further
        # commands arrive right after it.
        if mode != STATE_OFF and desired.get("temperature") is not None:
            data = {"hvac_mode": mode, "temperature": desired["temperature"]}
            return [ServiceCall("climate", "set_temperature", data)]
        return [ServiceCall("climate", "set_hvac_mode", {"hvac_mode": mode})]
    # One setting per command; the next once the device has confirmed it.
    if "temperature" in diff:
        return [ServiceCall("climate", "set_temperature", {"temperature": desired["temperature"]})]
    if "fan_mode" in diff:
        return [ServiceCall("climate", "set_fan_mode", {"fan_mode": desired["fan_mode"]})]
    if "preset_mode" in diff and mode != STATE_OFF:
        return [ServiceCall("climate", "set_preset_mode", {"preset_mode": desired["preset_mode"]})]
    return []


def switch_calls(
    entity_id: str, state: State, desired: Desired, diff: dict[str, Any]
) -> list[ServiceCall]:
    """On/off devices: switch or input_boolean."""
    if "state" not in diff:
        return []
    domain = entity_id.split(".", 1)[0]
    service = "turn_on" if desired["state"] == STATE_ON else "turn_off"
    return [ServiceCall(domain, service, {})]


def humidifier_calls(
    entity_id: str, state: State, desired: Desired, diff: dict[str, Any]
) -> list[ServiceCall]:
    if desired.get("state") == STATE_OFF:
        return [ServiceCall("humidifier", "turn_off", {})] if "state" in diff else []
    if "state" in diff:
        # Some humidifiers (Levoit) refuse settings right after power on: the
        # target and mode follow once the device reports it is on.
        return [ServiceCall("humidifier", "turn_on", {})]
    calls: list[ServiceCall] = []
    if "humidity" in diff:
        calls.append(ServiceCall("humidifier", "set_humidity", {"humidity": desired["humidity"]}))
    if "mode" in diff:
        calls.append(ServiceCall("humidifier", "set_mode", {"mode": desired["mode"]}))
    return calls


def fan_calls(
    entity_id: str, state: State, desired: Desired, diff: dict[str, Any]
) -> list[ServiceCall]:
    if desired.get("state") == STATE_OFF:
        return [ServiceCall("fan", "turn_off", {})] if "state" in diff else []
    calls = _fan_speed_calls(state, desired, diff)
    # Oscillation and air direction follow once the fan runs.
    if state.state == STATE_ON or calls:
        if "oscillating" in diff:
            calls.append(
                ServiceCall("fan", "oscillate", {"oscillating": bool(desired["oscillating"])})
            )
        if "direction" in diff:
            calls.append(ServiceCall("fan", "set_direction", {"direction": desired["direction"]}))
    return calls


def _fan_speed_calls(state: State, desired: Desired, diff: dict[str, Any]) -> list[ServiceCall]:
    if desired.get("preset_mode") is not None:
        if "preset_mode" in diff or "state" in diff:
            return [ServiceCall("fan", "turn_on", {"preset_mode": desired["preset_mode"]})]
        return []
    if desired.get("percentage") is not None and ("percentage" in diff or "state" in diff):
        if state.state == STATE_ON:
            return [ServiceCall("fan", "set_percentage", {"percentage": desired["percentage"]})]
        return [ServiceCall("fan", "turn_on", {"percentage": desired["percentage"]})]
    if "state" in diff:
        return [ServiceCall("fan", "turn_on", {})]
    return []


def number_calls(
    entity_id: str, state: State, desired: Desired, diff: dict[str, Any]
) -> list[ServiceCall]:
    """A number or input_number: its value is the state."""
    if "state" not in diff or desired.get("state") is None:
        return []
    domain = entity_id.split(".", 1)[0]
    return [ServiceCall(domain, "set_value", {"value": desired["state"]})]


def cover_calls(
    entity_id: str, state: State, desired: Desired, diff: dict[str, Any]
) -> list[ServiceCall]:
    """A blind, shutter or awning: its position (100 = open or out)."""
    if "current_position" not in diff or desired.get("current_position") is None:
        return []
    return [ServiceCall("cover", "set_cover_position", {"position": desired["current_position"]})]
