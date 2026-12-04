"""Offline Chromium DOM test driven by actual recorded engine results, not live HTTP."""
import json,tempfile,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from nexus.studio import Studio
from nexus.judge_demo import run

def main(out):
 out.mkdir(parents=True,exist_ok=True);errors=[];checks={}
 with tempfile.TemporaryDirectory() as d:
  s=Studio(d,'fixture');demo=run(s);req={'kind':'csv','input':'item,amount_cents\nTea,100\nCoffee,250\nTea,-25\n','fail':[],'controlled':False,'policy':'guided'};a=s.guided.start(req);inbox=s.guided.inbox();c=s.guided.decide({'run_id':a['view']['run_id'],'ticket':a['proposal']['ticket'],'approve':True});s.close()
  assert demo['passed'] and c['view']['success'];(out/'recorded_demo.json').write_text(json.dumps(demo,indent=2))
  assets=Path(__file__).resolve().parents[1]/'nexus/studio_assets';html=(assets/'index.html').read_text().replace('<link rel="stylesheet" href="/studio.css">','').replace('<script src="/studio.js" defer></script>','');records={'demo':demo,'inbox':inbox,'complete':c}
  with sync_playwright() as p:
   browser=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox']);page=browser.new_page(viewport={'width':1440,'height':1000});page.on('pageerror',lambda e:errors.append(str(e)))
   def setup(restore):
    page.set_content(html);page.add_style_tag(content=(assets/'studio.css').read_text());page.evaluate('''({records,restore})=>{let pending=restore;window.fetch=async(path,init)=>{let response;if(path==='/api/config')response={token:'COMPONENT_TEST',mode:'FIXTURE_TEST_ONLY',pdf:true};else if(path==='/api/history')response={runs:[records.complete.view]};else if(path==='/api/guided/inbox')response=pending?records.inbox:{runs:[],unavailable:[],interrupted_or_active:[]};else if(path==='/api/judge/demo')response=records.demo;else if(path==='/api/guided/decide'){pending=false;response=records.complete;}else throw Error('unexpected request '+path);return {ok:true,json:async()=>response};};}''',{'records':records,'restore':restore});page.add_script_tag(content=(assets/'studio.js').read_text());page.wait_for_function("document.getElementById('mode').textContent==='FIXTURE_TEST_ONLY'",timeout=10000)
   setup(False);page.locator('[data-page=demo]').click();page.locator('#run-demo').click();page.get_by_text('All proof checks passed').wait_for();page.screenshot(path=str(out/'live_proof.png'),full_page=True);page.get_by_role('button',name='Inspect evidence').nth(1).click();assert page.locator('#save').is_enabled();page.set_viewport_size({'width':390,'height':844});page.locator('#workspace-switch').click() if page.locator('#pro-nav').is_hidden() else None
   for name in ['overview','demo','execute','review','evidence','policy','providers','lab','graph','intelligence']:
    page.locator(f'[data-page={name}]').click();page.locator(f'[data-view={name}]').wait_for();checks[name]=page.evaluate('document.documentElement.scrollWidth<=innerWidth');assert checks[name],name
   page.locator('[data-page=demo]').click();page.screenshot(path=str(out/'mobile.png'),full_page=True);page.close();page=browser.new_page(viewport={'width':1440,'height':1000});page.on('pageerror',lambda e:errors.append(str(e)));setup(True);page.locator('#review-panel').wait_for();assert 'INITIAL' in page.locator('#review-reason').inner_text();page.screenshot(path=str(out/'restored_approval.png'),full_page=True);page.locator('#approve').click();page.wait_for_function("location.hash==='#evidence'");assert page.locator('#save').is_enabled();assert not errors,errors;browser.close()
 print(json.dumps({'transport':'OFFLINE_DOM_RECORDED_REAL_FIXTURE_RESPONSES','mobile_no_overflow':checks,'page_errors':errors,'live_demo_render':True,'restored_approval_render':True}))
if __name__=='__main__':main(Path(sys.argv[1]))
