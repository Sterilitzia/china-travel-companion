import copy
import json
from datetime import datetime, timezone, timedelta, date
from pathlib import Path
from .intent import LABELS

DATA=Path(__file__).resolve().parents[1]/'data'
CATALOG=json.loads((DATA/'catalog.json').read_text(encoding='utf-8'))
RULES=json.loads((DATA/'rules.json').read_text(encoding='utf-8'))
TERMINAL={'COMPLETED_DEMO','CANCELLED'}

def now():return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec='milliseconds')

def rules_for(scenario):
    today=datetime.now(timezone(timedelta(hours=8))).date()
    result=[]
    for rule in RULES:
        if scenario not in rule['scenarios']:continue
        r=copy.deepcopy(rule)
        r['stale']=(today-date.fromisoformat(r['checked_at'])).days>r['review_after_days']
        result.append(r)
    return result

def pool(task):
    if task.get('menu_items'):
        return [dict(id=f'menu-{i}',scenario='food',name_zh=m['name'],name_en=m['name'],cost=m['price'],
            minutes=20,allergens=[],ingredients=[],dietary=[],payments=['alipay','wechat','cash','card'],
            step_free=None,passport_supported=True,friction=.5,unverified_menu=True)
            for i,m in enumerate(task['menu_items'])]
    return copy.deepcopy([c for c in CATALOG['candidates'] if c['scenario']==task['intent']['scenario']])

def payment_options(c,p,failed):
    return [x for x in p['payments'] if x in c['payments'] and x not in failed and (x!='cash' or p['cash']+1e-6>=c['total_cost'])]

