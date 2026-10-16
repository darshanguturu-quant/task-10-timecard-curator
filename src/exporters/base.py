"""Abstract base class for payroll exporters."""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Dict, List
from src.models.employee import Employee
from src.models.timecard import Timecard


class BasePayrollExporter(ABC):
    """Abstract interface for exporting curated, approved timecard batches."""

    @abstractmethod
    def export(
        self,
        timecards: List[Timecard],
        employees: Dict[str, Employee],
        output_path: Path,
        batch_id: str,
    ) -> Path:
        """Serialize approved timecards to disk and return destination path."""
        pass
