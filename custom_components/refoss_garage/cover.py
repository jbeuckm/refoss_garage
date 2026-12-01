"""Garage door cover entity."""

from __future__ import annotations

import time
from typing import Any

from homeassistant.components.cover import (
    CoverDeviceClass,
    CoverEntity,
    CoverEntityFeature,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import RefossGarageConfigEntry, RefossGarageCoordinator
from .const import CONF_DEVICE_TYPE, CONF_MAC, CONF_UUID, DOMAIN, TRAVEL_TIME
from .device import DeviceError


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RefossGarageConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([RefossGarageDoor(entry.runtime_data)])


class RefossGarageDoor(CoordinatorEntity[RefossGarageCoordinator], CoverEntity):
    """A Refoss/Meross garage door opener."""

    _attr_device_class = CoverDeviceClass.GARAGE
    _attr_supported_features = CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE
    _attr_has_entity_name = True
    _attr_name = None

    def __init__(self, coordinator: RefossGarageCoordinator) -> None:
        super().__init__(coordinator)
        data = coordinator.entry.data
        self._attr_unique_id = f"{data[CONF_UUID]}_garage"
        system = coordinator.info.get("system", {})
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, data[CONF_UUID])},
            connections={(CONNECTION_NETWORK_MAC, data[CONF_MAC])},
            name=data.get(CONF_NAME) or "Garage Door",
            manufacturer="Refoss",
            model=str(data.get(CONF_DEVICE_TYPE) or system.get("hardware", {}).get("type", "")).upper(),
            sw_version=system.get("firmware", {}).get("version"),
            hw_version=system.get("hardware", {}).get("version"),
        )
        # (target_open, deadline) while a command is in flight
        self._moving: tuple[bool, float] | None = None

    def _moving_to(self) -> bool | None:
        if self._moving is None:
            return None
        target, deadline = self._moving
        if time.monotonic() > deadline or self.coordinator.data == target:
            self._moving = None
            return None
        return target

    @property
    def is_closed(self) -> bool | None:
        if self.coordinator.data is None:
            return None
        return not self.coordinator.data

    @property
    def is_opening(self) -> bool:
        return self._moving_to() is True

    @property
    def is_closing(self) -> bool:
        return self._moving_to() is False

    async def _command(self, open_: bool) -> None:
        try:
            await self.coordinator.device.set_open(open_)
        except DeviceError as err:
            raise HomeAssistantError(f"Garage door did not accept the command: {err}") from err
        self._moving = (open_, time.monotonic() + TRAVEL_TIME)
        self.async_write_ha_state()
        await self.coordinator.async_request_refresh()

    async def async_open_cover(self, **kwargs: Any) -> None:
        await self._command(True)

    async def async_close_cover(self, **kwargs: Any) -> None:
        await self._command(False)

    @callback
    def _handle_coordinator_update(self) -> None:
        self._moving_to()
        super()._handle_coordinator_update()
