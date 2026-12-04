import json,subprocess,sys,tempfile,unittest
from pathlib import Path
from nexus.contracts import FixtureRegistry,Tool
from nexus.independent_tools import TOOLS
from nexus.graph_scope import GoalRegistry,QUERY
from nexus.checkpoint import FixtureFileStore
from nexus.phase4 import engine
from nexus.run_view import build,save_new,load,dashboard,explain
from nexus.mcp_stdio import Session
from nexus.planner import NoPlan

RAW=b'item,amount_cents\nTea,100\nCoffee,250\nTea,-25\n'
ROOT=Path(__file__).resolve().parent.parent
class Phase4(unittest.TestCase):
    def test_scope_excludes_unrelated(self):
        r=GoalRegistry(FixtureRegistry(TOOLS),'sales_html',live=False)
        self.assertEqual({t.id for t in r.tools()},{'csv_clean','csv_jinja_direct','csv_sqlite_summary','csv_render'})
    def test_scope_cycle_bounded(self):
        r=GoalRegistry(FixtureRegistry((Tool('a',('x',),'y'),Tool('b',('y',),'x'))),'x',live=False)
        self.assertEqual(len(r.tools()),2)
    def test_scope_duplicate_rejected(self):
        t=Tool('a',('x',),'y');r=GoalRegistry(FixtureRegistry((t,t)),'y',live=False)
        with self.assertRaises(ValueError):r.tools()
    def test_live_scope_query_contract_mock_only(self):
        class Fake:
            conn=None
            def __init__(self):self.conn=self;self.calls=[]
            def execute(self,q,p):
                self.calls.append((q,p));self.rows=[{'id':t.id,'cost':t.cost,'gives':t.gives,'need':n} for t in TOOLS if t.gives==p['goal'] for n in t.needs or (None,)];return self
            def fetchall(self):return self.rows
        f=Fake();r=GoalRegistry(f,'sales_html',live=True);self.assertEqual(r.tools(),GoalRegistry(FixtureRegistry(TOOLS),'sales_html',live=False).tools());self.assertTrue(all(q==QUERY for q,p in f.calls));self.assertEqual({p['goal'] for q,p in f.calls},{'sales_html','sales_stats','rows','csv'})
    def run_case(self,base,fail=(),calls=None,raw=RAW):
        catalog=GoalRegistry(FixtureRegistry(TOOLS),'sales_html',live=False).tools();r=FixtureRegistry(catalog);store=FixtureFileStore(base);o=engine(r,store,fail,calls).run('sales_html',{'csv':raw});return o,store,catalog
    def test_independent_paths_and_resume(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);a=[];b=[];c=[];x,_,_=self.run_case(p/'a',calls=a);y,_,_=self.run_case(p/'b',['csv_jinja_direct'],b);z,_,_=self.run_case(p/'b',calls=c)
            self.assertEqual(a,['csv_clean','csv_jinja_direct']);self.assertEqual(b,['csv_clean','csv_jinja_direct','csv_sqlite_summary','csv_render']);self.assertEqual(c,[]);self.assertEqual(x.artifact.data,y.artifact.data);self.assertEqual(y.artifact.data,z.artifact.data);self.assertIn(b'>325<',x.artifact.data)
    def test_no_plan_if_both_dependencies_blocked(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(NoPlan):self.run_case(Path(d)/'a',['csv_jinja_direct','csv_sqlite_summary'])
    def test_empty_and_unicode(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for i,raw in enumerate((b'item,amount_cents\n','item,amount_cents\nچای,-10\nچای,12\n'.encode())):
                x,_,_=self.run_case(p/f'a{i}',raw=raw);y,_,_=self.run_case(p/f'b{i}',['csv_jinja_direct'],raw=raw);self.assertEqual(x.artifact.data,y.artifact.data)
    def test_view_lineage_redaction_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);calls=[];_,s,t=self.run_case(p/'state',['csv_jinja_direct'],calls);v=build(s.load(),'FIXTURE_TEST_ONLY',t,calls,'sales_html',True);save_new(p/'view',v)
            self.assertEqual(load(p/'view'),v);self.assertEqual({a['kind'] for a in explain(v,'sales_html')['lineage']},{'csv','rows','sales_stats','sales_html'});self.assertNotIn('Coffee',json.dumps(v));self.assertNotIn('data',v['artifacts'][0]);self.assertIn(b'<svg',dashboard(v));self.assertIn(b'FIXTURE_TEST_ONLY',dashboard(v))
            with self.assertRaises(FileExistsError):save_new(p/'view',v)
    def test_dashboard_escapes_text(self):
        v={'mode':'FIXTURE_TEST_ONLY','goal':'<script>bad</script>','success':False,'calls':[],'blocked':[],'trace':[['<script>bad</script>','BLOCKED']],'artifacts':[],'catalog':[]};h=dashboard(v);self.assertNotIn(b'<script>',h);self.assertIn(b'&lt;script&gt;',h)
    def test_mcp_lifecycle_and_path_rejected(self):
        s=Session('missing');r=lambda m,p={},i=1:s.handle({'jsonrpc':'2.0','method':m,'params':p,'id':i});self.assertEqual(r('tools/list')['error']['code'],-32002)
        self.assertEqual(r('initialize',{'protocolVersion':'2025-11-25','capabilities':{},'clientInfo':{'name':'test','version':'1'}})['result']['protocolVersion'],'2025-11-25');self.assertIsNone(s.handle({'jsonrpc':'2.0','method':'notifications/initialized'}));self.assertEqual(len(r('tools/list')['result']['tools']),2);self.assertEqual(r('tools/call',{'name':'inspect_run','arguments':{'path':'secret'}})['error']['code'],-32602);self.assertTrue(r('tools/call',{'name':'inspect_run'})['result']['isError'])
    def test_mcp_real_subprocess(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);calls=[];_,s,t=self.run_case(p/'state',['csv_jinja_direct'],calls);save_new(p/'view',build(s.load(),'FIXTURE_TEST_ONLY',t,calls,'sales_html',True))
            req=[{'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-11-25','capabilities':{},'clientInfo':{'name':'test','version':'1'}}},{'jsonrpc':'2.0','method':'notifications/initialized'},{'jsonrpc':'2.0','id':2,'method':'tools/list'},{'jsonrpc':'2.0','id':3,'method':'tools/call','params':{'name':'explain_artifact','arguments':{'kind':'sales_html'}}}]
            r=subprocess.run([sys.executable,'-m','nexus.mcp_stdio','--view',str(p/'view')],input='\n'.join(map(json.dumps,req))+'\n',capture_output=True,text=True,cwd=ROOT,timeout=8);self.assertEqual(r.returncode,0,r.stderr);rows=list(map(json.loads,r.stdout.splitlines()));self.assertEqual([a['id'] for a in rows],[1,2,3]);self.assertFalse(rows[-1]['result']['isError']);self.assertEqual(len(json.loads(rows[-1]['result']['content'][0]['text'])['lineage']),4)
    def test_cli_failure_no_report_and_fresh_paths(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);cmd=[sys.executable,'-m','nexus.phase4','--fixture-file',str(p/'state'),'--kind','csv','--input',str(ROOT/'samples/sales.csv'),'--output',str(p/'out'),'--view',str(p/'view'),'--dashboard',str(p/'dash'),'--fail','csv_jinja_direct','--fail','csv_sqlite_summary'];r=subprocess.run(cmd,capture_output=True,text=True,cwd=ROOT,timeout=10);self.assertEqual(r.returncode,2,r.stderr);self.assertFalse((p/'out').exists());self.assertFalse(load(p/'view')['success']);self.assertTrue((p/'dash').exists());r2=subprocess.run(cmd,capture_output=True,text=True,cwd=ROOT,timeout=10);self.assertEqual(r2.returncode,2);self.assertIn('output exists',r2.stderr)
