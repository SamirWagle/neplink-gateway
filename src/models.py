"""Pydantic and dataclass models for SOS payloads and API requests."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, Field, field_validator


VALID_URGENCIES = {"CRITICAL", "URGENT", "STABLE", "INFO"}
DEFAULT_URGENCY = "URGENT"
MAX_TEXT_LEN = 200


class SOSMessage(BaseModel):
    """Validated SOS payload extracted from a BitChat-style message."""

    id: str
    lat: float
    lon: float
    urgency: str = DEFAULT_URGENCY
    text: str = ""
    alt: Optional[float] = None
    battery: Optional[int] = None
    sender: Optional[str] = None
    timestamp: Optional[str] = None

    @field_validator("id")
    @classmethod
    def _id_nonempty(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            raise ValueError("id must be a non-empty string")
        return v

    @field_validator("lat")
    @classmethod
    def _lat_range(cls, v: float) -> float:
        if v < -90 or v > 90:
            raise ValueError("lat out of range")
        return v

    @field_validator("lon")
    @classmethod
    def _lon_range(cls, v: float) -> float:
        if v < -180 or v > 180:
            raise ValueError("lon out of range")
        return v

    @field_validator("urgency", mode="before")
    @classmethod
    def _normalize_urgency(cls, v):
        if v is None or str(v).strip() == "":
            return DEFAULT_URGENCY
        u = str(v).strip().upper()
        return u if u in VALID_URGENCIES else DEFAULT_URGENCY

    @field_validator("text", mode="before")
    @classmethod
    def _truncate_text(cls, v):
        if v is None:
            return ""
        s = str(v)
        return s if len(s) <= MAX_TEXT_LEN else s[:MAX_TEXT_LEN]

    @field_validator("timestamp", mode="before")
    @classmethod
    def _default_ts(cls, v):
        if v is None or str(v).strip() == "":
            return datetime.now(timezone.utc).isoformat()
        return str(v)

    model_config = {"validate_default": True}


class SimulateBitchatRequest(BaseModel):
    message: str = Field(..., description="A raw BitChat-style message string")


class SimulateSOSRequest(BaseModel):
    id: str
    lat: float
    lon: float
    urgency: Optional[str] = None
    text: Optional[str] = None
    alt: Optional[float] = None
    battery: Optional[int] = None
    sender: Optional[str] = None
    timestamp: Optional[str] = None


BROADCAST_MAX_TEXT_LEN = 280


class BroadcastIn(BaseModel):
    """Admin-posted broadcast addressed to every phone in vicinity."""

    text: str = Field(..., description="Body of the broadcast (max 280 chars)")
    sender: Optional[str] = Field(None, description="Display name of the sender")
    urgency: Optional[str] = Field(
        None,
        description="One of CRITICAL/URGENT/STABLE/INFO (defaults to INFO)",
    )

    @field_validator("text", mode="before")
    @classmethod
    def _validate_text(cls, v):
        s = "" if v is None else str(v).strip()
        if not s:
            raise ValueError("text must be a non-empty string")
        return s if len(s) <= BROADCAST_MAX_TEXT_LEN else s[:BROADCAST_MAX_TEXT_LEN]

    @field_validator("urgency", mode="before")
    @classmethod
    def _normalize_urgency(cls, v):
        if v is None or str(v).strip() == "":
            return "INFO"
        u = str(v).strip().upper()
        return u if u in VALID_URGENCIES else "INFO"
