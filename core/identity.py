"""
Identity + guardrails layer. Builds system context from config files for injection into agent prompts.
If config files do not exist, returns empty/minimal context so the system still runs.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


def _load_yaml_safe(path: Path) -> dict[str, Any]:
    """Load YAML file; return {} if missing or on error."""
    if not path.exists():
        return {}
    try:
        import yaml
        with open(path, encoding="utf-8") as f:
            out = yaml.safe_load(f)
            return out if isinstance(out, dict) else {}
    except Exception:
        return {}


def build_system_context(agent_id: str) -> dict[str, Any]:
    """
    Load identity, personality, guardrails, objectives from config/ and return
    a structured dict to inject into agent context. Centralized; do not hardcode in agents.
    """
    result: dict[str, Any] = {
        "identity": _load_yaml_safe(CONFIG_DIR / "identity.yaml"),
        "personality": _load_yaml_safe(CONFIG_DIR / "personality.yaml"),
        "guardrails": _load_yaml_safe(CONFIG_DIR / "guardrails.yaml"),
        "objectives": _load_yaml_safe(CONFIG_DIR / "objectives.yaml"),
        "agent_id": agent_id,
    }
    return result
