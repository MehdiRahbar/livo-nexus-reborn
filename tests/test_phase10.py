import os,sys,tempfile,unittest,subprocess
from pathlib import Path
from nexus.studio import Studio
from nexus.workspace_lock import WorkspaceLease,WorkspaceBusy
from nexus.guided import ExecutionPolicy

class WorkspaceTests(unittest.TestCase):
 def test_same_process_exclusion_and_release(self):
  with tempfile.TemporaryDirectory() as d:
   s=Studio(d,'fixture')
   try:self.assertRaises(WorkspaceBusy,Studio,d,'fixture')
   finally:s.close();s.close()
   t=Studio(d,'fixture');t.close()
 def test_other_process_exclusion(self):
  with tempfile.TemporaryDirectory() as d:
   s=Studio(d,'fixture')
   try:
    p=subprocess.run([sys.executable,'-c','from nexus.studio import Studio;import sys;Studio(sys.argv[1],"fixture")',d],capture_output=True,text=True,timeout=15)
    self.assertNotEqual(p.returncode,0);self.assertIn('Workspace is already open',p.stderr)
   finally:s.close()
 def test_os_releases_on_kill(self):
  with tempfile.TemporaryDirectory() as d:
   p=subprocess.Popen([sys.executable,'-u','-c','import sys,time;from nexus.studio import Studio;s=Studio(sys.argv[1],"fixture");print("LOCKED",flush=True);time.sleep(60)',d],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
   try:
    self.assertEqual(p.stdout.readline().strip(),'LOCKED');self.assertRaises(WorkspaceBusy,Studio,d,'fixture')
   finally:p.kill();p.communicate(timeout=10)
   s=Studio(d,'fixture');s.close()
 def test_mode_cannot_be_swapped(self):
  with tempfile.TemporaryDirectory() as d:
   s=Studio(d,'fixture');s.close();self.assertRaisesRegex(ValueError,'mode mismatch',Studio,d,'relate',seed=True)
   s=Studio(d,'fixture');s.close()
 def test_closed_owner_cannot_execute(self):
  with tempfile.TemporaryDirectory() as d:
   s=Studio(d,'fixture');s.close();self.assertRaisesRegex(ValueError,'closed',s.guided.inbox);self.assertRaisesRegex(ValueError,'closed',s.execute,{})
 def test_legacy_mixed_mode_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   (Path(d)/'studio.rl').touch();self.assertRaisesRegex(ValueError,'Native workspace',Studio,d,'fixture')
 def test_live_proof_does_not_contaminate_controlled_guided(self):
  from nexus.judge_demo import run as run_demo,INPUT
  with tempfile.TemporaryDirectory() as d:
   s=Studio(d,'fixture')
   try:
    demo=run_demo(s);self.assertTrue(demo['passed'])
    a=s.guided.start({'kind':'csv','input':INPUT,'fail':['csv_jinja_direct'],'controlled':True,'policy':'guided'})
    self.assertEqual(a['status'],'awaiting_approval')
    self.assertEqual(a['proposal']['route'],['csv_clean','csv_jinja_direct'])
   finally:s.close()
   s=Studio(d,'fixture')
   try:
    b=s.guided.decide({'run_id':a['view']['run_id'],'ticket':a['proposal']['ticket'],'approve':True})
    self.assertEqual(b['status'],'awaiting_approval')
    self.assertEqual(b['proposal']['reason'],'recovery')
    self.assertEqual(b['proposal']['route'],['csv_sqlite_summary','csv_render'])
    c=s.guided.decide({'run_id':b['view']['run_id'],'ticket':b['proposal']['ticket'],'approve':True})
    self.assertEqual(c['status'],'complete')
    self.assertTrue(c['view']['success'])
    self.assertEqual(c['view']['calls'].count('csv_clean'),1)
   finally:s.close()
 def test_guided_learn_false_skips_history_write(self):
  from nexus.judge_demo import INPUT
  from nexus.recent_history import RecentHistory
  from nexus.phase6 import REVISION
  with tempfile.TemporaryDirectory() as d:
   s=Studio(d,'fixture')
   try:
    r=s.guided.start({'kind':'csv','input':INPUT,'fail':['csv_jinja_direct'],'controlled':True,'policy':{'mode':'auto','adaptive':False,'max_calls':12,'max_units':24,'excluded':[]}},learn=False)
    self.assertEqual(r['status'],'complete')
    self.assertEqual(RecentHistory(Path(d)/'history.sqlite','controlled-studio-v1',REVISION).snapshot(),{})
   finally:s.close()
 def test_guided_learn_false_persists_across_restore(self):
  from nexus.judge_demo import INPUT
  from nexus.recent_history import RecentHistory
  from nexus.phase6 import REVISION
  with tempfile.TemporaryDirectory() as d:
   s=Studio(d,'fixture')
   try:
    a=s.guided.start({'kind':'csv','input':INPUT,'fail':[],'controlled':True,'policy':'guided'},learn=False)
    self.assertEqual(a['status'],'awaiting_approval')
    _,snap=s.guided.mail.get(a['view']['run_id'])
    self.assertIs(snap['learn'],False)
   finally:s.close()
   s=Studio(d,'fixture')
   try:
    b=s.guided.decide({'run_id':a['view']['run_id'],'ticket':a['proposal']['ticket'],'approve':True})
    self.assertEqual(b['status'],'complete')
    self.assertEqual(RecentHistory(Path(d)/'history.sqlite','controlled-studio-v1',REVISION).snapshot(),{})
   finally:s.close()
