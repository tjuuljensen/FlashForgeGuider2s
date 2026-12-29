from __future__ import annotations

from collections.abc import Callable

from homeassistant import config_entries, core
from homeassistant.components.button import ButtonEntity

from .const import COMMANDS, DOMAIN
from .protocol import send_printer_command


async def async_setup_entry(
    hass: core.HomeAssistant,
    config_entry: config_entries.ConfigEntry,
    async_add_entities: Callable,
) -> None:
    config = hass.data[DOMAIN][config_entry.entry_id]
    entities = [
        FlashforgeCommandButton(config, key, command)
        for key, command in COMMANDS.items()
    ]
    async_add_entities(entities, update_before_add=False)


class FlashforgeCommandButton(ButtonEntity):
    def __init__(self, printer_definition, key: str, command: str) -> None:
        self.ip = printer_definition["ip_address"]
        self.port = printer_definition["port"]
        self._attr_name = f"FlashForge Guider 2s {key.replace('_', ' ')}"
        self._attr_unique_id = f"flashforge_guider2s_{self.ip}_{key}"
        self._command = command

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self.ip)},
            "name": "FlashForge Guider 2s",
            "manufacturer": "FlashForge",
            "model": "Guider 2s",
        }

    async def async_press(self) -> None:
        await send_printer_command(self.ip, self.port, self._command)
