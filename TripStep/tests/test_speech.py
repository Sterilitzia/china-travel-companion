import base64
import io
import unittest
import wave
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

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


def wav_url(seconds=1.0, rate=16000):
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b'\x00\x00' * int(seconds * rate))
    return 'data:audio/wav;base64,' + base64.b64encode(buf.getvalue()).decode()


def said(text):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


CONF = {'LLM_API_KEY': 'k', 'LLM_BASE_URL': 'https://openrouter.ai/api/v1', 'LLM_MODEL': 'qwen/qwen3.5-9b'}


class VoiceInputTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def post(self, *answers, conf=CONF, audio=None):
        client = MagicMock(base_url='https://openrouter.ai/api/v1')
        client.chat.completions.create.side_effect = list(answers)
        with patch('backend.config.settings', return_value=conf), patch('backend.llm.make_client', return_value=client):
            response = self.client.post('/api/stt', json={'audio': audio or wav_url()})
        return response, client.chat.completions.create.call_args_list

    def test_transcript_sent_as_wav_to_the_audio_model(self):
        response, calls = self.post(said('我想去复旦大学'))
        self.assertEqual(response.json()['text'], '我想去复旦大学')
        kwargs = calls[0].kwargs
        self.assertEqual(kwargs['model'], 'qwen/qwen3.8-omni-flash')
        part = kwargs['messages'][1]['content'][0]
        self.assertEqual((part['type'], part['input_audio']['format']), ('input_audio', 'wav'))
        self.assertIn('Never translate', kwargs['messages'][0]['content'])

    def test_backup_model_when_first_fails(self):
        with self.assertLogs('tripstep.stt', 'WARNING'):
            response, calls = self.post(TimeoutError(), said('How do I get to the Bund?'))
        self.assertEqual(response.json(), {'text': 'How do I get to the Bund?', 'seconds': 1.0, 'model': 'google/gemini-3.1-flash-lite'})
        self.assertEqual(len(calls), 2)

    def test_all_models_fail_is_502(self):
        with self.assertLogs('tripstep.stt', 'WARNING'):
            response, _ = self.post(TimeoutError(), ConnectionError())
        self.assertEqual(response.status_code, 502)

    def test_rejects_non_wav_long_and_broken(self):
        self.assertEqual(self.post(audio='data:audio/webm;base64,AAAA')[0].status_code, 422)
        self.assertEqual(self.post(audio='data:audio/wav;base64,bm90IGEgd2F2')[0].status_code, 422)
        self.assertEqual(self.post(audio=wav_url(seconds=62, rate=8000))[0].status_code, 422)

    def test_too_short_skips_the_model(self):
        response, calls = self.post(audio=wav_url(seconds=0.1))
        self.assertEqual(response.json()['text'], '')
        self.assertEqual(calls, [])

    def test_no_key_is_503(self):
        self.assertEqual(self.post(conf={**CONF, 'LLM_API_KEY': ''})[0].status_code, 503)


class CleanTranscriptTest(unittest.TestCase):
    def test_strips_wrappers_and_no_speech_markers(self):
        self.assertEqual(speech.clean_transcript('Transcript: "Hello there"'), 'Hello there')
        self.assertEqual(speech.clean_transcript('“这个菜辣吗？”'), '这个菜辣吗？')
        for empty in ('', '  ', '(no speech)', '[silence]', '……', '（无语音）'):
            self.assertEqual(speech.clean_transcript(empty), '', empty)
        self.assertEqual(speech.clean_transcript('No, thanks.'), 'No, thanks.')
        self.assertEqual(speech.clean_transcript('Hello, I would\nlike to get to the Bund'), 'Hello, I would like to get to the Bund')


class SpokenRequestTest(unittest.TestCase):
    def test_line_breaks_and_commas_from_speech_do_not_hide_the_request(self):
        from backend.chat import new_request_scenario
        self.assertEqual(new_request_scenario('Hello, I would\nlike to get, to the Bund, from Fudan University.'), 'transport')
        self.assertEqual(new_request_scenario('I would like\nsome dinner, near Jing An'), 'food')

    def test_spoken_request_is_transport_without_asking_the_model(self):
        from fastapi.testclient import TestClient
        with patch('backend.config.settings', return_value={**CONF, 'LLM_API_KEY': ''}):
            state = TestClient(app).post('/api/chat/turn', json={'text': 'Hello, I would\nlike to get, to the Bund, from Fudan University.',
                                                                  'state': {}, 'language': 'en'}).json()['state']
        self.assertEqual(state['scenario'], 'transport')


if __name__ == '__main__':
    unittest.main()
