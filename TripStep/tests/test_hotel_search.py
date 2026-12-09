import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from backend import hotel
from backend.app import app

CONF = {'AMAP_KEY': 'k', 'LLM_API_KEY': ''}


def poi(name, city, loc, typecode='100102'):
    return {'name': name, 'address': '', 'location': loc, 'cityname': city, 'typecode': typecode}


def fake_amap(by_city):
    """Stand-in for Amap text search: {(keyword, city): [pois]}; counts requests."""
    calls = []

    def get(url, params):
        calls.append((params['keywords'], params.get('city')))
        pois = by_city.get((params['keywords'], params.get('city')), [])
        return MagicMock(json=MagicMock(return_value={'status': '1', 'info': 'OK', 'pois': pois}), raise_for_status=MagicMock())
    client = MagicMock()
    client.__enter__.return_value = client
    client.get.side_effect = get
    return client, calls


class SplitCityTest(unittest.TestCase):
    def test_english_and_chinese_city(self):
        self.assertEqual(hotel.split_city('shangrila shanghai'), ('上海', 'shangrila'))
        self.assertEqual(hotel.split_city('Hilton, Beijing'), ('北京', 'Hilton'))
        self.assertEqual(hotel.split_city('上海市静安香格里拉'), ('上海', '静安香格里拉'))

    def test_no_city_and_no_partial_word_match(self):
        self.assertEqual(hotel.split_city('ji hotel'), (None, 'ji hotel'))
        self.assertEqual(hotel.split_city('xianfeng inn'), (None, 'xianfeng inn'))  # not 西安


class TrimKeywordTest(unittest.TestCase):
    def test_drops_city_and_hotel_ending(self):
        self.assertEqual(hotel.trim_keyword('上海香格里拉大酒店'), '香格里拉')
        self.assertEqual(hotel.trim_keyword('希尔顿酒店'), '希尔顿')
        self.assertEqual(hotel.trim_keyword('全季酒店 南京路'), '全季酒店南京路')
        self.assertEqual(hotel.trim_keyword('上海酒店'), '上海酒店')  # nothing left to search otherwise


class FindHotelTest(unittest.TestCase):
    def run_find(self, text, near, by_city, guess=None):
        client, calls = fake_amap(by_city)
        with patch.object(hotel.httpx, 'Client', return_value=client), patch.object(hotel, 'model_keyword', return_value=guess):
            return hotel.find_hotel(text, near, CONF), calls

    def test_city_in_text_beats_phone_city(self):
        found, calls = self.run_find('shangrila shanghai', '广州', {
            ('香格里拉', '上海'): [poi('静安香格里拉大酒店', '上海市', '121.45,31.22')]}, guess=('香格里拉', None))
        self.assertEqual([p['name'] for p in found], ['静安香格里拉大酒店'])
        self.assertEqual(calls[0], ('香格里拉', '上海'))
        self.assertNotIn('广州', [c for _, c in calls])

    def test_best_name_match_wins_over_phone_city(self):
        found, _ = self.run_find('静安香格里拉', '广州', {
            ('静安香格里拉', '广州'): [poi('广州香格里拉大酒店', '广州市', '113.3,23.1')],
            ('静安香格里拉', None): [poi('静安香格里拉大酒店', '上海市', '121.45,31.22')]})
        self.assertEqual(found[0]['name'], '静安香格里拉大酒店')

    def test_equal_matches_prefer_phone_city(self):
        found, _ = self.run_find('希尔顿', '上海', {
            ('希尔顿', '上海'): [poi('上海城中希尔顿酒店', '上海市', '121.4,31.2')],
            ('希尔顿', None): [poi('北京希尔顿酒店', '北京市', '116.4,39.9')]})
        self.assertEqual([p['city'] for p in found], ['上海市', '北京市'])

    def test_amap_placeholder_and_weak_matches_dropped(self):
        found, _ = self.run_find('静安香格里拉', '广州', {
            ('静安香格里拉', '广州'): [poi('广东省广州市黄埔区长洲镇', [], '113.4,23.1', typecode=[]),
                                   poi('静心旅馆', '广州市', '113.2,23.1')]})
        self.assertEqual(found, [])

    def test_english_text_skipped_when_chinese_name_found(self):
        _, calls = self.run_find('hilton', '上海', {('希尔顿', '上海'): [poi('上海城中希尔顿酒店', '上海市', '121.4,31.2')]},
                                 guess=('希尔顿', None))
        self.assertNotIn('hilton', [k for k, _ in calls])

    def test_rate_limit_retried(self):
        client = MagicMock()
        client.__enter__.return_value = client
        busy = MagicMock(json=MagicMock(return_value={'status': '0', 'info': 'CUQPS_HAS_EXCEEDED_THE_LIMIT'}))
        ok = MagicMock(json=MagicMock(return_value={'status': '1', 'info': 'OK', 'pois': [poi('上海城中希尔顿酒店', '上海市', '1,2')]}))
        client.get.side_effect = [busy, ok]
        with patch.object(hotel.httpx, 'Client', return_value=client), patch.object(hotel.time, 'sleep'):
            self.assertEqual(len(hotel.amap_text('k', '希尔顿', '上海')), 1)


class HotelEndpointTest(unittest.TestCase):
    def test_endpoint_returns_places(self):
        found = [{'name': '静安香格里拉大酒店', 'address': '延安中路1218号', 'location': '121.45,31.22', 'city': '上海市'}]
        with patch('backend.config.settings', return_value=CONF), patch.object(hotel, 'find_hotel', return_value=found) as f:
            r = TestClient(app).get('/api/chat/hotel', params={'q': '静安香格里拉', 'city': '广州', 'lang': 'zh'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['places'][0]['name'], '静安香格里拉大酒店')
        self.assertEqual(f.call_args.args[:2], ('静安香格里拉', '广州'))

    def test_empty_query_rejected(self):
        self.assertEqual(TestClient(app).get('/api/chat/hotel', params={'q': ''}).status_code, 422)


if __name__ == '__main__':
    unittest.main()
