"""Employee, Schedule, Holiday, and Leave domain models."""

from datetime import date, time
from decimal import Decimal
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class ShiftSchedule(BaseModel):
    """Standard scheduled working hours for an employee."""
    schedule_id: str
    name: str  # e.g., "Standard 9-5", "4x10 Compressed", "Weekend Shift"
    work_days: List[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4])  # 0=Mon, 4=Fri
    start_time: str = "09:00"
    end_time: str = "17:30"
    expected_daily_hours: Decimal = Decimal("8.0")
    unpaid_break_minutes: Decimal = Decimal("30.0")


class Holiday(BaseModel):
    """Official company observed paid holiday."""
    date: str  # YYYY-MM-DD
    name: str
    paid_hours: Decimal = Decimal("8.0")


class LeaveRecord(BaseModel):
    """Approved PTO, Sick Leave, or Bereavement record."""
    leave_id: str
    employee_id: str
    date: str  # YYYY-MM-DD
    leave_type: str  # "PTO", "SICK", "BEREAVEMENT", "UNPAID"
    hours: Decimal = Decimal("8.0")
    approved_by: str
    status: str = "APPROVED"


class Employee(BaseModel):
    """Employee roster profile."""
    employee_id: str
    first_name: str
    last_name: str
    email: str
    department: str
    manager_id: Optional[str] = None
    manager_email: Optional[str] = None
    hourly_rate: Optional[Decimal] = None
    is_exempt: bool = False  # True for salaried exempt, False for non-exempt hourly
    schedule: ShiftSchedule = Field(default_factory=lambda: ShiftSchedule(schedule_id="SCHED-DEFAULT", name="Standard 9-5"))

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"
