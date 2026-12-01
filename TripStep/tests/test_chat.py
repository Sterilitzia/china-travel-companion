import unittest
from backend.chat import ChatState,Turn,turn

class ChatTests(unittest.TestCase):
    def send(self,text,state=None):
        return turn(Turn(text=text,state=ChatState.model_validate(state or {}),language='zh'))
    def test_one_instruction_fills_real_constraints_without_default_cap(self):
        r=self.send('我在上海想吃素食午餐，对花生过敏，预算100元，45分钟，2人，可以用支付宝。')
        s=r['state'];self.assertTrue(r['ready']);self.assertEqual(s['scenario'],'food');self.assertEqual(s['budget'],100)
        self.assertEqual(s['time_limit'],45);self.assertEqual(s['guests'],2);self.assertEqual(s['city'],'上海')
        self.assertIn('peanut',s['allergies']);self.assertIn('vegetarian',s['dietary']);self.assertEqual(s['payments'],['alipay'])
    def test_missing_information_is_asked_not_guessed(self):
        r=self.send('我想吃午饭');self.assertEqual(r['state']['awaiting'],'city');self.assertIsNone(r['state']['budget'])
        r=self.send('上海',r['state']);self.assertEqual(r['mode'],'food_search');self.assertIsNone(r['state']['budget'])
        r=self.send('预算80元',r['state']);self.assertEqual(r['state']['budget'],80)
    def test_correction_explicitly_changes_budget(self):
        r=self.send('我在上海想吃素食，花生过敏，预算60元，45分钟，1人，支付宝')
        r=self.send('预算改成80元',r['state']);self.assertEqual(r['state']['budget'],80)
    def test_route_extraction_asks_to_confirm_places(self):
        r=self.send('我在上海人民广场，想去东方明珠怎么走？')
        self.assertTrue(r['ready']);self.assertEqual(r['state']['city'],'上海')
        self.assertIn('人民广场',r['state']['origin']);self.assertEqual(r['state']['destination'],'东方明珠')
    def test_cash_balance_must_be_known(self):
        r=self.send('上海午餐 60元 45分钟 1人 没有过敏 没有忌口 支付宝和现金')
        self.assertFalse(r['ready']);self.assertEqual(r['state']['awaiting'],'cash')
        r=self.send('30元',r['state']);self.assertTrue(r['ready']);self.assertEqual(r['state']['budget'],60);self.assertEqual(r['state']['cash'],30)
    def test_no_false_supported_hotel(self):
        r=self.send('帮我订上海酒店');self.assertFalse(r['ready']);self.assertTrue(r['state']['unsupported'])
    def test_passport_and_accessibility_are_extracted(self):
        r=self.send('我在上海人民广场，坐轮椅去东方明珠，45分钟，预算10元')
        self.assertTrue(r['state']['step_free']);self.assertEqual(r['state']['time_limit'],45)
        self.assertEqual(r['state']['budget'],10)
        r=self.send('我持外国护照买门票，80元，50分钟，1人，支付宝')
        self.assertFalse(r['ready']);self.assertTrue(r['state']['passport']);self.assertIsNone(r['state']['awaiting'])
    def test_spelled_out_group_size(self):
        r=self.send("There are four of us near People's Square. We have 300 RMB in total and only 45 minutes for lunch. Two of us don't eat pork.")
        self.assertEqual(r['state']['guests'],4)
        self.assertEqual(r['state']['budget'],300)
        self.assertEqual(r['state']['time_limit'],45)
        self.assertIn('no_pork',r['state']['dietary'])
    def test_ticket_question_gives_help_without_unrelated_interrogation(self):
        r=self.send('I want to visit the Shanghai Tower tomorrow afternoon. I have a foreign passport, and my ticket budget is 200 RMB. Please help me figure out what I need to check before buying a ticket.')
        self.assertEqual(r['state']['scenario'],'ticket')
        self.assertIsNone(r['state']['awaiting'])
        self.assertIn('shanghaitower.com',r['message_en'])
        self.assertIn('cannot see live prices',r['message_en'])
        self.assertEqual(r['source_checked'],'2026-12-01')
    def test_switch_away_from_unfinished_task(self):
        a=self.send('I want lunch and I am allergic to peanuts')
        self.assertEqual(a['state']['awaiting'],'city')
        b=self.send('I want Shanghai Tower tickets with a budget of 200 RMB',a['state'])
        self.assertTrue(b['switched']);self.assertEqual(b['state']['scenario'],'ticket')
        self.assertIsNone(b['state']['awaiting']);self.assertEqual(b['state']['budget'],200)
        self.assertIn('peanut',b['state']['allergies'])
    def test_switch_back_without_inheriting_task_budget(self):
        a=self.send('I want Shanghai Tower tickets with a budget of 200 RMB')
        b=self.send('Find me a restaurant for dinner in Beijing',a['state'])
        self.assertTrue(b['switched']);self.assertEqual(b['state']['scenario'],'food')
        self.assertIsNone(b['state']['budget']);self.assertEqual(b['state']['city'],'北京')
    def test_followup_does_not_switch_task(self):
        a=self.send('I want lunch')
        b=self.send('Shanghai',a['state'])
        self.assertFalse(b['switched']);self.assertEqual(b['state']['city'],'上海')
    def test_cash_balance_not_mistaken_for_budget(self):
        r=self.send('I want dinner in Shanghai. My budget is 100 RMB and I have 60 RMB in cash.')
        self.assertEqual(r['state']['budget'],100);self.assertEqual(r['state']['cash'],60)

    def test_mixed_known_and_unknown_allergy_stays_unresolved(self):
        r=self.send('I want food in Shanghai. I am allergic to peanuts and kiwi.')
        self.assertIn('peanut',r['state']['allergies'])
        self.assertTrue(r['state']['extra_allergy'])
        self.assertFalse(r['state']['allergy_known'])
    def test_unknown_allergen_is_not_dropped(self):
        r=self.send('上海吃饭，花生过敏，鱼过敏，素食，预算60元，30分钟，1人，支付宝')
        self.assertTrue(r['ready']);self.assertIn('peanut',r['state']['allergies']);self.assertIn('fish',r['state']['allergies'])

if __name__=='__main__':unittest.main()
