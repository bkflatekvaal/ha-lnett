"""Data coordinator for Lnett Tariff."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, time, timedelta, timezone
import logging
from zoneinfo import ZoneInfo

from aiohttp import ClientError
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SOURCE_URL
from .parser import TariffData, parse_tariffs

_LOGGER = logging.getLogger(__name__)
_LNETT_TIME_ZONE = ZoneInfo("Europe/Oslo")
_RETRY_INTERVAL = timedelta(minutes=15)


class LnettDataUpdateCoordinator(DataUpdateCoordinator[TariffData]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=None,
        )
        self._running = False
        self._cancel_update: Callable[[], None] | None = None
        self._refresh_task: asyncio.Task | None = None

    @callback
    def async_start(self) -> None:
        """Start daily updates after successful config entry setup."""
        if not self._running:
            self._running = True
            self._async_schedule_next_update()

    @callback
    def async_stop(self) -> None:
        """Cancel the timer and its in-flight request on unload."""
        self._running = False
        if self._cancel_update is not None:
            self._cancel_update()
            self._cancel_update = None
        if self._refresh_task is not None:
            self._refresh_task.cancel()

    async def async_shutdown(self) -> None:
        """Also stop our timer when HA shuts down the coordinator."""
        self.async_stop()
        await super().async_shutdown()

    @callback
    def _async_schedule_next_update(self) -> None:
        """Use calendar midnight, not a fixed 24-hour duration."""
        now = dt_util.utcnow()
        tomorrow = now.astimezone(_LNETT_TIME_ZONE).date() + timedelta(days=1)
        next_update = datetime.combine(
            tomorrow, time.min, tzinfo=_LNETT_TIME_ZONE
        ).astimezone(timezone.utc)
        if not self.last_update_success:
            next_update = min(next_update, now + _RETRY_INTERVAL)
        self._cancel_update = async_track_point_in_utc_time(
            self.hass, self._async_scheduled_refresh, next_update
        )

    async def _async_scheduled_refresh(self, _now: datetime) -> None:
        """Refresh through the coordinator so failed updates retain old data."""
        self._cancel_update = None
        if not self._running or self.hass.is_stopping:
            return
        self._refresh_task = asyncio.current_task()
        try:
            await self.async_refresh()
        finally:
            self._refresh_task = None
            if self._running and not self.hass.is_stopping:
                self._async_schedule_next_update()

    async def _async_update_data(self) -> TariffData:
        session = async_get_clientsession(self.hass)
        try:
            async with session.get(
                SOURCE_URL,
                timeout=30,
                headers={"User-Agent": "Home Assistant Lnett Tariff integration"},
            ) as response:
                response.raise_for_status()
                html = await response.text()
            return parse_tariffs(
                html, as_of=dt_util.utcnow().astimezone(_LNETT_TIME_ZONE).date()
            )
        except (ClientError, TimeoutError, ValueError) as err:
            raise UpdateFailed(f"Unable to update Lnett tariff data: {err}") from err
