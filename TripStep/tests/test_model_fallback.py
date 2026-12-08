import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from backend import llm

CONF = {'LLM_API_KEY': 'k', 'LLM_BASE_URL': 'https://openrouter.ai/api/v1', 'LLM_MODEL': 'qwen/qwen3.5-9b'}
MSGS = [{'role': 'user', 'content': 'hi'}]


def reply(text):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


class ModelChainTest(unittest.TestCase):
    def test_default_falls_back_to_deepseek(self):
        self.assertEqual(llm.model_chain(CONF), ['qwen/qwen3.5-9b', 'deepseek/deepseek-v4.1-flash'])

    def test_configured_list_and_off_switch(self):
        self.assertEqual(llm.model_chain({**CONF, 'LLM_FALLBACK_MODELS': 'a/b, qwen/qwen3.5-9b ,c/d'}), ['qwen/qwen3.5-9b', 'a/b', 'c/d'])
        self.assertEqual(llm.model_chain({**CONF, 'LLM_FALLBACK_MODELS': 'none'}), ['qwen/qwen3.5-9b'])


class CompleteJsonTest(unittest.TestCase):
    def run_with(self, *outcomes, validate=None):
        client = MagicMock(base_url='https://openrouter.ai/api/v1')
        client.chat.completions.create.side_effect = list(outcomes)
        with patch.object(llm, 'make_client', return_value=client), self.assertLogs('tripstep.llm', 'WARNING') if any(isinstance(o, Exception) or o.choices[0].message.content == 'not json' for o in outcomes) else _null():
            result = llm.complete_json(CONF, 5, MSGS, max_tokens=50, validate=validate)
        return result, [c.kwargs['model'] for c in client.chat.completions.create.call_args_list]

    def test_first_model_answers(self):
        result, models = self.run_with(reply('```json\n{"a": 1}\n```'))
        self.assertEqual(result, {'a': 1})
        self.assertEqual(models, ['qwen/qwen3.5-9b'])

    def test_error_falls_back(self):
        result, models = self.run_with(TimeoutError('slow'), reply('{"a": 2}'))
        self.assertEqual(result, {'a': 2})
        self.assertEqual(models, ['qwen/qwen3.5-9b', 'deepseek/deepseek-v4.1-flash'])

    def test_bad_json_falls_back(self):
        result, _ = self.run_with(reply('not json'), reply('{"a": 3}'))
        self.assertEqual(result, {'a': 3})

    def test_failed_validation_falls_back(self):
        def need_b(d):
            if 'b' not in d:
                raise ValueError('missing b')
        result, _ = self.run_with(TimeoutError('x'), reply('{"b": 4}'), validate=need_b)
        self.assertEqual(result, {'b': 4})

    def test_all_fail_raises_last_error(self):
        with self.assertRaises(ConnectionError):
            self.run_with(TimeoutError('a'), ConnectionError('b'))


class _null:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


if __name__ == '__main__':
    unittest.main()
