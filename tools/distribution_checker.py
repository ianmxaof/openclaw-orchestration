"""
Keyword distribution checker: given target keywords and generated resume text,
compute presence across sections and section coverage / entropy.
"""
from __future__ import annotations

import math
from typing import Any


def section_keywords_presence(
    resume_sections: dict[str, str],
    target_keywords: list[str],
) -> dict[str, dict[str, bool]]:
    """For each section, which keywords appear. resume_sections e.g. {'summary': '...', 'skills': '...', 'experience': '...'}."""
    target_lower = [k.strip().lower() for k in target_keywords if k.strip()]
    out: dict[str, dict[str, bool]] = {}
    for section_name, text in resume_sections.items():
        text_lower = (text or "").lower()
        out[section_name] = {k: k in text_lower for k in target_lower}
    return out


def section_coverage(resume_sections: dict[str, str], target_keywords: list[str]) -> dict[str, float]:
    """Per-section: fraction of target keywords present (0–1)."""
    presence = section_keywords_presence(resume_sections, target_keywords)
    if not target_keywords:
        return {}
    out: dict[str, float] = {}
    for section, kw_present in presence.items():
        n = sum(1 for v in kw_present.values() if v)
        out[section] = n / len(target_keywords)
    return out


def distribution_entropy(resume_sections: dict[str, str], target_keywords: list[str]) -> float:
    """
    Shannon entropy of keyword placement: how spread across sections.
    Higher = more spread. Uses section coverage as distribution.
    """
    cov = section_coverage(resume_sections, target_keywords)
    if not cov:
        return 0.0
    total = sum(cov.values())
    if total <= 0:
        return 0.0
    probs = [v / total for v in cov.values() if v > 0]
    return -sum(p * math.log2(p) for p in probs)


def check(
    resume_sections: dict[str, str],
    target_keywords: list[str],
) -> dict[str, Any]:
    """
    Full check: presence, coverage, entropy. resume_sections: e.g. { "summary": "...", "skills": "...", "experience": "..." }.
    """
    presence = section_keywords_presence(resume_sections, target_keywords)
    coverage = section_coverage(resume_sections, target_keywords)
    entropy = distribution_entropy(resume_sections, target_keywords)
    return {
        "presence": presence,
        "section_coverage": coverage,
        "keyword_distribution_entropy": entropy,
    }
