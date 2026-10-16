"""Deterministic timecard rules engine coordinator."""

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Set

from src.models.employee import Employee, Holiday, LeaveRecord
from src.models.punch import PunchEvent, ShiftInterval
from src.models.timecard import DaySummary, Timecard, TimecardStatus
from src.models.exception import CuratorException
from src.rules.state_machine import PunchStateMachine
from src.rules.overtime_calc import OvertimeCalculator
from src.rules.schedule_matcher import ScheduleMatcher


class TimecardRulesEngine:
    """Orchestrates deterministic validation and hour calculations with zero LLM math."""

    @classmethod
    def evaluate_timecard(
        cls,
        timecard_id: str,
        employee: Employee,
        period_start: str,
        period_end: str,
        punches: List[PunchEvent],
        holidays: Optional[Dict[str, Holiday]] = None,
        leaves: Optional[Dict[str, LeaveRecord]] = None,
    ) -> Timecard:
        """Run full deterministic evaluation across a pay period."""
        holidays = holidays or {}
        leaves = leaves or {}

        # 1. Generate full list of calendar dates in pay period
        start_dt = datetime.strptime(period_start, "%Y-%m-%d").date()
        end_dt = datetime.strptime(period_end, "%Y-%m-%d").date()
        period_dates: List[str] = []
        curr = start_dt
        while curr <= end_dt:
            period_dates.append(curr.strftime("%Y-%m-%d"))
            curr += timedelta(days=1)

        # 2. Group punches by calendar date
        punches_by_date: Dict[str, List[PunchEvent]] = defaultdict(list)
        for p in punches:
            d_str = p.timestamp.split("T")[0]
            punches_by_date[d_str].append(p)

        # 3. Decompose and calculate daily hours
        all_exceptions: List[CuratorException] = []
        daily_intervals: Dict[str, List[ShiftInterval]] = {}
        daily_net_hours: Dict[str, Decimal] = {}
        worked_dates: Set[str] = set()

        for d_str in period_dates:
            day_punches = punches_by_date.get(d_str, [])
            if day_punches:
                worked_dates.add(d_str)

            intervals, excs = PunchStateMachine.validate_and_decompose(
                timecard_id=timecard_id,
                employee_id=employee.employee_id,
                date_str=d_str,
                punches=day_punches,
            )
            daily_intervals[d_str] = intervals
            all_exceptions.extend(excs)

            net_h = sum((iv.net_work_hours for iv in intervals), Decimal("0.0"))
            daily_net_hours[d_str] = net_h

        # 4. Check 7th consecutive day condition (worked all 7 days of period)
        is_7_day_run = len(period_dates) == 7 and all(daily_net_hours[d] > Decimal("0.0") for d in period_dates)

        daily_raw_splits: List[tuple[str, Decimal, Decimal, Decimal]] = []
        for idx, d_str in enumerate(period_dates):
            is_seventh = is_7_day_run and (idx == 6)
            reg, ot, dt = OvertimeCalculator.calculate_daily_hours(
                net_hours=daily_net_hours[d_str],
                is_seventh_day=is_seventh,
            )
            daily_raw_splits.append((d_str, reg, ot, dt))

        # 5. Apply weekly overtime threshold (40h cap on regular hours)
        weekly_adjusted = OvertimeCalculator.apply_weekly_overtime_threshold(daily_raw_splits)
        daily_final_hours: Dict[str, tuple[Decimal, Decimal, Decimal]] = {
            item[0]: (item[1], item[2], item[3]) for item in weekly_adjusted
        }

        # 6. Check absences, holidays, and leaves
        emp_leaves = {
            d: l for d, l in leaves.items() if l.employee_id == employee.employee_id
        }
        hol_hrs, pto_hrs, abs_excs = ScheduleMatcher.check_schedule_and_absences(
            timecard_id=timecard_id,
            employee=employee,
            period_dates=period_dates,
            worked_dates=worked_dates,
            holidays=holidays,
            leaves=emp_leaves,
        )
        all_exceptions.extend(abs_excs)

        # 7. Scan for ambiguous notes
        note_excs = ScheduleMatcher.scan_for_ambiguous_notes(
            timecard_id=timecard_id,
            employee_id=employee.employee_id,
            punches=punches,
        )
        all_exceptions.extend(note_excs)

        # Group exceptions by date
        excs_by_date: Dict[str, List[CuratorException]] = defaultdict(list)
        for exc in all_exceptions:
            excs_by_date[exc.date].append(exc)

        # 8. Assemble DaySummary and Timecard
        days: Dict[str, DaySummary] = {}
        tot_reg = Decimal("0.0")
        tot_ot = Decimal("0.0")
        tot_dt = Decimal("0.0")
        tot_hol = Decimal("0.0")
        tot_pto = Decimal("0.0")

        for d_str in period_dates:
            reg, ot, dt = daily_final_hours[d_str]
            h_hrs = hol_hrs.get(d_str, Decimal("0.0"))
            p_hrs = pto_hrs.get(d_str, Decimal("0.0"))
            day_total = reg + ot + dt + h_hrs + p_hrs

            tot_reg += reg
            tot_ot += ot
            tot_dt += dt
            tot_hol += h_hrs
            tot_pto += p_hrs

            days[d_str] = DaySummary(
                date=d_str,
                punches=punches_by_date.get(d_str, []),
                regular_hours=round(reg, 2),
                overtime_hours=round(ot, 2),
                doubletime_hours=round(dt, 2),
                holiday_hours=round(h_hrs, 2),
                pto_hours=round(p_hrs, 2),
                total_hours=round(day_total, 2),
                is_seventh_day=(is_7_day_run and d_str == period_dates[-1]),
                exceptions=excs_by_date.get(d_str, []),
            )

        gross_tot = tot_reg + tot_ot + tot_dt + tot_hol + tot_pto
        status = TimecardStatus.FLAGGED if all_exceptions else TimecardStatus.DRAFT

        return Timecard(
            timecard_id=timecard_id,
            employee_id=employee.employee_id,
            period_start=period_start,
            period_end=period_end,
            status=status,
            days=days,
            total_regular_hours=round(tot_reg, 2),
            total_overtime_hours=round(tot_ot, 2),
            total_doubletime_hours=round(tot_dt, 2),
            total_holiday_hours=round(tot_hol, 2),
            total_pto_hours=round(tot_pto, 2),
            gross_total_hours=round(gross_tot, 2),
        )
