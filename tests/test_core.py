import unittest
from dataclasses import replace
from nexus.contracts import Tool,FixtureRegistry
from nexus.planner import plan,NoPlan,SearchLimit
from nexus.demo import demo,TOOLS
from nexus.evidence import Artifact,invalidate
from nexus.runtime import Engine,ToolFailure

class Core(unittest.TestCase):
    def test_normal(self):
        r,_=demo(FixtureRegistry(TOOLS));self.assertEqual(r.artifact.data,b'REPORT:3:15');self.assertEqual(r.trace,(('clean','PASS'),('direct','PASS')))
    def test_synthesis(self):
        r,_=demo(FixtureRegistry(TOOLS),True);self.assertEqual(r.artifact.data,b'REPORT:3:15');self.assertEqual(r.trace,(('clean','PASS'),('direct','BLOCKED'),('summarize','PASS'),('render','PASS')))
    def test_no_path(self):
        with self.assertRaises(NoPlan):plan(FixtureRegistry(TOOLS),{'raw'},'report',{'direct','render'})
    def test_search_limit(self):
        with self.assertRaises(SearchLimit):plan(FixtureRegistry(TOOLS),{'raw'},'report',set(),1)
    def test_cheapest(self):
        reg=FixtureRegistry((Tool('expensive',('x',),'z',8),Tool('one',('x',),'y'),Tool('two',('y',),'z')))
        self.assertEqual([t.id for t in plan(reg,{'x'},'z',set())],['one','two'])
    def test_duplicate(self):
        with self.assertRaises(ValueError):plan(FixtureRegistry((TOOLS[0],TOOLS[0])),{'raw'},'report',set())
    def test_invalid_contract(self):
        with self.assertRaises(ValueError):Tool('a',('x',),'x')
    def test_tamper_closure(self):
        _,s=demo(FixtureRegistry(TOOLS),True);s['clean']=replace(s['clean'],data=b'bad');self.assertEqual(invalidate(s,set()),{'clean','summary','report'});self.assertEqual(set(s),{'raw'})
    def test_preserve_unrelated(self):
        _,s=demo(FixtureRegistry(TOOLS),True);s['unrelated']=Artifact.make('unrelated',b'x');invalidate(s,{'summary'});self.assertEqual(set(s),{'raw','clean','unrelated'})
    def test_bad_output_fails_closed(self):
        t=Tool('a',('x',),'y');e=Engine(FixtureRegistry((t,)),{'a':lambda d:b'bad'},{'x':lambda b:True,'y':lambda b:False});s={'x':Artifact.make('x',b'x')}
        with self.assertRaises(NoPlan):e.run('y',s)
        self.assertNotIn('y',s)
    def test_unknown_impl_fails_closed(self):
        t=Tool('a',('x',),'y');e=Engine(FixtureRegistry((t,)),{}, {'x':lambda b:True,'y':lambda b:True})
        with self.assertRaises(NoPlan):e.run('y',{'x':Artifact.make('x',b'x')})
    def test_two_inputs(self):
        t=Tool('a',('x','y'),'z');reg=FixtureRegistry((t,))
        with self.assertRaises(NoPlan):plan(reg,{'x'},'z',set())
        self.assertEqual(plan(reg,{'x','y'},'z',set()),(t,))
    def test_cycle_unreachable(self):
        reg=FixtureRegistry((Tool('a',('x',),'y'),Tool('b',('y',),'x')))
        with self.assertRaises(NoPlan):plan(reg,set(),'x',set())
    def test_budget(self):
        t=Tool('a',('x',),'y');e=Engine(FixtureRegistry((t,)),{}, {'x':lambda b:True,'y':lambda b:True})
        with self.assertRaises(ToolFailure):e.run('y',{'x':Artifact.make('x',b'x')},0)
    def test_invalid_input(self):
        e=Engine(FixtureRegistry(()),{}, {'x':lambda b:False})
        with self.assertRaises(NoPlan):e.run('x',{'x':Artifact.make('x',b'x')})

    def test_semantic_wrong_valid_shape_rejected(self):
        from nexus.demo import independent_check, valid_numbers, valid_report
        t=Tool('bad',('clean',),'report')
        e=Engine(FixtureRegistry((t,)),{'bad':lambda d:b'REPORT:3:999'},{'clean':valid_numbers,'report':valid_report},semantic_check=independent_check)
        with self.assertRaises(NoPlan):e.run('report',{'clean':Artifact.make('clean',b'[4,2,9]')})
