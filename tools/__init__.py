# OpenClaw tools: stateless shared utilities (embeddings, web fetch, file export, etc.)


def dispatch_tool(tool_name: str, *, context: dict, step_input: dict) -> object:
    """Invoke a tool by name. Returns result (any JSON-serializable value)."""
    if tool_name == "echo":
        from tools import echo
        return echo.echo(context=context, step_input=step_input)
    if tool_name == "distribution_check":
        from tools.distribution_checker import check
        sections = (step_input or {}).get("resume_sections") or context.get("resume_sections") or {}
        keywords = (step_input or {}).get("target_keywords") or context.get("target_keywords") or []
        return check(sections, keywords)
    if tool_name == "latent_skills":
        from tools.latent_skills import infer_skills
        bullets = (step_input or {}).get("bullets") or context.get("bullets") or []
        return infer_skills(bullets)
    return {"error": f"Unknown tool: {tool_name}"}
