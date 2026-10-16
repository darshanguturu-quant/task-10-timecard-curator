"""ADP Workforce Now standard paydata CSV exporter."""

import csv
from pathlib import Path
from typing import Dict, List
from src.exporters.base import BasePayrollExporter
from src.models.employee import Employee
from src.models.timecard import Timecard


class AdpPayrollExporter(BasePayrollExporter):
    """Exports timecards to ADP Workforce Now standard paydata CSV format."""

    def export(
        self,
        timecards: List[Timecard],
        employees: Dict[str, Employee],
        output_path: Path,
        batch_id: str,
    ) -> Path:
        output_path = Path(output_path).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)

        headers = ["Co Code", "Batch ID", "File #", "Earnings Code", "Hours"]

        with open(output_path, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(headers)

            for tc in sorted(timecards, key=lambda t: t.employee_id):
                entries = [
                    ("REG", tc.total_regular_hours),
                    ("OVT", tc.total_overtime_hours),
                    ("DBL", tc.total_doubletime_hours),
                    ("HOL", tc.total_holiday_hours),
                    ("PTO", tc.total_pto_hours),
                ]
                for code, hours in entries:
                    if hours > 0:
                        writer.writerow([
                            "AIN",
                            batch_id,
                            tc.employee_id,
                            code,
                            f"{hours:.2f}",
                        ])

        return output_path
