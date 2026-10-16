"""Markdown period summary report generator."""

from decimal import Decimal
from pathlib import Path
from typing import Dict, List
from src.exporters.base import BasePayrollExporter
from src.models.employee import Employee
from src.models.timecard import Timecard


class MarkdownReportExporter(BasePayrollExporter):
    """Exports human-readable Markdown summary report for payroll administrators."""

    def export(
        self,
        timecards: List[Timecard],
        employees: Dict[str, Employee],
        output_path: Path,
        batch_id: str,
    ) -> Path:
        output_path = Path(output_path).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)

        tot_emp = len(timecards)
        tot_reg = sum((tc.total_regular_hours for tc in timecards), Decimal("0.0"))
        tot_ot = sum((tc.total_overtime_hours for tc in timecards), Decimal("0.0"))
        tot_dt = sum((tc.total_doubletime_hours for tc in timecards), Decimal("0.0"))
        tot_hol = sum((tc.total_holiday_hours for tc in timecards), Decimal("0.0"))
        tot_pto = sum((tc.total_pto_hours for tc in timecards), Decimal("0.0"))
        gross_total = sum((tc.gross_total_hours for tc in timecards), Decimal("0.0"))

        lines = [
            f"# Pay Period Summary Report — Batch {batch_id}",
            "",
            "## 1. High-Level Summary",
            f"- **Employees Processed**: {tot_emp}",
            f"- **Gross Total Hours**: {gross_total:.2f}h",
            f"- **Regular Hours**: {tot_reg:.2f}h",
            f"- **Overtime Hours (1.5x)**: {tot_ot:.2f}h",
            f"- **Double Time Hours (2.0x)**: {tot_dt:.2f}h",
            f"- **Holiday Hours**: {tot_hol:.2f}h",
            f"- **PTO / Sick Hours**: {tot_pto:.2f}h",
            "",
            "## 2. Employee Breakdown",
            "",
            "| ID | Employee | Regular | OT | DT | Holiday | PTO | Total | Status | Approval Token |",
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
        ]

        for tc in sorted(timecards, key=lambda t: t.employee_id):
            emp = employees.get(tc.employee_id)
            name = emp.full_name if emp else tc.employee_id
            lines.append(
                f"| {tc.employee_id} | {name} | {tc.total_regular_hours:.2f}h | "
                f"{tc.total_overtime_hours:.2f}h | {tc.total_doubletime_hours:.2f}h | "
                f"{tc.total_holiday_hours:.2f}h | {tc.total_pto_hours:.2f}h | "
                f"**{tc.gross_total_hours:.2f}h** | {tc.status.value} | `{tc.approval_token or 'N/A'}` |"
            )

        content = "\n".join(lines) + "\n"
        with open(output_path, mode="w", encoding="utf-8") as f:
            f.write(content)

        return output_path
