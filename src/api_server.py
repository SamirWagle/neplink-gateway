"""FastAPI dashboard and simulation API."""

from __future__ import annotations

import time
from typing import Any

from fastapi import FastAPI, HTTPException

from .config import CONFIG
from .logger import get_logger
from .models import SimulateBitchatRequest, SimulateSOSRequest
from .sos_parser import sos_to_bitchat_message
from .storage import Storage

log = get_logger()


def build_app(storage: Storage, process_message) -> FastAPI:
    """Create the FastAPI app.

    `process_message(message: str, source: str) -> dict` is the central
    pipeline injected from main.py so the API stays decoupled from it.
    """
    app = FastAPI(title="NepLink Gateway", version="0.1.0")
    started_at = time.time()

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "gateway_id": CONFIG.gateway_id,
            "uptime_seconds": int(time.time() - started_at),
            "db": "ok" if storage.healthcheck() else "error",
            "gsm_enabled": CONFIG.gsm_enabled,
            "simulation_mode": CONFIG.simulation_mode,
        }

    @app.get("/status")
    def status() -> dict[str, Any]:
        s = storage.stats()
        return {
            "gateway_id": CONFIG.gateway_id,
            **s,
        }

    @app.get("/incidents")
    def incidents() -> list[dict[str, Any]]:
        return storage.list_incidents()

    @app.get("/incidents/{sos_id}")
    def incident(sos_id: str) -> dict[str, Any]:
        row = storage.get_incident(sos_id)
        if row is None:
            raise HTTPException(status_code=404, detail="incident not found")
        return row

    @app.get("/sms-events")
    def sms_events() -> list[dict[str, Any]]:
        return storage.list_sms_events()

    @app.post("/simulate/bitchat-message")
    def simulate_bitchat_message(req: SimulateBitchatRequest) -> dict[str, Any]:
        return process_message(req.message, "api-simulate-bitchat")

    @app.post("/simulate/sos")
    def simulate_sos(req: SimulateSOSRequest) -> dict[str, Any]:
        message = sos_to_bitchat_message(req.model_dump())
        return process_message(message, "api-simulate-sos")

    return app
