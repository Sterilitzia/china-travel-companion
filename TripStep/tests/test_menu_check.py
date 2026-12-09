import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import menu_check
from backend.app import app
from backend.menu_check import flags, keyword_tags, keyword_spicy, order_card


class KeywordTest(unittest.TestCase):
    def test_common_dishes(self):
        self.assertTrue({'chicken', 'peanut'} <= keyword_tags('宫保鸡丁'))
        self.assertNotIn('fish', keyword_tags('鱼香肉丝'))           # fish-fragrant has no fish
        self.assertIn('pork', keyword_tags('鱼香肉丝'))              # bare 肉 means pork
        self.assertEqual(keyword_tags('牛肉面'), {'beef', 'gluten'})  # 牛肉 is not pork
        self.assertNotIn('pork', keyword_tags('韭菜鸡蛋饺子'))
        self.assertIn('pork', keyword_tags('小笼包'))
        self.assertEqual(keyword_tags('肠粉'), set())                  # rice noodle roll, not offal
        self.assertEqual(keyword_tags('空心菜'), set())
        self.assertNotIn('beef', keyword_tags('干锅牛蛙'))
        self.assertEqual(keyword_spicy('水煮鱼'), 3)
        self.assertEqual(keyword_spicy('清蒸鲈鱼'), 0)


class FlagTest(unittest.TestCase):
    def test_allergy_stop_and_soy_ask(self):
        out = flags({'peanut', 'chicken'}, 2, ['peanut', 'soy'], [])
        self.assertEqual([(f['code'], f['severity']) for f in out], [('peanut', 'stop'), ('soy', 'ask')])

    def test_vegetarian_and_vegan(self):
        self.assertEqual(flags({'pork'}, 0, [], ['vegetarian'])[0]['severity'], 'stop')
        self.assertEqual(flags({'soy'}, 0, [], ['vegetarian'])[0]['severity'], 'ask')   # broth/lard can't be ruled out
        self.assertEqual(flags({'egg'}, 0, [], ['vegan'])[0]['code'], 'vegan')

    def test_halal(self):
        codes = {f['code'] for f in flags({'pork', 'alcohol'}, 0, [], ['halal_confirmation'])}
        self.assertEqual(codes, {'no_pork', 'halal_alcohol', 'halal'})

    def test_unknown_allergen_asks(self):
        self.assertEqual(flags(set(), 0, ['kiwi'], [])[0]['severity'], 'ask')

    def test_no_profile_no_flags(self):
        self.assertEqual(flags({'pork', 'peanut'}, 3, [], []), [])


class OrderCardTest(unittest.TestCase):
    def test_card_lists_dishes_and_asks_about_flagged_one(self):
        card = order_card([{'zh': '宫保鸡丁', 'en': 'Kung Pao Chicken', 'qty': 1, 'flags': [{'code': 'peanut', 'severity': 'stop'}]},
                           {'zh': '扬州炒饭', 'qty': 2, 'flags': []}], ['peanut'], ['no_pork'])
        self.assertIn('宫保鸡丁 × 1\n扬州炒饭 × 2', card['zh'])
        self.assertIn('我对花生过敏', card['zh'])
        self.assertIn('「宫保鸡丁」里可能有花生', card['zh'])
        self.assertIn('不吃猪肉', card['zh'])
        self.assertIn('Kung Pao Chicken × 1', card['en'])


class EndpointTest(unittest.TestCase):
    def setUp(self):
        menu_check._CACHE.clear()
        self.client = TestClient(app)

    def test_model_tags_are_merged_with_keywords(self):
        fake = {'1': {'en': 'Mapo Tofu', 'desc': 'Tofu in chili sauce', 'tags': ['pork', 'soy', 'bogus'], 'spicy': 3}}
        with patch('backend.app.settings', return_value={'LLM_API_KEY': 'k', 'LLM_BASE_URL': 'x', 'LLM_MODEL': 'm'}), \
             patch('backend.llm.complete_json', return_value=fake):
            r = self.client.post('/api/menu/check', json={'items': [{'zh': '麻婆豆腐', 'price': '22元'}], 'allergies': ['花生'], 'dietary': ['no_pork']})
        item = r.json()['items'][0]
        self.assertEqual(r.json()['allergies'], ['peanut'])
        self.assertEqual(item['en'], 'Mapo Tofu')
        self.assertEqual(item['tags'], ['pork', 'soy'])
        self.assertEqual([f['code'] for f in item['flags']], ['no_pork'])

    def test_works_without_model(self):
        with patch('backend.app.settings', return_value={'LLM_API_KEY': '', 'LLM_BASE_URL': 'x', 'LLM_MODEL': 'm'}):
            r = self.client.post('/api/menu/check', json={'items': [{'zh': '宫保鸡丁'}], 'allergies': ['peanut']})
        item = r.json()['items'][0]
        self.assertIsNone(item['en'])
        self.assertEqual(item['flags'][0]['code'], 'peanut')

    def test_order_endpoint(self):
        r = self.client.post('/api/menu/order', json={'items': [{'zh': '扬州炒饭', 'qty': 2}], 'allergies': [], 'dietary': []})
        self.assertTrue(r.json()['zh'].startswith('您好，我想点：\n扬州炒饭 × 2'))


if __name__ == '__main__':
    unittest.main()
