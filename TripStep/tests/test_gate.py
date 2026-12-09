import json
import unittest
from datetime import date
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import gate
from backend.app import app


class GateDataTest(unittest.TestCase):
    def test_every_source_is_complete_and_used(self):
        data = gate._data()
        used = set()
        for city in data['cities'].values():
            for item in city['options'] + [city.get('security') or {}]:
                ids = item.get('source') or []
                used.update([ids] if isinstance(ids, str) else ids)
        for key, src in data['sources'].items():
            self.assertTrue(src['url'].startswith('http') and src['title'], key)
        self.assertEqual(used, set(data['sources']))  # no dangling or unused sources

    def test_every_option_in_both_languages(self):
        data = gate._data()
        items = [o for c in data['cities'].values() for o in c['options']] + [data['common'][k] for k in ('qr', 'ticket', 'counter')]
        for o in items:
            self.assertTrue(o['title_en'] and o['title_zh'] and o['steps_en'] and len(o['steps_en']) == len(o['steps_zh']), o['title_en'])


class MetroGateTest(unittest.TestCase):
    def test_shanghai_card_first_all_sourced(self):
        g = gate.metro_gate('上海市')
        self.assertEqual(g['city'], 'shanghai')
        self.assertEqual([o['id'] for o in g['options']], ['card', 'qr', 'ticket', 'transport_card', 'counter'])
        self.assertTrue(all(o['sources'] for o in g['options']))
        self.assertIn('without a PIN', ' '.join(g['options'][0]['steps_en']))

    def test_english_city_names(self):
        self.assertEqual(gate.metro_gate('Beijing')['city'], 'beijing')
        self.assertEqual(gate.metro_gate('Shenzhen')['city'], 'shenzhen')

    def test_card_city_gets_unconfirmed_fallbacks(self):
        g = gate.metro_gate('广州')
        self.assertEqual([o['id'] for o in g['options']], ['card', 'qr', 'ticket', 'counter'])
        self.assertTrue(g['options'][0]['sources'])
        self.assertTrue(all(o['sources'] == [] for o in g['options'][1:]))

    def test_unknown_city_has_no_card_claim(self):
        g = gate.metro_gate('杭州')
        self.assertIsNone(g['city'])
        self.assertNotIn('card', [o['id'] for o in g['options']])
        self.assertEqual(g['security']['sources'], [])

    def test_beijing_security_is_sourced(self):
        self.assertEqual([s['id'] for s in gate.metro_gate('北京')['security']['sources']], ['bj-security'])
        self.assertEqual(len(gate.metro_gate('北京')['options'][0]['sources']), 2)

    def test_stale_after_review_period(self):
        self.assertFalse(gate.metro_gate('上海', today=date(2026, 12, 20))['stale'])
        self.assertTrue(gate.metro_gate('上海', today=date(2027, 6, 1))['stale'])


def amap(payload):
    from unittest.mock import MagicMock
    client = MagicMock()
    client.__enter__.return_value = client
    client.get.return_value = MagicMock(json=MagicMock(return_value=payload))
    return client


def transit(kind_name):
    return {'status': '1', 'info': 'OK', 'route': {'transits': [{'duration': '1200', 'distance': '5000', 'cost': '4', 'segments': [
        {'walking': {'distance': '300', 'duration': '240'}, 'bus': {'buslines': [{'name': kind_name, 'type': '地铁线路' if '地铁' in kind_name else '普通公交线路',
         'departure_stop': {'name': '人民广场'}, 'arrival_stop': {'name': '陆家嘴'}, 'via_num': '2', 'duration': '600'}]}}]}]}}


class RouteTest(unittest.TestCase):
    def post(self, line):
        with patch('backend.live.settings', return_value={'AMAP_KEY': 'k'}), patch('httpx.Client', return_value=amap(transit(line))), \
             patch('backend.live.localize_routes'):
            return TestClient(app).post('/api/chat/routes', json={'origin': '121.475164,31.228816', 'destination': '121.499740,31.239853',
                                                                   'city': '上海', 'mode': 'transit', 'language': 'zh'}).json()

    def test_metro_route_carries_gate_help(self):
        self.assertEqual(self.post('地铁2号线(浦东国际机场--徐泾东)')['gate']['city'], 'shanghai')

    def test_bus_only_route_has_none(self):
        self.assertIsNone(self.post('71路(延安东路外滩--申昆路枢纽站)')['gate'])


if __name__ == '__main__':
    unittest.main()
