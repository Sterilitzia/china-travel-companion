"""Never ask for what the visitor already said or does not need: no city for a drink order, no venue or city for a named place."""
import unittest
from unittest.mock import patch

from backend.chat import ChatState, Turn, landmark, ticket_venue, turn
from backend.quick_order import build, looks_like_order
from tests.test_chat import NO_MODEL

_offline = patch('backend.config.settings', return_value=NO_MODEL)
def setUpModule(): _offline.start()
def tearDownModule(): _offline.stop()


def send(text, state=None, language='en'):
    return turn(Turn(text=text, state=ChatState.model_validate(state or {}), language=language))


class OrderOneThingTest(unittest.TestCase):
    def test_bubble_tea_gets_a_card_not_a_question(self):
        r = send('i want a cup of bubble tea, less sugar and less ice')
        self.assertEqual(r['mode'], 'order_card')
        self.assertIsNone(r['state']['awaiting'])
        self.assertIn('珍珠奶茶（七分糖，少冰） × 1', r['card']['zh'])  # 少糖 is 七分糖 at most tea chains
        self.assertIn('Bubble tea (70% sugar, less ice) × 1', r['card']['en'])
        self.assertEqual(r['search_keyword'], '奶茶')
        self.assertNotIn('city', r['message_en'].lower())

    def test_chinese_order_and_options(self):
        r = send('来一杯拿铁，去冰，大杯', language='zh')
        self.assertIn('拿铁（去冰，大杯） × 1', r['card']['zh'])

    def test_quantity_and_item_words_are_not_options(self):
        card = build('two hot chocolates please')['card']
        self.assertIn('热巧克力 × 2', card['zh'])
        self.assertNotIn('热的', card['zh'])  # "hot" belongs to the drink's name

    def test_sugar_level_goes_on_every_drink(self):
        card = build('a latte and a bubble tea, 50% sugar')['card']
        self.assertIn('拿铁（五分糖） × 1', card['zh']); self.assertIn('珍珠奶茶（五分糖） × 1', card['zh'])

    def test_sugar_and_ice_percent_levels(self):
        for text, line in (('a milk tea, 30% sugar, 50% ice', '奶茶（三分糖，少冰） × 1'),  # no percent ice: 少冰
                           ('一杯奶茶，七分糖，三分冰', '奶茶（七分糖，少冰） × 1'),
                           ('bubble tea sugar 70% no ice', '珍珠奶茶（七分糖，去冰） × 1'),
                           ('a latte 100% sugar', '拿铁（全糖） × 1'),  # not read as "0% sugar"
                           ('milk tea half sugar, hot', '奶茶（五分糖，热的） × 1')):
            self.assertIn(line, build(text)['card']['zh'], text)

    def test_order_has_buttons_for_every_level(self):
        order = build('a bubble tea')['order']
        self.assertTrue(order['items'][0]['drink'])
        self.assertEqual([c['zh'] for c in order['choices']['sugar']], ['无糖', '三分糖', '五分糖', '七分糖', '全糖'])
        self.assertEqual([(c['zh'], c['label']) for c in order['choices']['ice']], [('去冰', 'No ice'), ('少冰', 'Less ice'), ('正常冰', 'Regular ice'), ('热的', 'Hot')])
        self.assertFalse(build('a bottle of water')['order']['items'][0]['drink'])

    def test_follow_up_changes_the_card(self):
        r = send('a bubble tea, less sugar')
        r = send('make it 30% sugar', r['state'])
        self.assertEqual(r['mode'], 'order_card'); self.assertIn('珍珠奶茶（三分糖） × 1', r['card']['zh'])
        r = send('改成去冰，大杯', r['state'], language='zh')
        self.assertIn('珍珠奶茶（三分糖，去冰，大杯） × 1', r['card']['zh'])
        r = send('small please', r['state'])
        self.assertIn('珍珠奶茶（三分糖，去冰，小杯） × 1', r['card']['zh'])  # size replaced, not added

    def test_follow_up_without_choices_is_not_an_update(self):
        r = send('a bubble tea, less sugar')
        self.assertNotEqual(send('I want a ticket to the Forbidden City', r['state']).get('mode'), 'order_card')
        self.assertIn('拿铁', send('a latte', r['state'])['card']['zh'])  # a new item is a new card

    def test_allergy_goes_on_the_card_and_milk_drink_warns(self):
        r = send('I am allergic to milk. I want a milk tea')
        self.assertIn('我对牛奶和奶制品过敏', r['card']['zh'])
        self.assertIn('milk or creamer', r['message_en'])

    def test_choices_alone_make_an_order(self):
        self.assertTrue(looks_like_order('a mango pomelo sago with less sugar'))
        self.assertTrue(looks_like_order('一杯杨枝甘露，少冰'))
        self.assertFalse(looks_like_order('I want lunch, not spicy'))

    def test_where_can_i_get_searches_right_away(self):
        r = send('where can i get coffee near here')
        self.assertEqual(r['mode'], 'order_card'); self.assertTrue(r['search_now'])

    def test_meals_and_staff_replies_are_not_orders(self):
        for text in ('I want lunch near the Bund', '我想吃午饭', 'find me a restaurant for dinner'):
            self.assertFalse(looks_like_order(text), text)
        r = send('the staff said the milk tea is 15 yuan', {'scenario': 'food', 'city': '上海', 'food_search_offered': True})
        self.assertNotEqual(r.get('mode'), 'order_card')

    def test_tickets_and_routes_are_not_orders(self):
        self.assertNotEqual(send('I want a ticket to the oriental pearl tower').get('mode'), 'order_card')
        self.assertEqual(send('how do I get to the coffee shop on Nanjing Road')['state']['scenario'], 'transport')


