"""SQLite-backed storage for incidents, SMS events, and gateway events."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterable, Optional

from .models import SOSMessage


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Storage:
    """Thread-safe SQLite wrapper. Single connection guarded by a lock."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            db_path, check_same_thread=False, isolation_level=None
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._init_schema()

    @contextmanager
    def _cursor(self):
        with self._lock:
            cur = self._conn.cursor()
            try:
                yield cur
            finally:
                cur.close()

    def _init_schema(self) -> None:
        with self._cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS incidents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sos_id TEXT UNIQUE NOT NULL,
                    sender TEXT,
                    urgency TEXT,
                    lat REAL,
                    lon REAL,
                    alt REAL,
                    text TEXT,
                    battery INTEGER,
                    timestamp TEXT,
                    raw_message TEXT,
                    received_at TEXT
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS sms_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sos_id TEXT,
                    phone TEXT,
                    body TEXT,
                    status TEXT,
                    error TEXT,
                    sent_at TEXT
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS gateway_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    level TEXT,
                    event_type TEXT,
                    details TEXT,
                    created_at TEXT
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS broadcasts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    msg_id TEXT UNIQUE NOT NULL,
                    text TEXT NOT NULL,
                    sender TEXT,
                    urgency TEXT,
                    created_at TEXT NOT NULL,
                    created_ts INTEGER NOT NULL
                )
                """
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_broadcasts_created_ts "
                "ON broadcasts (created_ts)"
            )

    # ---------- incidents ----------

    def incident_exists(self, sos_id: str) -> bool:
        with self._cursor() as cur:
            cur.execute("SELECT 1 FROM incidents WHERE sos_id = ?", (sos_id,))
            return cur.fetchone() is not None

    def save_incident(self, sos: SOSMessage, raw_message: str) -> bool:
        """Insert incident. Returns True on insert, False if duplicate."""
        with self._cursor() as cur:
            try:
                cur.execute(
                    """
                    INSERT INTO incidents (
                        sos_id, sender, urgency, lat, lon, alt, text,
                        battery, timestamp, raw_message, received_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sos.id,
                        sos.sender,
                        sos.urgency,
                        sos.lat,
                        sos.lon,
                        sos.alt,
                        sos.text,
                        sos.battery,
                        sos.timestamp,
                        raw_message,
                        _utcnow_iso(),
                    ),
                )
                return True
            except sqlite3.IntegrityError:
                return False

    def list_incidents(self, limit: int = 200) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM incidents ORDER BY id DESC LIMIT ?", (limit,)
            )
            return [dict(r) for r in cur.fetchall()]

    def get_incident(self, sos_id: str) -> Optional[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute("SELECT * FROM incidents WHERE sos_id = ?", (sos_id,))
            row = cur.fetchone()
            return dict(row) if row else None

    # ---------- sms events ----------

    def record_sms(
        self,
        sos_id: str,
        phone: str,
        body: str,
        status: str,
        error: Optional[str] = None,
    ) -> None:
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO sms_events (sos_id, phone, body, status, error, sent_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (sos_id, phone, body, status, error, _utcnow_iso()),
            )

    def list_sms_events(self, limit: int = 200) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM sms_events ORDER BY id DESC LIMIT ?", (limit,)
            )
            return [dict(r) for r in cur.fetchall()]

    # ---------- gateway events ----------

    def record_event(self, level: str, event_type: str, details: str = "") -> None:
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO gateway_events (level, event_type, details, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (level, event_type, details, _utcnow_iso()),
            )

    def count_events_by_type(self, event_type: str) -> int:
        with self._cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS c FROM gateway_events WHERE event_type = ?",
                (event_type,),
            )
            row = cur.fetchone()
            return int(row["c"]) if row else 0

    # ---------- aggregate stats ----------

    def stats(self) -> dict[str, int]:
        with self._cursor() as cur:
            cur.execute("SELECT COUNT(*) AS c FROM incidents")
            total = int(cur.fetchone()["c"])
            cur.execute(
                "SELECT COUNT(*) AS c FROM incidents WHERE urgency = 'CRITICAL'"
            )
            critical = int(cur.fetchone()["c"])
            cur.execute(
                "SELECT status, COUNT(*) AS c FROM sms_events GROUP BY status"
            )
            sms_counts: dict[str, int] = {row["status"]: int(row["c"]) for row in cur.fetchall()}
        return {
            "total_incidents": total,
            "critical_incidents": critical,
            "sms_sent": sms_counts.get("sent", 0),
            "sms_failed": sms_counts.get("failed", 0),
            "sms_simulated": sms_counts.get("simulated", 0),
            "duplicates": self.count_events_by_type("duplicate_sos"),
        }

    # ---------- broadcasts ----------

    def save_broadcast(
        self,
        msg_id: str,
        text: str,
        sender: Optional[str],
        urgency: str,
    ) -> dict[str, Any]:
        """Insert a new broadcast and return the stored row."""
        created_ts = int(datetime.now(timezone.utc).timestamp())
        created_at = _utcnow_iso()
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO broadcasts (msg_id, text, sender, urgency, created_at, created_ts)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (msg_id, text, sender, urgency, created_at, created_ts),
            )
            cur.execute("SELECT * FROM broadcasts WHERE msg_id = ?", (msg_id,))
            row = cur.fetchone()
            return dict(row) if row else {}

    def list_broadcasts(
        self,
        since_ts: int = 0,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Return broadcasts with created_ts strictly greater than since_ts.

        Phones poll this with ``since=<last seen ts>`` to receive only new
        announcements.
        """
        with self._cursor() as cur:
            cur.execute(
                """
                SELECT * FROM broadcasts
                WHERE created_ts > ?
                ORDER BY created_ts ASC
                LIMIT ?
                """,
                (since_ts, limit),
            )
            return [dict(r) for r in cur.fetchall()]

    def latest_broadcast_ts(self) -> int:
        with self._cursor() as cur:
            cur.execute("SELECT MAX(created_ts) AS ts FROM broadcasts")
            row = cur.fetchone()
            return int(row["ts"]) if row and row["ts"] is not None else 0

    def healthcheck(self) -> bool:
        try:
            with self._cursor() as cur:
                cur.execute("SELECT 1")
                return cur.fetchone() is not None
        except Exception:
            return False
