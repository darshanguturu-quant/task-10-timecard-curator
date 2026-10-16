"""Human-in-the-Loop approval gateway and state machine."""

from datetime import datetime, timezone
import hashlib
from typing import Dict, Any, List, Optional
import uuid

from src.models.timecard import Timecard, TimecardStatus
from src.models.exception import ExceptionSeverity
from src.audit.ledger import AuditLedger
from src.models.audit import AuditEventType


class ApprovalGateBlockedError(Exception):
    """Raised when payroll approval is attempted while unresolved critical exceptions exist."""
    pass


class ApprovalGateway:
    """Enforces human sign-off gates before payroll export disbursement."""

    def __init__(self, ledger: Optional[AuditLedger] = None):
        self.ledger = ledger

    @staticmethod
    def get_unresolved_critical_exceptions(timecard: Timecard) -> List[Any]:
        """Collect all unresolved HIGH and CRITICAL exceptions."""
        critical_excs = []
        for day in timecard.days.values():
            for exc in day.exceptions:
                if not exc.is_resolved and exc.severity in (ExceptionSeverity.HIGH, ExceptionSeverity.CRITICAL):
                    critical_excs.append(exc)
        return critical_excs

    def approve_timecard(
        self,
        timecard: Timecard,
        approver_id: str,
        force_waive_non_critical: bool = False
    ) -> Timecard:
        """Sign off on a timecard for payroll export."""
        blocking = self.get_unresolved_critical_exceptions(timecard)
        if blocking:
            raise ApprovalGateBlockedError(
                f"Cannot approve timecard {timecard.timecard_id} for employee {timecard.employee_id}. "
                f"{len(blocking)} blocking exception(s) remain unresolved: {[b.code.value for b in blocking]}."
            )

        now_str = datetime.now(timezone.utc).isoformat()
        token_seed = f"{timecard.timecard_id}:{approver_id}:{now_str}:{timecard.gross_total_hours}"
        approval_token = hashlib.sha256(token_seed.encode("utf-8")).hexdigest()[:16]

        timecard.status = TimecardStatus.APPROVED
        timecard.is_approved = True
        timecard.approved_by = approver_id
        timecard.approval_timestamp = now_str
        timecard.approval_token = approval_token

        if self.ledger:
            self.ledger.record_event(
                event_type=AuditEventType.TIMECARD_APPROVED,
                actor=f"APPROVER:{approver_id}",
                target_id=timecard.timecard_id,
                payload={
                    "employee_id": timecard.employee_id,
                    "gross_hours": str(timecard.gross_total_hours),
                    "regular_hours": str(timecard.total_regular_hours),
                    "overtime_hours": str(timecard.total_overtime_hours),
                    "approval_token": approval_token,
                },
            )

        return timecard

    def mark_exported(self, timecard: Timecard, export_batch_id: str) -> Timecard:
        """Transition timecard from APPROVED to EXPORTED."""
        if not timecard.is_approved:
            raise ApprovalGateBlockedError(
                f"Cannot export unapproved timecard {timecard.timecard_id}."
            )

        now_str = datetime.now(timezone.utc).isoformat()
        timecard.status = TimecardStatus.EXPORTED
        timecard.exported_at = now_str

        if self.ledger:
            self.ledger.record_event(
                event_type=AuditEventType.PAYROLL_EXPORTED,
                actor="SYSTEM_EXPORTER",
                target_id=timecard.timecard_id,
                payload={
                    "export_batch_id": export_batch_id,
                    "exported_at": now_str,
                },
            )

        return timecard
