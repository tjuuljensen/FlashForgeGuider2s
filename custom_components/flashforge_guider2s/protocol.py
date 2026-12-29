"""Bounded network transactions for status and control commands."""

import asyncio
import logging
import os
import re
from contextlib import asynccontextmanager, suppress
from typing import Required, TypedDict

logger = logging.getLogger(__name__)

BUFFER_SIZE = 1024
TIMEOUT_SECONDS = 5
STATUS_COMMAND = '~M601 S1'
PRINT_JOB_INFO_COMMAND = '~M27'
TEMPERATURE_COMMAND = '~M105'

STATUS_REPLY_REGEX = re.compile(r'CMD M27 Received.\r\n\w+ printing byte (\d+)/(\d+)\r\n(.*?)ok\r\n')
TEMPERATURE_REPLY_REGEX = re.compile(r'CMD M105 Received.\r\nT0:(\d+)\W*/(\d+) B:(\d+)\W*/(\d+)\r\n(.*?)ok\r\n')


class PrinterStatus(TypedDict, total=False):
    online: Required[bool]
    printing: bool
    progress: float
    bed_temperature: int
    desired_bed_temperature: int
    nozzle_temperature: int
    desired_nozzle_temperature: int


@asynccontextmanager
async def _connection(ip: str, port: int, timeout: float):
    """Use one deadline for connecting, exchanging messages and closing."""
    async with asyncio.timeout(timeout):
        reader, writer = await asyncio.open_connection(ip, port)
        try:
            yield reader, writer
        finally:
            writer.close()
            # A timeout or unload already cancelled the operation. Do not
            # let a stalled peer extend that deadline while closing.
            if not asyncio.current_task().cancelling():
                with suppress(OSError):
                    await writer.wait_closed()


async def send_msg(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter, payload: str
) -> str:
    writer.write(f"{payload}\r\n".encode())
    await writer.drain()
    result = await reader.read(BUFFER_SIZE)
    if not result:
        raise ConnectionError("Printer disconnected")
    return result.decode()


def parse_data(response: PrinterStatus, print_job_info: str, temperature_info: str) -> PrinterStatus:
    print_job_info_match = STATUS_REPLY_REGEX.match(print_job_info)
    if print_job_info_match:
        # For Guider 2s the number needs to be divided by 10
        progress10x = int(print_job_info_match.group(1))
        response['progress'] = float(progress10x/10)
    temperature_match = TEMPERATURE_REPLY_REGEX.match(temperature_info)
    if temperature_match:
        # Printer is printing if desired temperatures are greater than zero. If not, it's paused.
        desired_nozzle_temperature = int(temperature_match.group(2))
        desired_bed_temperature = int(temperature_match.group(4))
        response['printing'] = bool(desired_nozzle_temperature and desired_bed_temperature)
        response['nozzle_temperature'] = int(temperature_match.group(1))
        response['desired_nozzle_temperature'] = desired_nozzle_temperature
        response['bed_temperature'] = int(temperature_match.group(3))
        response['desired_bed_temperature'] = desired_bed_temperature
    return response


async def get_print_job_status(
    ip: str, port: int, *, timeout: float = TIMEOUT_SECONDS
) -> PrinterStatus:
    """Treat an unreachable printer as a normal offline reading."""
    try:
        async with _connection(ip, port, timeout) as (reader, writer):
            await send_msg(reader, writer, STATUS_COMMAND)
            job = await send_msg(reader, writer, PRINT_JOB_INFO_COMMAND)
            temperature = await send_msg(reader, writer, TEMPERATURE_COMMAND)
    except (OSError, UnicodeDecodeError) as err:
        logger.debug("Status request failed (%s)", type(err).__name__)
        return {"online": False}
    return parse_data({"online": True}, job, temperature)


async def send_printer_command(ip: str, port: int, command: str) -> bool:
    """Send a single control command without retrying it."""
    payload = command if command.startswith("~") else f"~{command}"
    try:
        async with _connection(ip, port, TIMEOUT_SECONDS) as (reader, writer):
            await send_msg(reader, writer, payload)
    except (OSError, UnicodeDecodeError) as err:
        logger.debug("Printer command failed (%s)", type(err).__name__)
        return False
    return True


if __name__ == '__main__':
    status = asyncio.run(get_print_job_status(os.environ['PRINTER_IP'], 8899))
    print(status)
