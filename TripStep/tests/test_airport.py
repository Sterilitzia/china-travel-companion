import unittest
from unittest.mock import MagicMock, patch

from backend import airport


def poi(name, typecode, loc='1,1'):
    return {'name': name, 'typecode': typecode, 'location': loc, 'address': '', 'cityname': '上海市'}


PUDONG = [poi('上海浦东国际机场', '150104', 'airfield'), poi('上海浦东国际机场1号航站楼', '150104', 't1'),
          poi('上海浦东国际机场2号航站楼', '150104', 't2'), poi('上海浦东国际机场2号航站楼(国内出发)', '150105'),
          poi('上海浦东国际机场长途汽车客运站', '150400'), poi('浦东机场(公交站)', '150700'),
          poi('上海浦东国际机场P7出租车蓄车场', '150905'), poi('上海浦东国际机场S1卫星厅', '150104'),
          poi('浦东1号2号航站楼(地铁站)', '150500', 'metro')]


class QueryTest(unittest.TestCase):
    def test_airport_names_but_not_airport_hotels_or_roads(self):
        for q in ('浦东国际机场', '虹桥机场', '首都机场T3', '浦东机场2号航站楼', 'Pudong airport', 'Pudong Airport Terminal 2'):
            self.assertTrue(airport.is_airport_query(q), q)
        for q in ('机场酒店', '机场路', '虹桥机场新村', '外滩'):
            self.assertFalse(airport.is_airport_query(q), q)

    def test_terminal_numbers(self):
        self.assertEqual(airport.terminal_no('上海浦东国际机场2号航站楼'), '2')
        self.assertEqual(airport.terminal_no('广州白云国际机场T3航站楼'), '3')
        self.assertEqual(airport.terminal_no('Terminal 1'), '1')
        self.assertIsNone(airport.terminal_no('上海浦东国际机场'))
        self.assertIsNone(airport.terminal_no('P7出租车蓄车场'))


class PlacesTest(unittest.TestCase):
    def test_terminals_replace_the_airfield_point(self):
        places, terminals = airport.airport_places('浦东国际机场', PUDONG)
        self.assertTrue(terminals)
        self.assertEqual([p['location'] for p in places], ['t1', 't2', 'metro'])  # no airfield, bus, taxi pool or satellite hall

    def test_terminal_asked_for_comes_first(self):
        places, _ = airport.airport_places('浦东机场T2', PUDONG)
        self.assertEqual(places[0]['location'], 't2')

    def test_departures_hall_stands_in_when_the_terminal_itself_is_missing(self):
        places, terminals = airport.airport_places('萧山国际机场', [poi('杭州萧山国际机场', '150104'), poi('杭州萧山国际机场3号航站楼', '150104', 't3'),
                                                                 poi('杭州萧山国际机场4号航站楼(国内出发)', '150105', 't4')])
        self.assertEqual([p['location'] for p in places], ['t3', 't4'])

    def test_closed_terminal_left_out(self):
        places, _ = airport.airport_places('白云国际机场', [poi('广州白云国际机场T1航站楼(暂停营业)', '150104', 't1'), poi('广州白云国际机场T2航站楼', '150104', 't2'),
                                                          poi('广州白云国际机场T3航站楼', '150104', 't3')])
        self.assertEqual([p['location'] for p in places], ['t2', 't3'])

    def test_no_terminals_keeps_the_airport_but_drops_offices_and_the_city_terminal(self):
        places, terminals = airport.airport_places('大兴国际机场', [poi('北京大兴国际机场', '150104', 'pkx'), poi('北京大兴国际机场城际酒店', '100100'),
                                                                 poi('北京大兴国际机场办公楼', '120201'), poi('北京大兴国际机场草桥城市航站楼', '150100', 'city')])
        self.assertFalse(terminals)
        self.assertEqual([p['location'] for p in places], ['pkx'])

    def test_other_searches_untouched(self):
        hotels = [poi('上海虹桥机场香格里拉酒店', '100100'), poi('上海浦东机场假日酒店', '100100')]
        self.assertEqual(airport.airport_places('机场酒店', hotels), (hotels, False))


class SearchTest(unittest.TestCase):
    def test_place_search_marks_terminals(self):
        client = MagicMock()
        client.__enter__.return_value = client
        client.get.return_value = MagicMock(json=MagicMock(return_value={'status': '1', 'info': 'OK', 'pois': PUDONG}))
        from backend import live
        with patch.object(live, 'settings', return_value={'AMAP_KEY': 'k'}), patch.object(live.httpx, 'Client', return_value=client), \
             patch.object(live, 'localize_places'):
            out = live.search_places(keyword='浦东国际机场', city='上海', user=None, lang='zh')
        self.assertTrue(out['terminals'])
        self.assertEqual([p['name'] for p in out['places']][:2], ['上海浦东国际机场1号航站楼', '上海浦东国际机场2号航站楼'])
        self.assertTrue(out['places'][0]['terminal'])
        self.assertNotIn('terminal', out['places'][2])  # the metro station
        self.assertEqual(client.get.call_args.kwargs['params']['offset'], 25)  # enough results to find every terminal


if __name__ == '__main__':
    unittest.main()
