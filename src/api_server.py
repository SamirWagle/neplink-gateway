"""FastAPI dashboard and simulation API."""

from __future__ import annotations

import time
from typing import Any, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .ble_peripheral import (
    BlePeripheral,
    generate_msg_id,
    make_broadcast_payload,
)
from .config import CONFIG
from .logger import get_logger
from .models import BroadcastIn, SimulateBitchatRequest, SimulateSOSRequest
from .sos_parser import sos_to_bitchat_message
from .storage import Storage

log = get_logger()


def build_app(
    storage: Storage,
    process_message,
    ble_peer: Optional[BlePeripheral] = None,
) -> FastAPI:
    """Create the FastAPI app.

    `process_message(message: str, source: str) -> dict` is the central
    pipeline injected from main.py so the API stays decoupled from it.
    `ble_peer` is the optional BLE peripheral used to fan broadcasts out
    over the mesh. If None, broadcasts are still HTTP-pollable but won't
    notify BLE-connected phones.
    """
    app = FastAPI(title="NepLink Gateway", version="0.1.0")

    # CORS — allow the browser web app (separate dev origin) to call this API.
    # Origins come from CORS_ORIGINS (comma-separated); "*" is dev-only.
    origins = [o.strip() for o in CONFIG.cors_origins.split(",") if o.strip()]
    allow_all = "*" in origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if allow_all else origins,
        # Credentials cannot be combined with the "*" wildcard per the CORS spec.
        allow_credentials=not allow_all,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    started_at = time.time()

    def require_admin(authorization: str | None = Header(default=None)) -> None:
        token = CONFIG.admin_token
        if not token:
            return  # auth disabled — dev only
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="missing bearer token")
        if authorization[len("Bearer ") :].strip() != token:
            raise HTTPException(status_code=403, detail="invalid bearer token")

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "gateway_id": CONFIG.gateway_id,
            "uptime_seconds": int(time.time() - started_at),
            "db": "ok" if storage.healthcheck() else "error",
            "gsm_enabled": CONFIG.gsm_enabled,
            "simulation_mode": CONFIG.simulation_mode,
            "broadcast_enabled": CONFIG.broadcast_enabled,
            "ble_peripheral_enabled": CONFIG.ble_peripheral_enabled,
        }

    @app.get("/status")
    def status() -> dict[str, Any]:
        s = storage.stats()
        return {
            "gateway_id": CONFIG.gateway_id,
            "latest_broadcast_ts": storage.latest_broadcast_ts(),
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

    # ── Broadcast endpoints ─────────────────────────────────
    @app.post("/broadcasts", dependencies=[Depends(require_admin)])
    def post_broadcast(req: BroadcastIn) -> dict[str, Any]:
        if not CONFIG.broadcast_enabled:
            raise HTTPException(status_code=403, detail="broadcasts disabled")
        msg_id = generate_msg_id()
        sender = (req.sender or CONFIG.gateway_id).strip() or CONFIG.gateway_id
        urgency = req.urgency or "INFO"
        row = storage.save_broadcast(
            msg_id=msg_id, text=req.text, sender=sender, urgency=urgency
        )
        # Fan out over BLE to any subscribed phones in radio range.
        if ble_peer is not None:
            payload = make_broadcast_payload(
                msg_id=msg_id,
                text=req.text,
                sender=sender,
                urgency=urgency,
                created_ts=row.get("created_ts", int(time.time())),
            )
            ble_peer.broadcast_json(payload)
        return row

    @app.get("/broadcasts")
    def list_broadcasts(
        since: int = Query(0, ge=0, description="created_ts cursor"),
        limit: int = Query(50, ge=1, le=200),
    ) -> dict[str, Any]:
        if not CONFIG.broadcast_enabled:
            return {"broadcasts": [], "latest_ts": 0}
        rows = storage.list_broadcasts(since_ts=since, limit=limit)
        latest_ts = (
            rows[-1]["created_ts"] if rows else storage.latest_broadcast_ts()
        )
        return {"broadcasts": rows, "latest_ts": latest_ts}

    return app
