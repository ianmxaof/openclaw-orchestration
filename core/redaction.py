"""
Secret redaction before logging or persisting. Does not mutate original.
Redacts: API keys, tokens, absolute local paths, env-like values.
"""
from __future__ import annotations

import copy
import os
import re
from typing import Any

# Keys that often hold secrets (case-insensitive match)
SECRET_KEYS = {
    "api_key", "apikey", "api-key", "secret", "token", "password", "passwd",
    "auth", "authorization", "bearer", "access_token", "refresh_token",
}

# Path-like keys or values that look like absolute paths
ABSOLUTE_PATH_PATTERN = re.compile(r"^[A-Za-z]:[\\/]|^/[^/]")


def _redact_value(key: str, value: Any) -> Any:
    key_lower = (key or "").lower()
    if key_lower in SECRET_KEYS:
        return "[REDACTED]"
    if isinstance(value, str) and ABSOLUTE_PATH_PATTERN.match(value.strip()):
        return "[REDACTED_PATH]"
    # Values that look like env var references
    if isinstance(value, str) and re.match(r"^[A-Z_][A-Z0-9_]*$", value) and len(value) > 2:
        if os.environ.get(value):
            return "[REDACTED]"
    return value


def redact_sensitive(data: dict[str, Any]) -> dict[str, Any]:
    """
    Return a deep copy of data with sensitive values redacted.
    Does not mutate the original. Redacts known secret keys, absolute paths, env values.
    """
    if not isinstance(data, dict):
        return data
    out = {}
    for k, v in data.items():
        if isinstance(v, dict):
            out[k] = redact_sensitive(v)
        elif isinstance(v, list):
            out[k] = [redact_sensitive(x) if isinstance(x, dict) else _redact_value(k, x) for x in v]
        else:
            out[k] = _redact_value(k, v)
    return out
