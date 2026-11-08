"""
Ollama client. Uses http://localhost:11434. Unified interface: messages + model -> content string.
"""
from __future__ import annotations

import json
import os
from typing import Any

OLLAMA_BASE = os.environ.get("OLLAMA_BASE", "http://localhost:11434")
OLLAMA_TIMEOUT = int(os.environ.get("OLLAMA_TIMEOUT", "360"))  # seconds; 6 min for cold model load


def llm_call(messages: list[dict[str, str]], model: str = "llama3", **kwargs: Any) -> str:
    """Call Ollama API. messages = [{"role": "system"|"user"|"assistant", "content": "..."}]. Returns assistant content."""
    try:
        import urllib.request
        body = json.dumps({"model": model, "messages": messages, "stream": False, **kwargs}).encode("utf-8")
        req = urllib.request.Request(
            f"{OLLAMA_BASE.rstrip('/')}/api/chat",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=OLLAMA_TIMEOUT) as resp:
            data = json.loads(resp.read().decode())
        return (data.get("message") or {}).get("content") or ""
    except Exception as e:
        raise RuntimeError(f"Ollama call failed: {e}") from e


def make_loader_compatible_call():
    """Return a function with loader signature (system_prompt, user_message, agent_id, config, tool_results, step_input) -> output dict."""
    def _call(
        system_prompt: str,
        user_message: str,
        agent_id: str,
        config: dict[str, Any],
        tool_results: dict[str, Any],
        step_input: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        model = config.get("model") or os.environ.get("LLM_MODEL", "llama3")
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]
        content = llm_call(messages, model=model)
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            return {"content": content, "raw": True}
    return _call
