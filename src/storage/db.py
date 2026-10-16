"""SQLite storage layer for Timecard Curator with safe connection management."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3
from src.config import DB_PATH


class TimecardDB:
    """Manages SQLite schema for employees, holidays, leaves, punches, and timecards."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = Path(db_path).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def get_connection(self):
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
        finally:
            conn.close()

    def _init_schema(self):
        with self.get_connection() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS employees (
                    employee_id TEXT PRIMARY KEY,
                    first_name TEXT NOT NULL,
                    last_name TEXT NOT NULL,
                    email TEXT NOT NULL,
                    department TEXT NOT NULL,
                    manager_id TEXT,
                    manager_email TEXT,
                    hourly_rate TEXT,
                    is_exempt INTEGER NOT NULL DEFAULT 0,
                    schedule_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS holidays (
                    date TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    paid_hours TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS leaves (
                    leave_id TEXT PRIMARY KEY,
                    employee_id TEXT NOT NULL,
                    date TEXT NOT NULL,
                    leave_type TEXT NOT NULL,
                    hours TEXT NOT NULL,
                    approved_by TEXT NOT NULL,
                    status TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS punches (
                    punch_id TEXT PRIMARY KEY,
                    employee_id TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    punch_type TEXT NOT NULL,
                    notes TEXT,
                    source TEXT NOT NULL,
                    is_modified INTEGER NOT NULL DEFAULT 0,
                    original_timestamp TEXT
                );

                CREATE TABLE IF NOT EXISTS timecards (
                    timecard_id TEXT PRIMARY KEY,
                    employee_id TEXT NOT NULL,
                    period_start TEXT NOT NULL,
                    period_end TEXT NOT NULL,
                    status TEXT NOT NULL,
                    total_regular_hours TEXT NOT NULL,
                    total_overtime_hours TEXT NOT NULL,
                    total_doubletime_hours TEXT NOT NULL,
                    total_holiday_hours TEXT NOT NULL,
                    total_pto_hours TEXT NOT NULL,
                    gross_total_hours TEXT NOT NULL,
                    is_approved INTEGER NOT NULL DEFAULT 0,
                    approved_by TEXT,
                    approval_timestamp TEXT,
                    approval_token TEXT,
                    exported_at TEXT,
                    timecard_json TEXT NOT NULL
                );
            """)
            conn.commit()
