"""Real browser end-to-end gate; no network policy overrides."""
import os,threading,tempfile,json,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from nexus.studio import Studio,Server

def run(out):
    with tempfile.TemporaryDirectory() as tmp:
        studio=Studio(tmp,'fixture');server=Server(studio);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        try:
            with sync_playwright() as p:
                opts={'headless':True,'args':['--no-sandbox']}
                if os.getenv('NEXUS_CHROMIUM'):opts['executable_path']=os.environ['NEXUS_CHROMIUM']
                browser=p.chromium.launch(**opts);page=browser.new_page(viewport={'width':1440,'height':1000},accept_downloads=True);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                page.goto(server.origin);page.get_by_text('Local engine ready').wait_for();page.screenshot(path=str(out/'overview.png'));page.locator('[data-page=execute]').click();page.locator('#run').click();page.get_by_text('Verified by independent checker').wait_for(timeout=30000);assert page.locator('#calls').text_content()=='2';normal=page.locator('#report').text_content()
                page.locator('[data-page=lab]').click();page.locator('#controlled').check();page.locator('#fault').select_option(['csv_jinja_direct']);page.locator('#run-lab').click();page.get_by_text('Verified by independent checker').wait_for(timeout=30000);assert page.locator('#blocked').text_content()=='1';assert page.locator('#report').text_content()==normal;assert 'csv_sqlite_summary' in page.locator('#trace').text_content();page.locator('#graph-nodes button').last.click();assert 'SHA-256' in page.locator('#node-detail').text_content();page.screenshot(path=str(out/'graph.png'))
                page.locator('[data-page=evidence]').click();page.screenshot(path=str(out/'evidence.png'));with_download=page.expect_download()
                with with_download as d:page.locator('#save').click()
                assert d.value.path().read_text()==normal
                if page.locator('#save-pdf').is_enabled():
                    with page.expect_download() as d:page.locator('#save-pdf').click()
                    assert d.value.path().read_bytes().startswith(b'%PDF-')
                page.locator('[data-page=lab]').click();page.locator('#fault').select_option(['csv_jinja_direct','csv_sqlite_summary']);page.locator('#run-lab').click();page.wait_for_function("document.querySelector('#outcome').textContent === 'No valid route'",timeout=30000);assert page.locator('#save').is_disabled()
                page.locator('[data-page=execute]').click();page.locator('#kind').select_option('text');page.locator('#source').fill('سلام دنیا سلام');page.locator('#run').click();page.get_by_text('Verified by independent checker').wait_for(timeout=30000);assert 'Text report' in page.locator('#report').text_content();page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth <= innerWidth');page.screenshot(path=str(out/'mobile.png'),full_page=True)
                assert not errors,errors;browser.close();print(json.dumps({'mode':'FIXTURE_TEST_ONLY','browser':'Chromium','normal':'PASS','repair':'PASS','download':'PASS','no_path':'PASS','unicode':'PASS','mobile_no_horizontal_scroll':'PASS','page_errors':errors}))
        finally:server.shutdown();server.server_close();t.join();studio.close()
if __name__=='__main__':
    out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True);run(out)
