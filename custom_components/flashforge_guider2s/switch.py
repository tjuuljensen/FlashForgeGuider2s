from __future__ import annotations

import logging
from typing import Callable

from homeassistant import config_entries, core
from homeassistant.components.switch import SwitchEntity
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .sensor import FlashforgeGuider2sCommonPropertiesMixin, get_coordinator
from .protocol import send_printer_command

LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: core.HomeAssistant,
    config_entry: config_entries.ConfigEntry,
    async_add_entities: Callable,
) -> bool:
    config = hass.data[DOMAIN][config_entry.entry_id]
    coordinator = await get_coordinator(hass, config_entry, config)
    async_add_entities([
        FlashforgeGuider2sLightSwitch(coordinator, config),
    ], update_before_add=True)


class FlashforgeGuider2sLightSwitch(
    FlashforgeGuider2sCommonPropertiesMixin, CoordinatorEntity, SwitchEntity
):
    """A switch to toggle the printer light."""

    def __init__(self, coordinator, printer_definition) -> None:
        super().__init__(coordinator)
        self.ip = printer_definition['ip_address']
        self.port = printer_definition['port']
        self._is_on = False

    @property
    def name(self) -> str:
        return f'{super().name} light'

    @property
    def unique_id(self) -> str:
        return f'{super().unique_id}_light'

    @property
    def is_on(self) -> bool:
        return self._is_on

    async def async_turn_on(self, **kwargs) -> None:
        ok = await send_printer_command(self.ip, self.port, "~M355 S1")
        if ok:
            self._is_on = True
            # Refresh state from printer
            await self.coordinator.async_request_refresh()
            self.async_write_ha_state()

    async def async_turn_off(self, **kwargs) -> None:
        ok = await send_printer_command(self.ip, self.port, "~M355 S0")
        if ok:
            self._is_on = False
            await self.coordinator.async_request_refresh()
            self.async_write_ha_state()
