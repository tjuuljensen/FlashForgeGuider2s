"""Set up FlashForge Guider 2s printers and their services."""

import asyncio
import logging
from time import perf_counter

import homeassistant.helpers.config_validation as cv
import voluptuous as vol
from homeassistant import config_entries, core
from homeassistant.const import CONF_IP_ADDRESS, CONF_PORT, Platform

from .const import (
    COMMANDS,
    CONF_SCAN_INTERVAL,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    SERVICE_REFRESH,
    SERVICE_SET_BED_TEMP,
    SERVICE_SET_NOZZLE_TEMP,
)
from .protocol import send_printer_command
from .sensor import FlashforgeGuider2sCoordinator

LOGGER = logging.getLogger(__name__)
PLATFORMS = (Platform.SENSOR, Platform.CAMERA, Platform.BINARY_SENSOR, Platform.BUTTON)
TEMPERATURE_COMMANDS = {
    SERVICE_SET_NOZZLE_TEMP: "M104",
    SERVICE_SET_BED_TEMP: "M140",
}


async def async_setup(hass: core.HomeAssistant, config: dict) -> bool:
    """Register services once, using the currently loaded entries as targets."""
    hass.data[DOMAIN] = {}

    async def handle_service(call: core.ServiceCall) -> None:
        ip_filter = call.data.get(CONF_IP_ADDRESS)
        tasks = []
        for printer in hass.data[DOMAIN].values():
            ip = printer[CONF_IP_ADDRESS]
            if ip_filter and ip != ip_filter:
                continue
            if call.service == SERVICE_REFRESH:
                tasks.append(printer["coordinator"].async_request_refresh())
                continue
            if call.service in TEMPERATURE_COMMANDS:
                command = f"{TEMPERATURE_COMMANDS[call.service]} S{call.data['temperature']}"
            else:
                command = COMMANDS[call.service]
            tasks.append(send_printer_command(ip, printer[CONF_PORT], command))
        await asyncio.gather(*tasks)

    schema = vol.Schema({vol.Optional(CONF_IP_ADDRESS): cv.string})
    temperature_schema = schema.extend({vol.Required("temperature"): vol.Coerce(int)})
    for service in (SERVICE_REFRESH, *COMMANDS):
        hass.services.async_register(DOMAIN, service, handle_service, schema)
    for service in TEMPERATURE_COMMANDS:
        hass.services.async_register(DOMAIN, service, handle_service, temperature_schema)
    return True


async def async_setup_entry(
    hass: core.HomeAssistant, entry: config_entries.ConfigEntry
) -> bool:
    """Register entities with an offline snapshot before probing the printer."""
    started = perf_counter()
    config = {CONF_PORT: DEFAULT_PORT, **entry.data, **entry.options}
    coordinator = FlashforgeGuider2sCoordinator(
        hass, entry, config, config.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    )
    printers = hass.data[DOMAIN]
    printers[entry.entry_id] = {**config, "coordinator": coordinator}

    def remove_printer() -> None:
        printers.pop(entry.entry_id, None)

    entry.async_on_unload(remove_printer)
    entry.async_on_unload(entry.add_update_listener(options_update_listener))

    platform_start = perf_counter()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    ready = perf_counter()
    LOGGER.debug(
        "Setup complete in %.1f ms (platforms %.1f ms), scheduling initial refresh",
        (ready - started) * 1000,
        (ready - platform_start) * 1000,
    )
    # async_request_refresh uses a debouncer that can create a foreground
    # task. Run this first refresh directly in the entry's background task.
    entry.async_create_background_task(
        hass, coordinator.async_refresh(), "FlashForge Guider 2s initial refresh"
    )
    return True


async def options_update_listener(
    hass: core.HomeAssistant, config_entry: config_entries.ConfigEntry
) -> None:
    """Handle options updates."""
    await hass.config_entries.async_reload(config_entry.entry_id)


async def async_unload_entry(
    hass: core.HomeAssistant, entry: config_entries.ConfigEntry
) -> bool:
    """Unload all platforms before the entry cancels its background tasks."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
