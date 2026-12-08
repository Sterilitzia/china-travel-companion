import unittest
from unittest.mock import patch, MagicMock
from backend.live import exit_label_en, station_exit_step, directions, RouteRequest
from backend.transit import pinyin_name, parse_line, transit_legs

def seg(line=None, entrance=None, exit=None, walk=None):
    buslines = [{'name': line[0], 'type': '地铁线路', 'departure_stop': {'name': line[1]}, 'arrival_stop': {'name': line[2]},
                 'via_num': '0', 'duration': '540', 'station_end_time': '2237'}] if line else []
    return {'walking': {'distance': walk, 'duration': '400'} if walk else [], 'bus': {'buslines': buslines},
            'entrance': entrance or [], 'exit': exit or []}

# Shape of a real AMap transit response (Fudan → Nanjing East Rd, 2026-12-01): one transfer, exits only at the ends.
AMAP = {'status': '1', 'route': {'transits': [{'duration': '2400', 'distance': '12000', 'cost': '4', 'segments': [
    seg(('地铁18号线(康文路--航头)', '复旦大学', '国权路'), entrance={'name': '2号口', 'location': '121.50,31.29'}, walk='300'),
    seg(('地铁10号线(基隆路--虹桥火车站)', '国权路', '南京东路'), exit={'name': 'B东北口', 'location': '121.48,31.23'}),
    seg(walk='250'),
]}]}}

class RouteExitTests(unittest.TestCase):
    def test_exit_labels(self):
        cases = {'2号口': 'Exit 2', '17号口': 'Exit 17', 'A出口': 'Exit A', 'B东北口': 'Exit B (northeast)',
                 '4A号口': 'Exit 4A', '1号出入口': 'Exit 1', '2号口(东南)': 'Exit 2 (southeast)', '3号出口': 'Exit 3'}
        for zh, en in cases.items():
            self.assertEqual(exit_label_en(zh), en, zh)
        self.assertIsNone(exit_label_en('东方明珠出口'))

    def test_step_text(self):
        self.assertEqual(station_exit_step({'name': '2号口'}, 'entrance'), 'Enter at Exit 2 · 2号口')
        self.assertEqual(station_exit_step({'name': '东方明珠出口'}, 'exit'), 'Leave by this exit · 东方明珠出口')
        self.assertIsNone(station_exit_step([], 'exit'))
        self.assertIsNone(station_exit_step({'name': ''}, 'exit'))

    @patch('backend.live.settings', return_value={'AMAP_KEY': 'test'})
    @patch('backend.live.httpx.Client')
    def test_transit_steps_include_entrance_and_exit_in_order(self, client, _):
        response = MagicMock(); response.json.return_value = AMAP
        client.return_value.__enter__.return_value.get.return_value = response
        req = RouteRequest(origin='121.503460,31.297257', destination='121.490317,31.240246', city='上海', mode='transit')
        steps = directions(req=req, user=None)['routes'][0]['steps']
        self.assertEqual(steps, ['步行 300 米', 'Enter at Exit 2 · 2号口', '地铁18号线(康文路--航头) · 复旦大学 → 国权路',
                                 '地铁10号线(基隆路--虹桥火车站) · 国权路 → 南京东路', 'Leave by Exit B (northeast) · B东北口', '步行 250 米'])
        route = directions(req=req, user=None)['routes'][0]
        self.assertEqual(route['transfers'], 1)
        self.assertEqual(route['walk_m'], 550)
        first, second = route['legs'][1], route['legs'][2]
        self.assertEqual((first['kind'], first['line_en'], first['color'], first['towards_zh']), ('metro', 'Line 18', '#C4984F', '航头'))
        self.assertEqual((first['from_py'], first['stops'], first['minutes'], first['last_train']), ('Fudan Daxue', 1, 9, '22:37'))
        self.assertEqual(first['entrance'], {'zh': '2号口', 'en': 'Exit 2'})
        self.assertIsNone(first['exit'])
        self.assertEqual(second['exit'], {'zh': 'B东北口', 'en': 'Exit B (northeast)'})

    def test_pinyin_names(self):
        cases = {'人民广场': 'Renmin Guangchang', '陆家嘴': 'Lujiazui', '南京东路': 'Nanjingdong Lu', '静安寺': "Jing'ansi",
                 '浦东1号2号航站楼': 'Pudong T1 T2', '虹桥2号航站楼': 'Hongqiao T2', '人民广场(武胜路)': 'Renmin Guangchang'}
        for zh, py in cases.items():
            self.assertEqual(pinyin_name(zh), py, zh)
        self.assertIsNone(pinyin_name('Lujiazui'))

    def test_line_names(self):
        self.assertEqual(parse_line('地铁2号线(蟠祥路·国家会计学院--浦东1号2号航站楼)', 'metro'), ('2号线', 'Line 2', '2', '浦东1号2号航站楼'))
        self.assertEqual(parse_line('451路(人民广场(武胜路)--周东南路S32)', 'bus'), ('451路', 'Bus 451', None, '周东南路S32'))
        self.assertEqual(parse_line('71路区间(黄陂北路--丰虹路)', 'bus')[1], 'Bus 71 (short route)')

    def test_bus_has_no_line_colour_and_other_cities_have_none(self):
        bus = {'walking': [], 'entrance': [], 'exit': [], 'bus': {'buslines': [
            {'name': '455路(上海火车站--利津路巨峰路)', 'type': '普通公交线路', 'departure_stop': {'name': '人民广场'}, 'arrival_stop': {'name': '陆家嘴'}},
            {'name': '17路(A--B)', 'type': '普通公交线路', 'departure_stop': {'name': '人民广场'}, 'arrival_stop': {'name': '陆家嘴'}}]}}
        leg = transit_legs([bus], '上海')[0]
        self.assertEqual((leg['kind'], leg['color'], leg['alternatives']), ('bus', None, ['17路']))
        self.assertIsNone(transit_legs(AMAP['route']['transits'][0]['segments'], '北京')[1]['color'])


if __name__ == '__main__':
    unittest.main()
