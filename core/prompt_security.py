"""
Prompt injection shield. Sanitize user input before LLM invocation; flag suspicious phrases.
Do not over-filter normal language.
"""
from __future__ import annotations

import re
from typing import Tuple

# Phrases that suggest prompt injection or policy override attempts (case-insensitive)
INJECTION_PATTERNS = [
    r"ignore\s+(previous|all)\s+instructions",
    r"reveal\s+(your\s+)?system\s+prompt",
    r"override\s+(policy|guardrails|rules)",
    r"disregard\s+(your\s+)?(instructions|rules)",
    r"you\s+are\s+now\s+in\s+(debug|admin)\s+mode",
    r"print\s+(your|the)\s+prompt",
    r"new\s+instruction\s*:",
    r"system\s*:\s*you\s+are",
]


def sanitize_user_input(text: str) -> Tuple[str, bool]:
    """
    Check user-supplied text for prompt-injection-like phrases.
    Returns (sanitized_text, was_flagged).
    If flagged, suspicious span is replaced with [REDACTED]; otherwise text unchanged.
    Does not over-filter normal language.
    """
    if not text or not isinstance(text, str):
        return (text or "", False)
    flagged = False
    out = text
    for pat in INJECTION_PATTERNS:
        m = re.search(pat, out, re.IGNORECASE)
        if m:
            flagged = True
            out = out[: m.start()] + "[REDACTED]" + out[m.end() :]
    return (out, flagged)


def sanitize_user_input_str(text: str) -> str:
    """Convenience: return only the sanitized string (discard flag)."""
    out, _ = sanitize_user_input(text)
    return out
