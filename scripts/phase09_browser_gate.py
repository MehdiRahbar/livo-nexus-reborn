"""Chromium component + real HTTP via Playwright request bridge, not native network E2E."""
import json,tempfile,threading,urllib.request,urllib.error,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from nexus.studio import Studio,Server

def main(out):
 out.mkdir(parents=True,exist_ok=True);errors=[];checks={};requests=[]
 with tempfile.TemporaryDirectory() as d:
  s=Studio(d,'fixture')
  with Server(s) as server:
   thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
   try:
    with sync_playwright() as p:
     browser=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox']);page=browser.new_page(viewport={'width':1440,'height':1000});page.on('pageerror',lambda e:errors.append(str(e)))
     def bridge(route):
      q=route.request;headers={k:v for k,v in q.headers.items() if k in ('content-type','x-nexus-token','origin')};req=urllib.request.Request(q.url,data=q.post_data_buffer,headers=headers,method=q.method);requests.append((q.method,q.url))
      try:
       with urllib.request.urlopen(req,timeout=90) as r:route.fulfill(status=r.status,headers=dict(r.headers),body=r.read())
      except urllib.error.HTTPError as e:route.fulfill(status=e.code,headers=dict(e.headers),body=e.read())
     page.route(server.origin+'/**',bridge);page.goto(server.origin,wait_until='domcontentloaded');page.get_by_text('Local engine ready').wait_for();page.locator('[data-page=demo]').click();page.locator('#run-demo').click();page.get_by_text('All proof checks passed').wait_for(timeout=90000);page.screenshot(path=str(out/'live_proof.png'),full_page=True);page.get_by_role('button',name='Inspect evidence').nth(1).click();assert page.locator('#save').is_enabled();page.locator('[data-page=execute]').click();page.locator('[name=preset][value=guided]').check();page.locator('#run').click();page.locator('#review-panel').wait_for(timeout=30000);page.reload(wait_until='domcontentloaded');page.locator('#review-panel').wait_for(timeout=30000);assert 'INITIAL' in page.locator('#review-reason').inner_text();page.screenshot(path=str(out/'restored_approval.png'),full_page=True);page.locator('#approve').click();page.wait_for_function("location.hash==='#evidence'",timeout=30000);assert page.locator('#save').is_enabled();page.set_viewport_size({'width':390,'height':844});page.locator('#workspace-switch').click() if page.locator('#pro-nav').is_hidden() else None
     for name in ['overview','demo','execute','review','evidence','policy','providers','lab','graph','intelligence']:
      page.locator(f'[data-page={name}]').click();page.locator(f'[data-view={name}]').wait_for();checks[name]=page.evaluate('document.documentElement.scrollWidth<=innerWidth');assert checks[name],name
     page.locator('[data-page=demo]').click();page.screenshot(path=str(out/'mobile.png'),full_page=True);assert not errors,errors;browser.close()
   finally:server.shutdown();thread.join();s.close()
 print(json.dumps({'transport':'PLAYWRIGHT_INTERCEPT_TO_REAL_HTTP','mobile_no_overflow':checks,'page_errors':errors,'live_demo':True,'approval_after_reload':True,'request_count':len(requests)}))
if __name__=='__main__':main(Path(sys.argv[1]))
