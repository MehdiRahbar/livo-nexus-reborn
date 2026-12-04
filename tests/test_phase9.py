import unittest,tempfile,subprocess,sys,json
from pathlib import Path
from nexus.studio import Studio
from nexus.judge_demo import run
from nexus.guided import GuidedRuns
from nexus.approval_store import ApprovalStore
from test_phase8 import REQ

class Phase9(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.s=Studio(self.tmp.name,'fixture');self.addCleanup(self.s.close)
 def decide(self,r,studio=None,approve=True):return (studio or self.s).guided.decide({'run_id':r['view']['run_id'],'ticket':r['proposal']['ticket'],'approve':approve})
 def test_restart_between_both_approvals(self):
  a=self.s.guided.start(REQ);self.s.close();s=Studio(self.tmp.name,'fixture');self.addCleanup(s.close);self.assertEqual(s.guided.inbox()['runs'][0],a);b=self.decide(a,s);s.close();s=Studio(self.tmp.name,'fixture');self.addCleanup(s.close);self.assertEqual(s.guided.inbox()['runs'][0],b);c=self.decide(b,s);self.assertTrue(c['view']['success']);self.assertEqual(c['view']['calls'].count('csv_clean'),1);self.assertFalse(s.guided.inbox()['runs']);self.assertRaises(ValueError,self.decide,b,s)
 def test_actual_process_restart(self):
  a=self.s.guided.start(REQ);payload={'run_id':a['view']['run_id'],'ticket':a['proposal']['ticket'],'approve':True}
  code='import sys,json;from nexus.studio import Studio;s=Studio(sys.argv[1],"fixture");print(json.dumps(s.guided.decide(json.loads(sys.argv[2]))));s.close()'
  self.s.close();b=json.loads(subprocess.check_output([sys.executable,'-c',code,self.tmp.name,json.dumps(payload)],text=True));self.assertEqual(b['proposal']['reason'],'recovery');self.assertEqual(b['view']['calls'],['csv_clean','csv_jinja_direct']);self.s=Studio(self.tmp.name,'fixture');self.addCleanup(self.s.close);self.assertTrue(self.decide(b)['view']['success'])
 def test_pending_multiple(self):
  a=self.s.guided.start(REQ);b=self.s.guided.start(REQ);self.assertEqual(len(self.s.guided.inbox()['runs']),2);self.decide(a,approve=False);self.assertEqual(self.s.guided.inbox()['runs'],[b])
 def test_interrupted_claim_not_replayed(self):
  a=self.s.guided.start(REQ);rid=a['view']['run_id'];status,snap=self.s.guided.mail.get(rid);self.s.guided.mail.claim(rid,snap);self.s.close();s=Studio(self.tmp.name,'fixture');self.addCleanup(s.close);self.assertIn(rid,s.guided.inbox()['interrupted_or_active']);self.assertRaises(ValueError,self.decide,a,s);self.assertFalse((Path(self.tmp.name)/rid/'report.html').exists())
 def test_claim_atomic(self):
  a=self.s.guided.start(REQ);rid=a['view']['run_id'];_,snap=self.s.guided.mail.get(rid);self.s.guided.mail.claim(rid,snap);self.assertRaises(ValueError,ApprovalStore(Path(self.tmp.name)/'approvals.sqlite').claim,rid,snap)
 def test_expiry_survives_restart(self):
  now=[100];g=GuidedRuns(self.s,lambda:now[0]);a=g.start(REQ);now[0]=1001;g=GuidedRuns(self.s,lambda:now[0]);self.assertFalse(g.inbox()['runs']);self.assertEqual(g.mail.get(a['view']['run_id'])[0],'stopped')
 def test_terminal_snapshot_redacted(self):
  a=self.s.guided.start(REQ);self.decide(a,approve=False);self.assertEqual(self.s.guided.mail.get(a['view']['run_id'])[1],{'rid':a['view']['run_id']})
 def test_demo(self):
  r=run(self.s);self.assertTrue(r['passed'],r['checks']);self.assertEqual(r['mode'],'FIXTURE_TEST_ONLY');self.assertEqual(len(set(x['view']['run_id'] for x in r['cases'].values())),3);self.assertEqual(r['cases']['normal']['report'],r['cases']['repaired']['report']);self.assertIsNone(r['cases']['unrecoverable']['report'])
