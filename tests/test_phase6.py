import tempfile,unittest,threading,json,urllib.request,urllib.error,sqlite3
from contextlib import closing
from pathlib import Path
from nexus.recent_history import RecentHistory,RecentStrategy,Policy
from nexus.evolution import key
from nexus.phase6 import engine,REVISION
from nexus.contracts import FixtureRegistry
from nexus.independent_tools import TOOLS
from nexus.graph_scope import GoalRegistry
from nexus.checkpoint import FixtureFileStore
from nexus.planner import plan
from nexus.studio import Studio,Server
CAT=GoalRegistry(FixtureRegistry(TOOLS),'sales_html',live=False).tools();DIRECT=next(t for t in CAT if t.id=='csv_jinja_direct');RAW=b'item,amount_cents\nTea,100\nCoffee,250\n'
class Recent(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name);self.now=10000000
        self.h=RecentHistory(self.p/'history.sqlite','test',REVISION,Policy(window=4,ttl_seconds=10),lambda:self.now)
    def test_expiration(self):
        for _ in range(4):self.h.record(DIRECT,False,100)
        self.assertGreater(RecentStrategy(self.h).cost(DIRECT),DIRECT.cost);self.now+=10001;self.assertEqual(RecentStrategy(self.h).cost(DIRECT),DIRECT.cost)
    def test_recent_reversal(self):
        for _ in range(4):self.h.record(DIRECT,False,100)
        a=RecentStrategy(self.h).cost(DIRECT)
        for _ in range(4):self.h.record(DIRECT,True,100)
        self.assertEqual(self.h.snapshot()[key(DIRECT)].failed,0);self.assertLess(RecentStrategy(self.h).cost(DIRECT),a)
    def test_window_bound(self):
        for _ in range(105):self.h.record(DIRECT,True,100)
        self.assertEqual(self.h.snapshot()[key(DIRECT)].ok,4)
        with closing(sqlite3.connect(self.h.path)) as c:self.assertEqual(c.execute('SELECT count(*) FROM recent').fetchone()[0],100)
    def test_namespace_and_clock(self):
        self.h.record(DIRECT,True,100);self.now-=1;self.assertEqual(self.h.snapshot(),{})
        self.now+=1;self.assertEqual(RecentHistory(self.h.path,'other',REVISION,clock=lambda:self.now).snapshot(),{});self.assertEqual(RecentHistory(self.h.path,'test','other',clock=lambda:self.now).snapshot(),{})
    def test_latency_optional(self):
        h=RecentHistory(self.h.path,'test',REVISION,Policy(latency_unit_ms=10),lambda:self.now)
        for _ in range(3):h.record(DIRECT,True,100_000_000)
        self.assertEqual(RecentStrategy(h).cost(DIRECT)-RecentStrategy(self.h).cost(DIRECT),10)
    def test_policy_validation(self):
        with self.assertRaises(ValueError):Policy(window=2,min_samples=3)
        with self.assertRaises(ValueError):self.h.record(DIRECT,1,0)
    def test_cross_run_and_resume(self):
        reg=FixtureRegistry(CAT)
        for i in range(3):engine(reg,FixtureFileStore(self.p/f'train{i}'),self.h,adaptive=False,fail=(DIRECT.id,)).run('sales_html',{'csv':RAW})
        calls=[];store=FixtureFileStore(self.p/'new');a=engine(reg,store,self.h,calls=calls).run('sales_html',{'csv':RAW});self.assertNotIn(DIRECT.id,calls);self.assertIn(b'>350<',a.artifact.data)
        before=self.h.snapshot();calls.clear();engine(reg,store,self.h,calls=calls).run('sales_html',{'csv':RAW});self.assertEqual(calls,[]);self.assertEqual(before,self.h.snapshot())
        self.now+=10001;calls.clear();b=engine(reg,FixtureFileStore(self.p/'after'),self.h,calls=calls).run('sales_html',{'csv':RAW});self.assertIn(DIRECT.id,calls);self.assertEqual(a.artifact.digest,b.artifact.digest)
class StudioTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.studio=Studio(self.tmp.name,'fixture');self.server=Server(self.studio);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.addCleanup(self.finish)
        self.req={'kind':'csv','input':RAW.decode(),'fail':[],'adaptive':True,'controlled':False}
    def finish(self):self.server.shutdown();self.server.server_close();self.thread.join();self.studio.close()
    def get(self,path):return urllib.request.urlopen(self.server.origin+path,timeout=15)
    def post(self,req=None,token=None,origin=None):
        r=urllib.request.Request(self.server.origin+'/api/run',data=json.dumps(req if req is not None else self.req).encode(),headers={'Content-Type':'application/json','Origin':origin or self.server.origin,'X-Nexus-Token':self.server.token if token is None else token});return json.load(urllib.request.urlopen(r,timeout=30))
    def test_assets(self):
        for path in ('/','/studio.js','/studio.css'):
            with self.get(path) as r:self.assertEqual(r.status,200);self.assertTrue(r.read());self.assertIn('default-src',r.headers['Content-Security-Policy'])
        with self.get('/api/config') as r:self.assertEqual(json.load(r)['mode'],'FIXTURE_TEST_ONLY')
    def test_normal_repair_and_storage(self):
        a=self.post();b=self.post(self.req|{'fail':[DIRECT.id],'controlled':True});self.assertTrue(a['view']['success']);self.assertTrue(b['view']['success']);self.assertEqual(a['report'],b['report']);self.assertIn(DIRECT.id,b['view']['blocked']);self.assertNotEqual(a['view']['run_id'],b['view']['run_id']);self.assertNotEqual(a['view']['profile'],b['view']['profile']);self.assertTrue((Path(self.tmp.name)/b['view']['run_id']/'report.html').exists())
    def test_no_route_no_report(self):
        a=self.post(self.req|{'controlled':True,'fail':[DIRECT.id,'csv_sqlite_summary']});self.assertFalse(a['view']['success']);self.assertIsNone(a['report']);self.assertFalse((Path(self.tmp.name)/a['view']['run_id']/'report.html').exists())
    def test_reject_origin_token(self):
        for kw in ({'token':'wrong'},{'origin':'https://example.org'}):
            with self.assertRaises(urllib.error.HTTPError) as e:self.post(**kw)
            self.assertEqual(e.exception.code,403)
    def test_reject_invalid_request(self):
        for req in (self.req|{'fail':[DIRECT.id]},self.req|{'input':'bad'},self.req|{'path':'secret'},self.req|{'controlled':True,'fail':['unlisted']}):
            with self.assertRaises(urllib.error.HTTPError) as e:self.post(req)
            self.assertEqual(e.exception.code,400)
    def test_text_workflow(self):
        a=self.post(self.req|{'kind':'text','input':'سلام دنیا سلام'});self.assertTrue(a['view']['success']);self.assertIn('Text report',a['report'])
