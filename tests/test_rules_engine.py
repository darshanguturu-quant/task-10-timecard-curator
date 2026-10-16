"""Comprehensive unit tests for the deterministic rules engine."""

from datetime import datetime
from decimal import Decimal
import pytest

from src.models.employee import Employee
from src.models.punch import PunchEvent, PunchType
from src.models.exception import ExceptionCode
from src.rules.rounder import PunchRounder
from src.rules.state_machine import PunchStateMachine
from src.rules.overtime_calc import OvertimeCalculator
from src.rules.schedule_matcher import ScheduleMatcher
from src.rules.engine import TimecardRulesEngine


def test_flsa_punch_rounding_exact_and_15min():
    """Verify FLSA 7/8 minute rounding rules."""
    # 09:07 rounds down to 09:00
    dt_down = datetime(2026, 10, 5, 9, 7, 30)
    rounded_down = PunchRounder.round_flsa_15min(dt_down)
    assert rounded_down.hour == 9 and rounded_down.minute == 0

    # 09:08 rounds up to 09:15
    dt_up = datetime(2026, 10, 5, 9, 8, 0)
    rounded_up = PunchRounder.round_flsa_15min(dt_up)
    assert rounded_up.hour == 9 and rounded_up.minute == 15

    # 09:53 rounds up to 10:00
    dt_hour_roll = datetime(2026, 10, 5, 9, 53, 0)
    rounded_hour = PunchRounder.round_flsa_15min(dt_hour_roll)
    assert rounded_hour.hour == 10 and rounded_hour.minute == 0

    # Duration calculation
    start = datetime(2026, 10, 5, 9, 0, 0)
    end = datetime(2026, 10, 5, 17, 30, 0)
    dur = PunchRounder.duration_to_decimal_hours(start, end)
    assert dur == Decimal("8.5")


def test_daily_overtime_calculation():
    """Verify daily regular, overtime, and double-time thresholds."""
    # Sub-8 hour
    reg, ot, dt = OvertimeCalculator.calculate_daily_hours(Decimal("6.5"))
    assert (reg, ot, dt) == (Decimal("6.5"), Decimal("0.0"), Decimal("0.0"))

    # Exactly 8 hours
    reg, ot, dt = OvertimeCalculator.calculate_daily_hours(Decimal("8.0"))
    assert (reg, ot, dt) == (Decimal("8.0"), Decimal("0.0"), Decimal("0.0"))

    # 10.5 hours (8h reg, 2.5h OT)
    reg, ot, dt = OvertimeCalculator.calculate_daily_hours(Decimal("10.5"))
    assert (reg, ot, dt) == (Decimal("8.0"), Decimal("2.5"), Decimal("0.0"))

    # 14.0 hours (8h reg, 4h OT, 2h DT)
    reg, ot, dt = OvertimeCalculator.calculate_daily_hours(Decimal("14.0"))
    assert (reg, ot, dt) == (Decimal("8.0"), Decimal("4.0"), Decimal("2.0"))


def test_weekly_overtime_threshold_40h():
    """Verify conversion of regular hours to weekly overtime beyond 40.0 hours."""
    # 6 consecutive 8.0-hour shifts (Monday to Saturday)
    daily = [
        ("2026-10-05", Decimal("8.0"), Decimal("0.0"), Decimal("0.0")),
        ("2026-10-06", Decimal("8.0"), Decimal("0.0"), Decimal("0.0")),
        ("2026-10-07", Decimal("8.0"), Decimal("0.0"), Decimal("0.0")),
        ("2026-10-08", Decimal("8.0"), Decimal("0.0"), Decimal("0.0")),
        ("2026-10-09", Decimal("8.0"), Decimal("0.0"), Decimal("0.0")),  # Reaches 40.0h
        ("2026-10-10", Decimal("8.0"), Decimal("0.0"), Decimal("0.0")),  # All 8h become OT
    ]
    adjusted = OvertimeCalculator.apply_weekly_overtime_threshold(daily)

    # Days 1-5 should have 8.0h regular
    for i in range(5):
        assert adjusted[i][1] == Decimal("8.0")
        assert adjusted[i][2] == Decimal("0.0")

    # Day 6 should have 0 regular, 8.0 overtime
    assert adjusted[5][1] == Decimal("0.0")
    assert adjusted[5][2] == Decimal("8.0")


def test_california_seventh_consecutive_day_rule():
    """Verify 7th day rule: first 8h is Overtime (1.5x), beyond 8h is Double Time (2.0x)."""
    reg, ot, dt = OvertimeCalculator.calculate_daily_hours(Decimal("10.0"), is_seventh_day=True)
    assert reg == Decimal("0.0")
    assert ot == Decimal("8.0")
    assert dt == Decimal("2.0")


def test_punch_state_machine_clean_sequence():
    """Verify clean shift with meal break produces correct net hours and 0 exceptions."""
    punches = [
        PunchEvent(punch_id="P1", employee_id="E1", timestamp="2026-10-05T09:00:00", punch_type=PunchType.CLOCK_IN),
        PunchEvent(punch_id="P2", employee_id="E1", timestamp="2026-10-05T12:30:00", punch_type=PunchType.BREAK_START),
        PunchEvent(punch_id="P3", employee_id="E1", timestamp="2026-10-05T13:00:00", punch_type=PunchType.BREAK_END),
        PunchEvent(punch_id="P4", employee_id="E1", timestamp="2026-10-05T17:30:00", punch_type=PunchType.CLOCK_OUT),
    ]
    intervals, excs = PunchStateMachine.validate_and_decompose("TC-1", "E1", "2026-10-05", punches)
    assert len(excs) == 0
    assert len(intervals) == 1
    assert intervals[0].net_work_hours == Decimal("8.0")
    assert intervals[0].unpaid_break_hours == Decimal("0.5")


