"""
Module registry: loads workflow definitions from modules/* (YAML/JSON).
Each module declares: id, name, steps (agent ids + step type), inputs/outputs, optional gates.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

# Prefer PyYAML if available
try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False

# Default modules dir relative to repo root
DEFAULT_MODULES_DIR = Path(__file__).resolve().parent.parent / "modules"


def _load_json(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _load_yaml(path: Path) -> dict[str, Any]:
    if not HAS_YAML:
        raise RuntimeError("PyYAML required for YAML workflows. pip install pyyaml")
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_module_definition(module_path: Path) -> dict[str, Any]:
    """Load a single module definition from a directory. Looks for workflow.yaml or workflow.json."""
    for name in ("workflow.yaml", "workflow.yml", "workflow.json"):
        p = module_path / name
        if p.exists():
            if p.suffix == ".json":
                return _load_json(p)
            return _load_yaml(p)
    raise FileNotFoundError(f"No workflow.yaml or workflow.json in {module_path}")


def discover_modules(modules_dir: Path | None = None) -> dict[str, dict[str, Any]]:
    """
    Discover all modules under modules_dir. Each subdir with workflow.yaml/json is a module.
    Returns dict keyed by module id: { "resume_tailoring": { "id": "...", "name": "...", "steps": [...] }, ... }
    """
    modules_dir = modules_dir or DEFAULT_MODULES_DIR
    if not modules_dir.exists():
        return {}

    result: dict[str, dict[str, Any]] = {}
    for entry in modules_dir.iterdir():
        if not entry.is_dir():
            continue
        try:
            definition = load_module_definition(entry)
        except FileNotFoundError:
            continue
        module_id = definition.get("id") or entry.name
        definition["_path"] = str(entry)
        result[module_id] = definition
    return result


class ModuleRegistry:
    """In-memory registry of discovered modules."""

    def __init__(self, modules_dir: Path | None = None):
        self._modules_dir = modules_dir or DEFAULT_MODULES_DIR
        self._modules: dict[str, dict[str, Any]] = {}

    def reload(self) -> None:
        self._modules = discover_modules(self._modules_dir)

    @property
    def modules(self) -> dict[str, dict[str, Any]]:
        if not self._modules:
            self.reload()
        return self._modules

    def get(self, module_id: str) -> dict[str, Any] | None:
        return self.modules.get(module_id)

    def list_ids(self) -> list[str]:
        return list(self.modules.keys())


# Singleton for convenience
_default_registry: ModuleRegistry | None = None


def get_registry(modules_dir: Path | None = None) -> ModuleRegistry:
    global _default_registry
    if _default_registry is None:
        _default_registry = ModuleRegistry(modules_dir)
    return _default_registry
