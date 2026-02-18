"""Load and query resume artifacts from store (JSON file or SQLite)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DEFAULT_ARTIFACTS_PATH = Path(__file__).resolve().parent / "artifacts.json"


def load_artifacts(path: Path | None = None) -> list[dict[str, Any]]:
    """Load artifact list from JSON file."""
    path = path or DEFAULT_ARTIFACTS_PATH
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, list) else data.get("artifacts", [])


def get_artifact_by_id(artifact_id: str, path: Path | None = None) -> dict[str, Any] | None:
    """Return one artifact by id."""
    for a in load_artifacts(path):
        if a.get("id") == artifact_id:
            return a
    return None


def get_artifact_text_verbatim(artifact: dict[str, Any]) -> str:
    """Return canonical text representation (for verbatim check). Role, company, bullets joined."""
    parts = [artifact.get("role", ""), artifact.get("company", "")]
    parts.extend(artifact.get("bullets") or [])
    return "\n".join(parts)
