"""Punch events and intervals domain models."""

from enum import Enum
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, Field


class PunchType(str, Enum):
    CLOCK_IN = "CLOCK_IN"
    CLOCK_OUT = "CLOCK_OUT"
    BREAK_START = "BREAK_START"
    BREAK_END = "BREAK_END"


class PunchSource(str, Enum):
    WEB = "WEB"
    MOBILE = "MOBILE"
    BADGE = "BADGE"
    MANUAL = "MANUAL"
    LLM_ADJUSTED = "LLM_ADJUSTED"


class PunchEvent(BaseModel):
    """Atomic time recording event."""
    punch_id: str
    employee_id: str
    timestamp: str  # ISO-8601 string, e.g. "2026-10-05T09:02:00"
    punch_type: PunchType
    notes: Optional[str] = None
    source: PunchSource = PunchSource.WEB
    is_modified: bool = False
    original_timestamp: Optional[str] = None


class ShiftInterval(BaseModel):
    """Calculated continuous working span bounded by clock in and clock out."""
    clock_in: str
    clock_out: str
    gross_hours: Decimal
    unpaid_break_hours: Decimal
    net_work_hours: Decimal
