"""Manager escalation agent for high-risk unresolved exceptions."""

from typing import List, Optional
from src.llm.client import ClaudeCliClient
from src.llm.fallback import HeuristicFallback
from src.models.employee import Employee
from src.models.exception import CuratorException


class EscalationAgent:
    """Recommends and drafts manager escalations when critical timesheet items remain unresolved."""

    def __init__(self, client: Optional[ClaudeCliClient] = None):
        self.client = client or ClaudeCliClient()

    def draft_escalation(
        self,
        manager_name: str,
        employee: Employee,
        exceptions: List[CuratorException]
    ) -> str:
        """Draft an escalation notice to a direct supervisor."""
        summary_lines = [f"- {exc.date} [{exc.severity.value}]: {exc.message}" for exc in exceptions]
        exc_details = "\n".join(summary_lines)

        if self.client.is_available():
            prompt = (
                f"You are a payroll compliance advisor.\n"
                f"Write a concise escalation alert to Manager {manager_name} regarding unsubmitted or unresolved "
                f"critical timecard exceptions for team member {employee.full_name}:\n"
                f"{exc_details}\n\n"
                f"Request prompt action and authorization in the curator dashboard."
            )
            llm_text = self.client.invoke(prompt)
            if llm_text:
                return llm_text

        return HeuristicFallback.draft_manager_escalation(
            manager_name=manager_name,
            employee_name=employee.full_name,
            exception_details=exc_details,
        )
