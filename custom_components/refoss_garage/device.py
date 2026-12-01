"""Local HTTP client for Refoss/Meross garage door openers."""

from __future__ import annotations

import hashlib
import json
import time
import uuid as uuidlib
from typing import Any

import aiohttp


class DeviceError(Exception):
    """The device did not answer or rejected the request."""


class GarageDevice:
    """Signs and sends requests to the opener's /config endpoint."""

    def __init__(self, session: aiohttp.ClientSession, host: str, key: str, device_uuid: str = "") -> None:
        self._session = session
        self.host = host
        self._key = key
        self.uuid = device_uuid

    async def request(self, namespace: str, method: str = "GET", payload: dict | None = None) -> dict[str, Any]:
        message_id = uuidlib.uuid4().hex
        timestamp = int(time.time())
        body = {
            "header": {
                "from": f"http://{self.host}/config",
                "messageId": message_id,
                "method": method,
                "namespace": namespace,
                "payloadVersion": 1,
                "sign": hashlib.md5(f"{message_id}{self._key}{timestamp}".encode()).hexdigest(),
                "timestamp": timestamp,
            },
            "payload": payload if payload is not None else {},
        }
        try:
            async with self._session.post(
                f"http://{self.host}/config",
                json=body,
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                data = json.loads(await resp.text())
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise DeviceError(f"{self.host}: {err}") from err
        header = data.get("header", {})
        if header.get("method") == "ERROR":
            raise DeviceError(f"{namespace}: {data.get('payload')}")
        return data.get("payload", {})

    async def info(self) -> dict[str, Any]:
        """Hardware/firmware details and current door digest."""
        payload = await self.request("Appliance.System.All")
        return payload.get("all", {})

    async def is_open(self, channel: int = 0) -> bool:
        payload = await self.request(
            "Appliance.GarageDoor.State", "GET", {"state": [{"channel": channel}]}
        )
        state = payload.get("state")
        if isinstance(state, list):
            state = next((s for s in state if s.get("channel", 0) == channel), state[0] if state else {})
        return bool(state.get("open"))

    async def set_open(self, open_: bool, channel: int = 0) -> None:
        await self.request(
            "Appliance.GarageDoor.State",
            "SET",
            {"state": {"channel": channel, "open": 1 if open_ else 0, "uuid": self.uuid}},
        )


def mac_from_uuid(device_uuid: str) -> str:
    """Meross/Refoss device UUIDs end with the Wi-Fi MAC address."""
    raw = device_uuid[-12:].lower()
    return ":".join(raw[i : i + 2] for i in range(0, 12, 2))


def find_ip_by_mac(mac: str) -> str | None:
    """Look up a MAC in the host's ARP table (works with host networking)."""
    try:
        with open("/proc/net/arp", encoding="ascii") as fh:
            next(fh)
            for line in fh:
                parts = line.split()
                if len(parts) >= 4 and parts[3].lower() == mac.lower() and parts[2] != "0x0":
                    return parts[0]
    except OSError:
        pass
    return None
