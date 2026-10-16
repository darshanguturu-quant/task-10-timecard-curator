"""Gusto payroll CSV exporter."""

import csv
from pathlib import Path
from typing import Dict, List
from src.exporters.base import BasePayrollExporter
from src.models.employee import Employee
from src.models.timecard import Timecard


class GustoPayrollExporter(BasePayrollExporter):
    """Exports timecards to official Gusto hours import CSV format."""

    def export(
        self,
        timecards: List[Timecard],
        employees: Dict[str, Employee],
        output_path: Path,
        batch_id: str,
    ) -> Path:
        output_path = Path(output_path).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)

        headers = [
            "employee_id",
            "first_name",
            "last_name",
            "regular_hours",
            "overtime_hours",
            "double_time_hours",
            "holiday_hours",
            "pto_hours",
            "gross_total_hours",
            "approval_token",
        ]

        with open(output_path, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(headers)

            for tc in sorted(timecards, key=lambda t: t.employee_id):
                emp = employees.get(tc.employee_id)
                first = emp.first_name if emp else tc.employee_id
                last = emp.last_name if emp else ""

                writer.writerow([
                    tc.employee_id,
                    first,
                    last,
                    f"{tc.total_regular_hours:.2f}",
                    f"{tc.total_overtime_hours:.2f}",
                    f"{tc.total_doubletime_hours:.2f}",
                    f"{tc.total_holiday_hours:.2f}",
                    f"{tc.total_pto_hours:.2f}",
                    f"{tc.gross_total_hours:.2f}",
                    tc.approval_token or "UNAPPROVED",
                ])

        return output_path
