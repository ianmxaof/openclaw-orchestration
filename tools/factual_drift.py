"""
Factual drift: embed original vs generated bullets, cosine similarity. Flag if < 0.85.
"""
from __future__ import annotations

from tools.embeddings import embed_text, cosine_similarity


def drift_score(original_bullets: list[str], generated_bullets: list[str]) -> dict:
    """Compare original and generated; return similarity and flag. Uses embedding similarity."""
    orig_text = " ".join(original_bullets or [])
    gen_text = " ".join(generated_bullets or [])
    if not orig_text or not gen_text:
        return {"similarity": 0.0, "passed": False, "note": "Empty input"}
    e1 = embed_text(orig_text)
    e2 = embed_text(gen_text)
    sim = cosine_similarity(e1, e2)
    threshold = 0.85
    return {
        "similarity": round(sim, 4),
        "passed": sim >= threshold,
        "threshold": threshold,
        "note": "Flag for review" if sim < threshold else "OK",
    }
