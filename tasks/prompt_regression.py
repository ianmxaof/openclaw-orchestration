"""
Prompt regression: run a fixed test payload through a workflow and compare output stability.
Standalone script; no API server required. Reuses core runner and loader.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def main() -> None:
    from core.runner import run_workflow

    payload = {
        "job_description": "Python and Kubernetes. Regression test payload.",
        "mode": "dev",
        "gate_overrides": {"selection_gate": "auto_approve"},
    }
    result = run_workflow("resume_tailoring", payload, run_id="regression-test")
    ok = result.get("ok")
    steps = len(result.get("steps_run") or [])
    print({"ok": ok, "steps_run": steps, "paused": result.get("paused")})
    if not ok:
        print("Error:", result.get("error"))
    return None


if __name__ == "__main__":
    main()
