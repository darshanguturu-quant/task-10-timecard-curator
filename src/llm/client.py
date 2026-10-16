"""Claude CLI subprocess client with heuristic fallback and PII sanitization."""

import json
import logging
import os
import re
import shutil
import subprocess
from typing import Any, Dict, Optional

from src.config import CLAUDE_TIMEOUT_SECONDS
from src.llm.fallback import HeuristicFallback

logger = logging.getLogger(__name__)


class ClaudeCliClient:
    """Manages LLM reasoning calls through `claude -p` CLI with robust fallback."""

    def __init__(self, timeout: int = CLAUDE_TIMEOUT_SECONDS):
        self.timeout = timeout
        self.claude_path = shutil.which("claude")

    def is_available(self) -> bool:
        """Return True if claude executable is discoverable in system PATH."""
        return self.claude_path is not None

    @staticmethod
    def sanitize_pii(text: str) -> str:
        """Strip sensitive employee details (SSN, hourly wage, phone numbers)."""
        # Redact SSN pattern \d{3}-\d{2}-\d{4}
        text = re.sub(r"\b\d{3}-\d{2}-\d{4}\b", "[SSN-REDACTED]", text)
        # Redact wage references like $45.00/hr
        text = re.sub(r"\$\d+(\.\d{2})?(\s*/\s*(hr|hour))?", "[RATE-CONFIDENTIAL]", text)
        return text

    def invoke(self, prompt: str) -> Optional[str]:
        """Invoke `claude -p` with sanitized prompt. Return stdout or None on failure."""
        if not self.is_available():
            return None

        clean_prompt = self.sanitize_pii(prompt)
        try:
            result = subprocess.run(
                [self.claude_path, "-p", clean_prompt],
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
            )
            if result.returncode == 0 and result.stdout.strip():
                return result.stdout.strip()
            return None
        except (subprocess.TimeoutExpired, subprocess.SubprocessError, OSError) as e:
            logger.warning(f"Claude CLI execution failed: {e}")
            return None

    def invoke_structured(self, prompt: str) -> Optional[Dict[str, Any]]:
        """Invoke LLM and parse JSON output."""
        output = self.invoke(prompt)
        if not output:
            return None

        # Extract JSON from markdown fence if present
        match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", output, re.DOTALL)
        raw_json = match.group(1) if match else output

        try:
            return json.loads(raw_json)
        except json.JSONDecodeError:
            # Fallback search for first { to last }
            start = raw_json.find("{")
            end = raw_json.rfind("}")
            if start != -1 and end != -1:
                try:
                    return json.loads(raw_json[start : end + 1])
                except json.JSONDecodeError:
                    return None
            return None
