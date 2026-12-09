import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from backend import amap
from backend.cache import Saved


class SavedTest(unittest.TestCase):
    def test_memory_only_without_a_folder(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('TRIPSTEP_CACHE_DIR', None)
            c = Saved('x')
            c['人民广场'] = "People's Square"
            self.assertIsNone(c.path)
            self.assertEqual(c['人民广场'], "People's Square")

    def test_survives_a_restart(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'TRIPSTEP_CACHE_DIR': tmp}):
            c = Saved('names', delay=0.05)
            c['外滩'] = 'The Bund'
            c.update({'陆家嘴': 'Lujiazui'})
            time.sleep(0.3)
            self.assertEqual(json.loads((Path(tmp) / 'names.json').read_text(encoding='utf-8')), {'外滩': 'The Bund', '陆家嘴': 'Lujiazui'})
            self.assertEqual(Saved('names')['外滩'], 'The Bund')  # a new process would load it

    def test_limit_drops_oldest(self):
        c = Saved('y', limit=2)
        c['a'], c['b'], c['c'] = 1, 2, 3
        self.assertEqual(list(c), ['b', 'c'])

    def test_unreadable_file_ignored(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'TRIPSTEP_CACHE_DIR': tmp}):
            (Path(tmp) / 'bad.json').write_text('{not json')
            self.assertEqual(dict(Saved('bad')), {})


def client_returning(payload):
    client = MagicMock()
    client.get.return_value = MagicMock(json=MagicMock(return_value=payload))
    return client


class AmapCacheTest(unittest.TestCase):
    def setUp(self):
        amap._CACHE.clear()

    def test_place_lookup_reused_when_the_app_caches(self):
        client = client_returning({'status': '1', 'info': 'OK', 'pois': [{'name': '外滩'}]})
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'TRIPSTEP_CACHE_DIR': tmp}):
            first = amap.get_json(client, 'https://restapi.amap.com/v3/place/text', {'key': 'k', 'keywords': '外滩'})
            first['pois'].clear()  # a caller changing its copy must not change the cache
            again = amap.get_json(client, 'https://restapi.amap.com/v3/place/text', {'key': 'other', 'keywords': '外滩'})
        self.assertEqual(client.get.call_count, 1)
        self.assertEqual(again['pois'], [{'name': '外滩'}])

    def test_routes_and_failures_not_cached(self):
        client = client_returning({'status': '0', 'info': 'INVALID'})
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'TRIPSTEP_CACHE_DIR': tmp}):
            for _ in range(2):
                amap.get_json(client, 'https://restapi.amap.com/v3/place/text', {'key': 'k', 'keywords': 'x'})
                amap.get_json(client, 'https://restapi.amap.com/v3/direction/transit/integrated', {'key': 'k', 'origin': '1,1'})
        self.assertEqual(client.get.call_count, 4)

    def test_off_without_a_cache_folder(self):
        client = client_returning({'status': '1', 'info': 'OK', 'pois': []})
        os.environ.pop('TRIPSTEP_CACHE_DIR', None)
        for _ in range(2):
            amap.get_json(client, 'https://restapi.amap.com/v3/place/text', {'key': 'k', 'keywords': 'x'})
        self.assertEqual(client.get.call_count, 2)


if __name__ == '__main__':
    unittest.main()
