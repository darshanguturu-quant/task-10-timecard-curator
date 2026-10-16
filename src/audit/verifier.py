"""Cryptographic audit chain verification and tamper detection."""

from typing import Dict, Any
from src.audit.ledger import AuditLedger


class AuditVerifier:
    """Verifies that the audit ledger has not been tampered with or modified."""

    @staticmethod
    def verify_ledger(ledger: AuditLedger) -> Dict[str, Any]:
        """Traverse the entire audit ledger and cryptographically verify all entries."""
        events = ledger.list_events()
        if not events:
            return {
                "is_valid": True,
                "total_events": 0,
                "message": "Audit ledger is empty (valid genesis).",
            }

        expected_prev_hash = "GENESIS"
        for idx, event in enumerate(events):
            # 1. Check prev_hash links to prior event's hash
            if event.prev_hash != expected_prev_hash:
                return {
                    "is_valid": False,
                    "tampered_index": idx,
                    "event_id": event.event_id,
                    "error": f"Hash chain broken at event {event.event_id}. Expected prev_hash '{expected_prev_hash}' but found '{event.prev_hash}'.",
                }

            # 2. Re-compute SHA-256 hash
            computed = event.compute_hash()
            if event.hash != computed:
                return {
                    "is_valid": False,
                    "tampered_index": idx,
                    "event_id": event.event_id,
                    "error": f"Data integrity violation at event {event.event_id}. Recorded hash '{event.hash}' does not match computed payload hash '{computed}'.",
                }

            expected_prev_hash = event.hash

        return {
            "is_valid": True,
            "total_events": len(events),
            "head_hash": expected_prev_hash,
            "message": f"Cryptographic audit chain intact. Verified {len(events)} events successfully.",
        }
