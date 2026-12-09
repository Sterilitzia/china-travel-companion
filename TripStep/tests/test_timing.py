import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from backend import timing
from backend.app import app


class SpanTest(unittest.TestCase):
    def test_spans_summed_per_stage(self):
        spans = timing.start()
        with timing.span('amap', 'place/text'):
            pass
        with timing.span('amap', 'direction'):
            pass
        with timing.span('model', 'x'):
            pass
        self.assertEqual({k: n for k, (_, n) in timing.summary(spans).items()}, {'amap': 2, 'model': 1})
        self.assertIn('amap;dur=', timing.header(spans, 12.3))
        self.assertTrue(timing.header(spans, 12.3).endswith('total;dur=12'))

    def test_parallel_work_in_a_pool_is_counted(self):
        spans = timing.start()

        def work(i):
            with timing.span('model', str(i)):
                return i
        with ThreadPoolExecutor(4) as pool:  # several tasks at once: each must land in this request's list
            self.assertEqual(list(pool.map(timing.carry(work), range(8))), list(range(8)))
            self.assertEqual(pool.submit(timing.carry(work), 9).result(), 9)
        self.assertEqual(len(spans), 9)

    def test_outside_a_request_nothing_is_recorded(self):
        timing._spans.set(None)
        with timing.span('amap'):
            pass  # no error


class HeaderTest(unittest.TestCase):
    def test_api_response_has_server_timing_with_amap(self):
        client = MagicMock()
        client.__enter__.return_value = client
        client.get.return_value = MagicMock(json=MagicMock(return_value={'status': '1', 'info': 'OK', 'pois': []}))
        with patch('backend.live.settings', return_value={'AMAP_KEY': 'k'}), patch('httpx.Client', return_value=client):
            r = TestClient(app).get('/api/chat/places', params={'keyword': '外滩', 'city': '上海', 'lang': 'zh'})
        self.assertEqual(r.status_code, 200)
        self.assertRegex(r.headers['server-timing'], r'amap;dur=\d+;desc="1x", total;dur=\d+')

    def test_static_files_untouched(self):
        self.assertNotIn('server-timing', TestClient(app).get('/').headers)


if __name__ == '__main__':
    unittest.main()
