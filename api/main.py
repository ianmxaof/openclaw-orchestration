"""
FastAPI app: health, list modules, invoke workflow (module_id, payload).
Payload includes job description, mode, and gate overrides.
Resume after gate via POST with run_id and resume_after_gate.
"""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

# Load .env before any LLM-related code (fixes LLM_BACKEND with uvicorn --reload on Windows)
_REPO_ROOT = Path(__file__).resolve().parent.parent
import os
_env_path = _REPO_ROOT / ".env"
if _env_path.exists():
    try:
        from dotenv import load_dotenv
        load_dotenv(_env_path, override=True)
    except ImportError:
        pass
    # Ensure LLM_BACKEND from project .env wins (bypasses dotenv override quirks)
    raw = _env_path.read_text(encoding="utf-8")
    for line in raw.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            if k.strip() == "LLM_BACKEND":
                val = v.strip().strip('"').strip("'")
                os.environ["LLM_BACKEND"] = val
                print(f"[OpenClaw] .env path: {_env_path.resolve()}")
                print(f"[OpenClaw] Parsed LLM_BACKEND={val!r} — effective: {os.environ.get('LLM_BACKEND')!r}")
                break
    else:
        print(f"[OpenClaw] No LLM_BACKEND in .env at {_env_path.resolve()}")

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

# Ensure repo root is on path
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from core.registry import get_registry
from core.runner import run_workflow
from store.run_memory import get_run as get_run_from_store, save_run as save_run_to_store, update_run_result as update_run_in_store


app = FastAPI(title="OpenClaw Orchestration", version="0.1.0")


class InvokePayload(BaseModel):
    job_description: str | None = None
    mode: str = Field(default="dev", description="dev | ops | hybrid")
    gate_overrides: dict[str, str] = Field(default_factory=dict, description="e.g. {'selection_gate': 'auto_approve'}")


class InvokeRequest(BaseModel):
    module_id: str = Field(..., description="e.g. resume_tailoring")
    payload: InvokePayload = Field(default_factory=InvokePayload)


class ResumeRequest(BaseModel):
    run_id: str
    resume_after_gate: str
    gate_overrides: dict[str, str] = Field(default_factory=dict)


@app.get("/health")
def health():
    return {"status": "ok", "service": "openclaw-orchestration"}


@app.get("/modules")
def list_modules():
    registry = get_registry()
    return {"modules": [{"id": mid, "name": m.get("name", mid)} for mid, m in registry.modules.items()]}


@app.post("/workflow/invoke")
def invoke_workflow(req: InvokeRequest):
    """Start a workflow run. Returns run_id and initial result (may be paused at a gate)."""
    payload = {
        "job_description": req.payload.job_description,
        "mode": req.payload.mode,
        "gate_overrides": {**req.payload.gate_overrides},
    }
    run_id = str(uuid.uuid4())
    result = run_workflow(req.module_id, payload, run_id=run_id)
    if result.get("ok") and "run_id" in result:
        save_run_to_store(run_id, req.module_id, payload, result)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "Workflow failed"))
    return result


@app.post("/workflow/resume")
def resume_workflow(req: ResumeRequest):
    """Resume a run after a gate (e.g. after human approval in Decide Inbox)."""
    stored = get_run_from_store(req.run_id)
    if not stored:
        raise HTTPException(status_code=404, detail="Run not found")
    payload = {**stored["payload"], "gate_overrides": {**req.gate_overrides}}
    result = run_workflow(
        stored["module_id"],
        payload,
        run_id=req.run_id,
        resume_after_gate=req.resume_after_gate,
    )
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "Resume failed"))
    update_run_in_store(req.run_id, result)
    return result


@app.post("/resume_tailoring/run")
def run_resume_tailoring(
    job_description: str = "",
    mode: str = "dev",
    gate_overrides: str | None = None,
):
    """Convenience: run resume_tailoring with JD text and mode. Returns run id and result."""
    payload = {"job_description": job_description, "mode": mode}
    if gate_overrides:
        import json
        try:
            payload["gate_overrides"] = json.loads(gate_overrides)
        except Exception:
            pass
    run_id = str(uuid.uuid4())
    result = run_workflow("resume_tailoring", payload, run_id=run_id)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "Run failed"))
    save_run_to_store(run_id, "resume_tailoring", payload, result)
    return {"run_id": run_id, **result}


@app.get("/runs/{run_id}")
def get_run(run_id: str):
    """Get stored run result (for dashboard). Backed by persistent run_memory DB."""
    stored = get_run_from_store(run_id)
    if not stored:
        raise HTTPException(status_code=404, detail="Run not found")
    return stored.get("result", {})


