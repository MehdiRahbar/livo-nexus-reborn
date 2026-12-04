import tempfile,unittest,json,subprocess,sys
from pathlib import Path
from dataclasses import replace
from nexus.checkpoint import FixtureFileStore,Checkpoint,decode,encode
from nexus.durable_demo import engine
from nexus.contracts import FixtureRegistry,Tool
from nexus.demo import TOOLS
from nexus.evidence import Artifact
from nexus.durable import DurableEngine
from nexus.runtime import ToolFailure
from nexus.planner import NoPlan

class Durable(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'state.json';self.store=FixtureFileStore(self.path);self.reg=FixtureRegistry(TOOLS);self.raw={'raw':b'[4,2,9]'};self.calls=[]
    def run_demo(self,fail=False,revision='demo-v2',raw=None):return engine(self.reg,self.store,fail,revision,self.calls).run('report',self.raw if raw is None else raw)
    def test_resume_no_execution(self):
        self.run_demo(True);self.calls.clear();r=self.run_demo();self.assertEqual(self.calls,[]);self.assertEqual(r.artifact.data,b'REPORT:3:15');self.assertEqual(r.blocked,{'direct'})
    def test_changed_input(self):
        self.run_demo();self.calls.clear();r=self.run_demo(raw={'raw':b'[1,2]'});self.assertEqual(r.artifact.data,b'REPORT:2:3');self.assertEqual(self.calls,['clean','direct'])
    def test_tampered_hash(self):
        self.run_demo(True);s=self.store.load();s.artifacts['summary']=replace(s.artifacts['summary'],data=b'bad');self.store.save(s);self.calls.clear();r=self.run_demo();self.assertEqual(self.calls,['summarize','render']);self.assertEqual(r.artifact.data,b'REPORT:3:15')
    def test_valid_hash_wrong_semantics(self):
        self.run_demo();s=self.store.load();a=s.artifacts['report'];s.artifacts['report']=Artifact.make('report',b'REPORT:3:999',a.inputs,a.producer);self.store.save(s);self.calls.clear();r=self.run_demo();self.assertEqual(self.calls,['direct']);self.assertEqual(r.artifact.data,b'REPORT:3:15')
    def test_forged_root(self):
        self.run_demo();s=self.store.load();s.artifacts['report']=Artifact.make('report',b'REPORT:3:999');self.store.save(s);self.calls.clear();self.run_demo();self.assertEqual(self.calls,['direct'])
    def test_revision_change(self):
        self.run_demo(True);self.calls.clear();r=self.run_demo(revision='v3');self.assertEqual(self.calls,['clean','direct']);self.assertFalse(r.blocked)
    def test_catalog_change(self):
        self.run_demo(True);self.reg=FixtureRegistry(tuple(replace(t,cost=2) if t.id=='clean' else t for t in TOOLS));self.calls.clear();self.run_demo();self.assertEqual(self.calls,['clean','direct'])
    def test_reopen_process(self):
        cmd=[sys.executable,'-m','nexus.durable_demo','--fixture-file',str(self.path)]
        first=json.loads(subprocess.check_output(cmd+['--fail']));second=json.loads(subprocess.check_output(cmd));self.assertEqual(first['calls_this_process'],['clean','direct','summarize','render']);self.assertEqual(second['calls_this_process'],[])
    def test_unknown_exception_stop_and_resume(self):
        e=engine(self.reg,self.store,calls=self.calls);e.impl['direct']=lambda d:(_ for _ in ()).throw(RuntimeError('process interrupted'))
        with self.assertRaises(RuntimeError):e.run('report',self.raw)
        self.assertEqual(set(self.store.load().artifacts),{'raw','clean'});self.calls.clear();self.run_demo();self.assertEqual(self.calls,['direct'])
    def test_corrupt_store_fails_closed(self):
        self.path.write_text('{broken');
        with self.assertRaises(ValueError):self.run_demo()
        self.assertEqual(self.path.read_text(),'{broken')
    def test_invalid_input(self):
        with self.assertRaises(ValueError):self.run_demo(raw={'raw':b'not json'})
        self.assertFalse(self.path.exists())
    def test_no_recovery(self):
        self.reg=FixtureRegistry(TOOLS[:2]);
        with self.assertRaises(NoPlan):self.run_demo(True)
        self.assertEqual(set(self.store.load().artifacts),{'raw','clean'})
    def test_budget_persisted(self):
        e=engine(self.reg,self.store,True)
        with self.assertRaises(ToolFailure):e.run('report',self.raw,max_failures=0)
        with self.assertRaises(ToolFailure):engine(self.reg,self.store).run('report',self.raw,max_failures=0)
    def test_duplicate_snapshot(self):
        self.run_demo();d=encode(self.store.load());d['artifacts'].append(d['artifacts'][0]);
        with self.assertRaises(ValueError):decode(d)
    def test_missing_dependency_receipt(self):
        self.run_demo();s=self.store.load();s.artifacts['report']=replace(s.artifacts['report'],inputs=());self.store.save(s);self.calls.clear();self.run_demo();self.assertEqual(self.calls,['direct'])
    def test_dependency_digest_mismatch(self):
        self.run_demo();s=self.store.load();s.artifacts['report']=replace(s.artifacts['report'],inputs=(('clean','wrong'),));self.store.save(s);self.calls.clear();self.run_demo();self.assertEqual(self.calls,['direct'])
    def test_failed_save_propagates(self):
        class Broken:
            def load(self):return Checkpoint()
            def save(self,s):raise OSError('disk unavailable')
        with self.assertRaises(OSError):engine(self.reg,Broken(),calls=self.calls).run('report',self.raw)
        self.assertEqual(self.calls,[])
    def test_untrusted_unrelated_root_dropped(self):
        self.run_demo();s=self.store.load();s.artifacts['unrelated']=Artifact.make('unrelated',b'bad');self.store.save(s);self.run_demo();self.assertNotIn('unrelated',self.store.load().artifacts)
    def test_empty_inputs(self):
        self.run_demo();
        with self.assertRaises(NoPlan):self.run_demo(raw={})
        self.assertFalse(self.store.load().artifacts)
    def test_abrupt_process_exit_after_commit(self):
        script='''import os,sys
from nexus.durable_demo import engine
from nexus.checkpoint import FixtureFileStore
from nexus.contracts import FixtureRegistry
from nexus.demo import TOOLS
s=FixtureFileStore(sys.argv[1]); original=s.save
count=0
def save(state):
    global count
    original(state);count+=1
    if count==2:os._exit(42)
s.save=save
engine(FixtureRegistry(TOOLS),s).run('report',{'raw':b'[4,2,9]'})
'''
        result=subprocess.run([sys.executable,'-c',script,str(self.path)]);self.assertEqual(result.returncode,42);self.assertEqual(set(self.store.load().artifacts),{'raw','clean'});self.run_demo();self.assertEqual(self.calls,['direct'])
