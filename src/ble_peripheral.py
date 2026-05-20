"""BLE peripheral for the Pi gateway.

Makes the Pi act as just-another peer on the NepLink mesh:

  * Advertises the NepLink mesh service UUID (0000fff0-…) under the name
    configured in ``CONFIG.ble_local_name``.
  * Hosts the mesh MSG characteristic (0000fff1-…) with Write + Notify.
  * Receives BitChat-style payloads written by phones (already encoded as
    JSON by the Flutter mesh service) and pipes them through the gateway's
    SOS processor — the same pipeline that handles HTTP-simulated traffic.
  * Pushes outbound broadcasts (admin announcements) by writing the JSON
    payload to the MSG characteristic and triggering a Notify so every
    subscribed phone receives it.

Heavy lift is done by `bless` (cross-platform BLE peripheral lib). On a Pi
this rides BlueZ over dbus; on macOS it uses CoreBluetooth.

If `bless` is unavailable or BLE is disabled, this module is a no-op so
the gateway still boots cleanly.
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
import uuid as _uuid
from typing import Callable, Optional

from .config import CONFIG
from .logger import get_logger

log = get_logger()

MESH_SERVICE_UUID = "0000fff0-0000-1000-8000-00805f9b34fb"
MESH_MSG_CHAR_UUID = "0000fff1-0000-1000-8000-00805f9b34fb"

MAX_NOTIFY_BYTES = 180

Dispatcher = Callable[[str, str], dict]


class BlePeripheral:
    """Run a BLE peripheral on its own asyncio thread.

    Designed to be safe to stop and restart; ``broadcast()`` is callable
    from any thread.
    """

    def __init__(self, dispatch: Dispatcher) -> None:
        self.dispatch = dispatch
        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._server = None  # bless server instance, lazy-built
        self._char_value = bytearray()
        self._running = False
        self._available = True
        try:
            import bless  # noqa: F401
        except Exception as e:
            self._available = False
            self._import_error = e

    def start(self) -> None:
        if not CONFIG.ble_peripheral_enabled:
            log.info("[ble] peripheral disabled via BLE_PERIPHERAL_ENABLED=false")
            return
        if not self._available:
            log.warning(
                "[ble] bless lib not importable (%s) — BLE peripheral skipped",
                getattr(self, "_import_error", "unknown"),
            )
            return
        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._thread_main, daemon=True, name="ble-peripheral"
        )
        self._thread.start()

    def _thread_main(self) -> None:
        try:
            self._loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self._loop)
            self._loop.run_until_complete(self._async_run())
        except Exception:
            log.exception("[ble] peripheral thread crashed")

    async def _async_run(self) -> None:
        from bless import (  # type: ignore
            BlessServer,
            BlessGATTCharacteristic,
            GATTCharacteristicProperties,
            GATTAttributePermissions,
        )

        self._BlessGATTCharacteristic = BlessGATTCharacteristic
        props = (
            GATTCharacteristicProperties.read
            | GATTCharacteristicProperties.write
            | GATTCharacteristicProperties.write_without_response
            | GATTCharacteristicProperties.notify
        )
        perms = (
            GATTAttributePermissions.readable
            | GATTAttributePermissions.writeable
        )

        server = BlessServer(name=CONFIG.ble_local_name, loop=self._loop)
        server.read_request_func = self._on_read
        server.write_request_func = self._on_write

        await server.add_new_service(MESH_SERVICE_UUID)
        await server.add_new_characteristic(
            MESH_SERVICE_UUID,
            MESH_MSG_CHAR_UUID,
            props,
            None,
            perms,
        )

        await server.start()
        self._server = server
        self._running = True
        log.info(
            "[ble] peripheral running name=%s svc=%s msg_char=%s",
            CONFIG.ble_local_name,
            MESH_SERVICE_UUID,
            MESH_MSG_CHAR_UUID,
        )

        # Park the loop — server runs callbacks; we just need to keep it alive.
        try:
            while self._running:
                await asyncio.sleep(1.0)
        finally:
            try:
                await server.stop()
            except Exception:
                log.exception("[ble] error stopping server")

    # ── GATT callbacks ──────────────────────────────────────
    def _on_read(self, characteristic, **kwargs) -> bytearray:
        return self._char_value

    def _on_write(self, characteristic, value: bytearray, **kwargs) -> None:
        try:
            text = bytes(value).decode("utf-8", errors="replace")
            log.info("[ble] write %d bytes: %s", len(value), text[:200])
            self._char_value = bytearray(value)
            # Re-use the gateway's normal pipeline so SOS messages written
            # over BLE go through dedup + SQLite + SMS just like HTTP.
            try:
                self.dispatch(text, "bitchat-ble")
            except Exception:
                log.exception("[ble] dispatcher failed for BLE-write payload")
        except Exception:
            log.exception("[ble] _on_write error")

    # ── Public API ──────────────────────────────────────────
    def broadcast_json(self, payload: dict) -> None:
        """Push a JSON payload to subscribed phones via Notify (thread-safe)."""
        if not self._running or self._server is None or self._loop is None:
            return
        try:
            data = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        except Exception:
            log.exception("[ble] failed to encode broadcast payload")
            return
        if len(data) > MAX_NOTIFY_BYTES:
            log.warning(
                "[ble] payload too large %d > %d — truncating",
                len(data),
                MAX_NOTIFY_BYTES,
            )
            data = data[:MAX_NOTIFY_BYTES]
        asyncio.run_coroutine_threadsafe(self._notify(data), self._loop)

    async def _notify(self, data: bytes) -> None:
        try:
            self._char_value = bytearray(data)
            char = self._server.get_characteristic(MESH_MSG_CHAR_UUID)
            if char is not None:
                char.value = self._char_value
            self._server.update_value(MESH_SERVICE_UUID, MESH_MSG_CHAR_UUID)
        except Exception:
            log.exception("[ble] notify failed")

    def stop(self) -> None:
        self._running = False


def make_broadcast_payload(
    msg_id: str,
    text: str,
    sender: str,
    urgency: str,
    created_ts: int,
) -> dict:
    """Build the JSON payload that matches the Flutter mesh wire format."""
    return {
        "id": msg_id,
        "t": "CHAT",  # rendered as a regular chat bubble on phones
        "ttl": 5,
        "sid": "pi-gateway",
        "from": sender,
        "msg": f"[broadcast] {text}",
        "urgency": urgency,
        "ts": created_ts,
    }


def generate_msg_id() -> str:
    """12-hex-char id matching the phone-side scheme."""
    return _uuid.uuid4().hex[:12]
