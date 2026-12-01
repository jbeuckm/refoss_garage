"""Minimal Refoss cloud client: sign in, list devices, sign out.

Only used during setup to obtain the account key and the device list.
The password is never stored; the session is signed out afterwards.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import string
import time
from typing import Any

import aiohttp

from .const import API_SECRET, APP_TYPE, APP_VERSION, REGIONS, VENDOR


class RefossCloudError(Exception):
    """Generic cloud failure."""


class RefossAuthError(RefossCloudError):
    """Wrong email or password."""


class RefossMfaRequired(RefossCloudError):
    """The account needs a one-time code."""


class RefossMfaInvalid(RefossCloudError):
    """The one-time code was wrong."""


def _md5(value: str) -> str:
    return hashlib.md5(value.encode("utf-8")).hexdigest()


def _envelope(params: dict[str, Any]) -> dict[str, Any]:
    encoded = base64.b64encode(
        json.dumps(params, separators=(",", ":"), ensure_ascii=False).encode()
    ).decode("ascii")
    timestamp = int(time.time() * 1000)
    nonce = "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(16))
    return {
        "params": encoded,
        "sign": _md5(API_SECRET + str(timestamp) + nonce + encoded),
        "timestamp": timestamp,
        "nonce": nonce,
    }


class RefossCloud:
    """Talks to the Refoss cloud API."""

    def __init__(self, session: aiohttp.ClientSession, region: str = "auto") -> None:
        self._session = session
        self.base_url = REGIONS.get(region, REGIONS["auto"])
        self.token: str | None = None
        self.key: str | None = None
        self.user_id: str | None = None

    async def _post(self, base_url: str, path: str, params: dict, redirects: int = 2) -> Any:
        headers = {
            "Content-Type": "application/json",
            "AppVersion": APP_VERSION,
            "AppType": APP_TYPE,
            "AppLanguage": "EN",
            "vender": VENDOR,
            "User-Agent": f"Refoss/{APP_VERSION}",
        }
        if self.token:
            headers["Authorization"] = "Basic " + self.token
        try:
            async with self._session.post(
                base_url + path,
                headers=headers,
                json=_envelope(params),
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp:
                if resp.status in (401, 403):
                    raise RefossAuthError(f"HTTP {resp.status}")
                if resp.status != 200:
                    raise RefossCloudError(f"HTTP {resp.status}")
                data = json.loads(await resp.text())
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise RefossCloudError(str(err)) from err

        status = str(data.get("apiStatus", 0))
        inner = data.get("data") if isinstance(data.get("data"), dict) else {}
        if status in ("0", "None"):
            return data.get("data", data)
        # 1030: the account lives in another region; retry there.
        if status == "1030" and inner.get("domain") and redirects > 0:
            self.base_url = inner["domain"].rstrip("/")
            return await self._post(self.base_url, path, params, redirects - 1)
        if status == "1033":
            raise RefossMfaRequired(str(data.get("info")))
        if status == "1032":
            raise RefossMfaInvalid(str(data.get("info")))
        if path.endswith("/signIn"):
            raise RefossAuthError(f"{status}: {data.get('info')}")
        raise RefossCloudError(f"{status}: {data.get('info')}")

    async def sign_in(self, email: str, password: str, mfa_code: str | None = None) -> None:
        params = {
            "email": email,
            "password": _md5(password),
            "encryption": 1,
            "agree": 1,
        }
        if mfa_code:
            params["mfaCode"] = mfa_code.strip()
        data = await self._post(self.base_url, "/v1/Auth/signIn", params)
        self.token = str(data["token"])
        self.key = str(data["key"])
        self.user_id = str(data["userid"])
        if data.get("domain"):
            self.base_url = str(data["domain"]).rstrip("/")

    async def devices(self) -> list[dict[str, Any]]:
        data = await self._post(self.base_url, "/v1/Device/devList", {})
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            for name in ("list", "devices", "deviceList", "devList"):
                if isinstance(data.get(name), list):
                    return data[name]
        return []

    async def sign_out(self) -> None:
        if not self.token:
            return
        try:
            await self._post(self.base_url, "/v1/Profile/Logout", {})
        except RefossCloudError:
            pass
        self.token = None
