"""Deterministic punch rounding algorithms."""

from datetime import datetime
from decimal import Decimal


class PunchRounder:
    """Enforces configurable punch rounding rules (Exact vs FLSA 7/8 minute rule)."""

    @staticmethod
    def round_exact_minutes(dt: datetime) -> datetime:
        """Strip seconds to nearest minute."""
        return dt.replace(second=0, microsecond=0)

    @staticmethod
    def round_flsa_15min(dt: datetime) -> datetime:
        """Apply FLSA 7/8 minute rule (nearest 15-minute interval: :00, :15, :30, :45).
        
        Minutes 1-7 round down to :00; 8-14 round up to :15.
        Minutes 16-22 round down to :15; 23-29 round up to :30.
        Minutes 31-37 round down to :30; 38-44 round up to :45.
        Minutes 46-52 round down to :45; 53-59 round up to :00 of next hour.
        """
        minute = dt.minute
        remainder = minute % 15
        
        if remainder <= 7:
            delta_mins = -remainder
        else:
            delta_mins = 15 - remainder

        rounded_minute = minute + delta_mins
        if rounded_minute == 60:
            from datetime import timedelta
            base = dt.replace(minute=0, second=0, microsecond=0)
            return base + timedelta(hours=1)
        else:
            return dt.replace(minute=rounded_minute, second=0, microsecond=0)

    @staticmethod
    def duration_to_decimal_hours(start_dt: datetime, end_dt: datetime) -> Decimal:
        """Compute exact duration in decimal hours rounded to 4 decimal places."""
        seconds = Decimal(str((end_dt - start_dt).total_seconds()))
        hours = seconds / Decimal("3600.0")
        return round(hours, 4)
