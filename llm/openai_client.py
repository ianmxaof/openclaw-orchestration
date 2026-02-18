"""
OpenAI-compatible API client. Model from config/env. Unified interface: messages + model -> content string.
"""
from __future__ import annotations

import json
import os
from typing import Any


def llm_call(messages: list[dict[str, str]], model: str = "gpt-4o-mini", **kwargs: Any) -> str:
    """Call OpenAI API. messages = [{"role": "system"|"user"|"assistant", "content": "..."}]. Returns assistant content."""
    try:
        openai = __import__("openai")
        client = getattr(openai, "OpenAI", None) or openai
        api = client() if callable(client) else client
        resp = api.chat.completions.create(model=model, messages=messages, **kwargs)
        return (resp.choices[0].message.content or "") if resp.choices else ""
    except Exception as e:
        raise RuntimeError(f"OpenAI call failed: {e}") from e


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
        model = config.get("model") or os.environ.get("LLM_MODEL", "gpt-4o-mini")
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
