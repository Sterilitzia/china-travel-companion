import base64
import io
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from backend import screen
from backend.app import app

CONF = {'LLM_API_KEY': 'k', 'LLM_BASE_URL': 'https://openrouter.ai/api/v1', 'LLM_MODEL': 'qwen/qwen3.5-9b'}
ROWS = [{'id': 1, 'text': '宫保鸡丁', 'box': [0.45, 0.24, 0.62, 0.26]},
        {'id': 2, 'text': '¥38', 'box': [0.45, 0.29, 0.53, 0.31]},
        {'id': 3, 'text': '+', 'box': [0.88, 0.28, 0.94, 0.31]},
        {'id': 4, 'text': '去结算', 'box': [0.76, 0.93, 0.89, 0.96]}]
CJK = '/usr/share/fonts/noto-cjk/NotoSansCJK-Medium.ttc'


def data_url(img, fmt='PNG'):
    buf = io.BytesIO()
    img.save(buf, fmt)
    return f'data:image/{fmt.lower()};base64,' + base64.b64encode(buf.getvalue()).decode()


def blank():
    return Image.new('RGB', (390, 844), 'white')


class GuideTest(unittest.TestCase):
    def guide(self, answer, goal=''):
        with patch('backend.llm.complete_json', return_value=answer) as call:
            out = screen.guide(blank(), ROWS, goal, ['Opened the menu'], 'en', CONF)
        return out, call

    def test_goals_cleaned(self):
        out, _ = self.guide({'screen_en': 'Ordering page', 'screen_zh': '点餐页',
                             'goals': [{'en': 'Order food', 'zh': '点菜'}, {'en': 'Pay'}, {'en': 'a'}, {'en': 'b'}],
                             'step': {'action': 'tap', 'box': 1, 'en': 'Tap'}})
        self.assertEqual(out['goals'][1], {'en': 'Pay', 'zh': 'Pay'})
        self.assertEqual(len(out['goals']), 3)
        self.assertIsNone(out['step'])  # no goal → no step even if the model sends one

    def test_step_points_at_a_real_box(self):
        out, call = self.guide({'screen_en': 'Menu', 'labels': {}, 'goals': [],
                                'step': {'action': 'tap', 'box': 3, 'en': 'Tap the yellow + next to 宫保鸡丁', 'zh': '点宫保鸡丁右边的+'},
                                'warn_en': None}, goal='Order kung pao chicken')
        self.assertEqual(out['step'], {'action': 'tap', 'box': 3, 'en': 'Tap the yellow + next to 宫保鸡丁', 'zh': '点宫保鸡丁右边的+'})
        sent = call.call_args.kwargs['messages'][1]['content']
        self.assertIn('Goal: Order kung pao chicken', sent[0]['text'])
        self.assertIn('Opened the menu', sent[0]['text'])
        self.assertIn('3. + @ 91,30', sent[0]['text'])  # number, text and centre in % for the model
        self.assertTrue(sent[1]['image_url']['url'].startswith('data:image/jpeg;base64,'))

    def test_invented_box_and_scroll_have_no_marker(self):
        out, _ = self.guide({'screen_en': 'Menu', 'step': {'action': 'tap', 'box': 42, 'en': 'Tap pay'}}, goal='pay')
        self.assertIsNone(out['step']['box'])
        out, _ = self.guide({'screen_en': 'Menu', 'step': {'action': 'scroll_down', 'box': 1, 'en': 'Scroll down'}}, goal='rice')
        self.assertIsNone(out['step']['box'])
        out, _ = self.guide({'screen_en': 'Menu', 'step': {'action': 'hack', 'box': 1, 'en': 'x'}}, goal='rice')
        self.assertIsNone(out['step'])

    def test_icons_misread_as_text_flagged(self):
        out, _ = self.guide({'screen_en': 'Menu', 'goals': [{'en': 'Pay'}], 'not_text': [3, 99, 'x']})
        self.assertEqual(out['not_text'], [3])

    def test_payment_warning_kept(self):
        out, _ = self.guide({'screen_en': 'Checkout', 'step': {'action': 'tap', 'box': 4, 'en': 'Tap 去结算'},
                             'warn_en': 'This pays ¥38', 'warn_zh': '这一步会付款 ¥38'}, goal='pay')
        self.assertEqual(out['warn'], {'en': 'This pays ¥38', 'zh': '这一步会付款 ¥38'})


    def test_model_chain_from_screen_models(self):
        conf = screen._screen_conf({**CONF, 'SCREEN_MODELS': 'a/b, c/d'})
        self.assertEqual((conf['LLM_MODEL'], conf['LLM_FALLBACK_MODELS']), ('a/b', 'c/d'))
        self.assertEqual(screen._screen_conf(CONF)['LLM_MODEL'], 'deepseek/deepseek-v4.1-flash')


