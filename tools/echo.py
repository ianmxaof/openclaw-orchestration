"""Echo tool: no-op / echo for stub validation."""


def echo(*, context: dict, step_input: dict) -> dict:
    """Return a minimal echo of context and step_input for validation."""
    return {"echo": True, "context_keys": list(context.keys()), "input_keys": list(step_input.keys())}
