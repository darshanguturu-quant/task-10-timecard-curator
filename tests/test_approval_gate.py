"""Unit tests for the Human Approval Gateway and exception reviewer."""

from decimal import Decimal
import pytest

from src.approval.gateway import ApprovalGateway, ApprovalGateBlockedError
from src.approval.reviewer import ExceptionReviewer
from src.models.audit import AuditEventType
from src.models.exception import CandidateFix, CuratorException, ExceptionCode, ExceptionSeverity
from src.models.timecard import DaySummary, Timecard, TimecardStatus
from src.models.punch import PunchEvent, PunchType


def test_approval_gateway_approves_clean_timecard(temp_env):
    """Verify approval gateway produces authorization token and transitions state."""
    gateway = ApprovalGateway(temp_env["ledger"])
    tc = Timecard(
        timecard_id="TC-APP-01",
        employee_id="E1",
        period_start="2026-10-05",
        period_end="2026-10-11",
        status=TimecardStatus.DRAFT,
        gross_total_hours=Decimal("40.0"),
    )
    approved_tc = gateway.approve_timecard(tc, approver_id="ADMIN-01")
    assert approved_tc.is_approved is True
    assert approved_tc.status == TimecardStatus.APPROVED
    assert approved_tc.approved_by == "ADMIN-01"
    assert approved_tc.approval_token is not None
    assert len(approved_tc.approval_token) == 16


def test_approval_gateway_blocks_critical_exceptions(temp_env):
    """Verify approval gateway strictly blocks sign-off if unhandled critical exceptions exist."""
    gateway = ApprovalGateway(temp_env["ledger"])
    tc = Timecard(
        timecard_id="TC-BLOCKED-01",
        employee_id="E1",
        period_start="2026-10-05",
        period_end="2026-10-11",
        status=TimecardStatus.FLAGGED,
        days={
            "2026-10-06": DaySummary(
                date="2026-10-06",
                exceptions=[
                    CuratorException(
                        exception_id="EX-B1",
                        timecard_id="TC-BLOCKED-01",
                        employee_id="E1",
                        date="2026-10-06",
                        code=ExceptionCode.MISSING_CLOCK_OUT,
                        severity=ExceptionSeverity.HIGH,
                        message="Missing clock out",
                        is_resolved=False,
                    )
                ]
            )
        }
    )
    with pytest.raises(ApprovalGateBlockedError) as exc_info:
        gateway.approve_timecard(tc, approver_id="ADMIN-01")
    assert "blocking exception" in str(exc_info.value)


def test_mark_exported_requires_prior_approval(temp_env):
    """Verify timecard cannot be exported without prior managerial sign-off."""
    gateway = ApprovalGateway(temp_env["ledger"])
    tc = Timecard(
        timecard_id="TC-EXP-01",
        employee_id="E1",
        period_start="2026-10-05",
        period_end="2026-10-11",
        status=TimecardStatus.DRAFT,
        is_approved=False,
    )
    with pytest.raises(ApprovalGateBlockedError):
        gateway.mark_exported(tc, export_batch_id="BATCH-001")

    # Now approve and export
    gateway.approve_timecard(tc, approver_id="ADMIN-01")
    exported_tc = gateway.mark_exported(tc, export_batch_id="BATCH-001")
    assert exported_tc.status == TimecardStatus.EXPORTED
    assert exported_tc.exported_at is not None


def test_exception_reviewer_accepts_fix(temp_env, sample_employee):
    """Verify reviewer applies candidate fix and resolves exception."""
    reviewer = ExceptionReviewer(ledger=temp_env["ledger"], repo=temp_env["repo"])
    tc = Timecard(
        timecard_id="TC-REV-01",
        employee_id=sample_employee.employee_id,
        period_start="2026-10-05",
        period_end="2026-10-05",
        status=TimecardStatus.FLAGGED,
        days={
            "2026-10-05": DaySummary(
                date="2026-10-05",
                punches=[
                    PunchEvent(punch_id="P1", employee_id=sample_employee.employee_id, timestamp="2026-10-05T09:00:00", punch_type=PunchType.CLOCK_IN),
                    PunchEvent(punch_id="P2", employee_id=sample_employee.employee_id, timestamp="2026-10-05T12:30:00", punch_type=PunchType.BREAK_START),
                    PunchEvent(punch_id="P3", employee_id=sample_employee.employee_id, timestamp="2026-10-05T13:00:00", punch_type=PunchType.BREAK_END),
                ],
                exceptions=[
                    CuratorException(
                        exception_id="EX-REV-01",
                        timecard_id="TC-REV-01",
                        employee_id=sample_employee.employee_id,
                        date="2026-10-05",
                        code=ExceptionCode.MISSING_CLOCK_OUT,
                        severity=ExceptionSeverity.HIGH,
                        message="Missing clock out",
                        candidate_fix=CandidateFix(
                            fix_id="FIX-1",
                            exception_id="EX-REV-01",
                            suggested_action="INSERT_CLOCK_OUT",
                            suggested_timestamp="2026-10-05T17:30:00",
                            suggested_punch_type="CLOCK_OUT",
                            confidence=Decimal("0.85"),
                            rationale="Applied standard schedule clock out time.",
                        )
                    )
                ]
            )
        }
    )

    new_tc = reviewer.accept_candidate_fix(
        timecard=tc,
        exception_id="EX-REV-01",
        reviewer_id="MGR-001",
        employee=sample_employee,
    )
    # The new timecard should now have a clock out, net hours calculated, and 0 open exceptions!
    assert new_tc.status == TimecardStatus.DRAFT
    assert new_tc.days["2026-10-05"].regular_hours > Decimal("0.0")


def test_exception_reviewer_waives_exception(temp_env):
    """Verify reviewer can waive non-critical or informational exceptions."""
    reviewer = ExceptionReviewer(ledger=temp_env["ledger"])
    tc = Timecard(
        timecard_id="TC-WAIVE-01",
        employee_id="E1",
        period_start="2026-10-05",
        period_end="2026-10-11",
        status=TimecardStatus.FLAGGED,
        days={
            "2026-10-05": DaySummary(
                date="2026-10-05",
                exceptions=[
                    CuratorException(
                        exception_id="EX-W1",
                        timecard_id="TC-WAIVE-01",
                        employee_id="E1",
                        date="2026-10-05",
                        code=ExceptionCode.MISSED_MEAL_BREAK,
                        severity=ExceptionSeverity.LOW,
                        message="Short break",
                    )
                ]
            )
        }
    )
    updated = reviewer.waive_exception(
        timecard=tc,
        exception_id="EX-W1",
        reason="Manager authorized short break due to release.",
        reviewer_id="MGR-001",
    )
    assert updated.days["2026-10-05"].exceptions[0].is_resolved is True
    assert updated.days["2026-10-05"].exceptions[0].resolution_action == "WAIVED"
    assert updated.status == TimecardStatus.DRAFT