class LabelsTest(unittest.TestCase):
    def setUp(self):
        screen._LABELS.clear()

    def test_only_chinese_lines_sent_and_chinese_answers_dropped(self):
        answer = {'1': 'Kung Pao Chicken', '4': '去结算', '99': 'Ghost', 'x': 'Bad'}
        with patch('backend.llm.complete_json', return_value=answer) as call:
            labels = screen.translate_labels(ROWS, 'img1', CONF)
        self.assertEqual(labels, {1: 'Kung Pao Chicken'})
        sent = call.call_args.kwargs['messages'][1]['content']
        self.assertEqual(sent, '1. 宫保鸡丁\n4. 去结算')  # prices and "+" need no translation

    def test_cached_per_screenshot(self):
        with patch('backend.llm.complete_json', return_value={'1': 'Kung Pao Chicken', '4': 'Checkout'}) as call:
            screen.translate_labels(ROWS, 'img2', CONF)
            screen.translate_labels(ROWS, 'img2', CONF)
        self.assertEqual(call.call_count, 1)

    def test_long_screens_split_into_parallel_batches_and_a_failed_batch_is_skipped(self):
        rows = [{'id': i, 'text': f'菜{i}', 'box': [0, 0, 1, 1]} for i in range(1, 66)]

        def fake(conf, timeout, messages, **kw):
            ids = [int(line.split('.')[0]) for line in messages[1]['content'].split('\n')]
            if ids[0] == 31:
                raise TimeoutError
            return {str(i): f'Dish {i}' for i in ids}
        with patch('backend.llm.complete_json', side_effect=fake) as call:
            labels = screen.translate_labels(rows, 'img3', CONF)
        self.assertEqual(call.call_count, 3)
        self.assertEqual(len(labels), 35)
        self.assertNotIn(31, labels)

    def test_mostly_chinese_answer_rejected_for_the_next_model(self):
        with self.assertRaises(ValueError):
            screen._check_labels({'1': '酒店', '2': '机票', '3': 'Train'}, [1, 2, 3])
        screen._check_labels({'1': 'Hotels', '2': 'Flights', '3': '火车'}, [1, 2, 3])


class CheckTest(unittest.TestCase):
    def test_missing_goals_or_step_makes_the_next_model_answer(self):
        with self.assertRaises(ValueError):
            screen._check({'screen_en': 'x', 'goals': []})
        with self.assertRaises(ValueError):
            screen._check({'screen_en': 'x', 'step': None}, goal='pay')
        screen._check({'screen_en': 'x', 'goals': [{'en': 'Pay'}]})
        screen._check({'screen_en': 'x', 'step': {'action': 'tap', 'box': 1, 'en': 'Tap 去结算'}}, goal='pay')


class MarkedImageTest(unittest.TestCase):
    def test_numbers_drawn_and_downscaled(self):
        url = screen.marked_image(Image.new('RGB', (1170, 2532), 'white'), ROWS)
        img = Image.open(io.BytesIO(base64.b64decode(url.split(',', 1)[1])))
        self.assertEqual(max(img.size), screen.MODEL_SIDE)
        self.assertLess(img.convert('L').getextrema()[0], 200)  # something was drawn


