"""Repository layer for persisting domain models in SQLite."""

from decimal import Decimal
import json
from typing import Dict, List, Optional
from src.models.employee import Employee, Holiday, LeaveRecord, ShiftSchedule
from src.models.punch import PunchEvent, PunchSource, PunchType
from src.models.timecard import Timecard, TimecardStatus
from src.storage.db import TimecardDB


class TimecardRepository:
    """Provides transactional storage and querying of timecard domain objects."""

    def __init__(self, db: Optional[TimecardDB] = None):
        self.db = db or TimecardDB()

    # --- Employees ---
    def save_employee(self, emp: Employee):
        with self.db.get_connection() as conn:
            sched_json = json.dumps(emp.schedule.model_dump(), default=str)
            conn.execute("""
                INSERT INTO employees (
                    employee_id, first_name, last_name, email, department,
                    manager_id, manager_email, hourly_rate, is_exempt, schedule_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(employee_id) DO UPDATE SET
                    first_name=excluded.first_name,
                    last_name=excluded.last_name,
                    email=excluded.email,
                    department=excluded.department,
                    manager_id=excluded.manager_id,
                    manager_email=excluded.manager_email,
                    hourly_rate=excluded.hourly_rate,
                    is_exempt=excluded.is_exempt,
                    schedule_json=excluded.schedule_json;
            """, (
                emp.employee_id, emp.first_name, emp.last_name, emp.email, emp.department,
                emp.manager_id, emp.manager_email, str(emp.hourly_rate) if emp.hourly_rate else None,
                1 if emp.is_exempt else 0, sched_json
            ))
            conn.commit()

    def get_employee(self, employee_id: str) -> Optional[Employee]:
        with self.db.get_connection() as conn:
            row = conn.execute("SELECT * FROM employees WHERE employee_id = ?;", (employee_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            sched = ShiftSchedule(**json.loads(d["schedule_json"]))
            return Employee(
                employee_id=d["employee_id"],
                first_name=d["first_name"],
                last_name=d["last_name"],
                email=d["email"],
                department=d["department"],
                manager_id=d["manager_id"],
                manager_email=d["manager_email"],
                hourly_rate=Decimal(d["hourly_rate"]) if d["hourly_rate"] else None,
                is_exempt=bool(d["is_exempt"]),
                schedule=sched,
            )

    def list_employees(self) -> Dict[str, Employee]:
        with self.db.get_connection() as conn:
            rows = conn.execute("SELECT * FROM employees ORDER BY employee_id;").fetchall()
            emps = {}
            for row in rows:
                d = dict(row)
                sched = ShiftSchedule(**json.loads(d["schedule_json"]))
                emp = Employee(
                    employee_id=d["employee_id"],
                    first_name=d["first_name"],
                    last_name=d["last_name"],
                    email=d["email"],
                    department=d["department"],
                    manager_id=d["manager_id"],
                    manager_email=d["manager_email"],
                    hourly_rate=Decimal(d["hourly_rate"]) if d["hourly_rate"] else None,
                    is_exempt=bool(d["is_exempt"]),
                    schedule=sched,
                )
                emps[emp.employee_id] = emp
            return emps

    # --- Holidays ---
    def save_holiday(self, holiday: Holiday):
        with self.db.get_connection() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO holidays (date, name, paid_hours)
                VALUES (?, ?, ?);
            """, (holiday.date, holiday.name, str(holiday.paid_hours)))
            conn.commit()

    def list_holidays(self) -> Dict[str, Holiday]:
        with self.db.get_connection() as conn:
            rows = conn.execute("SELECT * FROM holidays ORDER BY date;").fetchall()
            hols = {}
            for r in rows:
                hols[r["date"]] = Holiday(
                    date=r["date"],
                    name=r["name"],
                    paid_hours=Decimal(r["paid_hours"]),
                )
            return hols

    # --- Leaves ---
    def save_leave(self, leave: LeaveRecord):
        with self.db.get_connection() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO leaves (leave_id, employee_id, date, leave_type, hours, approved_by, status)
                VALUES (?, ?, ?, ?, ?, ?, ?);
            """, (leave.leave_id, leave.employee_id, leave.date, leave.leave_type, str(leave.hours), leave.approved_by, leave.status))
            conn.commit()

    def list_leaves(self) -> Dict[str, LeaveRecord]:
        with self.db.get_connection() as conn:
            rows = conn.execute("SELECT * FROM leaves ORDER BY date;").fetchall()
            leaves = {}
            for r in rows:
                leaves[r["date"]] = LeaveRecord(
                    leave_id=r["leave_id"],
                    employee_id=r["employee_id"],
                    date=r["date"],
                    leave_type=r["leave_type"],
                    hours=Decimal(r["hours"]),
                    approved_by=r["approved_by"],
                    status=r["status"],
                )
            return leaves

    # --- Punches ---
    def save_punch(self, punch: PunchEvent):
        with self.db.get_connection() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO punches (
                    punch_id, employee_id, timestamp, punch_type, notes, source, is_modified, original_timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """, (
                punch.punch_id, punch.employee_id, punch.timestamp,
                punch.punch_type.value if hasattr(punch.punch_type, "value") else str(punch.punch_type),
                punch.notes,
                punch.source.value if hasattr(punch.source, "value") else str(punch.source),
                1 if punch.is_modified else 0,
                punch.original_timestamp,
            ))
            conn.commit()

    def list_punches_for_employee(self, employee_id: str, period_start: str, period_end: str) -> List[PunchEvent]:
        with self.db.get_connection() as conn:
            rows = conn.execute("""
                SELECT * FROM punches 
                WHERE employee_id = ? AND timestamp >= ? AND timestamp <= ? || 'T23:59:59'
                ORDER BY timestamp ASC;
            """, (employee_id, period_start, period_end)).fetchall()
            punches = []
            for r in rows:
                punches.append(PunchEvent(
                    punch_id=r["punch_id"],
                    employee_id=r["employee_id"],
                    timestamp=r["timestamp"],
                    punch_type=PunchType(r["punch_type"]),
                    notes=r["notes"],
                    source=PunchSource(r["source"]),
                    is_modified=bool(r["is_modified"]),
                    original_timestamp=r["original_timestamp"],
                ))
            return punches

    # --- Timecards ---
    def save_timecard(self, timecard: Timecard):
        def default_serializer(o):
            if isinstance(o, Decimal):
                return str(o)
            return str(o)

        tc_json = json.dumps(timecard.model_dump(), default=default_serializer)
        with self.db.get_connection() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO timecards (
                    timecard_id, employee_id, period_start, period_end, status,
                    total_regular_hours, total_overtime_hours, total_doubletime_hours,
                    total_holiday_hours, total_pto_hours, gross_total_hours,
                    is_approved, approved_by, approval_timestamp, approval_token,
                    exported_at, timecard_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """, (
                timecard.timecard_id, timecard.employee_id, timecard.period_start, timecard.period_end,
                timecard.status.value if hasattr(timecard.status, "value") else str(timecard.status),
                str(timecard.total_regular_hours), str(timecard.total_overtime_hours),
                str(timecard.total_doubletime_hours), str(timecard.total_holiday_hours),
                str(timecard.total_pto_hours), str(timecard.gross_total_hours),
                1 if timecard.is_approved else 0,
                timecard.approved_by, timecard.approval_timestamp, timecard.approval_token,
                timecard.exported_at, tc_json
            ))
            conn.commit()

    def get_timecard(self, timecard_id: str) -> Optional[Timecard]:
        with self.db.get_connection() as conn:
            row = conn.execute("SELECT timecard_json FROM timecards WHERE timecard_id = ?;", (timecard_id,)).fetchone()
            if not row:
                return None
            data = json.loads(row["timecard_json"])
            return Timecard(**data)

    def list_timecards(self) -> List[Timecard]:
        with self.db.get_connection() as conn:
            rows = conn.execute("SELECT timecard_json FROM timecards ORDER BY employee_id ASC;").fetchall()
            return [Timecard(**json.loads(r["timecard_json"])) for r in rows]
