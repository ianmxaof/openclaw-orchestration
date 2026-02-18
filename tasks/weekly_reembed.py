"""
Weekly re-embed: rebuild vector index from artifact store. Improves vector accuracy over time.
Standalone script; no API server required. Reuses store and tools.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def main() -> None:
    from store.artifact_store import load_artifacts
    from store.vector_index import build_index

    artifacts = load_artifacts()
    build_index(artifacts)
    print(f"Re-embedded {len(artifacts)} artifacts into vector index.")
    return None


if __name__ == "__main__":
    main()
