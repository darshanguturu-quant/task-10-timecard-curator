"""Generic hierarchical JSON payroll exporter."""

from decimal import Decimal
import json
from pathlib import Path
from typing import Dict, List
from src.exporters.base import BasePayrollExporter
from src.models.employee import Employee
from src.models.timecard import Timecard


class GenericJsonPayrollExporter(BasePayrollExporter):
    """Exports comprehensive structured JSON payroll batch."""

    def export(
        self,
        timecards: List[Timecard],
        employees: Dict[str, Employee],
        output_path: Path,
        batch_id: str,
    ) -> Path:
        output_path = Path(output_path).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)

        def default_serializer(o):
            if isinstance(o, Decimal):
                return float(o)
            return str(o)

        payload = {
            "batch_id": batch_id,
            "total_timecards": len(timecards),
            "timecards": [],
        }

        for tc in timecards:
            emp = employees.get(tc.employee_id)
            tc_dict = tc.model_dump()
            tc_dict["employee"] = emp.model_dump() if emp else None
            payload["timecards"].append(tc_dict)

        with open(output_path, mode="w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, default=default_serializer)

        return output_path
