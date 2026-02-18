"""
Simple vector index for artifacts: store embeddings, search by similarity.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import sys
from pathlib import Path
_root = Path(__file__).resolve().parent.parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))
from tools.embeddings import embed_text, cosine_similarity

DEFAULT_INDEX_PATH = Path(__file__).resolve().parent / "vector_index.json"


def _artifact_text(art: dict[str, Any]) -> str:
    """Single text representation for embedding."""
    parts = [art.get("role", ""), art.get("company", "")]
    parts.extend(art.get("bullets") or [])
    parts.extend(art.get("skills") or [])
    return " ".join(parts)


def build_index(artifacts: list[dict[str, Any]], *, path: Path | None = None) -> None:
    """Build and persist index: id -> embedding."""
    path = path or DEFAULT_INDEX_PATH
    index: dict[str, list[float]] = {}
    for art in artifacts:
        aid = art.get("id")
        if not aid:
            continue
        index[aid] = embed_text(_artifact_text(art))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(index, f)


def load_index(path: Path | None = None) -> dict[str, list[float]]:
    """Load index from file."""
    path = path or DEFAULT_INDEX_PATH
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def search(
    query_embedding: list[float],
    index: dict[str, list[float]],
    top_k: int = 10,
) -> list[tuple[str, float]]:
    """Return (artifact_id, score) sorted by similarity descending."""
    scores = [(aid, cosine_similarity(query_embedding, emb)) for aid, emb in index.items()]
    scores.sort(key=lambda x: -x[1])
    return scores[:top_k]


def traverse_neighbors(
    artifact_ids: list[str],
    artifacts: list[dict[str, Any]],
    max_neighbors: int = 5,
) -> list[str]:
    """Expand artifact set by following semantic_edges. Returns ordered list including neighbors."""
    by_id = {a.get("id"): a for a in artifacts if a.get("id")}
    seen = set(artifact_ids)
    result = list(artifact_ids)
    for aid in artifact_ids:
        art = by_id.get(aid)
        if not art:
            continue
        edges = art.get("semantic_edges") or []
        for e in edges[:max_neighbors]:
            tid = e.get("target_artifact_id")
            if tid and tid not in seen:
                seen.add(tid)
                result.append(tid)
    return result
