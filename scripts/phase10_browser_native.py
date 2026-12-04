"""Real browser -> native Relate server. No route interception, no fixture.
Install playwright and its Chromium first. Run on a desktop with loopback access.
"""
import argparse,subprocess,sys,tempfile,json,time,urllib.request,socket
from pathlib import Path
from playwright.sync_api import sync_playwright

def main(out):
    out=Path(out).resolve();out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='nexus-browser-native-') as d:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        origin=f'http://127.0.0.1:{port}'
        with (out/'server.txt').open('wb') as log:
            proc=subprocess.Popen([sys.executable,'-m','nexus.studio','--mode','relate','--workspace',d,'--seed','--port',str(port)],stdout=log,stderr=subprocess.STDOUT)
            try:
                until=time.monotonic()+30
                while True:
                    if proc.poll() is not None:raise RuntimeError('Native server exited; see server.txt')
                    try:
                        with urllib.request.urlopen(origin+'/api/config',timeout=1) as r:config=json.load(r)
                        break
                    except OSError:
                        if time.monotonic()>until:raise RuntimeError('Native server not reachable')
                        time.sleep(.2)
                assert config['mode']=='RELATE'
                errors=[];checks={}
                with sync_playwright() as p:
                    browser=p.chromium.launch(headless=True)
                    try:
                        page=browser.new_page(viewport={'width':1440,'height':1000},accept_downloads=True);page.on('pageerror',lambda e:errors.append(str(e)))
                        page.goto(origin,wait_until='domcontentloaded');page.get_by_text('Local engine ready').wait_for()
                        page.locator('[data-page=demo]').click();page.locator('#run-demo').click();page.get_by_text('All proof checks passed').wait_for(timeout=90000);page.screenshot(path=str(out/'native-proof.png'),full_page=True)
                        page.get_by_role('button',name='Inspect evidence').nth(1).click();assert page.locator('#save').is_enabled()
                        with page.expect_download() as download:page.locator('#save').click()
                        download.value.save_as(str(out/'verified-report.html'));assert (out/'verified-report.html').read_bytes().startswith(b'<!doctype html>')
                        page.locator('[data-page=execute]').click();page.locator('[name=preset][value=guided]').check();page.locator('#run').click();page.locator('#review-panel').wait_for(timeout=30000);page.reload(wait_until='domcontentloaded');page.locator('#review-panel').wait_for(timeout=30000);page.locator('#approve').click();page.wait_for_function("() => location.hash==='#evidence'",timeout=30000);assert page.locator('#save').is_enabled()
                        page.set_viewport_size({'width':390,'height':844})
                        if page.locator('#pro-nav').is_hidden():page.locator('#workspace-switch').click()
                        for name in ['overview','demo','execute','review','evidence','policy','providers','lab','graph','intelligence']:
                            page.locator(f'[data-page={name}]').click();page.locator(f'[data-view={name}]').wait_for();checks[name]=page.evaluate('document.documentElement.scrollWidth<=innerWidth');assert checks[name],name
                        assert not errors,errors
                    finally:browser.close()
                (out/'summary.json').write_text(json.dumps({'mode':'RELATE','transport':'REAL_BROWSER_HTTP','passed':True,'mobile_no_overflow':checks,'page_errors':errors,'html_download':True},indent=2),encoding='utf-8')
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:proc.kill();proc.wait()
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);args=parser.parse_args();main(args.output)
