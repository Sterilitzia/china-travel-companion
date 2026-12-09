"""Actual user-entered information and live map lookup; no simulated provider execution."""
import json,re,time,uuid
import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel,Field
from typing import Literal
from .accounts import db,require_user
from .config import settings
from .intent import extract,llm_proposal,LABELS
from .engine import now,rules_for,evaluate
from .models import Profile,Scenario
from .transit import exit_label_en,station_exit_step,transit_legs,transit_notices,localize_places,localize_routes

router=APIRouter(prefix='/api/live',tags=['real'])
class RequestIn(BaseModel):
    text:str=Field(min_length=1,max_length=4000)
    profile:Profile=Field(default_factory=Profile)
    scenario:Scenario | None=None
    use_llm:bool=True
    conversation_confirmed:bool=False

class Candidate(BaseModel):
    name:str=Field(min_length=1,max_length=150)
    cost:float=Field(gt=0,le=100000)
    minutes:int=Field(gt=0,le=1440)
    payments:list[Literal['alipay','wechat','card','cash']]=Field(default_factory=list)
    known_allergens:list[str]=Field(default_factory=list,max_length=15)
    step_free:bool|None=None
    note:str=Field(default='',max_length=300)

class Update(BaseModel):
    version:int=Field(ge=1)
    action:Literal['candidate','verified','confirm','payment_failed','reconcile','result','cancel']
    candidate:Candidate|None=None
    evidence:str=Field(default='',max_length=1000)
    outcome:Literal['success','failure']|None=None
    payment:Literal['alipay','wechat','card','cash']|None=None
    charge_status:Literal['unknown','not_charged','refunded']='unknown'

def persist(c,task):
    task['updated_at']=now()
    c.execute('UPDATE real_tasks SET body=?,updated=? WHERE id=? AND user_id=?',(json.dumps(task,ensure_ascii=False),int(time.time()),task['id'],task['user_id']))
def event(task,action,message,evidence=None):
    entry={'at':now(),'action':action,'message':message}
    if evidence:entry['evidence']=evidence
    task['events'].append(entry)
def public(task):
    task=dict(task);task.pop('user_id',None);return task
def assess(x,task):
    candidate={'id':'user-option','name_zh':x['name'],'name_en':x['name'],'scenario':task['intent']['scenario'],'cost':x['cost'],'minutes':x['minutes'],
       'allergens':x['known_allergens'],'ingredients':[],'dietary':[],'payments':x['payments'],'step_free':x['step_free'],
       'passport_supported':None,'friction':.5,'unverified_menu':True}
    result=evaluate(candidate,task['profile'],task['failed_payments']);result['source']='user_supplied_unverified'
    return result
def card(task):
    p=task['profile'];c=task.get('candidate');name=c['name'] if c else task['intent']['text']
    az='、'.join(LABELS.get(a,(a,a))[0] for a in p['allergies']);ae=', '.join(LABELS.get(a,(a,a))[1] for a in p['allergies'])
    zh=f'您好，我想咨询：{name}。我们共{p["guests"]}人，总预算{p["budget"]:g}元，剩余时间{p["time_limit"]}分钟。请确认总价、时间和可用支付方式。'
    en=f'Hello, I would like to ask about {name}. We have {p["guests"]} guest(s), a total budget of CNY {p["budget"]:g} and {p["time_limit"]} minutes. Please confirm total price, time and accepted payment methods.'
    if az:zh+=f' 我对{az}过敏。请核实全部食材、酱料及共用设备交叉接触；如果不确定，请不要制作。';en+=f' I am allergic to {ae}. Please check all ingredients, sauces and cross-contact from shared equipment. If unsure, please do not prepare it.'
    if p['dietary']:zh+=' 我的饮食要求：'+', '.join({'vegetarian':'素食','vegan':'纯素','no_pork':'不吃猪肉','halal_confirmation':'清真认证需确认'}.get(x,x) for x in p['dietary'])+'。';en+=' My dietary requirements: '+', '.join(p['dietary'])+'.'
    if task['intent']['scenario']=='ticket':zh+=' 我持外国护照，请确认有效证件、预约和票务要求。';en+=' I use a foreign passport. Please confirm ID, reservation and ticket requirements.'
    if p['step_free']:zh+=' 我需要无障碍通行，请核实全程设施。';en+=' I need step-free access. Please check the full journey.'
    return {'zh':zh,'en':en}

