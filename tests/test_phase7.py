import unittest,tempfile,json,urllib.request,urllib.error,threading
from pathlib import Path
from nexus.studio import Studio,Server
from nexus import studio_exports

REQ={'kind':'csv','input':'item,amount_cents\nTea,100\nCoffee,250\n','fail':[],'adaptive':False,'controlled':False}
class Exports(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.studio=Studio(self.root,'fixture');self.addCleanup(self.studio.close)
    def test_history(self):
        a=self.studio.execute(REQ);b=self.studio.execute(REQ|{'controlled':True,'fail':['csv_clean']});(self.root/'ignored').mkdir();rows=studio_exports.history(self.root);self.assertEqual({x['run_id'] for x in rows},{a['view']['run_id'],b['view']['run_id']});self.assertEqual(sum(x['success'] for x in rows),1);self.assertNotIn('input',rows[0])
    def test_report_integrity(self):
        a=self.studio.execute(REQ);rid=a['view']['run_id'];_,title,values,_=studio_exports.report_data(self.root,rid);self.assertEqual(title,'Sales report');self.assertEqual(values['Total cents'],350);p=self.root/rid/'report.html';p.write_text('tampered');self.assertRaises(ValueError,studio_exports.report_data,self.root,rid)
    def test_failed_export(self):
        a=self.studio.execute(REQ|{'controlled':True,'fail':['csv_clean']});self.assertRaises(ValueError,studio_exports.report_data,self.root,a['view']['run_id'])
    def test_path_validation(self):
        for rid in ('../etc','/tmp','a'*32,None):self.assertRaises(ValueError,studio_exports.run_dir,self.root,rid)
    @unittest.skipUnless(studio_exports.available(),'optional ReportLab unavailable')
    def test_pdf(self):
        a=self.studio.execute(REQ);b=studio_exports.pdf(self.root,a['view']['run_id']);self.assertTrue(b.startswith(b'%PDF-'));self.assertEqual(b,studio_exports.pdf(self.root,a['view']['run_id']))
    def test_http_routes_and_auth(self):
        with Server(self.studio) as server:
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            try:
                def post(path,body,token=server.token):
                    r=urllib.request.Request(server.origin+path,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Origin':server.origin,'X-Nexus-Token':token});return urllib.request.urlopen(r,timeout=30)
                with post('/api/run',REQ) as r:rid=json.load(r)['view']['run_id']
                with post('/api/history',{}) as r:self.assertEqual(json.load(r)['runs'][0]['run_id'],rid)
                if studio_exports.available():
                    with post('/api/pdf',{'run_id':rid}) as r:self.assertEqual(r.headers['Content-Type'],'application/pdf');self.assertTrue(r.read().startswith(b'%PDF-'))
                for path,body in [('/api/history',{}),('/api/pdf',{'run_id':rid})]:
                    with self.assertRaises(urllib.error.HTTPError) as e:post(path,body,'wrong')
                    self.assertEqual(e.exception.code,403)
                with self.assertRaises(urllib.error.HTTPError) as e:post('/api/pdf',{'run_id':'../x'})
                self.assertEqual(e.exception.code,400)
            finally:server.shutdown();t.join()
