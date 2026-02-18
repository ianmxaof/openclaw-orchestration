"""
Tool permission matrix. Check agent_id vs tool_name before dispatch.
If agent not in config, no tools allowed.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "tool_permissions.yaml"

_cached: dict[str, Any] | None = None


def _load() -> dict[str, Any]:
    global _cached
    if _cached is not None:
        return _cached
    if not CONFIG_PATH.exists():
        _cached = {}
        return _cached
    try:
        import yaml
        with open(CONFIG_PATH, encoding="utf-8") as f:
            _cached = yaml.safe_load(f) or {}
        return _cached
    except Exception:
        _cached = {}
        return _cached


def get_allowed_tools(agent_id: str) -> list[str]:
    """Return list of tool names allowed for this agent. If agent not in config, return []."""
    config = _load()
    entry = config.get(agent_id) if isinstance(config, dict) else None
    if not isinstance(entry, dict):
        return []
    allowed = entry.get("allowed_tools")
    return list(allowed) if isinstance(allowed, list) else []


def is_tool_allowed(agent_id: str, tool_name: str) -> bool:
    """Return True if agent_id is allowed to use tool_name. Default (agent not in config) = False."""
    return tool_name in get_allowed_tools(agent_id)


class ToolNotAllowedError(Exception):
    """Raised when an agent attempts to use a tool not in its permission matrix."""
    def __init__(self, agent_id: str, tool_name: str):
        self.agent_id = agent_id
        self.tool_name = tool_name
        super().__init__(f"Agent {agent_id} is not allowed to use tool {tool_name}")