@router.post('/tasks')
def create(data:RequestIn,user=Depends(require_user)):
    proposal=None;warning=None
    if data.use_llm and settings()['LLM_API_KEY']:
        try:proposal=llm_proposal(data.text,settings())
        except Exception:warning='Model unavailable; please check the extracted details / 模型暂不可用，请核对条件'
    intent,profile=extract(data.text,data.profile,data.scenario,proposal)
    if data.conversation_confirmed:
        # The chat summary reflects later explicit corrections; retain conservative diet/allergy extraction.
        updated=data.profile.model_copy(deep=True)
        updated.allergies=list(dict.fromkeys(updated.allergies+profile.allergies))
        updated.dietary=list(dict.fromkeys(updated.dietary+profile.dietary))
        profile=Profile.model_validate(updated.model_dump())
    task={'id':str(uuid.uuid4()),'user_id':user['id'],'created_at':now(),'updated_at':now(),'version':1,
          'intent':intent,'profile':profile.model_dump(),'state':'NEEDS_CANDIDATE','candidate':None,'assessment':None,
          'failed_payments':[],'events':[],'rules':rules_for(intent['scenario']),'warning':warning,'verification':None,'result':None}
    if intent['uncertainties']:task['state']='NEEDS_INFO'
    event(task,'INTENT','Request understood; confirm details / 已理解需求，请核对条件')
    task['card']=card(task)
    with db.connect() as c:c.execute('INSERT INTO real_tasks VALUES(?,?,?,?)',(task['id'],user['id'],json.dumps(task,ensure_ascii=False),int(time.time())))
    return public(task)

@router.get('/tasks')
def list_tasks(user=Depends(require_user)):
    with db.connect() as c:rows=c.execute('SELECT body FROM real_tasks WHERE user_id=? ORDER BY updated DESC LIMIT 50',(user['id'],)).fetchall()
    return [public(json.loads(r[0])) for r in rows]

@router.get('/tasks/{id}')
def get_task(id:str,user=Depends(require_user)):
    with db.connect() as c:row=c.execute('SELECT body FROM real_tasks WHERE id=? AND user_id=?',(id,user['id'])).fetchone()
    if not row:raise HTTPException(404,'Task not found')
    return public(json.loads(row[0]))

@router.post('/tasks/{id}/events')
def update_task(id:str,data:Update,user=Depends(require_user)):
    with db.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT body FROM real_tasks WHERE id=? AND user_id=?',(id,user['id'])).fetchone()
        if not row:raise HTTPException(404,'Task not found')
        task=json.loads(row[0]);state=task['state'];action=data.action
        if task['version']!=data.version:raise HTTPException(409,'Task changed, please refresh / 任务已变化，请刷新')
        if state in ('USER_REPORTED_COMPLETE','CANCELLED'):raise HTTPException(409,'Task already closed')
        if action=='candidate':
            if state not in ('NEEDS_CANDIDATE','NEEDS_VERIFICATION','BLOCKED','READY'):raise HTTPException(409,'Resolve current status first')
            if not data.candidate:raise HTTPException(422,'Candidate required')
            x=data.candidate.model_dump();assessed=assess(x,task)
            task['candidate']=x;task['assessment']=assessed;task['verification']=None
            task['state']='NEEDS_VERIFICATION' if assessed['eligible'] else 'BLOCKED'
            task['card']=card(task);event(task,'CARE','User-supplied details checked against constraints; independently unverified.')
        elif action=='verified':
            if state!='NEEDS_VERIFICATION' or not data.evidence.strip():raise HTTPException(409,'Record the actual confirmation first')
            if any(check.startswith('unsupported_allergen:') for check in task['assessment']['checks']):raise HTTPException(409,'Unsupported allergen requires specialist assistance')
            task['verification']={'note':data.evidence.strip(),'at':now(),'source':'user_reported'};task['state']='READY'
            event(task,action,'User recorded their own verification; TripStep has not contacted the merchant.')
        elif action=='confirm':
            if state!='READY' or not data.evidence.strip():raise HTTPException(409,'Review the candidate and describe the intended action')
            task['state']='AWAITING_USER_ACTION';event(task,action,'User will perform the action through the merchant or official channel.',data.evidence.strip())
        elif action=='payment_failed':
            if state!='AWAITING_USER_ACTION' or not data.payment or not data.evidence.strip():raise HTTPException(409,'Record the failed payment and evidence')
            if data.payment not in task['assessment']['available_payments']:raise HTTPException(422,'Payment was not an available option')
            task['pending_payment']=data.payment;task['state']='AWAITING_RECONCILIATION';event(task,action,'Payment reported failed. Verify debit status before retrying.',data.evidence.strip())
        elif action=='reconcile':
            if state!='AWAITING_RECONCILIATION' or data.charge_status=='unknown' or not data.evidence.strip():raise HTTPException(409,'Resolve debit status with evidence first')
            payment=task.pop('pending_payment');task['failed_payments']=list(dict.fromkeys(task['failed_payments']+[payment]));task['verification']=None
            task['assessment']=assess(task['candidate'],task)
            task['state']='NEEDS_VERIFICATION' if task['assessment']['eligible'] else 'NEEDS_CANDIDATE'
            event(task,action,'User reported no debit or refund. Alternatives rechecked without relaxing constraints; confirmation reset.',data.evidence.strip())
        elif action=='result':
            if state!='AWAITING_USER_ACTION' or not data.evidence.strip() or not data.outcome:raise HTTPException(409,'Record the outcome and evidence')
            task['result']={'outcome':data.outcome,'note':data.evidence.strip(),'source':'user_reported','at':now()}
            task['state']='USER_REPORTED_COMPLETE' if data.outcome=='success' else 'NEEDS_CANDIDATE'
            event(task,action,'Outcome reported by user; TripStep has no provider verification.')
        elif action=='cancel':
            if state=='AWAITING_RECONCILIATION':raise HTTPException(409,'Check debit status before closing')
            task['state']='CANCELLED';event(task,action,'User cancelled task')
        task['version']+=1;persist(c,task)
    return public(task)


