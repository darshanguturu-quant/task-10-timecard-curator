"""Punch sequence state machine and chronological validation."""

from datetime import datetime
from decimal import Decimal
from typing import List, Tuple
import uuid

from src.config import MEAL_BREAK_THRESHOLD_HOURS, MINIMUM_MEAL_BREAK_MINUTES
from src.models.punch import PunchEvent, PunchType, ShiftInterval
from src.models.exception import CuratorException, ExceptionCode, ExceptionSeverity
from src.rules.rounder import PunchRounder


class PunchStateMachine:
    """Validates punch transitions and decomposes punches into shift intervals."""

    @staticmethod
    def parse_iso(ts_str: str) -> datetime:
        return datetime.fromisoformat(ts_str)

    @classmethod
    def validate_and_decompose(
        cls,
        timecard_id: str,
        employee_id: str,
        date_str: str,
        punches: List[PunchEvent]
    ) -> Tuple[List[ShiftInterval], List[CuratorException]]:
        """Validate chronological sequence of punches and return intervals and exceptions."""
        if not punches:
            return [], []

        # Sort chronologically
        sorted_punches = sorted(punches, key=lambda p: cls.parse_iso(p.timestamp))
        exceptions: List[CuratorException] = []
        intervals: List[ShiftInterval] = []

        current_in: PunchEvent = None
        current_break_start: PunchEvent = None
        accumulated_break_seconds = Decimal("0.0")

        for p in sorted_punches:
            # Check negative duration
            p_dt = cls.parse_iso(p.timestamp)

            if p.punch_type == PunchType.CLOCK_IN:
                if current_in is not None:
                    # Consecutive clock in
                    exceptions.append(CuratorException(
                        exception_id=f"EX-{timecard_id}-{date_str}-CONSECUTIVE_IN-{p.punch_id}",
                        timecard_id=timecard_id,
                        employee_id=employee_id,
                        date=date_str,
                        code=ExceptionCode.CONSECUTIVE_PUNCH,
                        severity=ExceptionSeverity.CRITICAL,
                        message=f"Consecutive CLOCK_IN detected at {p.timestamp} without preceding CLOCK_OUT.",
                        punch_id=p.punch_id,
                    ))
                current_in = p
                current_break_start = None
                accumulated_break_seconds = Decimal("0.0")

            elif p.punch_type == PunchType.BREAK_START:
                if current_in is None:
                    exceptions.append(CuratorException(
                        exception_id=f"EX-{timecard_id}-{date_str}-BREAK_NO_IN-{p.punch_id}",
                        timecard_id=timecard_id,
                        employee_id=employee_id,
                        date=date_str,
                        code=ExceptionCode.CONSECUTIVE_PUNCH,
                        severity=ExceptionSeverity.HIGH,
                        message=f"BREAK_START at {p.timestamp} without an active CLOCK_IN.",
                        punch_id=p.punch_id,
                    ))
                elif current_break_start is not None:
                    exceptions.append(CuratorException(
                        exception_id=f"EX-{timecard_id}-{date_str}-CONSECUTIVE_BREAK-{p.punch_id}",
                        timecard_id=timecard_id,
                        employee_id=employee_id,
                        date=date_str,
                        code=ExceptionCode.CONSECUTIVE_PUNCH,
                        severity=ExceptionSeverity.HIGH,
                        message=f"Consecutive BREAK_START at {p.timestamp}.",
                        punch_id=p.punch_id,
                    ))
                else:
                    current_break_start = p

            elif p.punch_type == PunchType.BREAK_END:
                if current_break_start is None:
                    exceptions.append(CuratorException(
                        exception_id=f"EX-{timecard_id}-{date_str}-BREAK_END_NO_START-{p.punch_id}",
                        timecard_id=timecard_id,
                        employee_id=employee_id,
                        date=date_str,
                        code=ExceptionCode.CONSECUTIVE_PUNCH,
                        severity=ExceptionSeverity.HIGH,
                        message=f"BREAK_END at {p.timestamp} without an active BREAK_START.",
                        punch_id=p.punch_id,
                    ))
                else:
                    b_start_dt = cls.parse_iso(current_break_start.timestamp)
                    break_secs = Decimal(str((p_dt - b_start_dt).total_seconds()))
                    if break_secs < Decimal("0.0"):
                        exceptions.append(CuratorException(
                            exception_id=f"EX-{timecard_id}-{date_str}-NEG_BREAK-{p.punch_id}",
                            timecard_id=timecard_id,
                            employee_id=employee_id,
                            date=date_str,
                            code=ExceptionCode.NEGATIVE_DURATION,
                            severity=ExceptionSeverity.CRITICAL,
                            message=f"Break duration is negative: {current_break_start.timestamp} to {p.timestamp}.",
                            punch_id=p.punch_id,
                        ))
                    else:
                        accumulated_break_seconds += break_secs
                    current_break_start = None

            elif p.punch_type == PunchType.CLOCK_OUT:
                if current_in is None:
                    exceptions.append(CuratorException(
                        exception_id=f"EX-{timecard_id}-{date_str}-OUT_NO_IN-{p.punch_id}",
                        timecard_id=timecard_id,
                        employee_id=employee_id,
                        date=date_str,
                        code=ExceptionCode.MISSING_CLOCK_IN,
                        severity=ExceptionSeverity.CRITICAL,
                        message=f"CLOCK_OUT at {p.timestamp} without preceding CLOCK_IN.",
                        punch_id=p.punch_id,
                    ))
                else:
                    in_dt = cls.parse_iso(current_in.timestamp)
                    total_span_secs = Decimal(str((p_dt - in_dt).total_seconds()))

                    if total_span_secs < Decimal("0.0"):
                        exceptions.append(CuratorException(
                            exception_id=f"EX-{timecard_id}-{date_str}-NEG_SHIFT-{p.punch_id}",
                            timecard_id=timecard_id,
                            employee_id=employee_id,
                            date=date_str,
                            code=ExceptionCode.NEGATIVE_DURATION,
                            severity=ExceptionSeverity.CRITICAL,
                            message=f"Shift duration is negative: {current_in.timestamp} to {p.timestamp}.",
                            punch_id=p.punch_id,
                        ))
                    else:
                        gross_hours = round(total_span_secs / Decimal("3600.0"), 4)
                        break_hours = round(accumulated_break_seconds / Decimal("3600.0"), 4)
                        net_work_hours = max(Decimal("0.0"), gross_hours - break_hours)

                        # Check meal break policy (> 5h shift requires >= 30m break)
                        if gross_hours >= MEAL_BREAK_THRESHOLD_HOURS:
                            break_minutes = break_hours * Decimal("60.0")
                            if break_minutes < MINIMUM_MEAL_BREAK_MINUTES:
                                exceptions.append(CuratorException(
                                    exception_id=f"EX-{timecard_id}-{date_str}-MEAL_BREAK-{p.punch_id}",
                                    timecard_id=timecard_id,
                                    employee_id=employee_id,
                                    date=date_str,
                                    code=ExceptionCode.MISSED_MEAL_BREAK,
                                    severity=ExceptionSeverity.MEDIUM,
                                    message=f"Shift of {gross_hours:.2f}h had only {break_minutes:.1f}m break (minimum {MINIMUM_MEAL_BREAK_MINUTES}m required).",
                                    punch_id=p.punch_id,
                                ))

                        intervals.append(ShiftInterval(
                            clock_in=current_in.timestamp,
                            clock_out=p.timestamp,
                            gross_hours=gross_hours,
                            unpaid_break_hours=break_hours,
                            net_work_hours=net_work_hours,
                        ))

                    current_in = None
                    current_break_start = None
                    accumulated_break_seconds = Decimal("0.0")

        # After loop, if still clocked in -> MISSING_CLOCK_OUT
        if current_in is not None:
            exceptions.append(CuratorException(
                exception_id=f"EX-{timecard_id}-{date_str}-MISSING_CLOCK_OUT-{current_in.punch_id}",
                timecard_id=timecard_id,
                employee_id=employee_id,
                date=date_str,
                code=ExceptionCode.MISSING_CLOCK_OUT,
                severity=ExceptionSeverity.HIGH,
                message=f"Employee clocked in at {current_in.timestamp} but never clocked out.",
                punch_id=current_in.punch_id,
            ))

        return intervals, exceptions
