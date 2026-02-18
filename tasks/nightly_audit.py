"""
Nightly audit: review last N runs (drift, entropy, profile lock). Standalone script; no API server required.
Reuses core and store modules.
"""
from __future__ import annotations

import sys
from pathlib import Path

# Run from repo root
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def main() -> None:
    from store.run_memory import _get_conn, init_schema, DEFAULT_DB_PATH

    limit = 10
    conn = _get_conn()
    init_schema(conn)
    try:
        rows = conn.execute(
            "SELECT run_id, workflow, timestamp, result_json FROM runs ORDER BY timestamp DESC LIMIT ?",
            (limit,),
        ).fetchall()
    finally:
        conn.close()

    report = {"runs_reviewed": len(rows), "findings": []}
    for row in rows:
        run_id, workflow, ts, result_json = row[0], row[1], row[2], row[3]
        if not result_json:
            continue
        import json
        result = json.loads(result_json)
        state = result.get("state") or {}
        eval_data = state.get("evaluation") or {}
        if isinstance(eval_data, dict):
            drift = eval_data.get("factual_drift") or {}
            if drift.get("passed") is False:
                report["findings"].append({"run_id": run_id, "type": "drift_fail", "workflow": workflow})
        retrieval = state.get("artifact_retriever") or {}
        if isinstance(retrieval, dict) and retrieval.get("_profile_lock_dropped"):
            report["findings"].append({"run_id": run_id, "type": "profile_lock_dropped", "workflow": workflow})
    print(report)
    return None


if __name__ == "__main__":
    main()
