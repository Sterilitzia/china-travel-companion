"""Optional local Edge QA using Playwright. No browser is installed by this script."""
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
if os.getenv('TRIPSTEP_PLAYWRIGHT_PATH'):sys.path.insert(0,os.environ['TRIPSTEP_PLAYWRIGHT_PATH'])
from playwright.sync_api import sync_playwright

def main():
    errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':1512,'height':1100},device_scale_factor=1)
        page.on('pageerror',lambda err:errors.append(str(err)))
        page.goto(os.getenv('TRIPSTEP_QA_URL','http://127.0.0.1:8765')+'/lab.html',wait_until='networkidle')
        page.screenshot(path=str(ROOT/'docs/desktop-start.png'),full_page=True)
        print('title:',page.title(),'root:',page.locator('h1').inner_text())
        print('body width:',page.evaluate('document.documentElement.scrollWidth'))
        page.get_by_role('button',name='Find my next step',exact=True).click()
        page.get_by_role('button',name='Use simulated staff reply for demo').wait_for()
        page.screenshot(path=str(ROOT/'docs/desktop-mission.png'),full_page=True)
        page.get_by_role('button',name='Use simulated staff reply for demo').click()
        page.get_by_role('button',name='Confirm this plan',exact=True).click()
        page.get_by_role('button',name='Run simulated action',exact=True).click()
        page.get_by_role('button',name='Payment declined · no debit',exact=True).click()
        page.get_by_role('button',name='Use simulated staff reply for demo').wait_for()
        assert 'cash' in page.locator('.budget-line').inner_text()
        page.get_by_role('button',name='Use simulated staff reply for demo').click()
        page.get_by_role('button',name='Confirm this plan',exact=True).click()
        page.get_by_role('button',name='Run simulated action',exact=True).click()
        page.get_by_role('button',name='Verify matching demo receipt',exact=True).click()
        page.locator('.completed-box').wait_for()
        page.screenshot(path=str(ROOT/'docs/desktop-completed.png'),full_page=True)
        for width in [390,768]:
            page.set_viewport_size({'width':width,'height':844})
            page.screenshot(path=str(ROOT/f'docs/mobile-{width}.png'),full_page=True)
            assert page.evaluate('document.documentElement.scrollWidth')<=width, f'Horizontal overflow at {width}'
        page.set_viewport_size({'width':1512,'height':1100})
        for language in ['en','zh','es','hi','ar','pt','fr','ru','ja','ko']:
            page.get_by_label('Interface language').select_option(language)
            assert page.locator('html').get_attribute('lang')==language
            assert page.locator('html').get_attribute('dir')==('rtl' if language=='ar' else 'ltr')
            assert page.locator('h1').is_visible()
        page.get_by_label('Interface language').select_option('es')
        assert page.get_by_text('Planificar mi próximo paso').count()==1
        assert page.get_by_role('checkbox').count()>0
        assert not errors,errors
        print('PASS: text -> CARE -> staff verification -> confirm -> execute -> payment failure -> replan -> receipt verification; responsive 390/768/1512; 10 language switches and Arabic RTL')
        browser.close()
    (ROOT/'docs/browser-result.json').write_text(json.dumps({'passed':True,'page_errors':errors,'viewports':[390,768,1512]},indent=2),encoding='utf-8')

if __name__=='__main__':main()
