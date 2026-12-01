import tempfile
import unittest
import uuid
from pathlib import Path
from backend.models import EventInput,Profile,TaskInput
from backend.store import Store,Conflict
from backend.engine import TransitionError

class AgentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'test.db')
        self.task=self.store.create(TaskInput(text='vegetarian peanut allergy, budget CNY 60, 45 minutes',profile=Profile(allergies=['peanut'],dietary=['vegetarian'])))
    def tearDown(self):self.tmp.cleanup()
    def act(self,action,**fields):
        self.task=self.store.event(self.task['id'],EventInput(action=action,version=self.task['version'],request_id=str(uuid.uuid4()),**fields));return self.task
    def ready(self):
        self.act('verify',merchant_confirmed=True,evidence='Simulated staff checked ingredients and cross-contact')
        self.act('confirm');self.act('execute')
    def test_hard_filter_and_evidence(self):
        t=self.task;self.assertEqual(t['state'],'NEEDS_VERIFICATION')
        self.assertEqual(t['selected']['id'],'food-tofu')
        rejected={x['id']:x['reasons'] for x in t['candidates']}
        self.assertTrue(any('allergen' in x for x in rejected['food-peanut']))
        self.assertTrue(any('budget' in x for x in rejected['food-banquet']))
        with self.assertRaises(TransitionError):self.act('confirm')
        with self.assertRaises(TransitionError):self.act('verify',merchant_confirmed=True,evidence='')
    def test_payment_unknown_then_replan_and_receipt(self):
        self.ready();self.act('payment_failed',payment='alipay',charge_status='unknown',evidence='timeout')
        self.assertEqual(self.task['state'],'AWAITING_RECONCILIATION')
        with self.assertRaises(TransitionError):self.act('execute')
        self.act('reconcile',charge_status='not_charged',evidence='statement confirms no debit')
        self.assertEqual(self.task['selected']['payment'],'cash')
        self.assertEqual(self.task['profile']['budget'],60)
        self.assertEqual(self.task['state'],'NEEDS_VERIFICATION')
        self.ready();receipt=self.task['receipt']
        with self.assertRaises(TransitionError):self.act('result',outcome='success',candidate_id=self.task['selected']['id'],evidence='wrong',amount=receipt['amount'])
        self.act('result',outcome='success',candidate_id=self.task['selected']['id'],evidence=receipt['reference'],amount=receipt['amount'])
        self.assertEqual(self.task['state'],'COMPLETED_DEMO')
        self.assertEqual(self.store.profile(self.task['profile_id'])['observed_payment_failures']['alipay'],1)
        with self.assertRaises(TransitionError):self.act('execute')
    def test_insufficient_cash_is_filtered(self):
        p=Profile(payments=['cash'],cash=5,allergies=['peanut'],dietary=['vegetarian'])
        task=self.store.create(TaskInput(text='food',profile=p))
        self.assertEqual(task['state'],'BLOCKED');self.assertIsNone(task['selected'])
    def test_no_candidate_and_no_automatic_relaxation(self):
        p=Profile(budget=1,time_limit=2,payments=['cash'],cash=100)
        task=self.store.create(TaskInput(text='food',profile=p))
        self.assertEqual(task['state'],'BLOCKED');self.assertEqual(task['profile']['budget'],1)
    def test_group_total(self):
        p=Profile(guests=3,budget=40)
        t=self.store.create(TaskInput(text='food',profile=p))
        self.assertIsNone(t['selected']);self.assertTrue(all(not x['eligible'] for x in t['candidates']))
    def test_ticket_requires_foreign_passport_verification(self):
        t=self.store.create(TaskInput(text='ticket for a foreign passport',scenario='ticket',profile=Profile(budget=80,time_limit=50)))
        self.assertEqual(t['state'],'NEEDS_VERIFICATION');self.assertIn('passport_and_reservation',t['selected']['checks'])
        no_passport=self.store.create(TaskInput(text='ticket',scenario='ticket',profile=Profile(budget=80,time_limit=50,passport=False)))
        self.assertEqual(no_passport['state'],'BLOCKED')
    def test_transport_delay_and_access(self):
        t=self.store.create(TaskInput(text='metro',scenario='transport',profile=Profile(budget=80,time_limit=45,step_free=True,payments=['cash'],cash=80)))
        self.assertEqual(t['selected']['id'],'transport-staff')
        t=self.store.event(t['id'],EventInput(action='delayed',version=t['version'],request_id=str(uuid.uuid4()),evidence='15 min queue',delay_minutes=15))
        self.assertEqual(t['state'],'BLOCKED');self.assertEqual(t['remaining_minutes'],30)
    def test_idempotency_and_optimistic_lock(self):
        event=EventInput(action='verify',version=self.task['version'],request_id=str(uuid.uuid4()),merchant_confirmed=True,evidence='checked')
        first=self.store.event(self.task['id'],event);second=self.store.event(self.task['id'],event)
        self.assertEqual(first,second)
        with self.assertRaises(Conflict):self.store.event(self.task['id'],event.model_copy(update={'evidence':'changed'}))
        with self.assertRaises(Conflict):self.store.event(self.task['id'],EventInput(action='confirm',version=1,request_id=str(uuid.uuid4())))
    def test_multilingual_requires_form_confirmation(self):
        task=self.store.create(TaskInput(text='Necesito una comida',profile=Profile(language='es')))
        self.assertEqual(task['state'],'NEEDS_INFO')
        task=self.store.create(TaskInput(text='Necesito una comida',profile=Profile(language='es'),constraints_confirmed=True))
        self.assertNotEqual(task['state'],'NEEDS_INFO')
    def test_menu_is_unverified(self):
        t=self.store.create(TaskInput(text='menu',modality='image',menu_items=[{'name':'面','price':20}],profile=Profile(allergies=['peanut'])))
        self.assertEqual(t['state'],'NEEDS_VERIFICATION');self.assertIn('ingredients_and_diet',t['selected']['checks'])
    def test_unknown_allergy_stops(self):
        t=self.store.create(TaskInput(text='I have a fish allergy',profile=Profile()))
        self.assertEqual(t['state'],'NEEDS_INFO')
    def test_deleted_profile_removes_tasks(self):
        self.store.delete_profile(self.task['profile_id'])
        from backend.store import NotFound
        with self.assertRaises(NotFound):self.store.get(self.task['id'])

if __name__=='__main__':unittest.main()
