import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch
from backend.transit import route_alerts, CHINA_TZ, _NOTICE_CACHE
from backend.chat import notice, NoticeRequest

def at(h, m):
    return datetime(2026, 12, 1, h, m, tzinfo=CHINA_TZ)

WALK = {'kind': 'walk', 'distance_m': 300, 'minutes': 7}
LINE2 = {'kind': 'metro', 'line_en': 'Line 2', 'line_zh': '2号线', 'from_zh': '人民广场', 'first_train': '06:02', 'last_train': '23:19', 'minutes': 8}
END_WALK = {'kind': 'walk', 'distance_m': 4800, 'minutes': 73}
NO_MODEL = {'LLM_API_KEY': '', 'LLM_MODEL': '', 'LLM_BASE_URL': ''}

class RouteAlertTests(unittest.TestCase):
    def kinds(self, legs, now):
        return [a['kind'] for a in route_alerts(legs, now)]

    def test_daytime_route_has_no_alerts(self):
        self.assertEqual(route_alerts([WALK, LINE2, WALK], at(12, 0)), [])

    def test_last_train_soon_counts_the_walk_to_the_station(self):
        alerts = route_alerts([WALK, LINE2], at(23, 0))
        self.assertEqual([a['kind'] for a in alerts], ['last_train_soon'])
        self.assertIn('23:07', alerts[0]['en']); self.assertIn('23:19', alerts[0]['zh'])
        self.assertEqual(self.kinds([WALK, LINE2], at(22, 50)), [])

    def test_missed_last_train_stops_the_route(self):
        alerts = route_alerts([WALK, LINE2], at(23, 30))
        self.assertEqual([(a['kind'], a['severity']) for a in alerts], [('missed_last_train', 'stop')])
        self.assertIn('Trains start again at 06:02', alerts[0]['en'])

    def test_after_midnight_is_still_the_previous_service_day(self):
        self.assertEqual(self.kinds([WALK, LINE2], at(2, 0)), ['missed_last_train'])
        self.assertEqual(self.kinds([WALK, LINE2], at(5, 30)), ['not_running_yet'])
        self.assertEqual(self.kinds([WALK, LINE2], at(6, 0)), [])

    def test_last_train_after_midnight(self):
        late = {**LINE2, 'last_train': '00:30'}
        self.assertEqual(self.kinds([WALK, late], at(23, 50)), [])
        self.assertEqual(self.kinds([WALK, late], at(0, 20)), ['last_train_soon'])

    def test_long_walk_at_the_end_suggests_a_more_specific_place(self):
        alerts = route_alerts([WALK, LINE2, END_WALK], at(12, 0))
        self.assertEqual([a['kind'] for a in alerts], ['long_walk'])
        self.assertIn('4.8 km', alerts[0]['en']); self.assertIn('terminal', alerts[0]['en'])

    @patch('backend.config.settings', return_value=NO_MODEL)
    def test_notice_without_model_returns_none(self, _):
        self.assertIsNone(notice(NoticeRequest(text='2号线6号口封闭'))['en'])

    @patch('backend.config.settings', return_value={'LLM_API_KEY': 'x', 'LLM_MODEL': 'm', 'LLM_BASE_URL': ''})
    @patch('openai.OpenAI')
    def test_notice_is_translated_once_and_cached(self, client, _):
        _NOTICE_CACHE.clear()
        client.return_value.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"1": "Exit 6 is closed."}'))])
        self.assertEqual(notice(NoticeRequest(text='6号口封闭'))['en'], 'Exit 6 is closed.')
        self.assertEqual(notice(NoticeRequest(text='6号口封闭'))['en'], 'Exit 6 is closed.')
        self.assertEqual(client.return_value.chat.completions.create.call_count, 1)

    @patch('openai.OpenAI')
    def test_one_bad_name_does_not_lose_the_others(self, client):
        from backend.transit import translate_names, _NAME_CACHE
        _NAME_CACHE.clear()
        client.return_value.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"1": "The Bund", "3": "外滩观景台"}'))])
        en = translate_names(['外滩', '中山东二路1号', '外滩观景台'], {'LLM_API_KEY': 'x', 'LLM_MODEL': 'm', 'LLM_BASE_URL': ''})
        self.assertEqual(en, {'外滩': 'The Bund'})

if __name__ == '__main__':
    unittest.main()
