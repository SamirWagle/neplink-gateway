"""SMS gateway. Talks to a GSM/3G modem using AT commands when enabled."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

from .config import CONFIG
from .logger import get_logger

log = get_logger()


@dataclass
class SMSResult:
    status: str  # "sent" | "failed" | "simulated"
    error: Optional[str] = None
    raw_response: Optional[str] = None


def _send_via_modem(phone: str, body: str, port: str, baud: int, timeout: float = 10.0) -> SMSResult:
    """Send one SMS via AT commands. Returns SMSResult; never raises."""
    try:
        import serial  # type: ignore
    except ImportError as e:
        return SMSResult(status="failed", error=f"pyserial missing: {e}")

    ser = None
    try:
        ser = serial.Serial(port, baud, timeout=timeout)
        time.sleep(0.5)

        def cmd(s: str, wait: float = 0.5) -> str:
            ser.write((s + "\r\n").encode("utf-8", errors="ignore"))
            time.sleep(wait)
            data = ser.read(ser.in_waiting or 1).decode("utf-8", errors="ignore")
            # Pull anything else that arrived shortly after.
            time.sleep(0.2)
            data += ser.read(ser.in_waiting).decode("utf-8", errors="ignore")
            return data

        resp = cmd("AT", 0.4)
        if "OK" not in resp:
            return SMSResult(status="failed", error="modem did not respond to AT", raw_response=resp)

        resp = cmd("AT+CMGF=1", 0.4)
        if "OK" not in resp:
            return SMSResult(status="failed", error="cannot set text mode", raw_response=resp)

        ser.write(f'AT+CMGS="{phone}"\r'.encode("utf-8", errors="ignore"))
        time.sleep(0.6)
        # Should see "> " prompt; we send body anyway.
        ser.read(ser.in_waiting)

        ser.write(body.encode("utf-8", errors="ignore"))
        ser.write(bytes([26]))  # Ctrl-Z to send

        # Wait for the modem to acknowledge — can take several seconds.
        deadline = time.time() + max(timeout, 8.0)
        accumulated = ""
        while time.time() < deadline:
            chunk = ser.read(ser.in_waiting or 1).decode("utf-8", errors="ignore")
            if chunk:
                accumulated += chunk
                if "OK" in accumulated:
                    return SMSResult(status="sent", raw_response=accumulated)
                if "ERROR" in accumulated:
                    return SMSResult(status="failed", error="modem returned ERROR", raw_response=accumulated)
            time.sleep(0.2)

        return SMSResult(status="failed", error="timeout waiting for modem", raw_response=accumulated)

    except Exception as e:
        return SMSResult(status="failed", error=f"{type(e).__name__}: {e}")
    finally:
        try:
            if ser is not None:
                ser.close()
        except Exception:
            pass


def send_sms(phone: str, body: str) -> SMSResult:
    """Top-level SMS send. Honors GSM_ENABLED and SMS_RETRY_COUNT.

    Never raises — failures are returned as SMSResult(status="failed", ...).
    """
    if not CONFIG.gsm_enabled:
        log.info("[sms] GSM disabled — simulating SMS to %s: %s", phone, body)
        return SMSResult(status="simulated")

    last: SMSResult = SMSResult(status="failed", error="not attempted")
    attempts = max(1, CONFIG.sms_retry_count + 1)
    for i in range(1, attempts + 1):
        log.info("[sms] attempt %d/%d to %s", i, attempts, phone)
        last = _send_via_modem(phone, body, CONFIG.gsm_port, CONFIG.gsm_baud)
        if last.status == "sent":
            return last
        log.warning("[sms] attempt %d failed: %s", i, last.error)
        time.sleep(1.0)
    return last
