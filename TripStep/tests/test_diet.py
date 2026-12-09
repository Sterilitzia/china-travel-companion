import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import menu_check
from backend.app import app
from backend.chat import avoided_meats, spice_level


def codes(fl):
    return {f['code']: f['severity'] for f in fl}


class DontEatTest(unittest.TestCase):
    def test_each_meat_flagged(self):
        for meat in menu_check.AVOID:
            self.assertEqual(codes(menu_check.flags([meat], 0, [], ['no_' + meat])), {'no_' + meat: 'stop'}, meat)

    def test_only_what_is_avoided(self):
        self.assertEqual(menu_check.flags(['pork', 'lamb'], 0, [], ['no_beef']), [])

    def test_halal_still_flags_pork(self):
        self.assertEqual(codes(menu_check.flags(['pork'], 0, [], ['halal_confirmation']))['no_pork'], 'stop')

    def test_vegetarian_covers_it(self):
        self.assertNotIn('no_beef', codes(menu_check.flags(['beef'], 0, [], ['vegetarian', 'no_beef'])))

    def test_order_card_one_line_with_hidden_ingredients(self):
        card = menu_check.order_card([{'zh': '鸡丝凉面', 'qty': 1}], [], ['no_pork', 'no_beef', 'no_fish'])
        self.assertIn('我不吃猪肉、牛肉、鱼，也不要用猪油、牛油、牛肉汤。', card['zh'])
        self.assertIn('I do not eat pork, beef or fish, and no lard, beef tallow or beef broth please.', card['en'])

    def test_picked_dish_is_asked_about(self):
        dish = {'zh': '红烧牛肉米线', 'en': 'Braised Beef Rice Noodles', 'qty': 1,
                'flags': [{'code': 'no_beef', 'severity': 'stop', 'zh': '可能含牛肉', 'en': 'Likely contains beef'}]}
        card = menu_check.order_card([dish], [], ['no_beef'])
        self.assertIn('「红烧牛肉米线」里可能有牛肉，可以不放吗？', card['zh'])
        self.assertIn('"Braised Beef Rice Noodles" may contain beef. Can you leave it out?', card['en'])

    def test_order_card_shellfish_mentions_oyster_sauce(self):
        self.assertIn('蚝油', menu_check.order_card([{'zh': '炒青菜', 'qty': 1}], [], ['no_shellfish'])['zh'])

    def test_order_card_halal_without_avoid_line_twice(self):
        card = menu_check.order_card([{'zh': '炒青菜', 'qty': 1}], [], ['halal_confirmation', 'no_pork'])
        self.assertEqual(card['zh'].count('我不吃猪肉'), 1)


class SaidTest(unittest.TestCase):
    def test_meats_from_text(self):
        for text, want in (("i don't eat beef", ['beef']), ('no pork or lamb please', ['pork', 'lamb']),
                           ("i can't eat seafood", ['fish', 'shellfish']), ('我不吃牛肉和羊肉', ['beef', 'lamb']),
                           ('不要内脏', ['offal']), ('i want beef noodles', []), ('no shellfish allergy here', []),
                           ('不要牛奶', []), ('how do i get to the bund without walking', [])):
            self.assertEqual(avoided_meats(text), want, text)


class SpiceTest(unittest.TestCase):
    def test_no_preference_no_flags(self):
        self.assertEqual(menu_check.flags([], 3, [], []), [])
        self.assertEqual(menu_check.flags([], 3, [], [], spice=3), [])

    def test_hotter_than_wanted_is_ask(self):
        self.assertEqual(codes(menu_check.flags([], 2, [], [], spice=1)), {'spice': 'ask'})
        self.assertEqual(codes(menu_check.flags([], 1, [], [], spice=0)), {'spice': 'ask'})

    def test_very_spicy_dish_for_not_spicy_is_stop(self):
        self.assertEqual(codes(menu_check.flags([], 3, [], [], spice=0)), {'spice': 'stop'})

    def test_mild_enough_dish_not_flagged(self):
        self.assertEqual(menu_check.flags([], 1, [], [], spice=1), [])

    def test_order_card_asks_per_dish(self):
        card = menu_check.order_card([{'zh': '水煮鱼', 'en': 'Boiled fish in chili oil', 'qty': 1, 'spicy': 3},
                                      {'zh': '蛋炒饭', 'qty': 1, 'spicy': 0}], [], [], spice=0)
        self.assertIn('我不能吃辣，请都不要放辣椒和花椒。', card['zh'])
        self.assertIn('「水煮鱼」可以做成不辣吗？', card['zh'])
        self.assertNotIn('蛋炒饭」可以', card['zh'])
        self.assertIn('Can Boiled fish in chili oil be made not spicy?', card['en'])

    def test_mild_card(self):
        card = menu_check.order_card([{'zh': '麻婆豆腐', 'qty': 1, 'spicy': 2}], [], [], spice=1)
        self.assertIn('我只能吃微辣，请都做微辣。', card['zh'])


class SpokenPreferenceTest(unittest.TestCase):
    def test_levels(self):
        for text, want in (("i can't eat spicy food", 0), ('不要辣', 0), ('我不吃辣', 0), ('no spice please', 0),
                           ('微辣就好', 1), ('a little spicy is ok', 1), ('中辣', 2), ('我能吃辣', 3), ('i love spicy food', 3),
                           ('how do i get to the bund', None), ('辣子鸡好吃吗', None)):
            self.assertEqual(spice_level(text), want, text)

    def test_chat_keeps_no_beef_and_spice(self):
        from tests.test_chat import NO_MODEL
        with patch('backend.config.settings', return_value=NO_MODEL):
            r = TestClient(app).post('/api/chat/turn', json={'text': "I want lunch near the Bund. I don't eat beef and I can't eat spicy food.",
                                                             'language': 'en'})
        state = r.json()['state']
        self.assertIn('no_beef', state['dietary'])
        self.assertEqual(state['spice'], 0)


class EndpointTest(unittest.TestCase):
    def test_check_and_order_take_spice(self):
        with patch('backend.menu_check.describe', return_value={}):
            c = TestClient(app).post('/api/menu/check', json={'items': [{'zh': '红烧牛肉米线'}, {'zh': '麻辣香锅'}],
                                                             'dietary': ['no_beef'], 'spice': 0}).json()
        by = {i['zh']: codes(i['flags']) for i in c['items']}
        self.assertEqual(by['红烧牛肉米线'].get('no_beef'), 'stop')
        self.assertEqual(by['麻辣香锅'].get('spice'), 'stop')
        self.assertEqual(c['spice'], 0)
        o = TestClient(app).post('/api/menu/order', json={'items': [{'zh': '麻辣香锅', 'qty': 1, 'spicy': 3}], 'spice': 0}).json()
        self.assertIn('「麻辣香锅」可以做成不辣吗？', o['zh'])

    def test_bad_spice_rejected(self):
        r = TestClient(app).post('/api/menu/check', json={'items': [{'zh': '米饭'}], 'spice': 7})
        self.assertEqual(r.status_code, 422)


if __name__ == '__main__':
    unittest.main()
