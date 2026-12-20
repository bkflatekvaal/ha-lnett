"""Coordinator regressions with real HA refresh/error handling and a fake clock.

Install requirements-test.txt before running these tests. Only HTTP and timer
registration are replaced; the DataUpdateCoordinator itself is not stubbed.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp import ClientError
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
import pytest
import pytest_asyncio

from custom_components import lnett
from custom_components.lnett import coordinator as module


def utc(value):
    return datetime.fromisoformat(value).astimezone(timezone.utc)


@pytest_asyncio.fixture
async def env(tmp_path, monkeypatch):
    hass = HomeAssistant(str(tmp_path))
    clock = SimpleNamespace(now=utc("2026-12-31T12:00:00+00:00"))
    monkeypatch.setattr(module.dt_util, "utcnow", lambda: clock.now)
    timers = []

    def track(_hass, action, when):
        timer = SimpleNamespace(action=action, when=when, cancelled=False)
        timers.append(timer)

        def cancel():
            timer.cancelled = True

        return cancel

    monkeypatch.setattr(module, "async_track_point_in_utc_time", track)
    html = (Path(__file__).parent / "fixtures/lnett_2026.html").read_text(
        encoding="utf-8"
    )
    # Publish both lists, with the future list first.
    future = html.replace("01.01.2026", "01.01.2027").replace(
        ">32 \u00f8re/kWh", ">34,50 \u00f8re/kWh"
    )
    response = MagicMock()
    response.text = AsyncMock(return_value=future + html)
    request = MagicMock()
    request.__aenter__ = AsyncMock(return_value=response)
    session = MagicMock()
    session.get.return_value = request
    monkeypatch.setattr(module, "async_get_clientsession", lambda _hass: session)
    entry = MagicMock()
    entry.state = ConfigEntryState.SETUP_IN_PROGRESS
    entry.pref_disable_polling = False
    coord = module.LnettDataUpdateCoordinator(hass, entry)
    yield SimpleNamespace(
        hass=hass, clock=clock, timers=timers, response=response,
        request=request, session=session, coord=coord,
    )
    coord.async_stop()
    await asyncio.sleep(0)
    await coord.async_shutdown()


async def fire(env):
    timer = env.timers[-1]
    assert not timer.cancelled
    env.clock.now = timer.when
    await timer.action(timer.when)


@pytest.mark.asyncio
@pytest.mark.parametrize(("now", "expected"), [
    ("2026-12-31T12:00:00+00:00", "2026-12-31T23:00:00+00:00"),
    ("2027-07-01T10:00:00+00:00", "2027-07-01T22:00:00+00:00"),
    # The local spring/autumn transition days last 23/25 hours.
    ("2027-03-27T23:00:00+00:00", "2027-03-28T22:00:00+00:00"),
    ("2027-10-30T22:00:00+00:00", "2027-10-31T23:00:00+00:00"),
])
async def test_next_oslo_midnight_independent_of_ha_timezone(env, now, expected):
    env.clock.now = utc(now)
    with patch.object(module.dt_util, "DEFAULT_TIME_ZONE", timezone.utc):
        await env.coord.async_config_entry_first_refresh()
        env.coord.async_start()
    assert env.coord.update_interval is None
    assert env.timers[-1].when == utc(expected)
    # Starting twice must not create another timer.
    env.coord.async_start()
    assert len(env.timers) == 1


@pytest.mark.asyncio
async def test_new_year_refresh_selects_new_list_and_rearms(env):
    await env.coord.async_config_entry_first_refresh()
    assert env.coord.data.energy_day == 32
    env.coord.async_start()
    await fire(env)
    assert env.coord.data.valid_from.isoformat() == "2027-01-01"
    assert env.coord.data.energy_day == 34.5
    assert env.timers[-1].when == utc("2027-01-01T23:00:00+00:00")
    assert env.session.get.call_count == 2


@pytest.mark.asyncio
async def test_response_crossing_midnight_uses_date_after_download(env):
    env.clock.now = utc("2026-12-31T22:59:59+00:00")
    html = env.response.text.return_value

    async def delayed_response():
        env.clock.now = utc("2026-12-31T23:00:01+00:00")
        return html

    env.response.text.side_effect = delayed_response
    await env.coord.async_config_entry_first_refresh()
    assert env.coord.data.energy_day == 34.5


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [ClientError("offline"), TimeoutError(),
                                        ValueError("bad HTML")])
async def test_failure_retains_data_retries_and_recovers(env, error):
    await env.coord.async_config_entry_first_refresh()
    previous = env.coord.data
    env.coord.async_start()
    env.response.text.side_effect = error
    await fire(env)
    assert not env.coord.last_update_success
    assert env.coord.data is previous
    assert env.timers[-1].when == env.clock.now + timedelta(minutes=15)
    # Repeated failure keeps retrying rather than postponing until tomorrow.
    await fire(env)
    assert env.timers[-1].when == env.clock.now + timedelta(minutes=15)
    env.response.text.side_effect = None
    await fire(env)
    assert env.coord.last_update_success
    assert env.coord.data.energy_day == 34.5
    assert env.timers[-1].when == utc("2027-01-01T23:00:00+00:00")


@pytest.mark.asyncio
async def test_failed_late_refresh_retries_no_later_than_midnight(env):
    await env.coord.async_config_entry_first_refresh()
    env.coord.async_start()

    async def delayed_failure():
        env.clock.now = utc("2027-01-01T22:55:00+00:00")
        raise ClientError("offline")

    env.response.text.side_effect = delayed_failure
    await fire(env)
    assert env.timers[-1].when == utc("2027-01-01T23:00:00+00:00")


@pytest.mark.asyncio
async def test_unload_cancels_timer_and_queued_callback_is_harmless(env):
    await env.coord.async_config_entry_first_refresh()
    env.coord.async_start()
    timer = env.timers[-1]
    env.coord.async_stop()
    env.coord.async_stop()
    assert timer.cancelled
    await timer.action(timer.when)
    assert env.session.get.call_count == 1
    assert len(env.timers) == 1


@pytest.mark.asyncio
async def test_unload_cancels_inflight_request_without_rearming(env):
    await env.coord.async_config_entry_first_refresh()
    env.coord.async_start()
    started = asyncio.Event()

    async def pending_response():
        started.set()
        await asyncio.Event().wait()

    env.response.text.side_effect = pending_response
    task = asyncio.create_task(fire(env))
    await asyncio.wait_for(started.wait(), timeout=1)
    env.coord.async_stop()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert len(env.timers) == 1
    assert env.coord._refresh_task is None
    assert env.request.__aexit__.await_count == 2


@pytest.mark.asyncio
async def test_setup_starts_timer_only_after_platforms_and_registers_cleanup(env):
    entry = MagicMock()
    entry.entry_id = "test"
    entry.pref_disable_polling = False
    entry.async_on_unload = MagicMock()

    async def setup_platforms(*_args):
        assert not env.timers

    env.hass.config_entries = MagicMock()
    env.hass.config_entries.async_forward_entry_setups = AsyncMock(
        side_effect=setup_platforms
    )
    with patch.object(lnett, "LnettDataUpdateCoordinator", return_value=env.coord):
        assert await lnett.async_setup_entry(env.hass, entry)
    assert len(env.timers) == 1
    entry.async_on_unload.assert_called_once_with(env.coord.async_stop)
    entry.async_on_unload.call_args.args[0]()
    assert env.timers[-1].cancelled


@pytest.mark.asyncio
async def test_polling_disabled_still_fetches_initial_data_but_has_no_timer(env):
    entry = MagicMock()
    entry.entry_id = "test"
    entry.pref_disable_polling = True
    env.hass.config_entries = MagicMock()
    env.hass.config_entries.async_forward_entry_setups = AsyncMock()
    with patch.object(lnett, "LnettDataUpdateCoordinator", return_value=env.coord):
        assert await lnett.async_setup_entry(env.hass, entry)
    assert env.coord.data.energy_day == 32
    assert not env.timers


@pytest.mark.asyncio
async def test_platform_setup_failure_does_not_start_timer(env):
    entry = MagicMock()
    entry.entry_id = "test"
    entry.pref_disable_polling = False
    env.hass.config_entries = MagicMock()
    env.hass.config_entries.async_forward_entry_setups = AsyncMock(
        side_effect=RuntimeError("platform setup failed")
    )
    with patch.object(lnett, "LnettDataUpdateCoordinator", return_value=env.coord):
        with pytest.raises(RuntimeError, match="platform setup failed"):
            await lnett.async_setup_entry(env.hass, entry)
    assert not env.timers
    entry.async_on_unload.call_args.args[0]()


@pytest.mark.asyncio
async def test_failed_first_refresh_does_not_leave_timer(env):
    from homeassistant.exceptions import ConfigEntryNotReady

    entry = MagicMock()
    env.response.text.side_effect = ClientError("offline")
    with patch.object(lnett, "LnettDataUpdateCoordinator", return_value=env.coord):
        with pytest.raises(ConfigEntryNotReady):
            await lnett.async_setup_entry(env.hass, entry)
    assert not env.timers
    entry.async_on_unload.assert_not_called()
