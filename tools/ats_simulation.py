"""
ATS-style keyword matcher: report keyword match % for a document vs target keywords.
"""
from __future__ import annotations


def ats_keyword_match(document: str, target_keywords: list[str]) -> dict:
    """Return match count and percentage. document and keywords are plain text."""
    doc_lower = (document or "").lower()
    target_lower = [k.strip().lower() for k in target_keywords if k.strip()]
    if not target_lower:
        return {"match_count": 0, "total_keywords": 0, "match_pct": 0.0, "matched": []}
    matched = [k for k in target_lower if k in doc_lower]
    return {
        "match_count": len(matched),
        "total_keywords": len(target_lower),
        "match_pct": round(len(matched) / len(target_lower), 4),
        "matched": matched,
    }


def ats_score_before_after(
    before_text: str,
    after_text: str,
    target_keywords: list[str],
) -> dict:
    """Compare keyword match before and after (e.g. before/after tailoring)."""
    before = ats_keyword_match(before_text, target_keywords)
    after = ats_keyword_match(after_text, target_keywords)
    return {
        "before": before,
        "after": after,
        "delta_pct": round(after["match_pct"] - before["match_pct"], 4),
    }
