"""Employee reminder generation agent."""

from typing import List, Optional
from src.llm.client import ClaudeCliClient
from src.llm.fallback import HeuristicFallback
from src.models.employee import Employee
from src.models.exception import CuratorException


class ReminderAgent:
    """Drafts context-aware, empathetic reminders for employees with missing punches."""

    def __init__(self, client: Optional[ClaudeCliClient] = None):
        self.client = client or ClaudeCliClient()

    def draft_reminder(
        self,
        employee: Employee,
        exceptions: List[CuratorException],
        cut_off_deadline: str = "Friday at 5:00 PM"
    ) -> str:
        """Draft a personalized reminder message."""
        if not exceptions:
            return f"Hi {employee.first_name}, all your timecard entries are in order. No action required."

        summary_lines = [f"- {exc.date}: {exc.message}" for exc in exceptions]
        exc_summary = "\n".join(summary_lines)

        if self.client.is_available():
            prompt = (
                f"You are a helpful, professional payroll assistant.\n"
                f"Draft a brief, polite, and encouraging email to {employee.first_name} reminding them "
                f"to resolve the following timesheet items before {cut_off_deadline}:\n"
                f"{exc_summary}\n\n"
                f"Keep it under 100 words, friendly, and actionable."
            )
            llm_text = self.client.invoke(prompt)
            if llm_text:
                return llm_text

        return HeuristicFallback.draft_employee_reminder(
            employee_name=employee.first_name,
            exception_summary=exc_summary,
            cut_off_deadline=cut_off_deadline,
        )
