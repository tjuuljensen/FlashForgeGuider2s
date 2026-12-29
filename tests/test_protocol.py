"""Check wire commands and socket cleanup without connecting to a printer."""

import asyncio
from unittest.mock import AsyncMock, Mock, call

import pytest

from custom_components.flashforge_guider2s import protocol

pytestmark = pytest.mark.asyncio
ADDRESS = ("192.0.2.1", 8899)


@pytest.fixture
def connection(monkeypatch):
    reader = AsyncMock(spec=asyncio.StreamReader)
    writer = Mock(spec=asyncio.StreamWriter)
    connect = AsyncMock(return_value=(reader, writer))
    monkeypatch.setattr(asyncio, "open_connection", connect)
    return connect, reader, writer


async def test_job_status(connection):
    connect, reader, writer = connection
    reader.read.side_effect = [
        b"ok\r\n",
        b"CMD M27 Received.\r\nSD printing byte 375/1000\r\nok\r\n",
        b"CMD M105 Received.\r\nT0:195/200 B:56/60\r\nok\r\n",
    ]
    assert await protocol.get_print_job_status(*ADDRESS) == {
        "online": True, "printing": True, "progress": 37.5,
        "nozzle_temperature": 195, "desired_nozzle_temperature": 200,
        "bed_temperature": 56, "desired_bed_temperature": 60,
    }
    connect.assert_awaited_once_with(*ADDRESS)
    assert writer.write.call_args_list == [
        call(b"~M601 S1\r\n"), call(b"~M27\r\n"), call(b"~M105\r\n")
    ]
    writer.close.assert_called_once()
    writer.wait_closed.assert_awaited_once()


@pytest.mark.parametrize("reply", [b"", b"\xff", ConnectionResetError()])
async def test_disconnect(connection, reply):
    _, reader, writer = connection
    reader.read.side_effect = [b"ok", reply]
    assert await protocol.get_print_job_status(*ADDRESS) == {"online": False}
    writer.close.assert_called_once()


@pytest.mark.parametrize("stage", ["connect", "drain", "read", "close"])
async def test_status_timeout(connection, stage):
    connect, reader, writer = connection
    reader.read.return_value = b"ok"

    async def hang(*args):
        await asyncio.Event().wait()

    operation = {"connect": connect, "drain": writer.drain,
                 "read": reader.read, "close": writer.wait_closed}[stage]
    operation.side_effect = hang
    async with asyncio.timeout(1):
        assert await protocol.get_print_job_status(*ADDRESS, timeout=0.02) == {"online": False}
    operation.assert_awaited_once()
    assert writer.close.call_count == int(stage != "connect")


async def test_cancellation(connection):
    _, reader, writer = connection
    started = asyncio.Event()

    async def hang(*args):
        started.set()
        await asyncio.Event().wait()

    reader.read.side_effect = hang
    task = asyncio.create_task(protocol.get_print_job_status(*ADDRESS))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    writer.close.assert_called_once()


@pytest.mark.parametrize("command", ["M25", "~M25"])
async def test_control_prefix(connection, command):
    _, reader, writer = connection
    reader.read.return_value = b"ok"
    assert await protocol.send_printer_command(*ADDRESS, command)
    writer.write.assert_called_once_with(b"~M25\r\n")
    writer.close.assert_called_once()


async def test_control_timeout_without_retry(connection, monkeypatch):
    connect, reader, writer = connection
    monkeypatch.setattr(protocol, "TIMEOUT_SECONDS", 0.02)

    async def hang(*args):
        await asyncio.Event().wait()

    reader.read.side_effect = hang
    async with asyncio.timeout(1):
        assert not await protocol.send_printer_command(*ADDRESS, "M25")
    connect.assert_awaited_once()
    writer.write.assert_called_once_with(b"~M25\r\n")
    writer.close.assert_called_once()
