"""Provider-specific options for the OpenAI-compatible client (OpenRouter by default, GLM still supported)."""
import json
import logging
import re
import time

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


FALLBACK_MODEL = 'deepseek/deepseek-v4.1-flash'
_log = logging.getLogger('tripstep.llm')


def model_chain(conf):
    """LLM_MODEL first, then LLM_FALLBACK_MODELS (comma-separated; default DeepSeek; 'none' turns fallback off)."""
    extra = conf.get('LLM_FALLBACK_MODELS') or FALLBACK_MODEL
    extra = [] if extra.strip().lower() == 'none' else [m.strip() for m in extra.split(',') if m.strip()]
    return list(dict.fromkeys([conf['LLM_MODEL'], *extra]))


def parse_json(text):
    return json.loads(re.sub(r'^```(?:json)?\s*|\s*```$', '', (text or '').strip()))


def complete_json(conf, timeout, messages, *, max_tokens, temperature=0, validate=None):
    """One chat call that returns parsed JSON, trying each model in model_chain() in turn.

    A model is skipped when it errors, times out, or answers with something that isn't
    valid JSON / fails validate(). Each attempt gets its own `timeout`. Raises the last error.
    """
    client = make_client(conf, timeout)
    last = None
    for i, model in enumerate(model_chain(conf)):
        started = time.monotonic()
        try:
            from .timing import span
            with span('model', model):
                out = client.chat.completions.create(model=model, temperature=temperature, max_tokens=max_tokens,
                                                     extra_body=thinking_off(client), messages=messages)
            data = parse_json(out.choices[0].message.content)
            if validate:
                validate(data)
            if i:
                _log.warning('model fallback: answered by %s', model)
            return data
        except Exception as error:
            last = error
            _log.warning('model %s failed after %.1fs (%s)', model, time.monotonic() - started, type(error).__name__)
    raise last or RuntimeError('no model configured')
