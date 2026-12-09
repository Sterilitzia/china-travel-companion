import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from backend.app import app
from backend.geo import distance_km, out_of_china, wgs84_to_gcj02


class GeoTest(unittest.TestCase):
    def test_shanghai_shift_is_a_few_hundred_metres(self):
        lat, lon = wgs84_to_gcj02(31.2985, 121.4990)
        self.assertTrue(0.001 < abs(lat - 31.2985) < 0.005)
        self.assertTrue(0.002 < abs(lon - 121.4990) < 0.008)

    def test_outside_china_unchanged(self):
        self.assertTrue(out_of_china(51.5, -0.12))
        self.assertEqual(wgs84_to_gcj02(51.5, -0.12), (51.5, -0.12))


def amap(payload):
    client = MagicMock()
    client.__enter__.return_value = client
    client.get.return_value = MagicMock(json=MagicMock(return_value=payload), raise_for_status=MagicMock())
    return client


class HereTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_municipality_city_from_province_and_empty_lists(self):
        payload = {'status': '1', 'regeocode': {'formatted_address': '上海市杨浦区邯郸路216号', 'addressComponent': {
            'province': '上海市', 'city': [], 'streetNumber': {'street': '邯郸路', 'number': '216号'}}}}
        with patch('backend.config.settings', return_value={'AMAP_KEY': 'k'}), patch('httpx.Client', return_value=amap(payload)) as http:
            r = self.client.get('/api/chat/here', params={'lat': 31.2985, 'lon': 121.4990})
        body = r.json()
        self.assertEqual(r.status_code, 200)
        self.assertEqual((body['city'], body['city_en'], body['address']), ('上海', 'Shanghai', '邯郸路216号'))
        sent = http.return_value.get.call_args.kwargs['params']['location']
        self.assertNotEqual(sent, '121.499000,31.298500')  # converted to GCJ-02 before asking Amap

    def test_outside_china_rejected(self):
        self.assertEqual(self.client.get('/api/chat/here', params={'lat': 51.5, 'lon': -0.12}).status_code, 422)

    def test_bad_coordinates(self):
        self.assertEqual(self.client.get('/api/chat/here', params={'lat': 200, 'lon': 0}).status_code, 422)


class FarAwayTest(unittest.TestCase):
    def test_distance(self):
        self.assertAlmostEqual(distance_km(113.32, 23.13, 121.45, 31.22), 1215, delta=25)  # Guangzhou → Shanghai
        self.assertLess(distance_km(121.80, 31.15, 121.45, 31.22), 45)  # Pudong Airport → Jing'an

    def test_city_route_refused_for_another_city(self):
        with patch('backend.live.settings', return_value={'AMAP_KEY': 'k'}), patch('httpx.Client') as http:
            r = TestClient(app).post('/api/chat/routes', json={'origin': '113.320000,23.130000', 'destination': '121.449000,31.223000',
                                                                'city': '广州', 'mode': 'transit'})
        self.assertEqual(r.status_code, 422)
        self.assertIn('train or flight', r.json()['detail'])
        http.assert_not_called()

    def test_airport_to_downtown_still_routed(self):
        with patch('backend.live.settings', return_value={'AMAP_KEY': 'k'}), \
             patch('httpx.Client', return_value=amap({'status': '1', 'route': {'transits': []}})):
            r = TestClient(app).post('/api/chat/routes', json={'origin': '121.808118,31.151526', 'destination': '121.449000,31.223000',
                                                                'city': '上海', 'mode': 'transit'})
        self.assertEqual(r.status_code, 200)


if __name__ == '__main__':
    unittest.main()
