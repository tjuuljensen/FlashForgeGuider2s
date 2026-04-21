from __future__ import annotations

import logging
from typing import Callable

from homeassistant import config_entries, core
from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .sensor import FlashforgeGuider2sCommonPropertiesMixin, get_coordinator

LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: core.HomeAssistant,
    config_entry: config_entries.ConfigEntry,
    async_add_entities: Callable,
) -> bool:
    config = hass.data[DOMAIN][config_entry.entry_id]
    coordinator = await get_coordinator(hass, config_entry, config)
    async_add_entities([
        FlashforgeGuider2sRefreshButton(coordinator, config),
    ], update_before_add=True)


class FlashforgeGuider2sRefreshButton(
    FlashforgeGuider2sCommonPropertiesMixin, CoordinatorEntity, ButtonEntity
):
    """A button to force refresh printer status."""

    def __init__(self, coordinator, printer_definition) -> None:
        super().__init__(coordinator)
        self.ip = printer_definition['ip_address']
        self.port = printer_definition['port']

    @property
    def name(self) -> str:
        return f'{super().name} refresh'

    @property
    def unique_id(self) -> str:
        return f'{super().unique_id}_refresh'

    async def async_press(self) -> None:
        await self.coordinator.async_request_refresh()
from __future__ import annotations

import logging
from typing import Callable

from homeassistant import config_entries, core
from homeassistant.components.button import ButtonEntity

from .const import DOMAIN
from .protocol import send_printer_command
from .sensor import get_coordinator

LOGGER = logging.getLogger(__name__)

BUTTONS = {
    "pause": "M25",
    "resume": "M24",
    "stop": "M0",
    "emergency_stop": "M112",
}


async def async_setup_entry(
    hass: core.HomeAssistant,
    config_entry: config_entries.ConfigEntry,
    async_add_entities: Callable,
) -> bool:
    config = hass.data[DOMAIN][config_entry.entry_id]
    coordinator = await get_coordinator(hass, config_entry, config)
    entities = [
        FlashforgeCommandButton(coordinator, config, key, command)
        for key, command in BUTTONS.items()
    ]
    async_add_entities(entities, update_before_add=False)


class FlashforgeCommandButton(ButtonEntity):
    def __init__(self, coordinator, printer_definition, key: str, command: str) -> None:
        self._coordinator = coordinator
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
