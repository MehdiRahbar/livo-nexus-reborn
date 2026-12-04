"""Offline DOM test with recorded responses from actual guided fixture runs.
Not a browser-network integration test.
"""
import json,sys,tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from nexus.studio import Studio

def main(out):
 out.mkdir(parents=True,exist_ok=True);errors=[];checks={}
 root=Path(__file__).resolve().parents[1];assets=root/'nexus/studio_assets'
 with tempfile.TemporaryDirectory() as d:
  s=Studio(d,'fixture');req={'kind':'csv','input':'item,amount_cents\nTea,100\nCoffee,250\nTea,-25\n','fail':['csv_jinja_direct'],'controlled':True,'policy':'guided'}
  a=s.guided.start(req)
  def approve(r):return s.guided.decide({'run_id':r['view']['run_id'],'ticket':r['proposal']['ticket'],'approve':True})
  b=approve(a);c=approve(b);custom=s.guided.start(req|{'fail':[],'controlled':False,'policy':{'mode':'auto','adaptive':True,'max_calls':3,'max_units':24,'excluded':['csv_jinja_direct']}});s.close()
  assert a['status']==b['status']=='awaiting_approval' and c['view']['success'] and custom['view']['success']
  record=[a,b,c,custom];(out/'recorded_results.json').write_text(json.dumps(record,indent=2));html=(assets/'index.html').read_text().replace('<link rel="stylesheet" href="/studio.css">','').replace('<script src="/studio.js" defer></script>','')
  with sync_playwright() as p:
   browser=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox']);page=browser.new_page(viewport={'width':1440,'height':1000});page.on('pageerror',lambda e:errors.append(str(e)));page.set_content(html);page.add_style_tag(content=(assets/'studio.css').read_text());page.evaluate('''(records)=>{let i=0;window.requests=[];window.fetch=async(path,init)=>{let response;if(path==='/api/config')response={token:'COMPONENT_TEST',mode:'FIXTURE_TEST_ONLY',pdf:true};else if(path==='/api/history')response={runs:[records[2].view]};else{window.requests.push({path,body:JSON.parse(init.body)});response=records[i++];}return {ok:true,json:async()=>response};};}''',record);page.add_script_tag(content=(assets/'studio.js').read_text());page.get_by_text('Local engine ready').wait_for();assert page.locator('#pro-nav').is_hidden();page.locator('[data-page=execute]').click();page.screenshot(path=str(out/'simple.png'),full_page=True)
   page.locator('[name=preset][value=guided]').check();page.locator('#workspace-switch').click();page.locator('[data-page=lab]').click();page.locator('#controlled').check();page.locator('#fault').select_option('csv_jinja_direct');page.locator('#run-lab').click();page.locator('#review-panel').wait_for();assert 'INITIAL' in page.locator('#review-reason').inner_text();page.screenshot(path=str(out/'approval_initial.png'),full_page=True);page.locator('#approve').click();page.wait_for_function("document.getElementById('review-reason').textContent.includes('RECOVERY')");page.screenshot(path=str(out/'approval_recovery.png'),full_page=True);page.locator('#approve').click();page.wait_for_function("location.hash === '#evidence'");assert page.locator('#save').is_enabled();assert 'approved' in page.locator('#decisions').inner_text();page.screenshot(path=str(out/'verified.png'),full_page=True)
   page.locator('[data-page=policy]').click();page.locator('#max-calls').fill('3');page.screenshot(path=str(out/'professional_policy.png'),full_page=True);page.locator('[data-page=providers]').click();page.locator('#provider-options input[value=csv_jinja_direct]').uncheck();page.screenshot(path=str(out/'providers.png'),full_page=True);page.locator('[data-page=policy]').click();page.locator('#use-custom').click();assert page.locator('[name=preset][value=custom]').is_checked();page.locator('#run').click();page.wait_for_function("location.hash === '#evidence'");assert page.locator('#save').is_enabled();page.locator('[data-page=graph]').click();page.screenshot(path=str(out/'graph.png'),full_page=True)
   requests=page.evaluate('window.requests');assert requests[0]['body']['policy']=='guided';assert requests[1]['body']['ticket']==a['proposal']['ticket'];assert requests[2]['body']['ticket']==b['proposal']['ticket'];assert requests[3]['body']['policy']=={'mode':'auto','adaptive':True,'max_calls':3,'max_units':24,'excluded':['csv_jinja_direct']};page.set_viewport_size({'width':390,'height':844});
   for name in ['overview','execute','review','evidence','policy','providers','lab','graph','intelligence']:
    page.locator(f'[data-page={name}]').click();page.locator(f'[data-view={name}]').wait_for();checks[name]=page.evaluate('document.documentElement.scrollWidth <= innerWidth');assert checks[name],name
   page.locator('[data-page=execute]').click();page.screenshot(path=str(out/'mobile.png'),full_page=True);assert not errors,errors;browser.close()
 print(json.dumps({'transport':'OFFLINE_DOM_RECORDED_REAL_FIXTURE_RESPONSES','mobile_no_overflow':checks,'page_errors':errors,'initial_and_recovery_approval':True,'custom_policy_request':True,'verified_export_enabled':True}))
if __name__=='__main__':main(Path(sys.argv[1]))
