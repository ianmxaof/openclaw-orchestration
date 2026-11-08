"""
Agent loader: given an agent id, load from agents/<id>/ (prompt, config, allowed tools).
Execute one step: inject context, call LLM, return structured output.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable

# Default agents dir relative to repo root
DEFAULT_AGENTS_DIR = Path(__file__).resolve().parent.parent / "agents"


def load_agent_config(agents_dir: Path, agent_id: str) -> dict[str, Any]:
    """Load config for an agent from agents/<id>/config.yaml or config.json."""
    agent_path = agents_dir / agent_id
    if not agent_path.is_dir():
        raise FileNotFoundError(f"Agent directory not found: {agent_path}")

    for name in ("config.yaml", "config.yml", "config.json"):
        p = agent_path / name
        if p.exists():
            if p.suffix == ".json":
                import json
                with open(p, encoding="utf-8") as f:
                    return json.load(f)
            try:
                import yaml
                with open(p, encoding="utf-8") as f:
                    return yaml.safe_load(f) or {}
            except ImportError:
                raise RuntimeError("PyYAML required for YAML agent config. pip install pyyaml")
    raise FileNotFoundError(f"No config.yaml or config.json in {agent_path}")


def load_agent_prompt(agents_dir: Path, agent_id: str) -> str:
    """Load system prompt from agents/<id>/prompt.md or prompt.txt."""
    agent_path = agents_dir / agent_id
    for name in ("prompt.md", "prompt.txt", "system.md", "system.txt"):
        p = agent_path / name
        if p.exists():
            return p.read_text(encoding="utf-8")
    return ""


def _resolve_default_llm_call() -> Callable[..., Any]:
    """Use LLM_BACKEND if set (llm.get_llm_call), else stub."""
    import os
    try:
        from llm import get_llm_call
        backend_env = os.environ.get("LLM_BACKEND", "(not set)")
        fn = get_llm_call()
        mod = getattr(fn, "__module__", "") or ""
        if "ollama" in mod:
            print(f"[OpenClaw] LLM: Ollama backend active (LLM_BACKEND={backend_env})")
        elif "openai" in mod:
            print(f"[OpenClaw] LLM: OpenAI backend active (LLM_BACKEND={backend_env})")
        else:
            print(f"[OpenClaw] LLM: STUB (LLM_BACKEND={backend_env}) — set LLM_BACKEND=ollama in same shell before uvicorn")
        return fn
    except Exception as e:
        print(f"[OpenClaw] LLM: fallback to stub — {e}")
        return _default_llm_call


class AgentLoader:
    """Loads agent definitions and runs a single step (context + LLM -> structured output)."""

    def __init__(self, agents_dir: Path | None = None, llm_call: Callable[..., Any] | None = None):
        self._agents_dir = agents_dir or DEFAULT_AGENTS_DIR
        self._llm_call = llm_call or _resolve_default_llm_call()

    def get_config(self, agent_id: str) -> dict[str, Any]:
        return load_agent_config(self._agents_dir, agent_id)

    def get_prompt(self, agent_id: str) -> str:
        return load_agent_prompt(self._agents_dir, agent_id)

    def get_tools(self, agent_id: str) -> list[str]:
        """Return list of tool names this agent is allowed to use."""
        config = self.get_config(agent_id)
        return config.get("tools") or config.get("allowed_tools") or []

    def run_step(
        self,
        agent_id: str,
        *,
        context: dict[str, Any],
        step_input: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Execute one agent step: build messages from prompt + context + step_input, call LLM, return output.
        Identity/guardrails from config/ are injected into context at load time (optional; missing files are OK).
        """
        prompt = self.get_prompt(agent_id)
        config = self.get_config(agent_id)
        tools = self.get_tools(agent_id)

        # Inject identity layer (centralized; no hardcoding in agents)
        try:
            from core.identity import build_system_context
            context = {**context, "system_context": build_system_context(agent_id)}
        except Exception:
            pass

        # Prompt injection shield: sanitize user-supplied text (e.g. JD) before LLM
        prompt_security_flag = False
        try:
            from core.prompt_security import sanitize_user_input
            raw_user_text = ""
            if step_input:
                raw_user_text = (step_input.get("job_description") or step_input.get("payload", {}).get("job_description") or "")
            if isinstance(raw_user_text, str) and raw_user_text:
                sanitized, prompt_security_flag = sanitize_user_input(raw_user_text)
                if prompt_security_flag and step_input and "job_description" in step_input:
                    step_input = {**step_input, "job_description": sanitized}
                elif prompt_security_flag and step_input and "payload" in step_input:
                    p = step_input["payload"] or {}
                    step_input = {**step_input, "payload": {**p, "job_description": sanitized}}
        except Exception:
            pass

        # Build user message from context and step input
        user_parts = []
        if context:
            user_parts.append(f"Context: {_format_context(context)}")
        if step_input:
            user_parts.append(f"Input: {_format_context(step_input)}")
        user_message = "\n\n".join(user_parts) if user_parts else "(no input)"

        # Invoke tools if the agent declares them; enforce tool permission matrix first
        tool_results = {}
        try:
            from core.tool_permissions import is_tool_allowed, ToolNotAllowedError
        except ImportError:
            is_tool_allowed = lambda a, t: True
            class ToolNotAllowedError(Exception):
                pass
        for tool_name in tools:
            if not is_tool_allowed(agent_id, tool_name):
                raise ToolNotAllowedError(agent_id, tool_name)
            tool_results[tool_name] = _invoke_tool_stub(tool_name, context, step_input)

        output = self._llm_call(
            system_prompt=prompt,
            user_message=user_message,
            agent_id=agent_id,
            config=config,
            tool_results=tool_results,
            step_input=step_input or {},
        )
        result = {"agent_id": agent_id, "output": output, "tool_results": tool_results}
        if prompt_security_flag:
            result["prompt_security_flag"] = True
        return result


