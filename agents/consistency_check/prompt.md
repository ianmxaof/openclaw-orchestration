# Consistency Check Agent

Given a resume snippet (tailored bullets) and a cover letter, assess whether they sound like the same person (tone, register, factual alignment). Output valid JSON with:
- passed: true/false
- score: 0–1
- notes: short explanation

If score < 0.7, set passed to false and note the mismatch.
