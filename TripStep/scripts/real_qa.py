"""QA against isolated --port 8767 server started with a dedicated TRIPSTEP_DB."""
import os,sys,uuid
sys.path.insert(0,os.getenv('TRIPSTEP_PLAYWRIGHT_PATH',''))
import httpx
from playwright.sync_api import sync_playwright,expect

base=os.getenv('TRIPSTEP_QA_URL','http://127.0.0.1:8767');name='qa_'+uuid.uuid4().hex[:10];password='safe-qa-pass-2026'
with httpx.Client(base_url=base,trust_env=False) as a,httpx.Client(base_url=base,trust_env=False) as b:
    assert a.get('/api/live/tasks').status_code==401
    assert a.post('/api/account/register',json={'username':name,'password':password}).status_code==201
    task=a.post('/api/live/tasks',json={'text':'vegetarian lunch peanut allergy','scenario':'food','use_llm':False,'profile':{'allergies':['peanut'],'dietary':['vegetarian']}}).json()
    assert task['state']=='NEEDS_CANDIDATE' and task['candidate'] is None
    taskid=task['id']
    def event(action,**kw):
        global task
        r=a.post(f'/api/live/tasks/{taskid}/events',json={'action':action,'version':task['version'],**kw})
        assert r.status_code==200,(action,r.status_code,r.text)
        task=r.json()
    candidate={'name':'Test restaurant, user-entered','cost':24,'minutes':20,'payments':['alipay','cash']}
    event('candidate',candidate=candidate)
    assert task['state']=='NEEDS_VERIFICATION' and task['assessment']['source']=='user_supplied_unverified'
    event('verified',evidence='Staff confirmed allergy and price')
    event('confirm',evidence='Order at counter')
    event('payment_failed',payment='alipay',evidence='Payment application reported failure')
    assert task['state']=='AWAITING_RECONCILIATION'
    r=a.post(f'/api/live/tasks/{taskid}/events',json={'action':'reconcile','version':task['version'],'charge_status':'unknown','evidence':'unknown'})
    assert r.status_code==409
    event('reconcile',charge_status='not_charged',evidence='Checked statement and staff receipt')
    assert task['state']=='NEEDS_VERIFICATION'
    assert task['assessment']['available_payments']==['cash']
    event('verified',evidence='Staff confirmed')
    event('confirm',evidence='Pay cash at counter')
    event('result',outcome='success',evidence='User says order was completed')
    assert task['state']=='USER_REPORTED_COMPLETE' and task['result']['source']=='user_reported'
    other='qa_'+uuid.uuid4().hex[:10]
    assert b.post('/api/account/register',json={'username':other,'password':password}).status_code==201
    assert b.get(f'/api/live/tasks/{taskid}').status_code==404
    assert b.post(f'/api/live/tasks/{taskid}/events',json={'action':'cancel','version':task['version']}).status_code==404
    assert a.post('/api/account/logout').status_code==200
    assert a.get('/api/account/me').status_code==401
    assert a.post('/api/account/login',json={'username':name,'password':password}).status_code==200
    print('PASS: registration, login/logout, account isolation, real candidate CARE, unknown debit, recovery, user-reported outcome')
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport={'width':1440,'height':1000})
    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(base,wait_until='networkidle')
    frame=page.frame_locator('iframe')
    frame.get_by_text('More China.').wait_for()
    page.screenshot(path='docs/real-welcome-qa.png')
    assert frame.locator('.album-photo').count()==8
    old=frame.locator('.is-front h2').inner_text()
    frame.get_by_role('button',name='Next card').click()
    assert frame.locator('.is-front h2').inner_text()!=old
    deck=frame.locator('.album-stack');box=deck.bounding_box()
    page.mouse.move(box['x']+box['width']*.75,box['y']+box['height']*.5)
    page.mouse.down();page.mouse.move(box['x']+box['width']*.25,box['y']+box['height']*.5,steps=8);page.mouse.up()
    assert frame.locator('.welcome-stage').count()==1
    page.get_by_role('button',name='Tablet preview').click()
    expect(page.locator('.device-frame')).to_have_css('width','1024px',timeout=4000)
    page.get_by_role('button',name='Phone preview').click()
    frame.get_by_role('button',name='Settings').click()
    for language in ['en','zh','es','hi','ar','pt','fr','ru','ja','ko']:
        frame.get_by_label('Interface language').select_option(language)
        assert frame.locator('html').get_attribute('lang')==language
    frame.get_by_label('Interface language').select_option('en')
    frame.get_by_role('dialog').get_by_role('button',name='×').click()
    frame.get_by_role('button',name='Sign in',exact=True).click()
    frame.get_by_label('Username').fill(name)
    frame.get_by_label('Password').fill(password)
    frame.get_by_role('dialog').get_by_role('button',name='Sign in',exact=True).click()
    frame.get_by_role('button',name=name).wait_for()
    frame.get_by_role('button',name='Open action workspace').first.click()
    frame.get_by_role('button',name='Review / edit',exact=True).click()
    frame.get_by_role('button',name='Advanced workspace',exact=True).click()
    frame.locator('#real-query').fill('Lunch, vegetarian, peanut allergy')
    frame.get_by_label('Total budget · CNY').fill('60')
    frame.get_by_label('Available time · min').fill('45')
    frame.get_by_label('Guests',exact=True).fill('1')
    frame.get_by_label('Cash on hand · CNY').fill('60')
    frame.get_by_label('City',exact=True).fill('Shanghai')
    frame.get_by_label('Alipay',exact=True).check()
    frame.get_by_label('Cash',exact=True).check()
    frame.get_by_label('Use AI to understand').uncheck()
    frame.get_by_role('button',name='Plan my next step').click()
    frame.get_by_text('Add an actual option').wait_for()
    candidate=frame.locator('#candidate')
    candidate.get_by_label('Merchant / option').fill('Real information entered by the user')
    candidate.get_by_label('Price per guest · CNY').fill('24')
    candidate.get_by_label('Time · min').fill('20')
    candidate.get_by_label('alipay',exact=True).check()
    candidate.get_by_label('cash',exact=True).check()
    candidate.get_by_role('button',name='Check against my constraints').click()
    frame.get_by_role('heading',name='Record the provider’s reply').wait_for()
    frame.get_by_placeholder('What did the staff confirm?').fill('Staff confirmed the ingredients and payment methods')
    frame.get_by_role('button',name='Save my verification').click()
    frame.get_by_placeholder('e.g. I will order at the counter').fill('Pay at the counter')
    frame.get_by_role('button',name='Confirm my next step').click()
    frame.get_by_placeholder('Record your result or the problem').fill('Alipay reported failure')
    frame.get_by_role('button',name='Report payment failure').click()
    frame.get_by_role('heading',name='Check before trying again').wait_for()
    frame.get_by_placeholder('Record how you checked').fill('Checked the statement: no debit')
    frame.get_by_role('button',name='Confirmed no debit').click()
    frame.get_by_role('heading',name='Record the provider’s reply').wait_for()
    page.screenshot(path='docs/real-preview-qa.png')
    assert not errors,errors
    print('PASS: phone/tablet preview, card navigation, sign-in and real task creation, no browser errors')
    browser.close()
