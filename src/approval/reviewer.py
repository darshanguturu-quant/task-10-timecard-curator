"""Interactive and programmatic exception reviewer and resolution engine."""

from datetime import datetime, timezone
from typing import Dict, List, Optional
import uuid

from src.audit.ledger import AuditLedger
from src.models.audit import AuditEventType
from src.models.employee import Employee, Holiday, LeaveRecord
from src.models.exception import CandidateFix, CuratorException
from src.models.punch import PunchEvent, PunchSource, PunchType
from src.models.timecard import Timecard, TimecardStatus
from src.rules.engine import TimecardRulesEngine
from src.storage.repository import TimecardRepository


class ExceptionReviewer:
    """Handles triage actions on flagged exceptions with audit tracking."""

    def __init__(self, ledger: Optional[AuditLedger] = None, repo: Optional[TimecardRepository] = None):
        self.ledger = ledger
        self.repo = repo

    def accept_candidate_fix(
        self,
        timecard: Timecard,
        exception_id: str,
        reviewer_id: str,
        employee: Employee,
        holidays: Optional[Dict[str, Holiday]] = None,
        leaves: Optional[Dict[str, LeaveRecord]] = None,
    ) -> Timecard:
        """Apply the candidate fix proposed by the LLM or rules engine."""
        target_exc: Optional[CuratorException] = None
        for day in timecard.days.values():
            for exc in day.exceptions:
                if exc.exception_id == exception_id:
                    target_exc = exc
                    break

        if not target_exc or not target_exc.candidate_fix:
            raise ValueError(f"Exception {exception_id} not found or has no candidate fix.")

        fix: CandidateFix = target_exc.candidate_fix
        now_str = datetime.now(timezone.utc).isoformat()

        # Mark fix accepted and exception resolved
        fix.is_accepted = True
        target_exc.is_resolved = True
        target_exc.resolution_action = "ACCEPTED_PROPOSAL"
        target_exc.resolution_notes = fix.rationale
        target_exc.resolved_by = reviewer_id
        target_exc.resolved_at = now_str

        # If purely a waiver or informational acknowledge, no punch mutations needed
        if fix.suggested_action in ("WAIVE", "APPLY_SCHEDULE", "MANUAL_REVIEW") and not fix.suggested_timestamp:
            all_resolved = all(
                exc.is_resolved
                for day in timecard.days.values()
                for exc in day.exceptions
            )
            if all_resolved:
                timecard.status = TimecardStatus.DRAFT

            if self.ledger:
                self.ledger.record_event(
                    event_type=AuditEventType.EXCEPTION_RESOLVED,
                    actor=f"REVIEWER:{reviewer_id}",
                    target_id=timecard.timecard_id,
                    payload={
                        "exception_id": exception_id,
                        "action": "ACCEPTED_PROPOSAL",
                        "fix_id": fix.fix_id,
                        "suggested_action": fix.suggested_action,
                        "new_gross_hours": str(timecard.gross_total_hours),
                    },
                )
            return timecard

        # Punch mutation path
        all_punches: List[PunchEvent] = []
        for day in timecard.days.values():
            all_punches.extend(day.punches)

        if fix.suggested_action == "INSERT_CLOCK_OUT" and fix.suggested_timestamp:
            new_punch = PunchEvent(
                punch_id=f"P-ADJ-{uuid.uuid4().hex[:6]}",
                employee_id=timecard.employee_id,
                timestamp=fix.suggested_timestamp,
                punch_type=PunchType.CLOCK_OUT,
                notes=f"Auto-inserted via accepted fix: {fix.rationale}",
                source=PunchSource.LLM_ADJUSTED,
                is_modified=True,
            )
            all_punches.append(new_punch)
            if self.repo:
                self.repo.save_punch(new_punch)

        elif fix.suggested_action == "UPDATE_TIMESTAMP" and fix.suggested_timestamp:
            for p in all_punches:
                if p.punch_id == target_exc.punch_id:
                    p.original_timestamp = p.timestamp
                    p.timestamp = fix.suggested_timestamp
                    p.is_modified = True
                    p.source = PunchSource.LLM_ADJUSTED
                    p.notes = f"{p.notes or ''} [Updated: {fix.rationale}]"
                    if self.repo:
                        self.repo.save_punch(p)

        # Collect prior resolved exceptions to preserve their status
        resolved_map = {
            e.exception_id: e
            for day in timecard.days.values()
            for e in day.exceptions
            if e.is_resolved
        }

        # Re-evaluate entire timecard with rules engine to deterministically recalculate
        new_tc = TimecardRulesEngine.evaluate_timecard(
            timecard_id=timecard.timecard_id,
            employee=employee,
            period_start=timecard.period_start,
            period_end=timecard.period_end,
            punches=all_punches,
            holidays=holidays,
            leaves=leaves,
        )

        # Restore status for still-present resolved exceptions
        for day in new_tc.days.values():
            for exc in day.exceptions:
                if exc.exception_id in resolved_map:
                    prev = resolved_map[exc.exception_id]
                    exc.is_resolved = True
                    exc.resolution_action = prev.resolution_action
                    exc.resolution_notes = prev.resolution_notes
                    exc.resolved_by = prev.resolved_by
                    exc.resolved_at = prev.resolved_at
                    exc.candidate_fix = prev.candidate_fix

        # If all exceptions in new_tc are resolved, status becomes DRAFT (ready for approval)
        all_resolved = all(
            exc.is_resolved
            for day in new_tc.days.values()
            for exc in day.exceptions
        )
        if all_resolved:
            new_tc.status = TimecardStatus.DRAFT

        if self.ledger:
            self.ledger.record_event(
                event_type=AuditEventType.EXCEPTION_RESOLVED,
                actor=f"REVIEWER:{reviewer_id}",
                target_id=timecard.timecard_id,
                payload={
                    "exception_id": exception_id,
                    "action": "ACCEPTED_PROPOSAL",
                    "fix_id": fix.fix_id,
                    "suggested_action": fix.suggested_action,
                    "new_gross_hours": str(new_tc.gross_total_hours),
                },
            )

        return new_tc

    def waive_exception(
        self,
        timecard: Timecard,
        exception_id: str,
        reason: str,
        reviewer_id: str,
    ) -> Timecard:
        """Waive a flagged exception with authorized justification."""
        target_exc = None
        for day in timecard.days.values():
            for exc in day.exceptions:
                if exc.exception_id == exception_id:
                    target_exc = exc
                    break

        if not target_exc:
            raise ValueError(f"Exception {exception_id} not found.")

        now_str = datetime.now(timezone.utc).isoformat()
        target_exc.is_resolved = True
        target_exc.resolution_action = "WAIVED"
        target_exc.resolution_notes = reason
        target_exc.resolved_by = reviewer_id
        target_exc.resolved_at = now_str

        # Check if all exceptions across timecard are resolved
        all_resolved = all(
            exc.is_resolved
            for day in timecard.days.values()
            for exc in day.exceptions
        )
        if all_resolved:
            timecard.status = TimecardStatus.DRAFT

        if self.ledger:
            self.ledger.record_event(
                event_type=AuditEventType.EXCEPTION_RESOLVED,
                actor=f"REVIEWER:{reviewer_id}",
                target_id=timecard.timecard_id,
                payload={
                    "exception_id": exception_id,
                    "action": "WAIVED",
                    "reason": reason,
                },
            )

        return timecard