def test_punch_state_machine_missing_clock_out():
    """Verify missing clock out raises MISSING_CLOCK_OUT exception."""
    punches = [
        PunchEvent(punch_id="P1", employee_id="E1", timestamp="2026-10-05T09:00:00", punch_type=PunchType.CLOCK_IN),
    ]
    intervals, excs = PunchStateMachine.validate_and_decompose("TC-1", "E1", "2026-10-05", punches)
    assert len(intervals) == 0
    assert len(excs) == 1
    assert excs[0].code == ExceptionCode.MISSING_CLOCK_OUT


def test_punch_state_machine_consecutive_punches_and_missing_in():
    """Verify consecutive clock in and out without in are flagged."""
    punches = [
        PunchEvent(punch_id="P1", employee_id="E1", timestamp="2026-10-05T09:00:00", punch_type=PunchType.CLOCK_IN),
        PunchEvent(punch_id="P2", employee_id="E1", timestamp="2026-10-05T09:15:00", punch_type=PunchType.CLOCK_IN),
    ]
    intervals, excs = PunchStateMachine.validate_and_decompose("TC-1", "E1", "2026-10-05", punches)
    assert any(e.code == ExceptionCode.CONSECUTIVE_PUNCH for e in excs)

    # Missing clock in
    punches_out_only = [
        PunchEvent(punch_id="P3", employee_id="E1", timestamp="2026-10-05T17:00:00", punch_type=PunchType.CLOCK_OUT),
    ]
    _, excs_out = PunchStateMachine.validate_and_decompose("TC-1", "E1", "2026-10-05", punches_out_only)
    assert any(e.code == ExceptionCode.MISSING_CLOCK_IN for e in excs_out)


def test_punch_state_machine_missed_meal_break():
    """Verify shifts >= 5 hours without at least 30m break are flagged."""
    punches = [
        PunchEvent(punch_id="P1", employee_id="E1", timestamp="2026-10-05T09:00:00", punch_type=PunchType.CLOCK_IN),
        PunchEvent(punch_id="P2", employee_id="E1", timestamp="2026-10-05T12:00:00", punch_type=PunchType.BREAK_START),
        PunchEvent(punch_id="P3", employee_id="E1", timestamp="2026-10-05T12:15:00", punch_type=PunchType.BREAK_END),  # Only 15m break!
        PunchEvent(punch_id="P4", employee_id="E1", timestamp="2026-10-05T15:00:00", punch_type=PunchType.CLOCK_OUT),
    ]
    intervals, excs = PunchStateMachine.validate_and_decompose("TC-1", "E1", "2026-10-05", punches)
    assert any(e.code == ExceptionCode.MISSED_MEAL_BREAK for e in excs)


def test_schedule_matcher_and_note_scanning(sample_employee, sample_holidays, sample_leaves):
    """Verify schedule absence flags, holiday crediting, and ambiguous note flags."""
    tc = TimecardRulesEngine.evaluate_timecard(
        timecard_id="TC-RULES-01",
        employee=sample_employee,
        period_start="2026-10-05",
        period_end="2026-10-11",
        punches=[
            # Only worked on Monday 2026-10-05 with an ambiguous note
            PunchEvent(punch_id="P1", employee_id=sample_employee.employee_id, timestamp="2026-10-05T09:00:00", punch_type=PunchType.CLOCK_IN, notes="Badge reader broken"),
            PunchEvent(punch_id="P2", employee_id=sample_employee.employee_id, timestamp="2026-10-05T12:30:00", punch_type=PunchType.BREAK_START),
            PunchEvent(punch_id="P3", employee_id=sample_employee.employee_id, timestamp="2026-10-05T13:00:00", punch_type=PunchType.BREAK_END),
            PunchEvent(punch_id="P4", employee_id=sample_employee.employee_id, timestamp="2026-10-05T17:30:00", punch_type=PunchType.CLOCK_OUT),
        ],
        holidays=sample_holidays,
        leaves=sample_leaves,
    )

    # Monday worked 8.0h
    assert tc.days["2026-10-05"].regular_hours == Decimal("8.0")
    assert any(e.code == ExceptionCode.AMBIGUOUS_NOTE for e in tc.days["2026-10-05"].exceptions)

    # Friday 2026-10-09 has approved PTO (8.0h)
    assert tc.days["2026-10-09"].pto_hours == Decimal("8.0")
    assert not any(e.code == ExceptionCode.UNSCHEDULED_ABSENCE for e in tc.days["2026-10-09"].exceptions)

    # Tuesday 2026-10-06 was not worked and has no leave -> UNSCHEDULED_ABSENCE
    assert any(e.code == ExceptionCode.UNSCHEDULED_ABSENCE for e in tc.days["2026-10-06"].exceptions)