class EndpointTest(unittest.TestCase):
    def setUp(self):
        screen._CACHE.clear()
        self.client = TestClient(app)

    def test_rejects_non_images(self):
        self.assertEqual(self.client.post('/api/screen', json={'image': 'data:text/plain;base64,aGk='}).status_code, 422)
        self.assertEqual(self.client.post('/api/screen', json={'image': 'data:image/png;base64,bm90IGFuIGltYWdl'}).status_code, 422)

    def test_text_only_without_model_key_and_ocr_cached(self):
        rows = [dict(r) for r in ROWS]
        with patch('backend.config.settings', return_value={**CONF, 'LLM_API_KEY': ''}), \
             patch.object(screen, 'read_text', return_value=rows) as ocr:
            first = self.client.post('/api/screen', json={'image': data_url(blank())}).json()
            self.client.post('/api/screen', json={'image': data_url(blank()), 'goal': 'pay'})
        self.assertEqual(ocr.call_count, 1)
        self.assertEqual([b['text'] for b in first['boxes']], ['宫保鸡丁', '¥38', '+', '去结算'])
        self.assertIsNone(first['boxes'][0]['en'])
        self.assertTrue(first['has_chinese'])
        self.assertIn('No model key', first['error'])
        self.assertEqual((first['width'], first['height']), (390, 844))

    def test_labels_merged_into_boxes(self):
        answer = {'screen': {'en': 'Menu', 'zh': '菜单'}, 'goals': [],
                  'step': {'action': 'tap', 'box': 3, 'en': 'Tap +', 'zh': '点+'}, 'warn': None}
        with patch('backend.config.settings', return_value=CONF), patch.object(screen, 'read_text', return_value=[dict(r) for r in ROWS]), \
             patch.object(screen, 'guide', return_value=answer) as guide, \
             patch.object(screen, 'translate_labels', return_value={1: 'Kung Pao Chicken'}):
            body = self.client.post('/api/screen', json={'image': data_url(blank()), 'goal': ' order ', 'done': ['a'], 'lang': 'en'}).json()
        self.assertEqual(body['boxes'][0]['en'], 'Kung Pao Chicken')
        self.assertEqual(body['step']['box'], 3)
        self.assertNotIn('icon', body['boxes'][0])
        self.assertEqual(guide.call_args.args[2:5], ('order', ['a'], 'en'))

    def test_icon_boxes_lose_their_label(self):
        answer = {'screen': {'en': 'Menu', 'zh': '菜单'}, 'goals': [], 'step': None, 'warn': None, 'not_text': [1]}
        with patch('backend.config.settings', return_value=CONF), patch.object(screen, 'read_text', return_value=[dict(r) for r in ROWS]), \
             patch.object(screen, 'guide', return_value=answer), patch.object(screen, 'translate_labels', return_value={1: 'Calendar', 4: 'Checkout'}):
            body = self.client.post('/api/screen', json={'image': data_url(blank())}).json()
        self.assertEqual((body['boxes'][0]['en'], body['boxes'][0]['icon']), (None, True))
        self.assertEqual(body['boxes'][3]['en'], 'Checkout')

    def test_chinese_ui_skips_labels(self):
        answer = {'screen': {'en': 'Menu', 'zh': '菜单'}, 'goals': [{'en': 'Pay', 'zh': '付款'}], 'step': None, 'warn': None}
        with patch('backend.config.settings', return_value=CONF), patch.object(screen, 'read_text', return_value=[dict(r) for r in ROWS]), \
             patch.object(screen, 'guide', return_value=answer), patch.object(screen, 'translate_labels') as labels:
            body = self.client.post('/api/screen', json={'image': data_url(blank()), 'lang': 'zh'}).json()
        labels.assert_not_called()
        self.assertEqual(body['goals'][0]['zh'], '付款')

    def test_model_failure_still_returns_text(self):
        with patch('backend.config.settings', return_value=CONF), patch.object(screen, 'read_text', return_value=[dict(r) for r in ROWS]), \
             patch.object(screen, 'guide', side_effect=TimeoutError), patch.object(screen, 'translate_labels', return_value={}):
            body = self.client.post('/api/screen', json={'image': data_url(blank())}).json()
        self.assertEqual(len(body['boxes']), 4)
        self.assertIn('unavailable', body['error'])


def _has_ocr():
    try:
        import rapidocr  # noqa: F401
        return os.path.exists(CJK)
    except ImportError:
        return False


@unittest.skipUnless(_has_ocr(), 'needs rapidocr and a CJK font')
class RealOcrTest(unittest.TestCase):
    def test_reads_chinese_buttons_with_positions(self):
        img = Image.new('RGB', (1080, 1600), 'white')
        d = ImageDraw.Draw(img)
        font = ImageFont.truetype(CJK, 56, index=2)
        d.text((80, 200), '请选择用餐人数', font=font, fill='black')
        d.rounded_rectangle((300, 1300, 780, 1420), 60, fill='#ffc300')
        d.text((540, 1360), '开始点餐', font=font, fill='black', anchor='mm')
        rows = screen.read_text(img)
        texts = {r['text']: r['box'] for r in rows}
        self.assertIn('请选择用餐人数', texts)
        self.assertIn('开始点餐', texts)
        x0, y0, x1, y1 = texts['开始点餐']
        self.assertTrue(0.3 < (x0 + x1) / 2 < 0.7 and 0.8 < (y0 + y1) / 2 < 0.9)
        self.assertEqual([r['id'] for r in rows], list(range(1, len(rows) + 1)))
        self.assertLess(rows[0]['box'][1], rows[-1]['box'][1])  # top to bottom


if __name__ == '__main__':
    unittest.main()
