import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from backend import speech
from backend.app import app


class SpeechTest(unittest.TestCase):
    def setUp(self):
        speech._CACHE.clear()
        self.client = TestClient(app)

    def test_returns_mp3_and_caches(self):
        with patch.object(speech, 'synthesize', AsyncMock(return_value=b'ID3audio')) as synth:
            first = self.client.get('/api/tts', params={'text': '师傅您好', 'lang': 'zh-CN'})
            second = self.client.get('/api/tts', params={'text': '师傅您好', 'lang': 'zh-CN'})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.headers['content-type'], 'audio/mpeg')
        self.assertEqual(second.content, b'ID3audio')
        synth.assert_awaited_once_with('师傅您好', 'zh-CN-XiaoxiaoNeural')

    def test_english_voice(self):
        with patch.object(speech, 'synthesize', AsyncMock(return_value=b'x')) as synth:
            self.client.get('/api/tts', params={'text': 'Hello', 'lang': 'en-US'})
        synth.assert_awaited_once_with('Hello', 'en-US-AriaNeural')

    def test_service_failure_is_502(self):
        with patch.object(speech, 'synthesize', AsyncMock(side_effect=OSError('offline'))):
            response = self.client.get('/api/tts', params={'text': '你好', 'lang': 'zh'})
        self.assertEqual(response.status_code, 502)

    def test_rejects_bad_input(self):
        self.assertEqual(self.client.get('/api/tts', params={'text': '你好', 'lang': 'fr'}).status_code, 400)
        self.assertEqual(self.client.get('/api/tts', params={'text': '长' * 401}).status_code, 422)
        self.assertEqual(self.client.get('/api/tts', params={'text': ''}).status_code, 422)


if __name__ == '__main__':
    unittest.main()
