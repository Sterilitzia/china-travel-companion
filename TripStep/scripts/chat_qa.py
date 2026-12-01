"""Browser acceptance test; run against an isolated QA database."""
import os,sys,uuid
sys.path.insert(0,os.getenv('TRIPSTEP_PLAYWRIGHT_PATH',''))
from playwright.sync_api import sync_playwright,expect

base=os.getenv('TRIPSTEP_QA_URL','http://127.0.0.1:8768')
name='chat_'+uuid.uuid4().hex[:10];password='safe-qa-pass-2026'
with sync_playwright() as p:
    browser=p.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport={'width':1440,'height':1000})
    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(base,wait_until='networkidle')
    frame=page.frame_locator('iframe')
    expect(frame.get_by_text('More China.')).to_be_visible()
    assert frame.get_by_label('Upload menu image').locator('svg path').count()==1
    assert frame.get_by_label('Voice input').locator('svg rect').count()==1
    frame.get_by_role('button',name='Switch language').click()
    frame.get_by_role('button',name='登录',exact=True).click()
    frame.get_by_role('button',name='还没有账户？注册').click()
    frame.get_by_label('用户名').fill(name);frame.get_by_label('密码').fill(password)
    frame.get_by_role('button',name='注册账户').click()
    expect(frame.get_by_role('button',name=name)).to_be_visible(timeout=10000)
    home=frame.locator('.composer-surface textarea')
    home.fill('我在上海想吃素食午餐，对花生过敏，预算100元，45分钟，2人，可以用支付宝和现金，现金余额100元。')
    home.press('Enter')
    expect(frame.get_by_text('任务已保存。',exact=False)).to_be_visible(timeout=15000)
    assert frame.locator('.chat-summary').last.inner_text().find('100')>=0
    send=frame.locator('.chat-composer textarea')
    def say(text,expected):
        send.fill(text);send.press('Enter');expect(frame.get_by_text(expected,exact=False).last).to_be_visible(timeout=12000)
    say('预算改成80元','我会保留其他条件')
    expect(frame.get_by_text('总预算：80 元').last).to_be_visible(timeout=12000)
    say('测试餐厅素面，25元，20分钟，支付宝和现金','通过了筛选')
    say('商家说可能没有花生，价格25元，20分钟，支付宝和现金','如果对方不确定')
    say('商家确认没有花生及交叉接触，25元，20分钟，支付宝和现金都可以','回复“确认”')
    say('确认','自行操作')
    say('支付宝支付失败','扣款状态不明')
    say('已确认未扣款','检查剩余支付方式')
    assert frame.locator('.chat-card').count()>=2
    frame.get_by_role('button',name='新对话').click()
    say('我在上海人民广场，想去东方明珠怎么走？','请选择正确的地点')
    places=frame.locator('.chat-choices button')
    expect(places.first).to_be_visible(timeout=15000);places.first.click()
    expect(frame.locator('.chat-choices')).to_have_count(2,timeout=15000)
    expect(frame.locator('.chat-choices').last.locator('button').first).to_be_visible(timeout=15000)
    frame.locator('.chat-choices').last.locator('button').first.click()
    frame.get_by_role('button',name='公交／地铁').last.click()
    expect(frame.get_by_text('高德地图返回了以下路线估计',exact=False)).to_be_visible(timeout=20000)
    page.screenshot(path='docs/chat-qa.png')
    assert not errors,errors
    guest=browser.new_page(viewport={'width':390,'height':844})
    guest.goto(base+'/welcome.html',wait_until='networkidle')
    guest.locator('.composer-surface textarea').fill('I want lunch')
    guest.locator('.composer-surface textarea').press('Enter')
    expect(guest.get_by_text('What is your total budget in CNY?',exact=False)).to_be_visible(timeout=12000)
    guest_send=guest.locator('.chat-composer textarea')
    for text,question in [('80','How many minutes'),('45','How many people'),('1','food allergies'),('no','dietary restrictions'),('none','Which city'),('Shanghai','Which payment methods'),('Alipay','Sign in to save')]:
        guest_send.fill(text);guest_send.press('Enter');expect(guest.get_by_text(question,exact=False).last).to_be_visible(timeout=12000)
    guest.get_by_role('button',name='Sign in / register').click()
    guest.get_by_role('button',name='New here? Create an account').click()
    guest.get_by_label('Username').fill('guest_'+uuid.uuid4().hex[:10]);guest.get_by_label('Password').fill(password)
    guest.get_by_role('button',name='Create account',exact=True).click()
    expect(guest.get_by_text('Task saved.',exact=False).last).to_be_visible(timeout=15000)
    guest.close()
    print('PASS: folder/mic icons, one-message extraction, saved task, conversational candidate, staff verification, payment recovery, live map route')
    browser.close()
