"""BitChat bridge.

This module is the seam between the BitChat (BLE mesh) world and the
gateway's processing pipeline. Today we support three modes:

  1. Simulation mode:
     The FastAPI /simulate/* endpoints inject messages directly. No BLE
     dependency, used for hackathon-day testing and Android team development.

  2. Stdin mode:
     If STDIN_MODE=true, read newline-delimited messages from standard input.
     This lets you pipe an external BitChat-capable client into the gateway:
         some-bitchat-client | python -m src.main

  3. Real BitChat mode (placeholder):
     The official BitChat protocol is BLE mesh + Noise XX + a custom packet
     format, which we do not implement here. The integration point is
     `RealBitchatReceiver.run()` below — wire a real BLE listener in there
     and call `dispatch(message_text, source="bitchat-ble")`.

The gateway never depends on BitChat being present. If the bridge cannot
run, the gateway still serves the API and accepts simulated messages.
"""

from __future__ import annotations

import sys
import threading
from typing import Callable

from .logger import get_logger

log = get_logger()

# Type alias for the dispatcher: accepts (message, source) and processes it.
Dispatcher = Callable[[str, str], None]


class StdinBridge:
    """Read each line from stdin and pass it to the dispatcher as a message."""

    def __init__(self, dispatch: Dispatcher) -> None:
        self.dispatch = dispatch
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def start(self) -> None:
        if self._thread is not None:
            return
        log.info("[bridge] starting stdin reader (STDIN_MODE=true)")
        self._thread = threading.Thread(target=self._run, daemon=True, name="stdin-bridge")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        try:
            for line in sys.stdin:
                if self._stop.is_set():
                    break
                line = line.rstrip("\n").rstrip("\r")
                if not line:
                    continue
                try:
                    self.dispatch(line, "stdin")
                except Exception as e:
                    log.exception("[bridge] dispatcher failed on stdin line: %s", e)
        except Exception as e:
            log.warning("[bridge] stdin reader stopped: %s", e)


class RealBitchatReceiver:
    """Placeholder for an actual BitChat BLE mesh listener.

    To plug in a real BitChat client:
      - Run a BitChat-compatible Linux client (or your own BLE listener).
      - When a chat-channel text frame arrives addressed to this gateway,
        call `self.dispatch(message_text, source="bitchat-ble")`.
      - Keep this method non-blocking for the rest of the app — run the
        receiver on its own thread or asyncio task.

    For today's MVP, the receiver intentionally does nothing so the
    gateway runs cleanly without BLE hardware.
    """

    def __init__(self, dispatch: Dispatcher) -> None:
        self.dispatch = dispatch

    def run(self) -> None:
        log.info(
            "[bridge] RealBitchatReceiver placeholder active — "
            "no native BitChat protocol implemented yet. "
            "Use /simulate/* endpoints or stdin mode."
        )
