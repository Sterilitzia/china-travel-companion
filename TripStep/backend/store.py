"""SQLite transactions: persisted tasks, profiles, optimistic locking and idempotency."""
import hashlib
import json
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from .engine import now, plan, trace, apply_event, TransitionError
from .intent import extract

class Conflict(ValueError):pass
class NotFound(ValueError):pass

class Store:
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as db:
            db.executescript('''
              CREATE TABLE IF NOT EXISTS profiles (id TEXT PRIMARY KEY, body TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, profile_id TEXT NOT NULL, body TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS requests (task_id TEXT, request_id TEXT, fingerprint TEXT, body TEXT,
                PRIMARY KEY(task_id,request_id));
            ''')
    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path,timeout=10)
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db:
                yield db
        finally:
            db.close()
    def create(self,data,proposal=None,llm_warning=None):
        intent,profile=extract(data.text,data.profile,data.scenario,proposal)
        if profile.language not in ('en','zh') and not data.constraints_confirmed:
            intent['uncertainties'].append('Review and confirm every budget, time, allergy and dietary restriction in the form; multilingual extraction may miss details.')
        task={'id':str(uuid.uuid4()),'profile_id':data.profile_id or str(uuid.uuid4()),'created_at':now(),
            'updated_at':now(),'version':1,'mode':'simulation','intent':intent,'profile':profile.model_dump(),
            'input_modality':data.modality,'menu_items':[m.model_dump() for m in data.menu_items],
            'state':'CREATED','events':[],'excluded':[],'failed_payments':[],
            'elapsed_minutes':0,'recoveries':0,'attempts':0,'warnings':[]}
        if data.menu_items and intent['scenario']!='food':
            raise TransitionError('Menu items are only accepted for food tasks / 菜单只适用于点餐任务')
        if llm_warning:task['warnings'].append(llm_warning)
        if data.modality=='image':task['warnings'].append('Menu names/prices are user-confirmed; ingredients and preparation time are unverified / 菜名价格经用户确认，配料和耗时仍待核实')
        if data.profile_id:
            memory=self.profile(data.profile_id)
            task['learned_payment_warnings']=dict(memory['observed_payment_failures'])
        trace(task,'INTENT','Intent structured; user constraints retained / 结构化意图并保留用户约束',source=intent['source'])
        plan(task)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT body FROM profiles WHERE id=?',(task['profile_id'],)).fetchone()
            if data.profile_id and not row:raise NotFound('Unknown profile')
            memory=json.loads(row[0]) if row else {'id':task['profile_id'],'completed_demos':0,'observed_payment_failures':{},'revision':0}
            memory.update(constraints=task['profile'],updated_at=now(),revision=memory['revision']+1)
            db.execute('INSERT OR REPLACE INTO profiles VALUES (?,?)',(memory['id'],json.dumps(memory,ensure_ascii=False)))
            db.execute('INSERT INTO tasks VALUES (?,?,?)',(task['id'],task['profile_id'],json.dumps(task,ensure_ascii=False)))
        return task
    def get(self,id):
        with self.connect() as db:
            row=db.execute('SELECT body FROM tasks WHERE id=?',(id,)).fetchone()
            if not row:raise NotFound('Unknown task')
            return json.loads(row[0])
    def profile(self,id):
        with self.connect() as db:
            row=db.execute('SELECT body FROM profiles WHERE id=?',(id,)).fetchone()
            if not row:raise NotFound('Unknown profile')
            return json.loads(row[0])
    def event(self,id,event):
        e=event.model_dump();fingerprint=hashlib.sha256(json.dumps(e,sort_keys=True).encode()).hexdigest()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            duplicate=db.execute('SELECT fingerprint,body FROM requests WHERE task_id=? AND request_id=?',(id,e['request_id'])).fetchone()
            if duplicate:
                if duplicate[0]!=fingerprint:raise Conflict('Request ID was reused with different content')
                return json.loads(duplicate[1])
            row=db.execute('SELECT body FROM tasks WHERE id=?',(id,)).fetchone()
            if not row:raise NotFound('Unknown task')
            task=json.loads(row[0])
            if task['version']!=e['version']:raise Conflict('Task changed. Refresh before retrying / 任务已变化，请刷新')
            before_failed=set(task['failed_payments'])
            apply_event(task,e)
            task['version']+=1;task['updated_at']=now()
            memory=json.loads(db.execute('SELECT body FROM profiles WHERE id=?',(task['profile_id'],)).fetchone()[0])
            for method in set(task['failed_payments'])-before_failed:
                memory['observed_payment_failures'][method]=memory['observed_payment_failures'].get(method,0)+1
            if task['state']=='COMPLETED_DEMO':memory['completed_demos']+=1
            memory['revision']+=1;memory['updated_at']=now();memory['last_state']=task['state']
            db.execute('UPDATE profiles SET body=? WHERE id=?',(json.dumps(memory,ensure_ascii=False),memory['id']))
            body=json.dumps(task,ensure_ascii=False)
            db.execute('UPDATE tasks SET body=? WHERE id=?',(body,id))
            db.execute('INSERT INTO requests VALUES (?,?,?,?)',(id,e['request_id'],fingerprint,body))
            return task
    def delete_profile(self,id):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('DELETE FROM requests WHERE task_id IN (SELECT id FROM tasks WHERE profile_id=?)',(id,))
            db.execute('DELETE FROM tasks WHERE profile_id=?',(id,))
            db.execute('DELETE FROM profiles WHERE id=?',(id,))
