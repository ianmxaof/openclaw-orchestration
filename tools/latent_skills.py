"""Latent skill surfacing: given bullets, infer implied skills (reverse-inference). Stub returns keywords from text."""


def infer_skills(bullets: list[str]) -> dict:
    """Return implied skills per bullet or merged. Stub: extract likely skill words."""
    merged = " ".join(bullets).lower()
    # Stub: return a few common skill-like tokens
    skills = []
    for word in ["python", "kubernetes", "aws", "react", "api", "ci/cd", "monitoring", "leadership"]:
        if word in merged:
            skills.append(word)
    return {"implied_skills": skills, "by_bullet": [{"bullet": b[:80], "skills": skills[:3]} for b in bullets[:5]]}
