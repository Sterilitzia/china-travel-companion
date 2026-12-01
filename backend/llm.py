"""Provider-specific request options for the OpenAI-compatible client (OpenRouter by default, GLM still supported)."""

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


def provider(client) -> str:
    url = str(client.base_url)
    if "openrouter.ai" in url:
        return "openrouter"
    if "bigmodel.cn" in url:
        return "glm"
    return "other"


def thinking_off(client) -> dict:
    """extra_body that turns off reasoning/thinking for the configured provider."""
    p = provider(client)
    if p == "openrouter":
        return {"reasoning": {"enabled": False}}
    if p == "glm":
        return {"thinking": {"type": "disabled"}}
    return {}
