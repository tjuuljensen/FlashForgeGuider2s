from collections.abc import Callable

from homeassistant import config_entries, core
from homeassistant.components.mjpeg.camera import MjpegCamera

from .const import DOMAIN
from .sensor import (
    FlashforgeGuider2sCommonPropertiesMixin,
    PrinterDefinition,
)


async def async_setup_entry(
    hass: core.HomeAssistant,
    config_entry: config_entries.ConfigEntry,
    async_add_entities: Callable,
) -> None:
    config = hass.data[DOMAIN][config_entry.entry_id]
    async_add_entities([FlashforgeGuider2sCamera(config)])


class FlashforgeGuider2sCamera(FlashforgeGuider2sCommonPropertiesMixin, MjpegCamera):
    def __init__(self, printer_definition: PrinterDefinition) -> None:
        self.ip = printer_definition['ip_address']
        self.port = printer_definition['port']
        super().__init__(name=self.name, mjpeg_url=self.stream_url, still_image_url=None)

    @property
    def name(self) -> str:
        return f'{super().name} camera'

    @property
    def unique_id(self) -> str:
        return f'{super().unique_id}_camera'

    @property
    def stream_url(self) -> str:
        return f'http://{self.ip}:8080/?action=stream'
