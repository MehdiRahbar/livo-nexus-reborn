"""Offline DOM component test; does not exercise browser network or live API.
Uses recorded real fixture execution result. Fake fetch responses are explicit.
"""
import json,sys
from pathlib import Path
from playwright.sync_api import sync_playwright

def main(out):
    out.mkdir(parents=True,exist_ok=True);root=Path(__file__).resolve().parents[1];assets=root/'nexus/studio_assets';record=json.loads((root/'phase07_demo/recovery.json').read_text());html=(assets/'index.html').read_text().replace('<link rel="stylesheet" href="/studio.css">','').replace('<script src="/studio.js" defer></script>','');errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox']);page=browser.new_page(viewport={'width':1440,'height':1000});page.on('pageerror',lambda e:errors.append(str(e)));page.set_content(html);page.add_style_tag(content=(assets/'studio.css').read_text());page.evaluate('(record)=>{window.fetch=async (path)=>({ok:true,json:async()=>path==="/api/config"?{token:"COMPONENT_TEST",mode:"FIXTURE_TEST_ONLY",pdf:true}:path==="/api/history"?{runs:[record.view]}:record});}',record);page.add_script_tag(content=(assets/'studio.js').read_text());page.get_by_text('Local engine ready').wait_for();page.screenshot(path=str(out/'overview.png'),full_page=True)
        page.locator('[data-page=execute]').click();page.locator('#run').wait_for();page.screenshot(path=str(out/'workflows.png'),full_page=True)
        page.locator('[data-page=lab]').click();page.locator('#controlled').check();page.locator('#fault').select_option('csv_jinja_direct');page.screenshot(path=str(out/'lab.png'),full_page=True);page.locator('#run-lab').click();page.locator('#node-detail code').wait_for();page.locator('#graph-nodes button').last.click();assert record['view']['artifacts'][-1]['sha256'] in page.locator('#node-detail').text_content() or len(page.locator('#node-detail code').text_content())==64;assert 'csv_sqlite_summary' in page.locator('#trace').text_content();page.screenshot(path=str(out/'graph.png'),full_page=True)
        page.locator('[data-page=evidence]').click();page.locator('#save').wait_for();assert page.locator('#save').is_enabled();page.screenshot(path=str(out/'evidence.png'),full_page=True)
        page.locator('[data-page=intelligence]').click();assert page.locator('#weights tr').count()==4;page.screenshot(path=str(out/'intelligence.png'),full_page=True)
        page.set_viewport_size({'width':390,'height':844});for_pages=['overview','execute','lab','graph','evidence','intelligence'];checks={}
        for name in for_pages:
            page.locator(f'[data-page={name}]').click();page.locator(f'[data-view={name}]').wait_for();checks[name]=page.evaluate('document.documentElement.scrollWidth <= innerWidth');assert checks[name],name
        page.locator('[data-page=graph]').click();page.screenshot(path=str(out/'mobile.png'),full_page=True);assert not errors,errors;browser.close();print(json.dumps({'kind':'OFFLINE_COMPONENT_TEST_WITH_RECORDED_FIXTURE','navigation':for_pages,'mobile_no_overflow':checks,'errors':errors}))
if __name__=='__main__':main(Path(sys.argv[1]))
