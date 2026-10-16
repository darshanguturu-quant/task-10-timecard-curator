"""Deterministic FLSA and state labor law overtime calculation engine."""

from decimal import Decimal
from typing import Dict, List, Tuple
from src.config import (
    DAILY_OVERTIME_THRESHOLD,
    DAILY_DOUBLETIME_THRESHOLD,
    WEEKLY_OVERTIME_THRESHOLD,
)


class OvertimeCalculator:
    """Computes exact daily, weekly, and 7th-consecutive-day overtime hours."""

    @staticmethod
    def calculate_daily_hours(net_hours: Decimal, is_seventh_day: bool = False) -> Tuple[Decimal, Decimal, Decimal]:
        """Return (regular_hours, overtime_hours, doubletime_hours) for a single day.
        
        If is_seventh_day is True (California standard):
          - First 8h are Overtime (1.5x)
          - Hours beyond 8h are Double Time (2.0x)
          - Regular hours = 0.0
        Otherwise standard daily rules apply:
          - <= 8.0h: Regular
          - > 8.0h and <= 12.0h: 8h Regular, (net - 8h) Overtime
          - > 12.0h: 8h Regular, 4h Overtime, (net - 12h) Double Time
        """
        if net_hours <= Decimal("0.0"):
            return Decimal("0.0"), Decimal("0.0"), Decimal("0.0")

        if is_seventh_day:
            if net_hours <= DAILY_OVERTIME_THRESHOLD:
                return Decimal("0.0"), net_hours, Decimal("0.0")
            else:
                ot = DAILY_OVERTIME_THRESHOLD
                dt = net_hours - DAILY_OVERTIME_THRESHOLD
                return Decimal("0.0"), ot, dt

        if net_hours <= DAILY_OVERTIME_THRESHOLD:
            return net_hours, Decimal("0.0"), Decimal("0.0")
        elif net_hours <= DAILY_DOUBLETIME_THRESHOLD:
            reg = DAILY_OVERTIME_THRESHOLD
            ot = net_hours - DAILY_OVERTIME_THRESHOLD
            return reg, ot, Decimal("0.0")
        else:
            reg = DAILY_OVERTIME_THRESHOLD
            ot = DAILY_DOUBLETIME_THRESHOLD - DAILY_OVERTIME_THRESHOLD  # 4.0h
            dt = net_hours - DAILY_DOUBLETIME_THRESHOLD
            return reg, ot, dt

    @staticmethod
    def apply_weekly_overtime_threshold(daily_breakdowns: List[Tuple[str, Decimal, Decimal, Decimal]]) -> List[Tuple[str, Decimal, Decimal, Decimal]]:
        """Given ordered list of (date_str, reg, ot, dt), apply the 40-hour weekly rule.
        
        Any regular hours exceeding 40.0 cumulative regular hours in the week
        are converted from regular to weekly overtime.
        """
        cumulative_regular = Decimal("0.0")
        adjusted_results: List[Tuple[str, Decimal, Decimal, Decimal]] = []

        for date_str, reg, ot, dt in daily_breakdowns:
            if cumulative_regular + reg <= WEEKLY_OVERTIME_THRESHOLD:
                cumulative_regular += reg
                adjusted_results.append((date_str, reg, ot, dt))
            elif cumulative_regular < WEEKLY_OVERTIME_THRESHOLD:
                allowed_reg = WEEKLY_OVERTIME_THRESHOLD - cumulative_regular
                overflow_ot = reg - allowed_reg
                cumulative_regular = WEEKLY_OVERTIME_THRESHOLD
                adjusted_results.append((date_str, allowed_reg, ot + overflow_ot, dt))
            else:
                # Already at or over 40h regular hours
                adjusted_results.append((date_str, Decimal("0.0"), ot + reg, dt))

        return adjusted_results
