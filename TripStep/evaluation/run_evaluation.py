"""Synthetic fixture evaluation; results are generated from actual execution only."""
import json
import sys
from pathlib import Path
from datetime import datetime,timezone,timedelta
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from backend.engine import CATALOG,evaluate,plan
from backend.models import Profile

CASES=[
 {'name':'peanut allergy and vegetarian','scenario':'food','profile':{'allergies':['peanut'],'dietary':['vegetarian']},'expected':'food-tofu'},
 {'name':'cash only, vegetarian','scenario':'food','profile':{'payments':['cash'],'cash':60,'dietary':['vegetarian']},'expected':'food-express'},
 {'name':'group budget blocks all food','scenario':'food','profile':{'guests':3,'budget':40},'expected':None},
 {'name':'foreign passport admission','scenario':'ticket','profile':{'budget':80,'time_limit':50},'expected':'ticket-official'},
 {'name':'missing passport blocks admission','scenario':'ticket','profile':{'budget':80,'time_limit':50,'passport':False},'expected':None},
 {'name':'step free and cash transport','scenario':'transport','profile':{'budget':80,'time_limit':45,'step_free':True,'payments':['cash'],'cash':80},'expected':'transport-staff'},
 {'name':'unavailable payment and low cash','scenario':'food','profile':{'payments':['cash'],'cash':5},'expected':None},
 {'name':'tight time excludes slow bus','scenario':'transport','profile':{'budget':80,'time_limit':45},'expected':'transport-metro'},
]
def main():
 rows=[]
 for case in CASES:
  p=Profile(**case['profile']).model_dump()
  task={'intent':{'scenario':case['scenario'],'uncertainties':[],'text':'Synthetic case','destination':None},'profile':p,'failed_payments':[],'excluded':[],'elapsed_minutes':0,'events':[],'id':'evaluation','menu_items':[]}
  plan(task)
  candidates=[x for x in CATALOG['candidates'] if x['scenario']==case['scenario']]
  baseline=min(candidates,key=lambda c:c['cost'])
  checked=evaluate(baseline,p)
  chosen=task['selected']
  rows.append({'name':case['name'],'expected_care':case['expected'],'care_selected':chosen['id'] if chosen else None,
   'care_violations':chosen['reasons'] if chosen else [],'care_behavior_passed':(chosen['id'] if chosen else None)==case['expected'],
   'baseline_selected':baseline['id'],'baseline_violations':checked['reasons']})
 result={'status':'completed','run_at':datetime.now(timezone(timedelta(hours=8))).isoformat(timespec='seconds'),
 'dataset':'Synthetic fixed catalog cases, developer-authored, no real users or live APIs',
 'baseline_definition':'Single-turn cost-first baseline: choose lowest unit-price fixture in same scenario without considering constraints or recovery. Violations evaluated with the same hard-constraint checker.',
 'cases':len(rows),'care':{'violations':sum(bool(r['care_violations']) for r in rows),'behavior_passed':sum(r['care_behavior_passed'] for r in rows)},
 'baseline':{'violations':sum(bool(r['baseline_violations']) for r in rows)},'details':rows}
 out=ROOT/'evaluation/results.json';out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({k:result[k] for k in ('cases','care','baseline')},ensure_ascii=False,indent=2))
 if result['care']['behavior_passed']!=result['cases']:raise SystemExit('Unexpected result: inspect evaluation/results.json')
if __name__=='__main__':main()
