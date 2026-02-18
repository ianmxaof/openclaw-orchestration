"""
Embedding tool: embed text for vector search. Uses OpenAI if available, else stub.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any


def embed_text(text: str, *, model: str | None = None) -> list[float]:
    """Return embedding vector for text. Stub: deterministic pseudo-vector from hash."""
    try:
        import openai
        client = getattr(openai, "OpenAI", None) or openai
        resp = client.embeddings.create(input=text[:8000], model=model or "text-embedding-3-small")
        return resp.data[0].embedding
    except Exception:
        pass
    # Stub: 384-dim deterministic pseudo-embedding from hash
    h = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return [((int(h[i : i + 2], 16) / 255.0) - 0.5) * 2 for i in range(0, min(384, len(h) - 1), 2)][:384]


def embed_batch(texts: list[str], *, model: str | None = None) -> list[list[float]]:
    """Return list of embedding vectors."""
    return [embed_text(t, model=model) for t in texts]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Cosine similarity between two vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(x * x for x in b) ** 0.5
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)
