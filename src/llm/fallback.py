"""Heuristic rule-based fallback engine for offline or mock environments."""

from decimal import Decimal
import re
from typing import Dict, Any, List, Optional
from src.models.exception import CandidateFix, CuratorException, ExceptionCode


class HeuristicFallback:
    """Provides high-quality deterministic heuristics when LLM is unavailable."""

    @staticmethod
    def parse_time_from_text(text: str, prefer_end_time: bool = False) -> Optional[str]:
        """Extract HH:MM:SS from phrases, distinguishing start times vs end times when both appear."""
        # Find all 12-hour occurrences: [('8', '45', 'am'), ('5', '15', 'pm')]
        matches12 = list(re.finditer(r"(\d{1,2}):(\d{2})\s*(am|pm)", text, re.IGNORECASE))
        if matches12:
            target_match = matches12[-1] if prefer_end_time and len(matches12) > 1 else matches12[0]
            h = int(target_match.group(1))
            m = int(target_match.group(2))
            meridiem = target_match.group(3).lower()
            if meridiem == "pm" and h != 12:
                h += 12
            elif meridiem == "am" and h == 12:
                h = 0
            return f"{h:02d}:{m:02d}:00"

        # Check for 24-hour standalone time without adjacent ISO characters (e.g., '17:30')
        matches24 = list(re.finditer(r"(?<![\d:T-])([01]?\d|2[0-3]):([0-5]\d)(?![\d:T-])", text))
        if matches24:
            target_match = matches24[-1] if prefer_end_time and len(matches24) > 1 else matches24[0]
            h = int(target_match.group(1))
            m = int(target_match.group(2))
            return f"{h:02d}:{m:02d}:00"

        return None

    @classmethod
    def disambiguate_note(cls, exception: CuratorException, note: str, default_end_time: str = "17:30:00") -> CandidateFix:
        """Heuristically propose a fix based on punch notes and exception type."""
        is_missing_out = (exception.code == ExceptionCode.MISSING_CLOCK_OUT)
        time_str = cls.parse_time_from_text(note, prefer_end_time=is_missing_out)

        if exception.code == ExceptionCode.MISSING_CLOCK_OUT:
            suggested_time = time_str if time_str else default_end_time
            return CandidateFix(
                fix_id=f"FIX-{exception.exception_id}",
                exception_id=exception.exception_id,
                suggested_action="INSERT_CLOCK_OUT",
                suggested_timestamp=f"{exception.date}T{suggested_time}",
                suggested_punch_type="CLOCK_OUT",
                confidence=Decimal("0.85") if time_str else Decimal("0.70"),
                rationale=f"Extracted timestamp '{suggested_time}' from employee notes: '{note}'" if time_str else f"Applied scheduled shift end time '{default_end_time}'.",
                source="RULES_ENGINE",
            )
        elif exception.code == ExceptionCode.AMBIGUOUS_NOTE:
            if time_str:
                return CandidateFix(
                    fix_id=f"FIX-{exception.exception_id}",
                    exception_id=exception.exception_id,
                    suggested_action="UPDATE_TIMESTAMP",
                    suggested_timestamp=f"{exception.date}T{time_str}",
                    confidence=Decimal("0.85"),
                    rationale=f"Adjusted punch timestamp to stated time '{time_str}' based on equipment failure explanation.",
                    source="RULES_ENGINE",
                )
            else:
                return CandidateFix(
                    fix_id=f"FIX-{exception.exception_id}",
                    exception_id=exception.exception_id,
                    suggested_action="WAIVE",
                    confidence=Decimal("0.75"),
                    rationale=f"Informational note acknowledged. Retained actual punch timestamp.",
                    source="RULES_ENGINE",
                )
        else:
            return CandidateFix(
                fix_id=f"FIX-{exception.exception_id}",
                exception_id=exception.exception_id,
                suggested_action="MANUAL_REVIEW",
                confidence=Decimal("0.50"),
                rationale="Requires manager review.",
                source="RULES_ENGINE",
            )

    @staticmethod
    def draft_employee_reminder(employee_name: str, exception_summary: str, cut_off_deadline: str) -> str:
        return (
            f"Hi {employee_name},\n\n"
            f"Our automated timesheet curator noticed an open item on your timecard:\n"
            f"{exception_summary}\n\n"
            f"Please review and submit your correction before the pay period cut-off ({cut_off_deadline}) "
            f"to ensure your payroll is processed on time without delay.\n\n"
            f"Thank you,\nPayroll Operations"
        )

    @staticmethod
    def draft_manager_escalation(manager_name: str, employee_name: str, exception_details: str) -> str:
        return (
            f"Attention {manager_name},\n\n"
            f"Employee {employee_name} has unresolved critical timecard exceptions that require managerial authorization:\n"
            f"{exception_details}\n\n"
            f"Please approve or adjust the proposed punch entries in the curator portal before period close.\n\n"
            f"Payroll Compliance Team"
        )

    @staticmethod
    def generate_executive_summary(total_employees: int, total_hours: Decimal, total_ot_hours: Decimal, open_exceptions: int) -> str:
        ot_pct = (total_ot_hours / total_hours * Decimal("100.0")) if total_hours > Decimal("0.0") else Decimal("0.0")
        return (
            f"### Pay Period Executive Summary\n"
            f"- **Employees Processed**: {total_employees}\n"
            f"- **Total Gross Hours**: {total_hours:.2f}h\n"
            f"- **Total Overtime Hours**: {total_ot_hours:.2f}h ({ot_pct:.1f}% of total)\n"
            f"- **Unresolved Exceptions**: {open_exceptions}\n"
            f"- **Payroll Status**: {'READY FOR RELEASE' if open_exceptions == 0 else 'ACTION REQUIRED (Blocked)'}\n"
        )
