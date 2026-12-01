"""Provider-specific options for the OpenAI-compatible client (OpenRouter by default, GLM still supported)."""

OPENROUTER_BASE_URL = 'https://openrouter.ai/api/v1'
DEFAULT_MODEL = 'qwen/qwen3.5-9b'


def make_client(conf, timeout):
    from openai import OpenAI  # imported here so tests can patch openai.OpenAI
    return OpenAI(api_key=conf['LLM_API_KEY'], base_url=conf['LLM_BASE_URL'], timeout=timeout, max_retries=0)


def provider(client):
    url = str(client.base_url)
    if 'openrouter.ai' in url:
        return 'openrouter'
    if 'bigmodel.cn' in url:
        return 'glm'
    return 'other'


def thinking_off(client):
    """extra_body that turns off reasoning/thinking for the configured provider."""
    p = provider(client)
    if p == 'openrouter':
        return {'reasoning': {'enabled': False}}
    if p == 'glm':
        return {'thinking': {'type': 'disabled'}}
    return {}
