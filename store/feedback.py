"""
Feedback and outcome logging. Structured storage only; no automation yet.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FEEDBACK_PATH = Path(__file__).resolve().parent / "feedback.json"
OUTCOMES_PATH = Path(__file__).resolve().parent / "outcomes.json"


def _read_json(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _write_json(path: Path, data: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=str)


def log_feedback(run_id: str, note: str, category: str = "general", **extra: Any) -> None:
    """Append a feedback entry. category e.g. override, manual_edit, correction."""
    entries = _read_json(FEEDBACK_PATH)
    entries.append({"run_id": run_id, "note": note, "category": category, **extra})
    _write_json(FEEDBACK_PATH, entries)


def log_outcome(run_id: str, callback: bool, sentiment: str = "", **extra: Any) -> None:
    """Append an outcome entry (e.g. interview callback, recruiter reply)."""
    entries = _read_json(OUTCOMES_PATH)
    entries.append({"run_id": run_id, "callback": callback, "sentiment": sentiment, **extra})
    _write_json(OUTCOMES_PATH, entries)


def get_feedback(run_id: str | None = None) -> list[dict[str, Any]]:
    """Return feedback entries, optionally filtered by run_id."""
    entries = _read_json(FEEDBACK_PATH)
    if run_id is not None:
        entries = [e for e in entries if e.get("run_id") == run_id]
    return entries


def get_outcomes(run_id: str | None = None) -> list[dict[str, Any]]:
    """Return outcome entries, optionally filtered by run_id."""
    entries = _read_json(OUTCOMES_PATH)
    if run_id is not None:
        entries = [e for e in entries if e.get("run_id") == run_id]
    return entries