def evaluate(c,p,failed=(),excluded=(),elapsed=0):
    c=copy.deepcopy(c)
    c['total_cost']=round(c['cost']*( (p['guests']+c.get('group_capacity',1)-1)//c.get('group_capacity',1) if c.get('shared_cost') else p['guests']),2)
    c['source']='user_menu_unverified' if c.get('unverified_menu') else 'simulation_fixture'
    c['reasons']=[]; c['checks']=[]
    reasons=c['reasons'];checks=c['checks']
    if c['id'] in excluded:reasons.append('unavailable / 本轮已不可用')
    if c['total_cost']>p['budget']+1e-6:reasons.append('budget / 超过总预算')
    if c['minutes']+elapsed>p['time_limit']:reasons.append('time / 超过剩余时间')
    if c['scenario']=='food':
        overlap=set(c['allergens'])&set(p['allergies'])
        if overlap:reasons.append('allergen / 已知含受限过敏原: '+', '.join(sorted(overlap)))
        unknown=set(p['allergies'])-set(LABELS)
        if unknown:checks.append('unsupported_allergen: '+', '.join(sorted(unknown)))
        for diet in p['dietary']:
            if diet=='halal_confirmation':checks.append('halal_certification')
            elif diet not in c['dietary'] and not c.get('unverified_menu'):reasons.append('diet / 不满足饮食限制: '+diet)
        if p['allergies']:checks.append('ingredients_and_cross_contact')
        if c.get('unverified_menu'):checks.extend(['menu_price','ingredients_and_diet','preparation_time','payment_acceptance'])
    if c['scenario']=='ticket':
        if not p['passport']:reasons.append('document / 当前护照条件不足，需人工确认其他证件')
        if c['passport_supported'] is False:reasons.append('document / 渠道不支持当前证件')
        checks.extend(['passport_and_reservation','live_availability_and_price'])
    if c['scenario']=='transport':checks.extend(['live_route_and_fare','destination_and_service_hours'])
    if p['step_free']:
        if c['step_free'] is False:reasons.append('access / 无法满足无障碍要求')
        else:checks.append('step_free_access')
    options=payment_options(c,p,failed)
    if not options:reasons.append('payment / 没有可用且余额足够的支付方式')
    c['available_payments']=options
    c['payment']=options[0] if options else None
    # CARE: constraints first; score only feasible candidates.
    components={'budget':round(45*max(0,1-c['total_cost']/p['budget']),2),
                'time':round(35*max(0,1-(c['minutes']+elapsed)/p['time_limit']),2),
                'readiness':round(20*(1-c['friction'])-2*len(set(checks)),2)}
    c['score_components']=components
    c['score']=round(sum(components.values()),2) if not reasons else None
    c['eligible']=not reasons
    c['checks']=list(dict.fromkeys(checks))
    return c

def trace(task,kind,message,**extra):
    task['events'].append({'seq':len(task['events'])+1,'at':now(),'kind':kind,'message':message,**extra})

def plan(task):
    p=task['profile']; remaining=max(0,p['time_limit']-task['elapsed_minutes'])
    candidates=[evaluate(c,p,task['failed_payments'],task['excluded'],task['elapsed_minutes']) for c in pool(task)]
    task['candidates']=sorted(candidates,key=lambda c:(not c['eligible'],-(c['score'] or 0),c['id']))
    viable=[c for c in task['candidates'] if c['eligible']]
    task['selected']=viable[0] if viable else None
    task['remaining_minutes']=remaining
    task['rules']=rules_for(task['intent']['scenario'])
    task['verification']=None;task['receipt']=None
    stale=any(r['stale'] for r in task['rules'])
    if task['intent']['uncertainties']:
        task['state']='NEEDS_INFO'
        task['next_action']='Clarify the highlighted constraints and create an updated task / 请明确约束后重新生成任务'
    elif not viable:
        task['state']='BLOCKED'
        task['next_action']='No safe candidate. Ask the user to revise constraints; never relax automatically / 无可行方案，请用户调整条件'
    else:
        if task.get('learned_payment_warnings',{}).get(task['selected']['payment'],0):
            task['selected']['checks'].append('previous_payment_failure_recheck')
        if stale:task['selected']['checks'].append('stale_rules_recheck')
        task['state']='NEEDS_VERIFICATION' if task['selected']['checks'] else 'AWAITING_CONFIRMATION'
        task['next_action']='Verify with merchant/staff / 向商家或工作人员核实' if task['selected']['checks'] else 'Confirm the plan / 请确认行动方案'
    trace(task,'CARE','Hard constraints filtered before scoring / 先过滤硬约束，再评分',
          accepted=len(viable),rejected=len(candidates)-len(viable),remaining_minutes=remaining)
    task['card']=communication_card(task)
    return task

def communication_card(task):
    c=task['selected'];p=task['profile']
    if not c:return None
    allergies_zh='、'.join(LABELS.get(a,(a,a))[0] for a in p['allergies'])
    allergies_en=', '.join(LABELS.get(a,(a,a))[1] for a in p['allergies'])
    zh=f"您好，我想要 {c['name_zh']}，共 {p['guests']} 人。总预算 {p['budget']:g} 元，剩余 {task['remaining_minutes']} 分钟。请确认总价、所需时间及是否接受 {c['payment']}。"
    en=f"Hello, I would like {c['name_en']} for {p['guests']} guest(s). My total budget is CNY {p['budget']:g} and I have {task['remaining_minutes']} minutes. Please confirm total price, time and {c['payment']} acceptance."
    if p['allergies'] and task['intent']['scenario']=='food':
        zh+=f" 我对{allergies_zh}过敏。请确认原料、酱汁、食用油及共用锅具的交叉接触风险；不确定请明确告诉我，先不要制作。"
        en+=f" I am allergic to {allergies_en}. Please check ingredients, sauces, cooking oil and shared-equipment cross-contact. If unsure, please tell me and do not prepare it yet."
    if p['dietary'] and task['intent']['scenario']=='food':
        zh+=' 饮食要求：'+', '.join({'vegetarian':'素食','vegan':'纯素','no_pork':'不吃猪肉','no_beef':'不吃牛肉','no_lamb':'不吃羊肉','no_chicken':'不吃鸡肉','no_duck':'不吃鸭肉','no_fish':'不吃鱼','no_shellfish':'不吃虾蟹贝类','no_offal':'不吃内脏','halal_confirmation':'清真认证需核实'}.get(x,x) for x in p['dietary'])+'。'
        en+=' Dietary requirements: '+', '.join(p['dietary'])+'.'
    if task['intent']['scenario']=='ticket':
        zh+=' 我使用外国护照。请确认是否需要预约、可用场次和入场证件。';en+=' I use a foreign passport. Please confirm reservation, available session and admission ID requirements.'
    if task['intent']['scenario']=='transport':
        destination=task['intent'].get('destination') or task['intent']['text']
        zh+=f' 我的目的地/原始请求：{destination}。请确认路线、终点、运营时间及票价。';en+=f' Destination/original request: {destination}. Please confirm route, destination, service hours and fare.'
    if p['step_free']:zh+=' 我需要无障碍通行，请核实电梯与全程可达。';en+=' I need step-free access. Please check lifts and the entire route.'
    return {'zh':zh,'en':en,'simulation':True,'verification_required':bool(c['checks'])}

class TransitionError(ValueError):pass

def apply_event(task,event):
    action=event['action'];state=task['state'];c=task['selected']
    if state in TERMINAL:raise TransitionError('Task is terminal / 任务已结束')
    if action=='cancel':
        if state in ('AWAITING_RESULT','AWAITING_RECONCILIATION'):
            raise TransitionError('Resolve the pending execution and debit status before cancelling / 请先核对待处理操作及扣款状态')
        task['state']='CANCELLED';task['next_action']='Task cancelled / 任务已取消'
    elif action=='verify':
        if state!='NEEDS_VERIFICATION' or not event['merchant_confirmed'] or not event['evidence'].strip():
            raise TransitionError('Merchant confirmation and evidence are required / 需要商家确认及核实记录')
        if any(x.startswith('unsupported_allergen:') for x in c['checks']):
            raise TransitionError('Unsupported allergen needs manual specialist review / 未支持的过敏原需人工进一步核实')
        task['verification']={'evidence':event['evidence'],'at':now(),'simulation':True,'candidate_id':c['id']}
        task['state']='AWAITING_CONFIRMATION';task['next_action']='Confirm the verified demo plan / 请确认已核实的演示方案'
    elif action=='confirm':
        if state!='AWAITING_CONFIRMATION':raise TransitionError('Confirm only after verification / 必须先核实')
        task['state']='READY_TO_EXECUTE';task['next_action']='Run the simulated action / 执行模拟操作'
    elif action=='execute':
        if state!='READY_TO_EXECUTE':raise TransitionError('Explicit confirmation is required / 需要先确认方案')
        task['attempts']+=1
        task['receipt']={'reference':f"SIM-{task['id'][:8]}-{task['attempts']}",'task_id':task['id'],
            'candidate_id':c['id'],'amount':c['total_cost'],'payment':c['payment'],'simulation':True,'status':'pending_user_verification'}
        task['state']='AWAITING_RESULT';task['next_action']='Verify receipt or inject a failure / 核对回执，或注入故障'
    elif action=='result':
        if state!='AWAITING_RESULT':raise TransitionError('No pending execution / 没有待验证的执行')
        receipt=task['receipt']
        if event['outcome']=='success':
            if event['candidate_id']!=c['id'] or event['evidence']!=receipt['reference'] or event['amount'] is None or abs(event['amount']-c['total_cost'])>.001:
                raise TransitionError('Receipt reference, candidate and amount must match / 回执、候选及金额必须匹配')
            task['state']='COMPLETED_DEMO';task['next_action']='Demo completed with matched receipt / 演示完成，回执已匹配'
            receipt['status']='verified_demo';task['profile_outcome']='successful_demo'
        else:
            task['state']='AWAITING_RECONCILIATION';task['next_action']='Check debit status before retry / 重试前先核对扣款状态'
    elif action=='payment_failed':
        if state!='AWAITING_RESULT':raise TransitionError('Payment failure requires a pending execution / 仅可对待验证执行注入支付故障')
        if event['payment']!=c['payment']:raise TransitionError('Failure must match the attempted payment method')
        task['pending_failure']={'payment':c['payment'],'evidence':event['evidence']}
        if event['charge_status']=='unknown':
            task['state']='AWAITING_RECONCILIATION';task['next_action']='Debit status unknown. Verify before any new payment / 扣款不明，核对后再付款'
        else:recover(task,event)
    elif action=='reconcile':
        if state!='AWAITING_RECONCILIATION' or event['charge_status']=='unknown' or not event['evidence'].strip():raise TransitionError('Resolved debit status and evidence are required / 需要明确扣款状态与核对记录')
        if not task.get('pending_failure'):task['pending_failure']={'payment':c['payment']}
        recover(task,event)
    elif action in ('sold_out','delayed'):
        if state not in ('NEEDS_VERIFICATION','AWAITING_CONFIRMATION','READY_TO_EXECUTE'):raise TransitionError('Cannot replace a plan with unsettled or terminal execution / 需先结清待验证执行')
        if not event['evidence'].strip():raise TransitionError('Failure evidence is required')
        if action=='sold_out':task['excluded'].append(c['id'])
        else:task['elapsed_minutes']+=event['delay_minutes']
        recover(task,event)
    else:raise TransitionError('Unsupported transition')
    trace(task,action,event.get('evidence') or action,state_before=state,state_after=task['state'])
    return task

def recover(task,event):
    task['recoveries']+=1
    if event['action'] in ('payment_failed','reconcile'):
        failed=task.pop('pending_failure',{}).get('payment') or task['selected']['payment']
        if failed not in task['failed_payments']:task['failed_payments'].append(failed)
    if task['recoveries']>3:
        task['state']='BLOCKED';task['next_action']='Recovery limit reached. Ask for human assistance / 达到恢复上限，请人工协助'
        return
    trace(task,'RECOVERING','Preserve all hard constraints; discard previous confirmation / 保留硬约束，旧确认作废',reason=event['action'])
    plan(task)
