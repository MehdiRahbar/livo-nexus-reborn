import tempfile,unittest,subprocess,sys,json
from pathlib import Path
from unittest.mock import patch
from nexus.file_workflow import engine
from nexus.file_tools import TOOLS,MAX_INPUT
from nexus.file_verify import verify,valid
from nexus.contracts import FixtureRegistry
from nexus.checkpoint import FixtureFileStore
from nexus.isolated import invoke
from nexus.evidence import Artifact
from nexus.runtime import ToolFailure
from nexus.planner import NoPlan
CSV=b'item,amount_cents\nTea,100\nCoffee,250\nTea,125\nRefund,-50\n'
TEXT='Nexus repairs workflows. Nexus checks outputs. گراف و گراف'.encode()
class FileTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name);self.reg=FixtureRegistry(TOOLS)
    def go(self,kind,goal,raw,fail=(),state='state',calls=None):
        return engine(self.reg,FixtureFileStore(self.path/state),fail,calls).run(goal,{kind:raw})
    def test_csv_repair(self):
        a=self.go('csv','sales_html',CSV,state='normal');calls=[];b=self.go('csv','sales_html',CSV,['csv_direct'],state='repair',calls=calls)
        self.assertEqual(a.artifact.data,b.artifact.data);self.assertIn(b'Total cents</th><td>425',b.artifact.data);self.assertEqual(calls,['csv_clean','csv_direct','csv_summary','csv_render'])
    def test_text_repair(self):
        a=self.go('text','text_html',TEXT,state='normal');b=self.go('text','text_html',TEXT,['text_direct'],state='repair');self.assertEqual(a.artifact.data,b.artifact.data);self.assertIn(b'Words</th><td>9',b.artifact.data)
    def test_resume(self):
        a=self.go('csv','sales_html',CSV,['csv_direct']);calls=[];b=self.go('csv','sales_html',CSV,calls=calls);self.assertEqual(a.artifact,b.artifact);self.assertEqual(calls,[])
    def test_changed_input(self):
        a=self.go('csv','sales_html',CSV);calls=[];b=self.go('csv','sales_html',CSV.replace(b'250',b'350'),calls=calls);self.assertNotEqual(a.artifact.digest,b.artifact.digest);self.assertEqual(calls,['csv_clean','csv_direct'])
    def test_no_plan(self):
        with self.assertRaises(NoPlan):self.go('csv','sales_html',CSV,['csv_direct','csv_summary'])
    def test_bad_csv(self):
        for b in (b'other,x\na,2',b'item,amount_cents\na,foo',b'item,amount_cents\na,2,3',b'item,amount_cents\n',b'x'* (MAX_INPUT+1)):
            if b==b'item,amount_cents\n':self.assertTrue(valid('csv',b));continue
            with self.assertRaises(ValueError):self.go('csv','sales_html',b)
    def test_html_wrong_value(self):
        t=next(t for t in TOOLS if t.id=='csv_direct');d={'rows':Artifact.make('rows',b'[["Tea",100]]')};b=invoke(t.id,{'rows':d['rows'].data});self.assertTrue(verify(t,b,d));self.assertFalse(verify(t,b.replace(b'>100<',b'>101<'),d));self.assertFalse(verify(t,b+b'<script>alert(1)</script>',d))
    def test_worker_timeout(self):
        with self.assertRaisesRegex(ToolFailure,'timeout'):invoke('csv_clean',{'csv':CSV},timeout=0.000001)
    def test_worker_failure(self):
        with self.assertRaisesRegex(ToolFailure,'worker failed'):invoke('csv_clean',{'csv':b'bad'})
    def test_unknown_worker(self):
        with self.assertRaises(ToolFailure):invoke('arbitrary_command',{})
    def test_unicode(self):
        for s in ('Straße İ ﬃ ½ ² _hello', '😀 گراف\n گراف', ''):self.go('text','text_html',s.encode(),state='u')
    def test_cli_and_no_clobber(self):
        src=self.path/'input.csv';src.write_bytes(CSV);out=self.path/'out.html';state=self.path/'state.json'
        args=[sys.executable,'-m','nexus.file_workflow','--fixture-file',str(state),'--kind','csv','--input',str(src),'--output',str(out),'--fail','csv_direct']
        a=subprocess.run(args,capture_output=True,check=True);self.assertEqual(json.loads(a.stdout)['mode'],'FIXTURE_TEST_ONLY');self.assertTrue(out.read_bytes().startswith(b'<!doctype html>'));before=out.read_bytes();self.assertNotEqual(subprocess.run(args,capture_output=True).returncode,0);self.assertEqual(out.read_bytes(),before)
    def test_cli_alias(self):
        src=self.path/'input.csv';src.write_bytes(CSV);alias=self.path/'alias.csv'
        try:alias.hardlink_to(src)
        except OSError:self.skipTest('hardlink unavailable')
        a=subprocess.run([sys.executable,'-m','nexus.file_workflow','--fixture-file',str(alias),'--kind','csv','--input',str(src),'--output',str(self.path/'o.html')],capture_output=True);self.assertNotEqual(a.returncode,0);self.assertEqual(src.read_bytes(),CSV)
    def test_tampered_cached_html(self):
        a=self.go('csv','sales_html',CSV);store=FixtureFileStore(self.path/'state');s=store.load();old=s.artifacts['sales_html'];s.artifacts['sales_html']=Artifact.make(old.kind,old.data.replace(b'>425<',b'>999<'),old.inputs,old.producer);store.save(s);calls=[];b=self.go('csv','sales_html',CSV,calls=calls);self.assertEqual(a.artifact.data,b.artifact.data);self.assertEqual(calls,['csv_direct'])
    def test_wrong_worker_output_repair(self):
        real=invoke
        def corrupt(t,d,timeout):
            b=real(t,d,timeout);return b.replace(b'>425<',b'>999<') if t=='csv_direct' else b
        with patch('nexus.file_workflow.invoke',side_effect=corrupt):o=self.go('csv','sales_html',CSV)
        self.assertIn('csv_direct',o.blocked);self.assertIn(b'>425<',o.artifact.data)
