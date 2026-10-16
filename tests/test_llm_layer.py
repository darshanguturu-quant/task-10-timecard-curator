"""Unit tests for the LLM judgment layer and heuristic fallbacks."""

from decimal import Decimal
import pytest

from src.llm.client import ClaudeCliClient
from src.llm.fallback import HeuristicFallback
from src.llm.disambiguator import Disambiguator
from src.llm.reminder import ReminderAgent
from src.llm.escalation import EscalationAgent
from src.llm.summarizer import ExecutiveSummarizer
from src.models.employee import Employee
from src.models.exception import CuratorException, ExceptionCode, ExceptionSeverity
from src.models.timecard import Timecard, DaySummary


def test_claude_cli_pii_sanitization():
    """Verify that employee SSNs and hourly wage rates are redacted prior to model invocation."""
    raw_prompt = "Employee John Doe with SSN 123-45-6789 earning $45.50/hr submitted punch late."
    sanitized = ClaudeCliClient.sanitize_pii(raw_prompt)
    assert "123-45-6789" not in sanitized
    assert "[SSN-REDACTED]" in sanitized
    assert "$45.50" not in sanitized
    assert "[RATE-CONFIDENTIAL]" in sanitized


def test_heuristic_fallback_time_parsing():
    """Verify robust extraction of times from unstructured employee notes."""
    note = "Badge reader died at 8:45 AM, worked until 5:15 PM fixing database indices"
    
    # Start time
    start_time = HeuristicFallback.parse_time_from_text(note, prefer_end_time=False)
    assert start_time == "08:45:00"

    # End time
    end_time = HeuristicFallback.parse_time_from_text(note, prefer_end_time=True)
    assert end_time == "17:15:00"

    # 24-hour time
    note_24 = "Left building at 18:00"
    t24 = HeuristicFallback.parse_time_from_text(note_24)
    assert t24 == "18:00:00"


def test_disambiguator_proposes_fix():
    """Verify disambiguator creates structured candidate fixes with confidence."""
    disambiguator = Disambiguator()
    exc = CuratorException(
        exception_id="EX-TEST-1",
        timecard_id="TC-1",
        employee_id="EMP-1",
        date="2026-10-06",
        code=ExceptionCode.MISSING_CLOCK_OUT,
        severity=ExceptionSeverity.HIGH,
        message="Employee clocked in at 09:00:00 but never clocked out.",
    )
    fix = disambiguator.disambiguate(
        exception=exc,
        note="Worked late on release until 18:30",
        default_end_time="17:30:00",
    )
    assert fix.suggested_action == "INSERT_CLOCK_OUT"
    assert fix.suggested_timestamp == "2026-10-06T18:30:00"
    assert fix.confidence >= Decimal("0.70")


def test_reminder_agent_drafting(sample_employee):
    """Verify reminder agent drafts context-aware, polite reminder."""
    agent = ReminderAgent()
    exc = CuratorException(
        exception_id="EX-TEST-1",
        timecard_id="TC-1",
        employee_id=sample_employee.employee_id,
        date="2026-10-06",
        code=ExceptionCode.MISSING_CLOCK_OUT,
        severity=ExceptionSeverity.HIGH,
        message="Missing clock out at end of shift.",
    )
    msg = agent.draft_reminder(sample_employee, [exc], cut_off_deadline="Friday at 5pm")
    assert sample_employee.first_name in msg
    assert "Friday at 5pm" in msg
    assert "2026-10-06" in msg


def test_escalation_agent_drafting(sample_employee):
    """Verify escalation agent drafts supervisor alert."""
    agent = EscalationAgent()
    exc = CuratorException(
        exception_id="EX-TEST-1",
        timecard_id="TC-1",
        employee_id=sample_employee.employee_id,
        date="2026-10-06",
        code=ExceptionCode.CONSECUTIVE_PUNCH,
        severity=ExceptionSeverity.CRITICAL,
        message="Illegal consecutive punch sequence.",
    )
    msg = agent.draft_escalation(
        manager_name="Sarah",
        employee=sample_employee,
        exceptions=[exc],
    )
    assert "Sarah" in msg
    assert sample_employee.full_name in msg
    assert "CRITICAL" in msg


def test_executive_summarizer():
    """Verify executive summary generation across period timecards."""
    summarizer = ExecutiveSummarizer()
    tc1 = Timecard(
        timecard_id="TC-1",
        employee_id="E1",
        period_start="2026-10-05",
        period_end="2026-10-11",
        total_regular_hours=Decimal("40.0"),
        total_overtime_hours=Decimal("5.0"),
        gross_total_hours=Decimal("45.0"),
    )
    summary = summarizer.summarize_period([tc1])
    assert "Employees Processed" in summary and "1" in summary
    assert "45.00h" in summary
    assert "READY FOR RELEASE" in summary
