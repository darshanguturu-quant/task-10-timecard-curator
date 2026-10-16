"""Cryptographic audit models and event types."""

import hashlib
import json
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class AuditEventType(str, Enum):
    TIMECARD_INGESTED = "TIMECARD_INGESTED"
    PUNCH_RECORDED = "PUNCH_RECORDED"
    RULE_VIOLATION_FLAGGED = "RULE_VIOLATION_FLAGGED"
    LLM_PROPOSAL_GENERATED = "LLM_PROPOSAL_GENERATED"
    REMINDER_SENT = "REMINDER_SENT"
    ESCALATION_TRIGGERED = "ESCALATION_TRIGGERED"
    PUNCH_MANUALLY_ADJUSTED = "PUNCH_MANUALLY_ADJUSTED"
    EXCEPTION_RESOLVED = "EXCEPTION_RESOLVED"
    TIMECARD_APPROVED = "TIMECARD_APPROVED"
    PAYROLL_EXPORTED = "PAYROLL_EXPORTED"


class AuditEvent(BaseModel):
    """Immutable, append-only event in the tamper-evident audit ledger."""
    event_id: str
    event_type: AuditEventType
    timestamp: str  # ISO-8601
    actor: str
    target_id: str
    payload: Dict[str, Any] = Field(default_factory=dict)
    prev_hash: str = "GENESIS"
    hash: str = ""

    def compute_hash(self) -> str:
        """Compute SHA-256 fingerprint chaining with prev_hash."""
        def default_serializer(o):
            if isinstance(o, Decimal):
                return str(o)
            return str(o)

        raw = json.dumps({
            "event_id": self.event_id,
            "event_type": self.event_type.value if hasattr(self.event_type, "value") else str(self.event_type),
            "timestamp": self.timestamp,
            "actor": self.actor,
            "target_id": self.target_id,
            "payload": self.payload,
            "prev_hash": self.prev_hash,
        }, sort_keys=True, default=default_serializer)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()
