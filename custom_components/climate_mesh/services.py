"""Actions of ClimateMesh."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN, SERVICE_FAN_TIMER
from .core.ventilation import DEFAULT_TIMER

FAN_TIMER_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ENTITY_ID): cv.entity_ids,
        vol.Optional("duration", default=DEFAULT_TIMER): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=24 * 60)
        ),
        vol.Optional("toggle", default=False): cv.boolean,
    }
)


@callback
def async_register_services(hass: HomeAssistant) -> None:
    async def fan_timer(call: ServiceCall) -> None:
        """Run the fans of the rooms the entities belong to for a while."""
        wanted = set(call.data[ATTR_ENTITY_ID])
        rooms = []
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            for room in entry.runtime_data.rooms.values():
                ids = {
                    c.entity_id
                    for k, c in room.controls.items()
                    if k.startswith(("fan:", "supply:"))
                }
                if ids & wanted:
                    rooms.append(room)
        if not rooms:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_fan_room")
        for room in rooms:
            room.start_fan_timer(call.data["duration"], toggle=call.data["toggle"])

    hass.services.async_register(DOMAIN, SERVICE_FAN_TIMER, fan_timer, schema=FAN_TIMER_SCHEMA)
