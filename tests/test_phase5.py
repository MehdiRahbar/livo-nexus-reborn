import tempfile,unittest
from pathlib import Path
from dataclasses import replace
from nexus.contracts import FixtureRegistry,Tool
from nexus.evolution import History,Strategy,Stats,key
from nexus.phase5 import engine,REVISION
from nexus.independent_tools import TOOLS
from nexus.graph_scope import GoalRegistry
from nexus.checkpoint import FixtureFileStore
from nexus.planner import plan,NoPlan
from nexus.evidence import Artifact

RAW=b'item,amount_cents\nTea,100\nCoffee,250\n'
CAT=GoalRegistry(FixtureRegistry(TOOLS),'sales_html',live=False).tools()

class Phase5(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name);self.h=History(self.p/'h.sqlite','test',REVISION);self.reg=FixtureRegistry(CAT)
    def run_case(self,store='state',reg=None,fail=(),adaptive=True,calls=None,learn=True):
        return engine(reg or self.reg,FixtureFileStore(self.p/store),self.h,adaptive=adaptive,learn=learn,fail=fail,calls=calls).run('sales_html',{'csv':RAW})
    def test_actual_observations_and_resume_no_duplicate(self):
        calls=[];self.run_case(fail=('csv_jinja_direct',),calls=calls);self.assertEqual(len(calls),4);before=self.h.snapshot();self.assertEqual(sum(s.ok+s.failed for s in before.values()),4);self.assertEqual(sum(s.failed for s in before.values()),1);calls.clear();self.run_case(calls=calls);self.assertEqual(calls,[]);self.assertEqual(self.h.snapshot(),before)
    def test_reopen_profile_and_revision_isolation(self):
        self.run_case();self.assertEqual(History(self.p/'h.sqlite','test',REVISION).snapshot(),self.h.snapshot());self.assertEqual(History(self.p/'h.sqlite','other',REVISION).snapshot(),{});self.assertEqual(History(self.p/'h.sqlite','test','v2').snapshot(),{})
    def test_penalty_changes_order_not_contract(self):
        for t in CAT:
            for i in range(8):self.h.record(t,t.id!='csv_jinja_direct',100)
        s=Strategy(self.h);p=plan(self.reg,{'csv'},'sales_html',set(),cost_of=s.cost);self.assertEqual([t.id for t in p],['csv_clean','csv_sqlite_summary','csv_render']);self.assertEqual([t.id for t in plan(self.reg,{'csv'},'sales_html',set())],['csv_clean','csv_jinja_direct']);self.assertEqual(self.reg.tools(),CAT)
    def test_learn_disabled(self):
        self.run_case(learn=False);self.assertEqual(self.h.snapshot(),{})
    def test_weight_change_preserves_receipts(self):
        calls=[];a=self.run_case(calls=calls);calls.clear();reg=FixtureRegistry(tuple(replace(t,cost=9) for t in CAT));b=self.run_case(reg=reg,calls=calls);self.assertEqual(calls,[]);self.assertEqual(a.artifact.digest,b.artifact.digest)
    def test_remove_provider_reuse_clean(self):
        a=self.run_case();calls=[];reg=FixtureRegistry(tuple(t for t in CAT if t.id!='csv_jinja_direct'));b=self.run_case(reg=reg,calls=calls);self.assertEqual(calls,['csv_sqlite_summary','csv_render']);self.assertEqual(a.artifact.digest,b.artifact.digest)
    def test_remove_all_paths_fail_closed(self):
        self.run_case();reg=FixtureRegistry(tuple(t for t in CAT if t.gives!='sales_html'))
        with self.assertRaises(NoPlan):self.run_case(reg=reg)
    def test_tampered_receipt_rechecked(self):
        self.run_case();s=FixtureFileStore(self.p/'state');state=s.load();a=state.artifacts['sales_html'];state.artifacts['sales_html']=Artifact.make(a.kind,b'<!doctype html>fake',a.inputs,a.producer);s.save(state);calls=[];self.run_case(calls=calls);self.assertEqual(calls,['csv_jinja_direct'])
    def test_no_samples_no_penalty(self):
        t=CAT[0];self.h.record(t,False,10);self.assertEqual(Strategy(self.h).cost(t),t.cost)
    def test_unknown_weight_rejected(self):
        with self.assertRaises(ValueError):plan(self.reg,{'csv'},'sales_html',set(),cost_of=lambda t:0)
    def test_history_revision_mismatch(self):
        with self.assertRaises(ValueError):Strategy(self.h).scope('wrong',CAT)
    def test_invalid_observation(self):
        with self.assertRaises(ValueError):self.h.record(CAT[0],True,-1)
    def test_adaptive_actual_worker_route(self):
        for t in CAT:
            for i in range(8):self.h.record(t,t.id!='csv_jinja_direct',100)
        calls=[];o=self.run_case(calls=calls);self.assertEqual(calls,['csv_clean','csv_sqlite_summary','csv_render']);self.assertIn(b'>350<',o.artifact.data)
