"""
Local LLM runtime. Unified interface via LLM_BACKEND=stub|ollama|openai.
Returns a callable compatible with core.loader AgentLoader(llm_call=...).
"""
from __future__ import annotations

import os
from typing import Any, Callable

_BACKEND = (os.environ.get("LLM_BACKEND") or "stub").strip().lower()


def get_backend() -> str:
    """Return current backend name for debugging."""
    return _BACKEND


def _stub_call(
    system_prompt: str,
    user_message: str,
    agent_id: str,
    config: dict[str, Any],
    tool_results: dict[str, Any],
    step_input: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Use default stub from loader (imported lazily to avoid circular deps)."""
    from core.loader import _default_llm_call
    return _default_llm_call(system_prompt, user_message, agent_id, config, tool_results, step_input or {})


def get_llm_call() -> Callable[..., dict[str, Any]]:
    """
    Return LLM callable for AgentLoader. Reads LLM_BACKEND (stub|ollama|openai).
    If backend unavailable, fallback to stub with warning.
    """
    if _BACKEND == "stub":
        return _stub_call
    if _BACKEND == "ollama":
        try:
            from llm.ollama_client import make_loader_compatible_call
            return make_loader_compatible_call()
        except Exception as e:
            import warnings
            warnings.warn(f"Ollama backend unavailable, using stub: {e}", UserWarning)
            return _stub_call
    if _BACKEND == "openai":
        try:
            from llm.openai_client import make_loader_compatible_call
            return make_loader_compatible_call()
        except Exception as e:
            import warnings
            warnings.warn(f"OpenAI backend unavailable, using stub: {e}", UserWarning)
            return _stub_call
    return _stub_call
