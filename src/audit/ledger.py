"""Cryptographic append-only event ledger with SHA-256 hash chaining."""

from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional
import uuid
from datetime import datetime, timezone

from src.config import DB_PATH
from src.models.audit import AuditEvent, AuditEventType


class AuditLedger:
    """Manages immutable audit trail with cryptographic hash chaining."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = Path(db_path).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def get_connection(self):
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def _init_schema(self):
        with self.get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_events (
                    sequence_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT UNIQUE NOT NULL,
                    event_type TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    prev_hash TEXT NOT NULL,
                    hash TEXT NOT NULL
                );
            """)
            conn.commit()

    def get_latest_hash(self) -> str:
        """Return hash of the most recent audit entry or 'GENESIS'."""
        with self.get_connection() as conn:
            row = conn.execute(
                "SELECT hash FROM audit_events ORDER BY sequence_id DESC LIMIT 1;"
            ).fetchone()
            if row:
                return row["hash"]
            return "GENESIS"

    def record_event(
        self,
        event_type: AuditEventType,
        actor: str,
        target_id: str,
        payload: Dict[str, Any],
        timestamp: Optional[str] = None
    ) -> AuditEvent:
        """Append an immutable event to the hash chain."""
        if timestamp is None:
            timestamp = datetime.now(timezone.utc).isoformat()

        latest_hash = self.get_latest_hash()
        event_id = f"EVT-{uuid.uuid4().hex[:12]}"

        event = AuditEvent(
            event_id=event_id,
            event_type=event_type,
            timestamp=timestamp,
            actor=actor,
            target_id=target_id,
            payload=payload,
            prev_hash=latest_hash,
        )
        event.hash = event.compute_hash()

        payload_json = json.dumps(payload, default=str)
        with self.get_connection() as conn:
            conn.execute("""
                INSERT INTO audit_events (
                    event_id, event_type, timestamp, actor, target_id, payload, prev_hash, hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """, (
                event.event_id,
                event.event_type.value if hasattr(event.event_type, "value") else str(event.event_type),
                event.timestamp,
                event.actor,
                event.target_id,
                payload_json,
                event.prev_hash,
                event.hash,
            ))
            conn.commit()

        return event

    def list_events(self, target_id: Optional[str] = None) -> List[AuditEvent]:
        """Retrieve audit events in sequential order."""
        with self.get_connection() as conn:
            if target_id:
                rows = conn.execute(
                    "SELECT * FROM audit_events WHERE target_id = ? ORDER BY sequence_id ASC;",
                    (target_id,)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM audit_events ORDER BY sequence_id ASC;"
                ).fetchall()

            events = []
            for r in rows:
                events.append(AuditEvent(
                    event_id=r["event_id"],
                    event_type=AuditEventType(r["event_type"]),
                    timestamp=r["timestamp"],
                    actor=r["actor"],
                    target_id=r["target_id"],
                    payload=json.loads(r["payload"]),
                    prev_hash=r["prev_hash"],
                    hash=r["hash"],
                ))
            return events
