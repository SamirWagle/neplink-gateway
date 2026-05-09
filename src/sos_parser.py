"""Parse and validate BitChat-style !SOS text messages.

A valid message looks like:
    !SOS {"id":"sos-001","lat":28.21,"lon":85.56,"urgency":"CRITICAL","text":"..."}

Lowercase prefix and arbitrary whitespace between the prefix and the JSON
body are accepted.
"""

from __future__ import annotations

import json
import re
from typing import Optional

from pydantic import ValidationError

from .models import SOSMessage


# Match "!SOS" or "!sos" at the start, followed by whitespace, then the JSON body.
_SOS_PREFIX_RE = re.compile(r"^\s*!sos\s+(?P<body>\{.*\})\s*$", re.IGNORECASE | re.DOTALL)


class SOSParseError(Exception):
    """Raised when a message looks like SOS but cannot be parsed/validated."""


def looks_like_sos(message: str) -> bool:
    if not isinstance(message, str):
        return False
    stripped = message.lstrip()
    return stripped.lower().startswith("!sos")


def parse_sos(message: str) -> Optional[SOSMessage]:
    """Return a validated SOSMessage, or None if the message is not SOS.

    Raises SOSParseError if the message is clearly an SOS but invalid.
    """
    if not looks_like_sos(message):
        return None

    match = _SOS_PREFIX_RE.match(message)
    if not match:
        raise SOSParseError("malformed SOS: missing JSON body after !SOS")

    body = match.group("body")
    try:
        payload = json.loads(body)
    except json.JSONDecodeError as e:
        raise SOSParseError(f"invalid JSON: {e}") from e

    if not isinstance(payload, dict):
        raise SOSParseError("SOS payload must be a JSON object")

    try:
        return SOSMessage(**payload)
    except ValidationError as e:
        raise SOSParseError(f"validation failed: {e}") from e


def sos_to_bitchat_message(payload: dict) -> str:
    """Build a !SOS BitChat-style string from a dict (used by /simulate/sos)."""
    cleaned = {k: v for k, v in payload.items() if v is not None}
    return "!SOS " + json.dumps(cleaned, separators=(",", ":"))


def format_sms(sos: SOSMessage, max_len: int = 160) -> str:
    """Build a compact SMS body. Truncates the free-text portion if needed."""
    parts = [
        f"SOS {sos.urgency}",
        f"ID:{sos.id}",
        f"{sos.lat:.4f},{sos.lon:.4f}",
    ]
    if sos.alt is not None:
        parts.append(f"Alt:{int(sos.alt)}m")
    if sos.text:
        parts.append(sos.text)
    if sos.battery is not None:
        parts.append(f"Batt:{sos.battery}%")

    body = " | ".join(parts)
    if len(body) <= max_len:
        return body

    # Too long — shrink the free-text segment and rebuild.
    overflow = len(body) - max_len
    if sos.text and overflow > 0:
        keep = max(0, len(sos.text) - overflow - 3)
        shrunk = (sos.text[:keep] + "...") if keep > 0 else "..."
        parts = [
            f"SOS {sos.urgency}",
            f"ID:{sos.id}",
            f"{sos.lat:.4f},{sos.lon:.4f}",
        ]
        if sos.alt is not None:
            parts.append(f"Alt:{int(sos.alt)}m")
        parts.append(shrunk)
        if sos.battery is not None:
            parts.append(f"Batt:{sos.battery}%")
        body = " | ".join(parts)

    return body[:max_len]
