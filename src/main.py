"""NepLink gateway entrypoint.

Wires together:
  - storage (SQLite)
  - SOS parser
  - SMS gateway
  - BitChat bridge (simulation / stdin / placeholder real BLE)
  - BLE peripheral (Pi joins the NepLink mesh as another peer)
  - FastAPI server
"""

from __future__ import annotations

from typing import Any

import uvicorn

from .api_server import build_app
from .ble_peripheral import BlePeripheral
from .bitchat_bridge import StdinBridge
from .config import CONFIG
from .logger import get_logger, log_event
from .sos_parser import SOSParseError, format_sms, looks_like_sos, parse_sos
from .sms_gateway import send_sms
from .storage import Storage

log = get_logger()


def _make_processor(storage: Storage):
    """Build the central pipeline closure used by the API and bridges."""

    def process_incoming_bitchat_message(message: str, source: str) -> dict[str, Any]:
        log.info("[recv] from %s: %s", source, message[:200])
        log_event("INFO", "message_received", f"source={source} len={len(message)}", store=storage)

        if not looks_like_sos(message):
            log_event("INFO", "non_sos_message", f"source={source}", store=storage)
            return {"result": "ignored", "reason": "not an SOS message"}

        try:
            sos = parse_sos(message)
        except SOSParseError as e:
            log_event("WARNING", "invalid_sos", f"source={source} error={e}", store=storage)
            return {"result": "invalid", "error": str(e)}

        if sos is None:
            return {"result": "ignored", "reason": "not an SOS message"}

        # Deduplicate by sos_id.
        if storage.incident_exists(sos.id):
            log_event(
                "INFO",
                "duplicate_sos",
                f"sos_id={sos.id} source={source}",
                store=storage,
            )
            return {
                "result": "duplicate",
                "sos_id": sos.id,
                "sms_status": "skipped",
            }

        inserted = storage.save_incident(sos, message)
        if not inserted:
            # Race: another path inserted between exists() and save().
            log_event("INFO", "duplicate_sos", f"sos_id={sos.id} source={source}", store=storage)
            return {"result": "duplicate", "sos_id": sos.id, "sms_status": "skipped"}

        log_event("INFO", "incident_saved", f"sos_id={sos.id} urgency={sos.urgency}", store=storage)

        body = format_sms(sos)
        result = send_sms(CONFIG.emergency_phone, body)
        storage.record_sms(
            sos_id=sos.id,
            phone=CONFIG.emergency_phone,
            body=body,
            status=result.status,
            error=result.error,
        )

        log_event(
            "INFO" if result.status in ("sent", "simulated") else "ERROR",
            f"sms_{result.status}",
            f"sos_id={sos.id} phone={CONFIG.emergency_phone} error={result.error or ''}",
            store=storage,
        )

        return {
            "result": "processed",
            "sos_id": sos.id,
            "urgency": sos.urgency,
            "sms_status": result.status,
            "sms_error": result.error,
            "sms_body": body,
        }

    return process_incoming_bitchat_message


def main() -> None:
    log.info("[neplink] starting gateway id=%s", CONFIG.gateway_id)
    log.info(
        "[neplink] simulation_mode=%s stdin_mode=%s gsm_enabled=%s "
        "broadcasts=%s ble_peripheral=%s",
        CONFIG.simulation_mode,
        CONFIG.stdin_mode,
        CONFIG.gsm_enabled,
        CONFIG.broadcast_enabled,
        CONFIG.ble_peripheral_enabled,
    )

    storage = Storage(CONFIG.db_path)
    log_event("INFO", "gateway_start", f"id={CONFIG.gateway_id}", store=storage)

    process_message = _make_processor(storage)

    if CONFIG.stdin_mode:
        StdinBridge(process_message).start()

    ble_peer = BlePeripheral(process_message)
    ble_peer.start()

    app = build_app(storage, process_message, ble_peer=ble_peer)

    uvicorn.run(app, host=CONFIG.api_host, port=CONFIG.api_port, log_level="info")


if __name__ == "__main__":
    main()