def _format_context(obj: dict[str, Any]) -> str:
    import json
    return json.dumps(obj, indent=2, default=str)


def _invoke_tool_stub(tool_name: str, context: dict[str, Any], step_input: dict[str, Any] | None) -> Any:
    """Stub: invoke a shared tool by name. Real implementation in tools/."""
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from tools import dispatch_tool
    return dispatch_tool(tool_name, context=context or {}, step_input=step_input or {})


def _default_llm_call(
    system_prompt: str,
    user_message: str,
    agent_id: str,
    config: dict[str, Any],
    tool_results: dict[str, Any],
    step_input: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Default LLM call: stub outputs for pipeline validation. In production, replace with real API.
    """
    step_input = step_input or {}
    # Echo agent
    if "echo" in agent_id.lower():
        return {"echo": user_message, "role": "assistant"}
    # JD Parser: return structured blob from job_description
    if agent_id == "jd_parser":
        jd = step_input.get("job_description") or step_input.get("payload", {}).get("job_description") or ""
        return {"raw_text": jd, "sections": {"full": jd[:500] + "..." if len(jd) > 500 else jd}}
    # Signal extraction: return signal map + decomposition stub
    if agent_id == "signal_extraction":
        jd_struct = step_input.get("jd_structured") or {}
        return {
            "signals": [
                {"type": "hard_requirement", "text": "Python experience", "weight": 1.0},
                {"type": "soft_preference", "text": "Kubernetes", "weight": 0.8},
                {"type": "cultural_signal", "text": "team collaboration", "weight": 0.3},
            ],
            "team_culture": "collaborative, results-oriented",
            "seniority_tells": ["lead", "5+ years"],
            "implicit_gaps": [],
        }
    # Artifact retriever: rank artifact_pool by simple keyword overlap
    if agent_id == "artifact_retriever":
        pool = step_input.get("artifact_pool") or []
        signals = (step_input.get("signal_map") or {}).get("signals") or []
        keywords = [s.get("text", "").lower() for s in signals if s.get("type") in ("hard_requirement", "soft_preference")]
        ranked = []
        for art in pool:
            aid = art.get("id", "")
            text = " ".join(art.get("bullets", []) + art.get("skills", [])).lower()
            if not keywords:
                score = 0.5
            else:
                matches = sum(1 for k in keywords if k in text)
                score = min(1.0, matches / max(len(keywords), 1))
            ranked.append({"artifact_id": aid, "score": round(score, 2), "justification": "Keyword match"})
        ranked.sort(key=lambda x: -x["score"])
        return {"ranked": ranked[:5]}
    # Artifact retriever v2: vector search + graph traversal
    if agent_id == "artifact_retriever_v2":
        pool = step_input.get("artifact_pool") or []
        signal_map = step_input.get("signal_map") or {}
        try:
            from tools.embeddings import embed_text, cosine_similarity
            from store.vector_index import load_index, build_index, search, traverse_neighbors
            from store.artifact_store import load_artifacts
        except Exception:
            # Fallback to keyword ranking like v1
            signals = signal_map.get("signals") or []
            keywords = [s.get("text", "").lower() for s in signals if s.get("type") in ("hard_requirement", "soft_preference")]
            ranked = []
            for art in pool:
                aid = art.get("id", "")
                text = " ".join(art.get("bullets", []) + art.get("skills", [])).lower()
                score = min(1.0, sum(1 for k in keywords if k in text) / max(len(keywords), 1)) if keywords else 0.5
                ranked.append({"artifact_id": aid, "score": round(score, 2), "justification": "Keyword fallback"})
            ranked.sort(key=lambda x: -x["score"])
            return {"ranked": ranked[:5]}
        query_text = " ".join([s.get("text", "") for s in signal_map.get("signals") or []])
        query_embed = embed_text(query_text)
        index = load_index()
        if not index and pool:
            build_index(pool)
            index = load_index()
        top_ids = [aid for aid, _ in search(query_embed, index, top_k=5)]
        expanded_ids = traverse_neighbors(top_ids, pool, max_neighbors=3)
        # Build ranked with scores (reuse similarity for expanded)
        by_id = {a.get("id"): a for a in pool if a.get("id")}
        ranked = []
        for i, aid in enumerate(expanded_ids):
            score = 1.0 - (i * 0.1) if i < len(top_ids) else 0.5
            ranked.append({"artifact_id": aid, "score": round(max(0.2, score), 2), "justification": "Vector + graph"})
        return {"ranked": ranked[:8]}
    # Persona injection: company voice for rewrite style
    if agent_id == "persona_injection":
        return {
            "company_voice": "Formal, metric-driven; prefer strong action verbs and quantified impact.",
            "style_constraints": ["Use past tense", "Lead with outcomes"],
        }
    # Cover letter agent
    if agent_id == "cover_letter_agent":
        voice = (step_input.get("company_voice") or "")[:100]
        return {"cover_letter": f"Dear Hiring Manager,\n\nI am writing to express my interest. My experience aligns with your requirements. {voice}\n\nSincerely,\n[Candidate]"}
    # Consistency check
    if agent_id == "consistency_check":
        return {"passed": True, "score": 0.9, "notes": "Tone and register aligned."}
    # Evaluation agent: run metrics
    if agent_id == "evaluation_agent":
        bullets = step_input.get("tailored_bullets") or []
        cover = step_input.get("cover_letter") or ""
        signal_map = step_input.get("signal_map") or {}
        original_texts = step_input.get("original_artifact_texts") or []
        keywords = [s.get("text", "") for s in signal_map.get("signals") or [] if s.get("type") in ("hard_requirement", "soft_preference")]
        before_text = " ".join(original_texts)
        after_text = " ".join(bullets)
        try:
            from tools.ats_simulation import ats_score_before_after
            ats = ats_score_before_after(before_text, after_text, keywords)
        except Exception:
            ats = {"before": {}, "after": {}, "delta_pct": 0}
        try:
            from tools.factual_drift import drift_score
            drift = drift_score(original_texts, bullets)
        except Exception:
            drift = {"similarity": 0, "passed": True}
        try:
            from tools.distribution_checker import check
            sections = {"experience": after_text, "summary": after_text[:500]}
            dist = check(sections, keywords)
            entropy = dist.get("keyword_distribution_entropy", 0)
        except Exception:
            entropy = 0
        return {
            "ats_before_after": ats,
            "factual_drift": drift,
            "keyword_entropy": entropy,
            "narrative_score": 4,
            "skim_warning": "" if bullets else "No content",
        }
    # Rewrite agent: return tailored bullets from selected_artifact_texts (+ optional company_voice)
    if agent_id == "rewrite_agent":
        texts = step_input.get("selected_artifact_texts") or []
        bullets = []
        for t in texts:
            for line in t.split("\n"):
                line = line.strip()
                if line and not line.startswith("http") and len(line) > 10:
                    bullets.append(line)
        return {"tailored_bullets": bullets[:10] if bullets else ["(No content to tailor.)"]}
    # Hiring manager pass
    if agent_id == "hiring_manager_pass":
        bullets = step_input.get("tailored_bullets") or []
        return {"human_optimized_bullets": bullets, "notes": "Optional human-readability pass applied."}
    # Hybrid framing
    if agent_id == "hybrid_framing":
        return {
            "unifying_narrative": "Reliable systems across development and operations.",
            "suggested_summary": "Experienced in building and operating reliable systems end-to-end.",
        }
    # Council synthesizer (aggregator)
    if agent_id == "council_synthesizer":
        outputs = step_input.get("council_outputs") or []
        return {
            "decision": "proceed",
            "summary": f"Synthesized {len(outputs)} council outputs.",
            "scores": {o.get("agent_id", i): 1 for i, o in enumerate(outputs)},
        }
    return {"message": f"Agent {agent_id} processed the input.", "structured": {"received": True}}
