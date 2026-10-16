"""Pytest fixtures for Timecard Curator test suite."""

from decimal import Decimal
from pathlib import Path
import tempfile
import pytest

from src.models.employee import Employee, Holiday, LeaveRecord, ShiftSchedule
from src.storage.db import TimecardDB
from src.storage.repository import TimecardRepository
from src.audit.ledger import AuditLedger


@pytest.fixture
def temp_env():
    """Provides isolated temporary database and repository."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        db_path = Path(tmp_dir) / "test_curator.db"
        db = TimecardDB(db_path)
        repo = TimecardRepository(db)
        ledger = AuditLedger(db_path)
        yield {
            "tmp_dir": Path(tmp_dir),
            "db_path": db_path,
            "db": db,
            "repo": repo,
            "ledger": ledger,
        }


@pytest.fixture
def sample_employee():
    """Standard hourly employee with 9-5 schedule."""
    return Employee(
        employee_id="EMP-TEST-001",
        first_name="Alice",
        last_name="Tester",
        email="alice.tester@example.com",
        department="Engineering",
        hourly_rate=Decimal("40.00"),
        schedule=ShiftSchedule(
            schedule_id="SCHED-M-F",
            name="Standard 9-5",
            work_days=[0, 1, 2, 3, 4],
            start_time="09:00",
            end_time="17:30",
            expected_daily_hours=Decimal("8.0"),
            unpaid_break_minutes=Decimal("30.0"),
        )
    )


@pytest.fixture
def sample_holidays():
    """Test company holidays."""
    return {
        "2026-10-12": Holiday(
            date="2026-10-12",
            name="Indigenous Peoples' Day",
            paid_hours=Decimal("8.0"),
        )
    }


@pytest.fixture
def sample_leaves():
    """Approved employee leave records."""
    return {
        "2026-10-09": LeaveRecord(
            leave_id="LV-TEST-01",
            employee_id="EMP-TEST-001",
            date="2026-10-09",
            leave_type="PTO",
            hours=Decimal("8.0"),
            approved_by="MGR-001",
            status="APPROVED",
        )
    }
