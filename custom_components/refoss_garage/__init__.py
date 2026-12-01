"""Refoss Garage: local control of Refoss/Meross garage door openers."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_KEY, CONF_MAC, CONF_UUID, DOMAIN, SCAN_INTERVAL
from .device import DeviceError, GarageDevice, find_ip_by_mac

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.COVER]

type RefossGarageConfigEntry = ConfigEntry["RefossGarageCoordinator"]


class RefossGarageCoordinator(DataUpdateCoordinator[bool]):
    """Polls the opener for its open/closed state."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} {entry.title}",
            update_interval=timedelta(seconds=SCAN_INTERVAL),
            config_entry=entry,
        )
        self.entry = entry
        self.device = GarageDevice(
            async_get_clientsession(hass),
            entry.data[CONF_HOST],
            entry.data[CONF_KEY],
            entry.data[CONF_UUID],
        )
        self.info: dict = {}

    async def _async_setup(self) -> None:
        try:
            self.info = await self.device.info()
        except DeviceError:
            await self._rediscover()
            self.info = await self.device.info()

    async def _rediscover(self) -> bool:
        """If the opener moved to a new IP, find it again by MAC."""
        ip = await self.hass.async_add_executor_job(find_ip_by_mac, self.entry.data[CONF_MAC])
        if ip and ip != self.device.host:
            _LOGGER.info("Refoss opener moved from %s to %s", self.device.host, ip)
            self.device.host = ip
            self.hass.config_entries.async_update_entry(
                self.entry, data={**self.entry.data, CONF_HOST: ip}
            )
            return True
        return False

    async def _async_update_data(self) -> bool:
        try:
            return await self.device.is_open()
        except DeviceError as err:
            if await self._rediscover():
                try:
                    return await self.device.is_open()
                except DeviceError:
                    pass
            raise UpdateFailed(str(err)) from err


async def async_setup_entry(hass: HomeAssistant, entry: RefossGarageConfigEntry) -> bool:
    coordinator = RefossGarageCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RefossGarageConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
