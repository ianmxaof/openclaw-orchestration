"""
Runner: for a registered module, run steps in order.
At each "gate" step, pause and return control to API (human-in-the-loop) or run a programmatic check.
"""
from __future__ import annotations

from typing import Any

from .loader import AgentLoader
from .registry import ModuleRegistry, get_registry


STEP_TYPE_AGENT = "agent"
STEP_TYPE_GATE = "gate"
STEP_TYPE_COUNCIL = "council"


def run_workflow(
    module_id: str,
    payload: dict[str, Any],
    *,
    registry: ModuleRegistry | None = None,
    loader: AgentLoader | None = None,
    run_id: str | None = None,
    resume_after_gate: str | None = None,
) -> dict[str, Any]:
    """
    Run a workflow by module_id. Payload includes job description, mode, gate overrides.
    If resume_after_gate is set, execution continues from after that gate step.
    Returns run result with status, steps_run, gate_paused_at (if paused), and output.
    """
    registry = registry or get_registry()
    loader = loader or AgentLoader()
    module = registry.get(module_id)
    if not module:
        return {"ok": False, "error": f"Module not found: {module_id}"}

    steps = module.get("steps") or []
    if not steps:
        return {"ok": False, "error": "Module has no steps"}

    mode = payload.get("mode") or "dev"
    context: dict[str, Any] = {
        "mode": mode,
        "payload": payload,
        "run_id": run_id,
    }
    # Inject artifact pool for resume_tailoring (and similar modules that need it)
    if module_id == "resume_tailoring":
        try:
            from store.artifact_store import load_artifacts
            context["artifact_pool"] = load_artifacts()
        except Exception:
            context["artifact_pool"] = []
    context["state"] = {}
    steps_run: list[dict[str, Any]] = []
    state: dict[str, Any] = {}
    gate_paused_at: str | None = None

    skip_until = resume_after_gate  # If resuming, skip steps until we pass this gate id

    for i, step_def in enumerate(steps):
        step_id = step_def.get("id") or f"step_{i}"
        step_type = step_def.get("type") or STEP_TYPE_AGENT
        agent_id = step_def.get("agent_id") or step_def.get("agent")
        context["state"] = state

        if skip_until:
            if step_type == STEP_TYPE_GATE and step_def.get("id") == skip_until:
                skip_until = None
            else:
                continue

        if step_type == STEP_TYPE_AGENT:
            if not agent_id:
                return {"ok": False, "error": f"Step {step_id} missing agent_id", "steps_run": steps_run}
            step_input = _step_input_from_payload(step_def, payload, state, steps_run, context)
            try:
                result = loader.run_step(agent_id, context=context, step_input=step_input)
            except Exception as e:
                return {
                    "ok": False,
                    "error": str(e),
                    "steps_run": steps_run,
                    "failed_step": step_id,
                }
            steps_run.append({"step_id": step_id, "type": STEP_TYPE_AGENT, "result": result})
            state[step_id] = result.get("output")
            if result.get("prompt_security_flag"):
                state["_prompt_security_flag"] = True
            # Profile lock: cap ops-heavy artifacts when mode is developer
            if module_id == "resume_tailoring" and (agent_id or "").lower() == "artifact_retriever":
                state[step_id] = _apply_profile_lock(state[step_id], payload)
            context["state"] = state
            context["steps_run"] = steps_run
            continue

        if step_type == STEP_TYPE_COUNCIL:
            # Multi-agent council: run agents (sequential), then aggregator
            council_agents = step_def.get("agents") or []
            aggregator_id = step_def.get("aggregator")
            if not council_agents or not aggregator_id:
                return {"ok": False, "error": f"Council step {step_id} needs agents and aggregator", "steps_run": steps_run}
            council_input = _step_input_from_payload(step_def, payload, state, steps_run, context)
            council_outputs: list[dict[str, Any]] = []
            for c_agent_id in council_agents:
                try:
                    c_result = loader.run_step(c_agent_id, context=context, step_input=council_input)
                    council_outputs.append({"agent_id": c_agent_id, "output": c_result.get("output")})
                except Exception as e:
                    return {"ok": False, "error": str(e), "steps_run": steps_run, "failed_step": step_id}
            agg_input = {**council_input, "council_outputs": council_outputs}
            try:
                agg_result = loader.run_step(aggregator_id, context=context, step_input=agg_input)
            except Exception as e:
                return {"ok": False, "error": str(e), "steps_run": steps_run, "failed_step": step_id}
            state[step_id] = agg_result.get("output")
            steps_run.append({"step_id": step_id, "type": STEP_TYPE_COUNCIL, "result": {"council_outputs": council_outputs, "aggregator_output": agg_result.get("output")}})
            context["state"] = state
            context["steps_run"] = steps_run
            continue

        if step_type == STEP_TYPE_GATE:
            gate_id = step_def.get("id") or f"gate_{i}"
            validation = step_def.get("validation")
            gate_action = payload.get("gate_overrides", {}).get(gate_id)
            if validation == "selection_validation":
                # When auto_approve, skip validation and inject empty selection so pipeline can continue
                if gate_action == "auto_approve":
                    state[gate_id] = {"approved": True, "selected_artifact_ids": [], "selected_artifact_texts": []}
                    steps_run.append({"step_id": gate_id, "type": STEP_TYPE_GATE, "result": state[gate_id]})
                    continue
                # Programmatic gate: run verbatim check, inject selected_artifact_texts into state
                retrieval_step_id = step_def.get("retrieval_step_id") or _find_retrieval_step_id(steps)
                ok_val, gate_result = _run_selection_validation(state, retrieval_step_id)
                if not ok_val:
                    return {
                        "ok": False,
                        "error": gate_result.get("error", "Selection validation failed"),
                        "steps_run": steps_run,
                    }
                state[gate_id] = gate_result
                steps_run.append({"step_id": gate_id, "type": STEP_TYPE_GATE, "result": gate_result})
                continue
            if validation == "consistency_check_pass":
                # When auto_approve, skip consistency check so pipeline can complete
                if gate_action == "auto_approve":
                    state[gate_id] = {"approved": True, "consistency_passed": True}
                    steps_run.append({"step_id": gate_id, "type": STEP_TYPE_GATE, "result": state[gate_id]})
                    continue
                # Check that consistency_check agent step passed
                check_step_id = step_def.get("check_step_id") or "consistency_check"
                check_output = state.get(check_step_id)
                passed = (check_output or {}).get("passed") if isinstance(check_output, dict) else None
                if passed is not True:
                    return {
                        "ok": False,
                        "error": "Consistency check failed: resume and cover letter mismatch",
                        "steps_run": steps_run,
                        "consistency_result": check_output,
                    }
                state[gate_id] = {"approved": True, "consistency_passed": True}
                steps_run.append({"step_id": gate_id, "type": STEP_TYPE_GATE, "result": state[gate_id]})
                continue
            gate_action = payload.get("gate_overrides", {}).get(gate_id)
            if gate_action == "auto_approve":
                steps_run.append({"step_id": gate_id, "type": STEP_TYPE_GATE, "result": {"approved": True}})
                continue
            # Pause for human approval unless auto_approve
            gate_paused_at = gate_id
            return {
                "ok": True,
                "paused": True,
                "gate_paused_at": gate_paused_at,
                "run_id": run_id,
                "steps_run": steps_run,
                "state": state,
                "context": context,
            }

    return {
        "ok": True,
        "paused": False,
        "run_id": run_id,
        "steps_run": steps_run,
        "state": state,
        "output": state,
    }


