"""Printer status and progress from a single poll per entry."""

import logging
from collections.abc import Callable
from datetime import timedelta
from time import perf_counter
from typing import Any, TypedDict

from homeassistant import config_entries, core
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)

from .const import DOMAIN
from .protocol import TIMEOUT_SECONDS, PrinterStatus, get_print_job_status

LOGGER = logging.getLogger(__name__)
INITIAL_TIMEOUT_SECONDS = 2


class PrinterDefinition(TypedDict):
    ip_address: str
    port: int


async def async_setup_entry(
    hass: core.HomeAssistant,
    config_entry: config_entries.ConfigEntry,
    async_add_entities: Callable,
) -> None:
    config = hass.data[DOMAIN][config_entry.entry_id]
    coordinator = config["coordinator"]
    async_add_entities(
        [
            FlashforgeGuider2sStateSensor(coordinator),
            FlashforgeGuider2sProgressSensor(coordinator),
        ]
    )


class FlashforgeGuider2sCoordinator(DataUpdateCoordinator[PrinterStatus]):
    """Start offline so setup never has to wait for a powered-off printer."""

    def __init__(self, hass, entry, printer_definition: PrinterDefinition, scan_interval: int):
        super().__init__(
            hass,
            LOGGER,
            name="FlashForge Guider 2s",
            config_entry=entry,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.ip = printer_definition["ip_address"]
        self.port = printer_definition["port"]
        self.data = {"online": False}
        self._initial = True

    async def _async_update_data(self) -> PrinterStatus:
        initial = self._initial
        self._initial = False
        timeout = INITIAL_TIMEOUT_SECONDS if initial else TIMEOUT_SECONDS
        started = perf_counter()
        status = await get_print_job_status(self.ip, self.port, timeout=timeout)
        LOGGER.debug(
            "%s refresh completed in %.1f ms (%s, timeout %s s)",
            "Initial" if initial else "Scheduled or requested",
            (perf_counter() - started) * 1000,
            "online" if status["online"] else "offline",
            timeout,
        )
        return status


class FlashforgeGuider2sCommonPropertiesMixin:
    @property
    def name(self) -> str:
        return 'FlashForge Guider 2s'

    @property
    def unique_id(self) -> str:
        return f'flashforge_guider2s_{self.ip}'

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self.ip)},
            "name": "FlashForge Guider 2s",
            "manufacturer": "FlashForge",
            "model": "Guider 2s",
        }


class BaseFlashforgeGuider2sSensor(FlashforgeGuider2sCommonPropertiesMixin, CoordinatorEntity):
    def __init__(self, coordinator: FlashforgeGuider2sCoordinator) -> None:
        super().__init__(coordinator)
        self.ip = coordinator.ip

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self.coordinator.data


class FlashforgeGuider2sStateSensor(BaseFlashforgeGuider2sSensor):
    @property
    def name(self) -> str:
        return f'{super().name} state'

    @property
    def unique_id(self) -> str:
        return f'{super().unique_id}_state'

    @property
    def available(self) -> bool:
        return True

    @property
    def state(self) -> str:
        if not self.coordinator.data["online"]:
            return "offline"
        return "printing" if self.coordinator.data.get("printing") else "online"

    @property
    def icon(self) -> str:
        return 'mdi:printer-3d'


class FlashforgeGuider2sProgressSensor(BaseFlashforgeGuider2sSensor):
    @property
    def name(self) -> str:
        return f'{super().name} progress'

    @property
    def unique_id(self) -> str:
        return f'{super().unique_id}_progress'

    @property
    def available(self) -> bool:
        return bool(self.coordinator.data.get('online'))

    @property
    def state(self) -> float:
        return self.coordinator.data.get('progress', 0)

    @property
    def icon(self) -> str:
        return 'mdi:percent-circle'

    @property
    def unit_of_measurement(self) -> str:
        return '%'
