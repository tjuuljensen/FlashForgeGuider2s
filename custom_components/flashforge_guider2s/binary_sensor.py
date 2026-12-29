from __future__ import annotations

from collections.abc import Callable

from homeassistant import config_entries, core
from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .sensor import FlashforgeGuider2sCommonPropertiesMixin


async def async_setup_entry(
    hass: core.HomeAssistant,
    config_entry: config_entries.ConfigEntry,
    async_add_entities: Callable,
) -> None:
    config = hass.data[DOMAIN][config_entry.entry_id]
    async_add_entities([FlashforgeGuider2sOnlineBinarySensor(config["coordinator"])])


class FlashforgeGuider2sOnlineBinarySensor(
    FlashforgeGuider2sCommonPropertiesMixin, CoordinatorEntity, BinarySensorEntity
):
    """Indicates if the printer is online."""

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self.ip = coordinator.ip

    @property
    def name(self) -> str:
        return f'{super().name} online'

    @property
    def unique_id(self) -> str:
        return f'{super().unique_id}_online'

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.data.get('online'))

    @property
    def extra_state_attributes(self):
        return self.coordinator.data