def _step_input_from_payload(
    step_def: dict[str, Any],
    payload: dict[str, Any],
    state: dict[str, Any],
    steps_run: list[dict[str, Any]],
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build step input from payload, state, and context."""
    context = context or {}
    input_map = step_def.get("input") or step_def.get("inputs") or {}
    if not input_map:
        result = {"payload": payload, "state": state}
        if context.get("artifact_pool") is not None:
            result["artifact_pool"] = context["artifact_pool"]
        return result
    result: dict[str, Any] = {}
    for key, source in input_map.items():
        if isinstance(source, str) and source.startswith("state."):
            parts = source.split(".")[1:]  # drop "state"
            if not parts:
                continue
            val = state.get(parts[0])
            for p in parts[1:]:
                val = (val or {}).get(p)
            result[key] = val
        elif isinstance(source, str) and source.startswith("__context."):
            ctx_key = source.split(".", 1)[1]
            result[key] = context.get(ctx_key)
        elif isinstance(source, str) and source == "payload":
            result[key] = payload
        else:
            result[key] = payload.get(source) if source in payload else state.get(source)
    result.setdefault("payload", payload)
    result.setdefault("state", state)
    if context.get("artifact_pool") is not None and "artifact_pool" not in result:
        result["artifact_pool"] = context["artifact_pool"]
    return result


# Max fraction of selected artifacts that can be ops-tagged when mode is dev (configurable)
DEFAULT_MAX_OPS_PCT_DEV = 0.4


def _apply_profile_lock(retrieval_output: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """Cap % of selected artifacts that are ops-tagged when mode is dev. Returns updated output."""
    mode = (payload.get("mode") or "").lower()
    if mode != "dev":
        return retrieval_output
    ranked = retrieval_output.get("ranked") or []
    if not ranked:
        return retrieval_output
    try:
        from store.artifact_store import get_artifact_by_id
    except Exception:
        return retrieval_output
    max_ops_pct = payload.get("max_ops_pct") if payload.get("max_ops_pct") is not None else DEFAULT_MAX_OPS_PCT_DEV
    if max_ops_pct is None:
        max_ops_pct = DEFAULT_MAX_OPS_PCT_DEV
    allowed_ops = max(0, int(len(ranked) * max_ops_pct))
    kept: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []  # for audit logging
    ops_count = 0
    for r in ranked:
        aid = r.get("artifact_id")
        art = get_artifact_by_id(aid) if aid else None
        tags = (art or {}).get("tags") or []
        is_ops = "ops" in [t.lower() for t in tags]
        if is_ops:
            if ops_count < allowed_ops:
                kept.append(r)
                ops_count += 1
            else:
                dropped.append({"artifact_id": aid, "reason": "ops_cap_exceeded", "mode": "dev"})
        else:
            kept.append(r)
    out = {**retrieval_output, "ranked": kept}
    if dropped:
        out["_profile_lock_dropped"] = dropped  # audit: which artifacts were dropped and why
    return out


def _find_retrieval_step_id(steps: list[dict[str, Any]]) -> str:
    for s in steps:
        if (s.get("agent_id") or s.get("agent") or "").lower() == "artifact_retriever":
            return s.get("id") or "artifact_retriever"
    return "artifact_retriever"


def _run_selection_validation(state: dict[str, Any], retrieval_step_id: str) -> tuple[bool, dict[str, Any]]:
    """
    Validate that every selected artifact id exists in corpus and text is verbatim.
    Returns (ok, result_dict). result_dict has selected_artifact_texts and optionally approved=True.
    """
    try:
        from store.artifact_store import get_artifact_by_id, load_artifacts, get_artifact_text_verbatim
    except Exception:
        return False, {"error": "Store not available for selection validation"}
    retrieval_output = state.get(retrieval_step_id)
    if not retrieval_output:
        return False, {"error": "No retrieval output to validate"}
    # Handle both full step result (output key) and raw output
    if isinstance(retrieval_output, dict) and "ranked" in retrieval_output:
        ranked = retrieval_output["ranked"]
    elif isinstance(retrieval_output, dict) and "output" in retrieval_output:
        out = retrieval_output["output"]
        ranked = out.get("ranked", []) if isinstance(out, dict) else []
    else:
        ranked = retrieval_output.get("ranked", []) if isinstance(retrieval_output, dict) else []
    if not ranked:
        return False, {"error": "No ranked selection to validate"}
    artifact_ids = [r.get("artifact_id") for r in ranked if r.get("artifact_id")]
    selected_texts: list[str] = []
    for aid in artifact_ids:
        art = get_artifact_by_id(aid)
        if not art:
            return False, {"error": f"Artifact id not in corpus: {aid}"}
        selected_texts.append(get_artifact_text_verbatim(art))
    return True, {
        "approved": True,
        "selected_artifact_ids": artifact_ids,
        "selected_artifact_texts": selected_texts,
    }
