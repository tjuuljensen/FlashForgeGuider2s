"""Exercise the real HA lifecycle with simulated printer responses."""

import asyncio
import logging
from datetime import timedelta
from unittest.mock import AsyncMock, call

import pytest
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

import custom_components.flashforge_guider2s as integration
from custom_components.flashforge_guider2s import button, protocol, sensor
from custom_components.flashforge_guider2s.const import DOMAIN

pytestmark = pytest.mark.asyncio
IP = "192.0.2.1"
STATE = "sensor.flashforge_guider_2s_state"
PROGRESS = "sensor.flashforge_guider_2s_progress"
ONLINE = "binary_sensor.flashforge_guider_2s_online"
PRINTING = {"online": True, "printing": True, "progress": 37.5, "bed_temperature": 56}
CONTROLS = {"pause": "M25", "resume": "M24", "stop": "M0", "emergency_stop": "M112"}


def add_entry(hass, ip=IP, options=None):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"ip_address": ip, "port": 8899, "scan_interval": 60},
        options=options or {},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def status(monkeypatch):
    mock = AsyncMock(return_value={"online": False})
    monkeypatch.setattr(sensor, "get_print_job_status", mock)
    return mock


async def test_setup_without_printer_response(hass, status, caplog):
    """No connection response is required for HA or any platform to finish."""
    started = asyncio.Event()
    release = asyncio.Event()

    async def blocked(*args, **kwargs):
        started.set()
        await release.wait()
        return PRINTING

    status.side_effect = blocked
    caplog.set_level(logging.DEBUG, logger=integration.__name__)
    entry = add_entry(hass)
    try:
        async with asyncio.timeout(5):
            assert await hass.config_entries.async_setup(entry.entry_id)
            await hass.async_block_till_done(wait_background_tasks=False)
            await started.wait()
        status.assert_awaited_once_with(IP, 8899, timeout=2)
        assert hass.states.get(STATE).state == "offline"
        assert hass.states.get(PROGRESS).state == "unavailable"
        assert hass.states.get(ONLINE).state == "off"
        registry = er.async_get(hass)
        entities = er.async_entries_for_config_entry(registry, entry.entry_id)
        expected = {STATE, PROGRESS, ONLINE, "camera.flashforge_guider_2s_camera"}
        expected.update(f"button.flashforge_guider_2s_{key}" for key in CONTROLS)
        assert {entity.entity_id for entity in entities} == expected
        for entity in entities:
            suffix = entity.entity_id.split("flashforge_guider_2s_")[1]
            assert entity.unique_id == f"{DOMAIN}_{IP}_{suffix}"
        assert "Setup complete in" in caplog.text
        assert "Initial refresh completed" not in caplog.text
    finally:
        release.set()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(STATE).state == "printing"
    assert hass.states.get(PROGRESS).state == "37.5"
    assert hass.states.get(ONLINE).state == "on"
    assert hass.states.get(ONLINE).attributes["bed_temperature"] == 56
    assert "Initial refresh completed" in caplog.text
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_recovery_and_polling(hass, status):
    entry = add_entry(hass, options={"scan_interval": 30})
    status.side_effect = [{"online": False}, PRINTING, {"online": False}, {"online": True}]
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert status.await_count == 1
    assert hass.states.get(STATE).state == "offline"
    now = dt_util.utcnow()
    async_fire_time_changed(hass, now + timedelta(seconds=31))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert status.await_count == 2
    status.assert_awaited_with(IP, 8899, timeout=5)
    assert hass.states.get(ONLINE).state == "on"
    assert hass.states.get(STATE).state == "printing"
    async_fire_time_changed(hass, now + timedelta(seconds=62))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(ONLINE).state == "off"
    assert hass.states.get(PROGRESS).state == "unavailable"
    assert "bed_temperature" not in hass.states.get(STATE).attributes
    await hass.services.async_call(DOMAIN, "refresh", {"ip_address": IP}, blocking=True)
    assert hass.states.get(STATE).state == "online"
    assert status.await_count == 4
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_unload_during_probe_and_reload(hass, status):
    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def blocked(*args, **kwargs):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    status.side_effect = blocked
    entry = add_entry(hass)
    async with asyncio.timeout(5):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await started.wait()
        assert await hass.config_entries.async_unload(entry.entry_id)
        await cancelled.wait()
    assert entry.entry_id not in hass.data[DOMAIN]
    status.side_effect = None
    status.return_value = PRINTING
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert status.await_count == 2
    assert hass.states.get(STATE).state == "printing"
    assert len(er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)) == 8
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_controls_and_ip_filter(hass, status, monkeypatch):
    send = AsyncMock(return_value=True)
    monkeypatch.setattr(integration, "send_printer_command", send)
    monkeypatch.setattr(button, "send_printer_command", send)
    first = add_entry(hass)
    second = add_entry(hass, "192.0.2.2", {"port": 9000})
    assert await hass.config_entries.async_setup(first.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    send.assert_not_awaited()
    assert set(hass.services.async_services()[DOMAIN]) == {
        *CONTROLS, "refresh", "set_nozzle_temperature", "set_bed_temperature"
    }
    for key, command in CONTROLS.items():
        await hass.services.async_call(DOMAIN, key, {"ip_address": IP}, blocking=True)
        send.assert_awaited_once_with(IP, 8899, command)
        send.reset_mock()
        await hass.services.async_call(
            "button", "press", {"entity_id": f"button.flashforge_guider_2s_{key}"}, blocking=True
        )
        send.assert_awaited_once_with(IP, 8899, command)
        send.reset_mock()
    for key, command in (("nozzle", "M104"), ("bed", "M140")):
        await hass.services.async_call(
            DOMAIN, f"set_{key}_temperature", {"temperature": "0"}, blocking=True
        )
        assert send.await_args_list == [
            call(IP, 8899, f"{command} S0"), call("192.0.2.2", 9000, f"{command} S0")
        ]
        send.reset_mock()
    assert await hass.config_entries.async_unload(first.entry_id)
    await hass.services.async_call(DOMAIN, "pause", {}, blocking=True)
    send.assert_awaited_once_with("192.0.2.2", 9000, "M25")
    assert await hass.config_entries.async_unload(second.entry_id)


async def test_change_scan_interval(hass, status):
    entry = add_entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    assert flow["type"] == "form"
    result = await hass.config_entries.options.async_configure(
        flow["flow_id"], user_input={"scan_interval": 45}
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done(wait_background_tasks=True)
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    assert coordinator.update_interval == timedelta(seconds=45)
    assert status.await_count == 2
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_offline_deadline_and_manual_recovery(hass, monkeypatch, caplog):
    """Keep the real coordinator and protocol, replacing only the socket."""
    started = asyncio.Event()
    reader = AsyncMock(spec=asyncio.StreamReader)
    writer = AsyncMock(spec=asyncio.StreamWriter)

    async def stalled_connection(*args):
        started.set()
        await asyncio.Event().wait()

    connect = AsyncMock(side_effect=stalled_connection)
    monkeypatch.setattr(protocol.asyncio, "open_connection", connect)
    caplog.set_level(logging.DEBUG, logger=integration.__name__)
    entry = add_entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await started.wait()
    await hass.async_block_till_done(wait_background_tasks=False)
    assert "Initial refresh completed" not in caplog.text
    async with asyncio.timeout(4):
        await hass.async_block_till_done(wait_background_tasks=True)
    assert "Status request failed (TimeoutError)" in caplog.text
    assert "Initial refresh completed" in caplog.text
    assert hass.states.get(STATE).state == "offline"
    assert hass.states.get(ONLINE).state == "off"
    connect.assert_awaited_once_with(IP, 8899)

    connect.side_effect = None
    connect.return_value = (reader, writer)
    reader.read.side_effect = [
        b"ok\r\n",
        b"CMD M27 Received.\r\nSD printing byte 10/1000\r\nok\r\n",
        b"CMD M105 Received.\r\nT0:25/0 B:24/0\r\nok\r\n",
    ]
    await hass.services.async_call(DOMAIN, "refresh", {}, blocking=True)
    assert hass.states.get(STATE).state == "online"
    assert hass.states.get(ONLINE).state == "on"
    assert hass.states.get(PROGRESS).state == "1.0"
    assert "Scheduled or requested refresh completed" in caplog.text
    assert connect.await_count == 2
    assert await hass.config_entries.async_unload(entry.entry_id)
