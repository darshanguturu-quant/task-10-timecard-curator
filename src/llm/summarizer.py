"""Executive pay period anomaly and readiness summarizer."""

from decimal import Decimal
from typing import List, Optional
from src.llm.client import ClaudeCliClient
from src.llm.fallback import HeuristicFallback
from src.models.timecard import Timecard


class ExecutiveSummarizer:
    """Produces high-level executive summaries of pay period status and anomalies."""

    def __init__(self, client: Optional[ClaudeCliClient] = None):
        self.client = client or ClaudeCliClient()

    def summarize_period(self, timecards: List[Timecard]) -> str:
        """Generate executive briefing for payroll administrator."""
        total_emp = len(timecards)
        total_hours = sum((tc.gross_total_hours for tc in timecards), Decimal("0.0"))
        total_ot = sum((tc.total_overtime_hours + tc.total_doubletime_hours for tc in timecards), Decimal("0.0"))
        
        all_exceptions = []
        for tc in timecards:
            for day in tc.days.values():
                all_exceptions.extend([e for e in day.exceptions if not e.is_resolved])

        open_exc_count = len(all_exceptions)

        if self.client.is_available():
            prompt = (
                f"You are a Senior Payroll Officer.\n"
                f"Generate a crisp, 3-bullet executive briefing for period close:\n"
                f"- Total Employees: {total_emp}\n"
                f"- Total Hours: {total_hours}\n"
                f"- Overtime Hours: {total_ot}\n"
                f"- Unresolved Exceptions: {open_exc_count}\n"
                f"State whether payroll is approved to release and specify any urgent risks."
            )
            llm_text = self.client.invoke(prompt)
            if llm_text:
                return llm_text

        return HeuristicFallback.generate_executive_summary(
            total_employees=total_emp,
            total_hours=total_hours,
            total_ot_hours=total_ot,
            open_exceptions=open_exc_count,
        )