class FoodWithoutCityTest(unittest.TestCase):
    def test_no_place_searches_near_the_phone(self):
        for text in ('I want lunch', '我想吃午饭', "I'm hungry, find me a restaurant"):
            r = send(text)
            self.assertEqual(r['mode'], 'food_nearby', text); self.assertIsNone(r['state']['awaiting'], text)

    def test_landmark_gives_the_city(self):
        for text, city in (('lunch near the bund', '上海'), ("dinner near People's Square", '上海'), ('restaurants near the Forbidden City', '北京')):
            r = send(text)
            self.assertEqual(r['mode'], 'food_search', text); self.assertEqual(r['state']['city'], city, text)

    def test_english_place_is_searched_in_chinese(self):
        r = send("People's Square", {'scenario': 'food', 'awaiting': 'near'})
        self.assertEqual(r['state']['near'], '人民广场'); self.assertEqual(r['mode'], 'food_search')

    def test_unknown_place_asks_which_city_it_is_in(self):
        r = send('I want lunch near Nanjing Road')  # Shanghai and Nanjing both have one
        self.assertEqual(r['state']['awaiting'], 'city'); self.assertIn('Nanjing Road', r['message_en'])


class TicketTest(unittest.TestCase):
    def test_named_place_is_not_asked_again(self):
        for text, venue, city in (('i want a ticket to the oriental pearl tower', '东方明珠广播电视塔', '上海'),
                                  ('我想买故宫的门票', '故宫博物院', '北京'),
                                  ('tickets for the terracotta army tomorrow', '秦始皇帝陵博物院（兵马俑）', '西安')):
            r = send(text)
            self.assertEqual(r['state']['venue'], venue, text); self.assertEqual(r['state']['city'], city, text)
            self.assertIsNone(r['state']['awaiting'], text)
            self.assertNotIn('Tell me the venue', r['message_en']); self.assertNotIn('Before buying', r['message_en'])
            self.assertIn(venue, r['message_zh'])

    def test_no_place_asks_only_which_place(self):
        r = send('I want to buy tickets')
        self.assertEqual(r['state']['awaiting'], 'venue'); self.assertEqual(r['message_en'], 'Which place do you want tickets for?')
        r = send('the oriental pearl tower', r['state'])
        self.assertEqual(r['state']['city'], '上海'); self.assertIsNone(r['state']['awaiting'])

    def test_train_tickets_point_to_12306(self):
        r = send('I want train tickets from Shanghai to Beijing')
        self.assertIn('12306', r['message_en']); self.assertEqual(r['source_url'], 'https://www.12306.cn/en/')

    def test_shanghai_tower_keeps_its_official_page(self):
        self.assertIn('shanghaitower.com', send('Shanghai Tower tickets please')['message_en'])

    def test_venue_words(self):
        self.assertEqual(ticket_venue('I want a ticket to the Jade Buddha Temple tomorrow'), 'Jade Buddha Temple')
        self.assertEqual(landmark('the bund')['city'], '上海')


if __name__ == '__main__':
    unittest.main()
