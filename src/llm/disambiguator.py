"""Disambiguation agent for unstructured punch notes and missing entries."""

from decimal import Decimal
from typing import Optional
from src.llm.client import ClaudeCliClient
from src.llm.fallback import HeuristicFallback
from src.models.exception import CandidateFix, CuratorException


class Disambiguator:
    """Interprets free-form punch notes to propose candidate corrections."""

    def __init__(self, client: Optional[ClaudeCliClient] = None):
        self.client = client or ClaudeCliClient()

    def disambiguate(
        self,
        exception: CuratorException,
        note: Optional[str] = None,
        default_end_time: str = "17:30:00"
    ) -> CandidateFix:
        """Propose candidate resolution for a flagged exception."""
        note_text = note or ""

        # Try LLM if available and note contains context
        if self.client.is_available() and note_text:
            prompt = (
                f"You are an expert HR timecard curation assistant.\n"
                f"An employee has an exception: {exception.code.value} on date {exception.date}.\n"
                f"The employee provided the following note:\n"
                f"\"{note_text}\"\n"
                f"Standard scheduled end time is {default_end_time}.\n\n"
                f"Analyze the note and suggest a correction in JSON format:\n"
                f"{{\n"
                f"  \"suggested_action\": \"INSERT_CLOCK_OUT\" or \"UPDATE_TIMESTAMP\" or \"WAIVE\",\n"
                f"  \"suggested_timestamp\": \"YYYY-MM-DDTHH:MM:SS\" (or null),\n"
                f"  \"confidence\": 0.85,\n"
                f"  \"rationale\": \"Explanation of why this fix is proposed\"\n"
                f"}}\n"
                f"Respond ONLY with valid JSON."
            )
            res = self.client.invoke_structured(prompt)
            if res and "suggested_action" in res and "confidence" in res:
                return CandidateFix(
                    fix_id=f"FIX-{exception.exception_id}",
                    exception_id=exception.exception_id,
                    suggested_action=res.get("suggested_action", "MANUAL_REVIEW"),
                    suggested_timestamp=res.get("suggested_timestamp"),
                    confidence=Decimal(str(res.get("confidence", 0.85))),
                    rationale=res.get("rationale", "Proposed via Claude LLM judgment layer."),
                    source="LLM",
                )

        # Fallback to deterministic heuristic
        return HeuristicFallback.disambiguate_note(
            exception=exception,
            note=note_text,
            default_end_time=default_end_time,
        )
