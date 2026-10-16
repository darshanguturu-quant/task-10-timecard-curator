"""Schedule, holiday, leave, and note pattern matching rules."""

from datetime import datetime, date
from decimal import Decimal
from typing import Dict, List, Optional, Set, Tuple
import uuid

from src.models.employee import Employee, Holiday, LeaveRecord
from src.models.exception import CuratorException, ExceptionCode, ExceptionSeverity
from src.models.punch import PunchEvent


class ScheduleMatcher:
    """Matches actual worked dates against shift schedules, holidays, and approved leaves."""

    AMBIGUOUS_KEYWORDS = [
        "badge", "forgot", "died", "broken", "reader", "around", "about",
        "roughly", "rollback", "deploy", "late", "left", "kiosk", "override",
    ]

    @classmethod
    def check_schedule_and_absences(
        cls,
        timecard_id: str,
        employee: Employee,
        period_dates: List[str],
        worked_dates: Set[str],
        holidays: Dict[str, Holiday],
        leaves: Dict[str, LeaveRecord],
    ) -> Tuple[Dict[str, Decimal], Dict[str, Decimal], List[CuratorException]]:
        """Return (holiday_hours_by_date, pto_hours_by_date, exceptions)."""
        holiday_hours: Dict[str, Decimal] = {}
        pto_hours: Dict[str, Decimal] = {}
        exceptions: List[CuratorException] = []

        scheduled_days = set(employee.schedule.work_days)  # e.g., {0, 1, 2, 3, 4}

        for d_str in period_dates:
            dt = datetime.strptime(d_str, "%Y-%m-%d").date()
            weekday = dt.weekday()

            if weekday in scheduled_days:
                if d_str not in worked_dates:
                    # Not worked on a scheduled day
                    if d_str in holidays:
                        holiday_hours[d_str] = holidays[d_str].paid_hours
                    elif d_str in leaves and leaves[d_str].status == "APPROVED":
                        pto_hours[d_str] = leaves[d_str].hours
                    else:
                        # Unscheduled absence
                        exceptions.append(CuratorException(
                            exception_id=f"EX-{timecard_id}-{d_str}-UNSCHEDULED_ABSENCE",
                            timecard_id=timecard_id,
                            employee_id=employee.employee_id,
                            date=d_str,
                            code=ExceptionCode.UNSCHEDULED_ABSENCE,
                            severity=ExceptionSeverity.HIGH,
                            message=f"No punches recorded on scheduled workday {d_str} ({employee.schedule.name}) and no approved leave/holiday.",
                        ))
            else:
                # Weekend or unscheduled day
                if d_str in worked_dates:
                    # Worked on non-scheduled day - informational or check schedule misalignment
                    pass

        return holiday_hours, pto_hours, exceptions

    @classmethod
    def scan_for_ambiguous_notes(
        cls,
        timecard_id: str,
        employee_id: str,
        punches: List[PunchEvent]
    ) -> List[CuratorException]:
        """Scan punch notes for ambiguity or mentions of equipment failure."""
        exceptions: List[CuratorException] = []
        for p in punches:
            if not p.notes:
                continue
            lower_note = p.notes.lower()
            if any(kw in lower_note for kw in cls.AMBIGUOUS_KEYWORDS):
                date_str = p.timestamp.split("T")[0]
                exceptions.append(CuratorException(
                    exception_id=f"EX-{timecard_id}-{date_str}-AMBIGUOUS_NOTE-{p.punch_id}",
                    timecard_id=timecard_id,
                    employee_id=employee_id,
                    date=date_str,
                    code=ExceptionCode.AMBIGUOUS_NOTE,
                    severity=ExceptionSeverity.MEDIUM,
                    message=f"Ambiguous note on {p.punch_type.value}: '{p.notes}'",
                    punch_id=p.punch_id,
                ))
        return exceptions
