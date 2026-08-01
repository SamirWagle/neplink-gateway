"""Configuration loader for NepLink gateway.

Reads .env when present, falls back to safe defaults so the gateway can
start even on a fresh install with no SIM card and no GSM modem.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    # python-dotenv missing or .env unreadable — keep going with env vars only.
    pass


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "y", "on")


def _int(value: str | None, default: int) -> int:
    try:
        return int(value) if value is not None else default
    except ValueError:
        return default


@dataclass
class Config:
    gateway_id: str
    api_host: str
    api_port: int
    db_path: str
    simulation_mode: bool
    stdin_mode: bool
    gsm_enabled: bool
    gsm_port: str
    gsm_baud: int
    emergency_phone: str
    sms_retry_count: int
    broadcast_enabled: bool
    admin_token: str
    ble_peripheral_enabled: bool
    ble_local_name: str
    # CORS origins for the browser web app. Comma-separated; "*" allows any
    # (dev only). e.g. "http://localhost:5173,https://neplink.example".
    cors_origins: str

    @classmethod
    def load(cls) -> "Config":
        return cls(
            gateway_id=os.getenv("GATEWAY_ID", "pi-gateway-001"),
            api_host=os.getenv("API_HOST", "0.0.0.0"),
            api_port=_int(os.getenv("API_PORT"), 8080),
            db_path=os.getenv("DB_PATH", "./neplink_gateway.db"),
            simulation_mode=_bool(os.getenv("SIMULATION_MODE"), True),
            stdin_mode=_bool(os.getenv("STDIN_MODE"), False),
            gsm_enabled=_bool(os.getenv("GSM_ENABLED"), False),
            gsm_port=os.getenv("GSM_PORT", "/dev/ttyUSB0"),
            gsm_baud=_int(os.getenv("GSM_BAUD"), 115200),
            emergency_phone=os.getenv("EMERGENCY_PHONE", "+977XXXXXXXXXX"),
            sms_retry_count=_int(os.getenv("SMS_RETRY_COUNT"), 2),
            broadcast_enabled=_bool(os.getenv("BROADCAST_ENABLED"), True),
            admin_token=os.getenv("ADMIN_TOKEN", "").strip(),
            ble_peripheral_enabled=_bool(os.getenv("BLE_PERIPHERAL_ENABLED"), False),
            ble_local_name=os.getenv("BLE_LOCAL_NAME", "NepLink-PiGW"),
            cors_origins=os.getenv("CORS_ORIGINS", "*"),
        )


CONFIG = Config.load()
