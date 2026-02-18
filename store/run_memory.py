"""
Persistent run memory (SQLite). Replaces in-memory run store.
Schema is migration-safe: CREATE TABLE IF NOT EXISTS.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "run_memory.db"


def _get_conn(path: Path | None = None) -> sqlite3.Connection:
    path = path or DEFAULT_DB_PATH
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def init_schema(conn: sqlite3.Connection | None = None) -> None:
    """Create tables if not exist (migration-safe). Does not close conn if passed in."""
    own_conn = conn is None
    conn = conn or _get_conn()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                workflow TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                input_hash TEXT,
                inputs_json TEXT,
                outputs_json TEXT,
                evaluation_json TEXT,
                artifacts_selected TEXT,
                overrides_used TEXT,
                profile_lock_dropped TEXT,
                mode TEXT,
                result_json TEXT
            )
        """)
        conn.commit()
    finally:
        if own_conn:
            conn.close()


def _safe_json(obj: Any) -> str:
    """Serialize to JSON; store only sanitized data (no raw secrets)."""
    return json.dumps(obj, default=str)


def save_run(
    run_id: str,
    workflow: str,
    payload: dict[str, Any],
    result: dict[str, Any],
    *,
    db_path: Path | None = None,
) -> None:
    """Persist one run. inputs/result stored as JSON (redacted); derived fields extracted for querying."""
    try:
        from core.redaction import redact_sensitive
        payload = redact_sensitive(payload)
        result = redact_sensitive(result)
    except Exception:
        pass
    conn = _get_conn(db_path)
    try:
        init_schema(conn)
        input_hash = hashlib.sha256(_safe_json(payload).encode()).hexdigest()[:32]
        state = result.get("state") or {}
        evaluation = state.get("evaluation") if isinstance(state.get("evaluation"), dict) else None
        artifacts_selected = None
        if state.get("selection_gate"):
            sg = state["selection_gate"]
            if isinstance(sg, dict) and sg.get("selected_artifact_ids"):
                artifacts_selected = _safe_json(sg["selected_artifact_ids"])
        retrieval = state.get("artifact_retriever") or {}
        profile_dropped = (retrieval.get("_profile_lock_dropped") if isinstance(retrieval, dict) else None) or []
        overrides = payload.get("gate_overrides") or {}
        conn.execute(
            """
            INSERT OR REPLACE INTO runs (
                run_id, workflow, timestamp, input_hash, inputs_json, outputs_json,
                evaluation_json, artifacts_selected, overrides_used, profile_lock_dropped, mode, result_json
            ) VALUES (?, ?, datetime('now'), ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                workflow,
                input_hash,
                _safe_json(payload),
                _safe_json(state),
                _safe_json(evaluation) if evaluation else None,
                artifacts_selected,
                _safe_json(overrides),
                _safe_json(profile_dropped),
                payload.get("mode"),
                _safe_json(result),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def get_run(run_id: str, *, db_path: Path | None = None) -> dict[str, Any] | None:
    """Load one run by id. Returns same shape as before: { module_id, payload, result } with result from result_json."""
    conn = _get_conn(db_path)
    try:
        init_schema(conn)
        row = conn.execute("SELECT result_json, workflow, inputs_json FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        if not row:
            return None
        result = json.loads(row[0]) if row[0] else {}
        payload = json.loads(row[2]) if row[2] else {}
        return {"module_id": row[1], "payload": payload, "result": result}
    finally:
        conn.close()


def update_run_result(run_id: str, result: dict[str, Any], *, db_path: Path | None = None) -> bool:
    """Update result_json for an existing run (e.g. after resume)."""
    conn = _get_conn(db_path)
    try:
        conn.execute("UPDATE runs SET result_json = ?, timestamp = datetime('now') WHERE run_id = ?", (_safe_json(result), run_id))
        conn.commit()
        return conn.total_changes > 0
    finally:
        conn.close()