def search_nearby(keyword:str,location:str,lang:str='en'):
    """Real AMap nearby POIs; distance is straight-line, not walking distance."""
    import re
    if not keyword or len(keyword)>100 or not re.fullmatch(r'-?\d{1,3}\.\d{1,6},-?\d{1,2}\.\d{1,6}',location):
        raise HTTPException(422,'Invalid search keyword or coordinates')
    key=settings()['AMAP_KEY']
    if not key:raise HTTPException(503,'Map key not configured / 未配置高德地图密钥')
    try:
        with httpx.Client(timeout=8,trust_env=False) as client:
            from .amap import get_json
            data=get_json(client,'https://restapi.amap.com/v3/place/around',{'key':key,'location':location,'keywords':keyword,'radius':3000,'sortrule':'distance','offset':20,'page':1,'extensions':'base'})
    except Exception:raise HTTPException(502,'Map service unavailable / 地图服务不可用')
    if data.get('status')!='1':raise HTTPException(502,'Map request rejected; check API key permissions / 地图请求失败，请检查密钥权限')
    places=[]
    for p in data.get('pois',[]):
        if isinstance(p,dict):
            distance=p.get('distance');distance=int(distance) if isinstance(distance,(str,int)) and str(distance).isdigit() else None
            places.append({'name':p.get('name',''),'address':p.get('address',''),'location':p.get('location',''),'city':p.get('cityname',''),'distance_m':distance})
    localize_places(places,settings() if lang!='zh' else {})
    return {'source':'AMap Web Service','retrieved_at':now(),'radius_m':3000,'places':places,'warning':'Distances are straight-line estimates; price, dietary safety, opening hours and availability are not verified.'}

@router.get('/places')
def search_places(keyword:str=Query(min_length=1,max_length=100),city:str=Query(min_length=1,max_length=80),user=Depends(require_user),lang:str=Query(default='en',max_length=5)):
    key=settings()['AMAP_KEY']
    if not key:raise HTTPException(503,'Map key not configured / 未配置高德地图密钥')
    from .airport import is_airport_query,airport_places
    airport=is_airport_query(keyword)
    params={'key':key,'keywords':keyword,'city':city,'citylimit':'true','offset':25 if airport else 10,'page':1,'extensions':'base'}
    try:
        with httpx.Client(timeout=8,trust_env=False) as client:
            from .amap import get_json
            data=get_json(client,'https://restapi.amap.com/v3/place/text',params)
    except Exception:raise HTTPException(502,'Map service unavailable / 地图服务不可用')
    if data.get('status')!='1':raise HTTPException(502,'Map request rejected; check API key permissions / 地图请求失败，请检查密钥权限')
    pois=[p for p in data.get('pois',[]) if isinstance(p,dict)]
    pois,terminals=airport_places(keyword,pois)  # airports: one point per open terminal, not the middle of the airfield
    result=[]
    for p in pois[:10]:
        place={'name':p.get('name',''),'address':p.get('address',''),'location':p.get('location',''),'city':p.get('cityname','')}
        if terminals and p.get('typecode') in ('150104','150105'):place['terminal']=True
        result.append(place)
    localize_places(result,settings() if lang!='zh' else {})
    return {'source':'AMap Web Service','retrieved_at':now(),'places':result,'terminals':terminals,'warning':'Results do not verify price, food safety, availability or payment acceptance.'}

CITY_ROUTE_KM=80  # wider than any city trip we route (Pudong Airport ↔ downtown ≈ 45 km, Daxing ↔ downtown ≈ 50 km)