@app.get("/", response_class=HTMLResponse)
def root():
    return """
    <html><body>
    <h1>OpenClaw Orchestration</h1>
    <ul>
      <li><a href="/health">Health</a></li>
      <li><a href="/modules">Modules</a></li>
      <li><a href="/dashboard">Dashboard</a></li>
      <li><a href="/docs">API Docs</a></li>
    </ul>
    </body></html>
    """


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard():
    """Minimal UI: JD textarea, mode selector, Run button. Display artifact pool, scores, resume snippet."""
    return """
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>OpenClaw Dashboard</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 800px; margin: 1rem auto; padding: 0 1rem; }
    label { display: block; margin-top: 0.5rem; }
    textarea { width: 100%; min-height: 120px; }
    select { margin-left: 0.5rem; }
    button { margin-top: 0.5rem; padding: 0.4rem 1rem; }
    #result { margin-top: 1rem; padding: 1rem; background: #f5f5f5; border-radius: 6px; }
    .artifact { margin: 0.5rem 0; padding: 0.5rem; background: #fff; border-left: 3px solid #333; }
    .bullets { list-style: none; padding-left: 0; }
  </style>
</head>
<body>
  <h1>Resume Tailoring</h1>
  <form id="runForm">
    <label>Job description</label>
    <textarea name="job_description" id="jd" placeholder="Paste JD here...">Looking for Python and Kubernetes experience.</textarea>
    <label>Mode <select name="mode" id="mode"><option value="dev">Dev</option><option value="ops">Ops</option><option value="hybrid">Hybrid</option></select></label>
    <label><input type="checkbox" id="autoApprove" checked> Auto-approve selection gate</label>
    <button type="submit">Run</button>
  </form>
  <div id="result"></div>
  <script>
    document.getElementById('runForm').onsubmit = async (e) => {
      e.preventDefault();
      const jd = document.getElementById('jd').value;
      const mode = document.getElementById('mode').value;
      const autoApprove = document.getElementById('autoApprove').checked;
      const params = { job_description: jd, mode };
      if (autoApprove) params.gate_overrides = JSON.stringify({ selection_gate: 'auto_approve', consistency_gate: 'auto_approve' });
      const resultEl = document.getElementById('result');
      resultEl.innerHTML = 'Running...';
      try {
        const r = await fetch('/resume_tailoring/run?' + new URLSearchParams(params), { method: 'POST' });
        const data = await r.json();
        if (!r.ok) throw new Error(data.detail || 'Run failed');
        const runId = data.run_id;
        let html = '<p><strong>Run ID:</strong> ' + runId + '</p>';
        const state = data.state || {};
        const artifactRetriever = state.artifact_retriever;
        if (artifactRetriever && artifactRetriever.ranked) {
          html += '<h3>Artifact pool (selected)</h3>';
          artifactRetriever.ranked.forEach(a => {
            html += '<div class="artifact">' + (a.artifact_id || '') + ' &mdash; score: ' + (a.score ?? '') + '<br><small>' + (a.justification || '') + '</small></div>';
          });
        }
        const rewrite = state.rewrite;
        if (rewrite && rewrite.tailored_bullets) {
          html += '<h3>Generated resume snippet</h3><ul class="bullets">';
          rewrite.tailored_bullets.forEach(b => { html += '<li>' + escapeHtml(b) + '</li>'; });
          html += '</ul>';
        }
        const coverLetter = state.cover_letter;
        if (coverLetter && coverLetter.cover_letter) {
          html += '<h3>Cover letter</h3><pre style="white-space:pre-wrap;background:#fff;padding:0.5rem;">' + escapeHtml(coverLetter.cover_letter) + '</pre>';
        }
        const consistencyCheck = state.consistency_check;
        if (consistencyCheck) {
          html += '<p><strong>Consistency:</strong> ' + (consistencyCheck.passed ? 'Passed' : 'Failed') + ' (score: ' + (consistencyCheck.score ?? '') + ')</p>';
        }
        const evaluation = state.evaluation;
        if (evaluation) {
          const output = evaluation.output || evaluation;
          html += '<h3>Metrics</h3><ul>';
          if (output.ats_before_after) {
            const a = output.ats_before_after.after || {};
            html += '<li>ATS match: ' + (a.match_pct != null ? (a.match_pct * 100).toFixed(1) + '%' : '') + '</li>';
          }
          if (output.factual_drift) html += '<li>Factual drift: ' + (output.factual_drift.passed ? 'OK' : 'Review') + ' (sim: ' + (output.factual_drift.similarity ?? '') + ')</li>';
          if (output.keyword_entropy != null) html += '<li>Keyword entropy: ' + Number(output.keyword_entropy).toFixed(2) + '</li>';
          if (output.narrative_score != null) html += '<li>Narrative score: ' + output.narrative_score + '/5</li>';
          if (output.skim_warning) html += '<li>Skim: ' + escapeHtml(output.skim_warning) + '</li>';
          if (!output.ats_before_after && !output.factual_drift && output.keyword_entropy == null && output.narrative_score == null && !output.skim_warning) {
            html += '<li><em>Evaluation completed (LLM output format may differ). Raw: ' + escapeHtml(JSON.stringify(output).slice(0, 200)) + (JSON.stringify(output).length > 200 ? '…' : '') + '</em></li>';
          }
          html += '</ul>';
        }
        if (data.paused) html += '<p><em>Paused at gate: ' + (data.gate_paused_at || '') + '. Use POST /workflow/resume to continue.</em></p>';
        resultEl.innerHTML = html;
      } catch (err) {
        resultEl.innerHTML = '<p style="color:red">' + escapeHtml(String(err.message)) + '</p>';
      }
    };
    function escapeHtml(s) { const d = document.createElement('div'); d.textContent = s; return d.innerHTML; }
  </script>
</body>
</html>
"""
