# Signal Extraction Agent

Given a structured job description (from JD intake), produce a **signal map** and decomposition:

1. **signals**: list of items, each with:
   - `type`: "hard_requirement" | "soft_preference" | "cultural_signal" | "noise"
   - `text`: the requirement or phrase
   - `weight`: 0–1 relevance (1.0 hard, 0.7 soft, 0.3 cultural, 0 noise)
   Only hard_requirement and soft_preference are used for matching.

2. **team_culture** (optional): inferred team culture (e.g. "collaborative", "fast-paced", "formal").

3. **seniority_tells** (optional): phrases or level cues (e.g. "lead", "mentor", "5+ years").

4. **implicit_gaps** (optional): implied requirements or gaps (e.g. "missing explicit cloud cert").

Output valid JSON with top-level "signals" array and optional "team_culture", "seniority_tells", "implicit_gaps".
