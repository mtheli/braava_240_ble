"""iRobot Braava 240 BLE integration for Home Assistant.

Communicates with the Braava 240 robot mop over Bluetooth Low Energy using
its GATT protocol.

Supported functionality:
  • Query robot status (idle / cleaning / error) and mission details
  • Query battery level
  • Start and stop cleaning missions
"""

import logging

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_ENTITY_ID, Platform
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import BraavaDataUpdateCoordinator, async_remove_stored_data
from .missions import sessions_between

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.BUTTON, Platform.NUMBER, Platform.SELECT, Platform.SWITCH, Platform.TEXT, Platform.VACUUM, Platform.SENSOR, Platform.BINARY_SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_GET_SESSIONS = "get_sessions"
SERVICE_GET_SESSIONS_SCHEMA = vol.Schema({
    vol.Optional(ATTR_ENTITY_ID): cv.entity_id,
    vol.Optional("start"): cv.datetime,
    vol.Optional("end"): cv.datetime,
})


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the action."""

    async def get_sessions(call: ServiceCall) -> ServiceResponse:
        """Return the kept missions, oldest first."""
        coordinators = hass.data.get(DOMAIN, {})
        if entity_id := call.data.get(ATTR_ENTITY_ID):
            entity = er.async_get(hass).async_get(entity_id)
            coordinator = coordinators.get(entity.config_entry_id) if entity else None
            if coordinator is None:
                raise ServiceValidationError(f"{entity_id} is not an entity of a loaded Braava 240")
        elif len(coordinators) == 1:
            coordinator = next(iter(coordinators.values()))
        else:
            raise ServiceValidationError(
                "No Braava 240 is loaded" if not coordinators
                else "There is more than one Braava 240: give an entity of the one meant"
            )
        start, end = call.data.get("start"), call.data.get("end")
        return {
            "sessions": sessions_between(
                (coordinator.data or {}).get("missions"),
                dt_util.as_utc(start) if start else None,
                dt_util.as_utc(end) if end else None,
            )
        }

    hass.services.async_register(
        DOMAIN, SERVICE_GET_SESSIONS, get_sessions,
        schema=SERVICE_GET_SESSIONS_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up the Braava 240 integration from a config entry."""
    address = entry.data["address"]

    coordinator = BraavaDataUpdateCoordinator(
        hass,
        address,
        entry.entry_id,
        sw_version=entry.data.get("sw_version"),
        hw_version=entry.data.get("hw_version"),
        serial_number=entry.data.get("serial_number"),
    )

    # Last known values first, so the entities do not start empty while the
    # robot is off.
    await coordinator.async_load_stored_data()

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = coordinator

    # Forward setup to all platforms before starting the BLE loop so entities
    # are registered and available to receive the first data push.
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Start persistent BLE connection in the background
    coordinator.start_live_monitoring()

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry and disconnect from the robot."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        coordinator: BraavaDataUpdateCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.async_shutdown()

    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Delete the stored values when the entry is removed."""
    await async_remove_stored_data(hass, entry.entry_id)