class RouteRequest(BaseModel):
    origin:str=Field(pattern=r'^-?\d{1,3}(?:\.\d{1,6})?,-?\d{1,2}(?:\.\d{1,6})?$')
    destination:str=Field(pattern=r'^-?\d{1,3}(?:\.\d{1,6})?,-?\d{1,2}(?:\.\d{1,6})?$')
    city:str=Field(min_length=1,max_length=80)
    mode:Literal['walk','transit']='transit'
    language:str=Field(default='en',max_length=5)

@router.post('/routes')
def directions(req:RouteRequest,user=Depends(require_user)):
    key=settings()['AMAP_KEY']
    if not key:raise HTTPException(503,'Map key not configured / 未配置高德地图密钥')
    for point in (req.origin,req.destination):
        lon,lat=map(float,point.split(','))
        if not (-180<=lon<=180 and -90<=lat<=90):raise HTTPException(422,'Invalid coordinates')
    from .geo import distance_km
    km=distance_km(*map(float,req.origin.split(',')),*map(float,req.destination.split(',')))
    if km>CITY_ROUTE_KM:  # Amap answers with intercity trains we cannot show properly (a 517-minute "Line 2 → Line 2")
        raise HTTPException(422,f'These places are about {round(km):,} km apart. That is a train or flight, not a city route / 两地相距约 {round(km):,} 公里，需要乘火车或飞机，不是市内路线')
    params={'key':key,'origin':req.origin,'destination':req.destination}
    endpoint='https://restapi.amap.com/v3/direction/walking'
    if req.mode=='transit':endpoint='https://restapi.amap.com/v3/direction/transit/integrated';params.update(city=req.city,extensions='all')
    try:
        with httpx.Client(timeout=10,trust_env=False) as client:
            from .amap import get_json
            data=get_json(client,endpoint,params)
    except Exception:raise HTTPException(502,'Map route service unavailable / 地图路线服务不可用')
    if data.get('status')!='1':raise HTTPException(502,'Map route request rejected / 地图路线请求失败')
    route=data.get('route') or {};items=route.get('transits' if req.mode=='transit' else 'paths') or []
    results=[]
    def number(value):
        try:return float(value)
        except (TypeError,ValueError):return None
    for item in items[:5]:
        if not isinstance(item,dict):continue
        duration=number(item.get('duration'));distance=number(item.get('distance'))
        steps=[]
        if req.mode=='walk':
            for s in item.get('steps') or []:
                if isinstance(s,dict):steps.append(str(s.get('instruction') or '')[:300])
        else:
            for seg in item.get('segments') or []:
                if not isinstance(seg,dict):continue
                walking=seg.get('walking') or {}
                if isinstance(walking,dict) and number(walking.get('distance')):
                    steps.append('步行 '+str(walking.get('distance'))+' 米')
                # AMap gives the entrance on the first metro ride and the exit on the last; transfers have neither.
                entrance=station_exit_step(seg.get('entrance'),'entrance')
                if entrance:steps.append(entrance)
                for line in (seg.get('bus') or {}).get('buslines') or []:
                    if isinstance(line,dict):steps.append(str(line.get('name') or '')+' · '+str((line.get('departure_stop') or {}).get('name') or '')+' → '+str((line.get('arrival_stop') or {}).get('name') or ''))
                leave=station_exit_step(seg.get('exit'),'exit')
                if leave:steps.append(leave)
        cost=item.get('cost');cost=cost.get('transit_fee') if isinstance(cost,dict) else cost
        result={'duration_min':round(duration/60) if duration is not None else None,'distance_m':distance,'cost_cny':number(cost),'steps':steps[:30]}
        if req.mode=='transit':
            legs=transit_legs(item.get('segments'),req.city)
            rides=[l for l in legs if l['kind']!='walk']
            result.update(legs=legs,transfers=max(0,len(rides)-1),walk_m=round(sum(l['distance_m'] for l in legs if l['kind']=='walk')),
                          notices=transit_notices(item))
        results.append(result)
    localize_routes(results,req.mode,settings() if req.language!='zh' else {})
    taxi=number(route.get('taxi_cost')) if req.mode=='transit' else None
    from .gate import metro_gate
    metro=any(l['kind']=='metro' for r in results for l in r.get('legs') or [])
    return {'source':'AMap Web Service','retrieved_at':now(),'mode':req.mode,'routes':results,'taxi_cost_cny':taxi,
            'gate':metro_gate(req.city) if metro else None,  # how to get through the gate on the first metro ride, with sources
            'warning':'Estimates may change. Confirm actual stops, fare, access and service hours before travel.'}
