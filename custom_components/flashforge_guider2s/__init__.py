import asyncio
from typing import Any, Dict

import homeassistant.helpers.config_validation as cv
from homeassistant import config_entries, core
from homeassistant.const import CONF_IP_ADDRESS
from homeassistant.exceptions import ConfigEntryNotReady
import voluptuous as vol

from .const import (
    CONF_SCAN_INTERVAL,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    SERVICE_EMERGENCY_STOP,
    SERVICE_PAUSE,
    SERVICE_REFRESH,
    SERVICE_RESUME,
    SERVICE_SET_BED_TEMP,
    SERVICE_SET_NOZZLE_TEMP,
    SERVICE_STOP,
)
from .protocol import send_printer_command
from .sensor import FlashforgeGuider2sCoordinator


async def async_setup_entry(
    hass: core.HomeAssistant, entry: config_entries.ConfigEntry
) -> bool:
    """Set up platform from a ConfigEntry."""
    hass.data.setdefault(DOMAIN, {})
    merged_config: Dict[str, Any] = {**entry.data, **entry.options}
    coordinator = FlashforgeGuider2sCoordinator(
        hass,
        merged_config,
        scan_interval=merged_config.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
    )
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception as err:  # noqa: BLE001 - ensure ConfigEntryNotReady bubbles before platform setup
        raise ConfigEntryNotReady from err

    hass_data: Dict[str, Any] = dict(merged_config)
    hass_data["coordinator"] = coordinator
    # Registers update listener to update config entry when options are updated.
    unsub_options_update_listener = entry.add_update_listener(options_update_listener)
    # Store a reference to the unsubscribe function to cleanup if an entry is unloaded.
    hass_data['unsub_options_update_listener'] = unsub_options_update_listener
    hass.data[DOMAIN][entry.entry_id] = hass_data

    async def _iter_targets(ip_filter: str | None):
        for entry_data in hass.data.get(DOMAIN, {}).values():
            if not isinstance(entry_data, dict):
                continue
            ip = entry_data.get("ip_address")
            port = entry_data.get("port", DEFAULT_PORT)
            if ip_filter and ip != ip_filter:
                continue
            yield ip, port, entry_data.get("coordinator")

    async def handle_refresh_service(call) -> None:
        """Force immediate refresh for all configured printers."""
        ip_filter = call.data.get(CONF_IP_ADDRESS)
        tasks = []
        async for _, _, coordinator in _iter_targets(ip_filter):
            if coordinator:
                tasks.append(coordinator.async_request_refresh())
        if tasks:
            await asyncio.gather(*tasks)

    async def _run_command(call, command: str) -> None:
        ip_filter = call.data.get(CONF_IP_ADDRESS)
        tasks = []
        async for ip, port, _ in _iter_targets(ip_filter):
            tasks.append(send_printer_command(ip, port, command))
        if tasks:
            await asyncio.gather(*tasks)

    async def _run_temp_command(call, template: str) -> None:
        ip_filter = call.data.get(CONF_IP_ADDRESS)
        temperature = call.data["temperature"]
        command = template.format(temp=temperature)
        tasks = []
        async for ip, port, _ in _iter_targets(ip_filter):
            tasks.append(send_printer_command(ip, port, command))
        if tasks:
            await asyncio.gather(*tasks)

    if not hass.services.has_service(DOMAIN, SERVICE_REFRESH):
        hass.services.async_register(
            DOMAIN,
            SERVICE_REFRESH,
            handle_refresh_service,
            vol.Schema({vol.Optional(CONF_IP_ADDRESS): cv.string}),
        )
    if not hass.services.has_service(DOMAIN, SERVICE_PAUSE):
        hass.services.async_register(
            DOMAIN,
            SERVICE_PAUSE,
            lambda call: _run_command(call, "M25"),
            vol.Schema({vol.Optional(CONF_IP_ADDRESS): cv.string}),
        )
    if not hass.services.has_service(DOMAIN, SERVICE_RESUME):
        hass.services.async_register(
            DOMAIN,
            SERVICE_RESUME,
            lambda call: _run_command(call, "M24"),
            vol.Schema({vol.Optional(CONF_IP_ADDRESS): cv.string}),
        )
    if not hass.services.has_service(DOMAIN, SERVICE_STOP):
        hass.services.async_register(
            DOMAIN,
            SERVICE_STOP,
            lambda call: _run_command(call, "M0"),
            vol.Schema({vol.Optional(CONF_IP_ADDRESS): cv.string}),
        )
    if not hass.services.has_service(DOMAIN, SERVICE_EMERGENCY_STOP):
        hass.services.async_register(
            DOMAIN,
            SERVICE_EMERGENCY_STOP,
            lambda call: _run_command(call, "M112"),
            vol.Schema({vol.Optional(CONF_IP_ADDRESS): cv.string}),
        )
    if not hass.services.has_service(DOMAIN, SERVICE_SET_NOZZLE_TEMP):
        hass.services.async_register(
            DOMAIN,
            SERVICE_SET_NOZZLE_TEMP,
            lambda call: _run_temp_command(call, "M104 S{temp}"),
            vol.Schema(
                {
                    vol.Required("temperature"): vol.Coerce(int),
                    vol.Optional(CONF_IP_ADDRESS): cv.string,
                }
            ),
        )
    if not hass.services.has_service(DOMAIN, SERVICE_SET_BED_TEMP):
        hass.services.async_register(
            DOMAIN,
            SERVICE_SET_BED_TEMP,
            lambda call: _run_temp_command(call, "M140 S{temp}"),
            vol.Schema(
                {
                    vol.Required("temperature"): vol.Coerce(int),
                    vol.Optional(CONF_IP_ADDRESS): cv.string,
                }
            ),
        )

        async def _run_light_command(call) -> None:
            """Send a light toggle command or arbitrary command to the printer.

            Usage: either provide `command` (string) or provide `state`: "on"/"off".
            Defaults map to M355 S1 / M355 S0 if no explicit command is given.
            """
            ip_filter = call.data.get(CONF_IP_ADDRESS)
            cmd = call.data.get("command")
            state = call.data.get("state")
            if not cmd:
                if state in ("on", "ON", "On"):
                    cmd = "~M355 S1"
                elif state in ("off", "OFF", "Off"):
                    cmd = "~M355 S0"
                else:
                    # Nothing sensible to do
                    return
            tasks = []
            async for ip, port, _ in _iter_targets(ip_filter):
                tasks.append(send_printer_command(ip, port, cmd))
            if tasks:
                await asyncio.gather(*tasks)

    # Forward the setup to the sensor and camera platforms.
    hass.async_create_task(
        hass.config_entries.async_forward_entry_setups(entry, ['sensor', 'camera', 'binary_sensor', 'button'])
    )
    # hass.async_create_task(
    #     hass.config_entries.async_forward_entry_setups(entry, 'camera')
    # )
    return True


async def options_update_listener(
    hass: core.HomeAssistant, config_entry: config_entries.ConfigEntry
):
    """Handle options update."""
    await hass.config_entries.async_reload(config_entry.entry_id)


async def async_unload_entry(
    hass: core.HomeAssistant, entry: config_entries.ConfigEntry
) -> bool:
    """Unload a config entry."""
    unload_ok = all(
        await asyncio.gather(
            *[hass.config_entries.async_forward_entry_unload(entry, 'sensor')],
            *[hass.config_entries.async_forward_entry_unload(entry, 'camera')],
            *[hass.config_entries.async_forward_entry_unload(entry, 'binary_sensor')],
        )
    )
    # Remove options_update_listener.
    hass.data[DOMAIN][entry.entry_id]['unsub_options_update_listener']()

    # Remove config entry from domain.
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)

    return unload_ok


async def async_setup(hass: core.HomeAssistant, config: dict) -> bool:
    """Set up the GitHub Custom component from yaml configuration."""
    hass.data.setdefault(DOMAIN, {})
    return True
