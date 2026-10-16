"""Unit tests for cryptographic audit ledger and tamper detection."""

import pytest
from src.audit.ledger import AuditLedger
from src.audit.verifier import AuditVerifier
from src.models.audit import AuditEventType


def test_audit_event_hash_chaining(temp_env):
    """Verify append-only events link cryptographically via SHA-256 hash chaining."""
    ledger: AuditLedger = temp_env["ledger"]

    # Record 3 events
    e1 = ledger.record_event(
        event_type=AuditEventType.TIMECARD_INGESTED,
        actor="SYSTEM",
        target_id="EMP-001",
        payload={"source": "test.csv"},
    )
    assert e1.prev_hash == "GENESIS"
    assert len(e1.hash) == 64

    e2 = ledger.record_event(
        event_type=AuditEventType.RULE_VIOLATION_FLAGGED,
        actor="RULES_ENGINE",
        target_id="EMP-001",
        payload={"violation": "MISSING_CLOCK_OUT"},
    )
    assert e2.prev_hash == e1.hash
    assert len(e2.hash) == 64

    e3 = ledger.record_event(
        event_type=AuditEventType.TIMECARD_APPROVED,
        actor="MGR-001",
        target_id="TC-EMP-001",
        payload={"hours": "40.0"},
    )
    assert e3.prev_hash == e2.hash

    # Verify ledger integrity
    res = AuditVerifier.verify_ledger(ledger)
    assert res["is_valid"] is True
    assert res["total_events"] == 3


def test_audit_verifier_detects_payload_tampering(temp_env):
    """Verify tamper detection when database rows are modified outside the engine."""
    ledger: AuditLedger = temp_env["ledger"]

    ledger.record_event(
        event_type=AuditEventType.TIMECARD_INGESTED,
        actor="SYSTEM",
        target_id="EMP-001",
        payload={"hours": "40.0"},
    )
    e2 = ledger.record_event(
        event_type=AuditEventType.TIMECARD_APPROVED,
        actor="MGR-001",
        target_id="TC-EMP-001",
        payload={"hours": "40.0"},
    )

    # Maliciously modify second record's payload directly in SQLite
    with ledger.get_connection() as conn:
        conn.execute(
            "UPDATE audit_events SET payload = ? WHERE event_id = ?;",
            ('{"hours": "999.0"}', e2.event_id)
        )
        conn.commit()

    # Verifier must catch the mismatch
    res = AuditVerifier.verify_ledger(ledger)
    assert res["is_valid"] is False
    assert res["event_id"] == e2.event_id
    assert "Data integrity violation" in res["error"]


def test_audit_verifier_detects_broken_chain(temp_env):
    """Verify tamper detection when prev_hash is altered."""
    ledger: AuditLedger = temp_env["ledger"]

    ledger.record_event(
        event_type=AuditEventType.TIMECARD_INGESTED,
        actor="SYSTEM",
        target_id="EMP-001",
        payload={"a": 1},
    )
    e2 = ledger.record_event(
        event_type=AuditEventType.RULE_VIOLATION_FLAGGED,
        actor="RULES_ENGINE",
        target_id="EMP-001",
        payload={"b": 2},
    )

    # Maliciously alter prev_hash
    with ledger.get_connection() as conn:
        conn.execute(
            "UPDATE audit_events SET prev_hash = ? WHERE event_id = ?;",
            ("0000000000000000000000000000000000000000000000000000000000000000", e2.event_id)
        )
        conn.commit()

    res = AuditVerifier.verify_ledger(ledger)
    assert res["is_valid"] is False
    assert "Hash chain broken" in res["error"]
