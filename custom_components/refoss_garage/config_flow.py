"""Config flow: Refoss login → pick garage opener → confirm local address."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_EMAIL, CONF_HOST, CONF_NAME, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .cloud import (
    RefossAuthError,
    RefossCloud,
    RefossCloudError,
    RefossMfaInvalid,
    RefossMfaRequired,
)
from .const import (
    CONF_DEVICE_TYPE,
    CONF_KEY,
    CONF_MAC,
    CONF_REGION,
    CONF_USER_ID,
    CONF_UUID,
    DOMAIN,
    GARAGE_TYPES,
    REGIONS,
)
from .device import DeviceError, GarageDevice, find_ip_by_mac, mac_from_uuid

_LOGGER = logging.getLogger(__name__)

CONF_MFA = "mfa_code"
CONF_DEVICE = "device"


class RefossGarageConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Refoss Garage."""

    VERSION = 1

    def __init__(self) -> None:
        self._region = "auto"
        self._email = ""
        self._password = ""
        self._key = ""
        self._user_id = ""
        self._devices: dict[str, dict[str, Any]] = {}
        self._device: dict[str, Any] = {}

    async def _login(self, mfa_code: str | None = None) -> None:
        cloud = RefossCloud(async_get_clientsession(self.hass), self._region)
        try:
            await cloud.sign_in(self._email, self._password, mfa_code)
            devices = await cloud.devices()
        finally:
            await cloud.sign_out()
        self._key = cloud.key or ""
        self._user_id = cloud.user_id or ""
        # Drop the password as soon as the key is in hand.
        self._password = ""
        self._devices = {
            d["uuid"]: d
            for d in devices
            if d.get("uuid") and str(d.get("deviceType", "")).lower() in GARAGE_TYPES
        }

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._region = user_input[CONF_REGION]
            self._email = user_input[CONF_EMAIL].strip()
            self._password = user_input[CONF_PASSWORD]
            try:
                await self._login()
            except RefossMfaRequired:
                return await self.async_step_mfa()
            except RefossAuthError as err:
                _LOGGER.warning("Refoss sign-in rejected: %s", err)
                errors["base"] = "invalid_auth"
            except RefossCloudError as err:
                _LOGGER.warning("Refoss cloud error: %s", err)
                errors["base"] = "cannot_connect"
            else:
                return await self.async_step_pick()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_REGION, default=self._region): SelectSelector(
                        SelectSelectorConfig(
                            options=list(REGIONS),
                            translation_key="region",
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    ),
                    vol.Required(CONF_EMAIL, default=self._email): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.EMAIL, autocomplete="username")
                    ),
                    vol.Required(CONF_PASSWORD): TextSelector(
                        TextSelectorConfig(
                            type=TextSelectorType.PASSWORD, autocomplete="current-password"
                        )
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_mfa(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                await self._login(user_input[CONF_MFA])
            except RefossMfaInvalid:
                errors["base"] = "invalid_mfa"
            except RefossCloudError:
                errors["base"] = "cannot_connect"
            else:
                return await self.async_step_pick()
        return self.async_show_form(
            step_id="mfa",
            data_schema=vol.Schema({vol.Required(CONF_MFA): str}),
            errors=errors,
        )

    async def async_step_pick(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if not self._devices:
            return self.async_abort(reason="no_devices")
        if user_input is None and len(self._devices) == 1:
            user_input = {CONF_DEVICE: next(iter(self._devices))}
        if user_input is not None:
            self._device = self._devices[user_input[CONF_DEVICE]]
            await self.async_set_unique_id(self._device["uuid"])
            self._abort_if_unique_id_configured()
            return await self.async_step_host()
        options = {
            u: f"{d.get('devName') or d.get('deviceType')} ({d.get('deviceType')})"
            for u, d in self._devices.items()
        }
        return self.async_show_form(
            step_id="pick",
            data_schema=vol.Schema({vol.Required(CONF_DEVICE): vol.In(options)}),
        )

    async def async_step_host(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        device_uuid = self._device["uuid"]
        mac = mac_from_uuid(device_uuid)
        name = self._device.get("devName") or "Garage Door"
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            device = GarageDevice(async_get_clientsession(self.hass), host, self._key, device_uuid)
            try:
                info = await device.info()
            except DeviceError as err:
                _LOGGER.warning("Could not reach opener at %s: %s", host, err)
                errors["base"] = "cannot_reach_device"
            else:
                hw = info.get("system", {}).get("hardware", {})
                if hw.get("uuid") and hw["uuid"] != device_uuid:
                    errors["base"] = "wrong_device"
                else:
                    return self.async_create_entry(
                        title=name,
                        data={
                            CONF_HOST: host,
                            CONF_KEY: self._key,
                            CONF_USER_ID: self._user_id,
                            CONF_UUID: device_uuid,
                            CONF_MAC: mac,
                            CONF_NAME: name,
                            CONF_DEVICE_TYPE: self._device.get("deviceType"),
                            CONF_REGION: self._region,
                        },
                    )
        suggested = (
            user_input[CONF_HOST]
            if user_input
            else await self.hass.async_add_executor_job(find_ip_by_mac, mac) or ""
        )
        return self.async_show_form(
            step_id="host",
            data_schema=vol.Schema({vol.Required(CONF_HOST, default=suggested): str}),
            description_placeholders={"name": name, "mac": mac},
            errors=errors,
        )
