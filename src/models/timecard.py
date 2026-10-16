"""Day summary and Timecard domain models."""

from decimal import Decimal
from enum import Enum
from typing import Dict, List, Optional
from pydantic import BaseModel, Field
from src.models.punch import PunchEvent
from src.models.exception import CuratorException


class TimecardStatus(str, Enum):
    DRAFT = "DRAFT"
    FLAGGED = "FLAGGED"
    UNDER_REVIEW = "UNDER_REVIEW"
    APPROVED = "APPROVED"
    EXPORTED = "EXPORTED"


class DaySummary(BaseModel):
    """Calculated hours and state for an employee on a single calendar day."""
    date: str  # YYYY-MM-DD
    punches: List[PunchEvent] = Field(default_factory=list)
    regular_hours: Decimal = Decimal("0.0")
    overtime_hours: Decimal = Decimal("0.0")
    doubletime_hours: Decimal = Decimal("0.0")
    holiday_hours: Decimal = Decimal("0.0")
    pto_hours: Decimal = Decimal("0.0")
    total_hours: Decimal = Decimal("0.0")
    is_seventh_day: bool = False
    exceptions: List[CuratorException] = Field(default_factory=list)


class Timecard(BaseModel):
    """Pay period timesheet for an individual employee."""
    timecard_id: str
    employee_id: str
    period_start: str  # YYYY-MM-DD
    period_end: str    # YYYY-MM-DD
    status: TimecardStatus = TimecardStatus.DRAFT
    days: Dict[str, DaySummary] = Field(default_factory=dict)
    
    # Totals across period (Deterministic Decimal sums)
    total_regular_hours: Decimal = Decimal("0.0")
    total_overtime_hours: Decimal = Decimal("0.0")
    total_doubletime_hours: Decimal = Decimal("0.0")
    total_holiday_hours: Decimal = Decimal("0.0")
    total_pto_hours: Decimal = Decimal("0.0")
    gross_total_hours: Decimal = Decimal("0.0")

    is_approved: bool = False
    approved_by: Optional[str] = None
    approval_timestamp: Optional[str] = None
    approval_token: Optional[str] = None
    exported_at: Optional[str] = None
