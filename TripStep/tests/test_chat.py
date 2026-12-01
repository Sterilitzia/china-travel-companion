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
        r=self.send('我想吃午饭');self.assertEqual(r['state']['awaiting'],'budget');self.assertIsNone(r['state']['budget'])
        r=self.send('80',r['state']);self.assertEqual(r['state']['budget'],80);self.assertEqual(r['state']['awaiting'],'time_limit')
        r=self.send('一小时',r['state']);self.assertEqual(r['state']['time_limit'],60);self.assertEqual(r['state']['awaiting'],'guests')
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
        self.assertTrue(r['ready']);self.assertTrue(r['state']['passport'])
    def test_unknown_allergen_is_not_dropped(self):
        r=self.send('上海吃饭，花生过敏，鱼过敏，素食，预算60元，30分钟，1人，支付宝')
        self.assertTrue(r['ready']);self.assertIn('peanut',r['state']['allergies']);self.assertIn('fish',r['state']['allergies'])

if __name__=='__main__':unittest.main()
