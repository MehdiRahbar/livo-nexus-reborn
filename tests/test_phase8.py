import unittest,tempfile,json,threading,urllib.request,urllib.error
from pathlib import Path
from nexus.studio import Studio,Server
from nexus.guided import GuidedRuns,ExecutionPolicy
REQ={'kind':'csv','input':'item,amount_cents\nTea,100\nCoffee,250\n','fail':['csv_jinja_direct'],'controlled':True,'policy':'guided'}
class Guided(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.s=Studio(self.tmp.name,'fixture');self.addCleanup(self.s.close);self.g=self.s.guided
 def decide(self,r,approve=True):return self.g.decide({'run_id':r['view']['run_id'],'ticket':r['proposal']['ticket'],'approve':approve})
 def test_two_approvals(self):
  a=self.g.start(REQ);self.assertEqual(a['view']['calls'],[]);self.assertEqual(a['status'],'awaiting_approval');b=self.decide(a);self.assertEqual(b['view']['calls'],['csv_clean','csv_jinja_direct']);self.assertEqual(b['proposal']['route'],['csv_sqlite_summary','csv_render']);self.assertIsNone(b['report']);self.assertRaises(ValueError,self.decide,a);c=self.decide(b);self.assertTrue(c['view']['success']);self.assertEqual(c['view']['calls'].count('csv_clean'),1);self.assertEqual(c['status'],'complete');self.assertRaises(ValueError,self.decide,b)
 def test_reject_initial(self):
  a=self.g.start(REQ);b=self.decide(a,False);self.assertEqual(b['status'],'stopped');self.assertEqual(b['view']['calls'],[]);self.assertIsNone(b['report']);self.assertFalse((Path(self.tmp.name)/b['view']['run_id']/'report.html').exists())
 def test_reject_recovery(self):
  a=self.decide(self.g.start(REQ));b=self.decide(a,False);self.assertEqual(b['view']['calls'],['csv_clean','csv_jinja_direct']);self.assertIsNone(b['report'])
 def test_auto(self):
  a=self.g.start(REQ|{'policy':'balanced'});self.assertEqual(a['status'],'complete');self.assertEqual(a['view']['calls'],['csv_clean','csv_jinja_direct','csv_sqlite_summary','csv_render']);self.assertEqual([x['event'] for x in a['view']['decisions']],['automatic','automatic'])
 def test_budget_counts_failures(self):
  a=self.g.start(REQ|{'policy':{'mode':'auto','adaptive':False,'max_calls':3,'max_units':24,'excluded':[]}});self.assertEqual(a['status'],'stopped');self.assertEqual(len(a['view']['calls']),2);self.assertIn('budget',a['view']['error']);self.assertIsNone(a['report'])
 def test_units_budget(self):
  a=self.g.start(REQ|{'policy':{'mode':'auto','adaptive':False,'max_calls':12,'max_units':5,'excluded':[]}});self.assertEqual(a['status'],'stopped');self.assertEqual(a['view']['spent_units'],2)
 def test_exclusions(self):
  a=self.g.start(REQ|{'fail':[],'policy':{'mode':'auto','adaptive':False,'max_calls':12,'max_units':24,'excluded':['csv_jinja_direct']}});self.assertTrue(a['view']['success']);self.assertNotIn('csv_jinja_direct',a['view']['calls']);self.assertEqual(len(a['view']['calls']),3)
 def test_expiry(self):
  now=[0];self.g=GuidedRuns(self.s,clock=lambda:now[0]);a=self.g.start(REQ);now[0]=901;b=self.decide(a);self.assertEqual(b['view']['calls'],[]);self.assertIn('expired',b['view']['error'])
 def test_bad_ticket(self):
  a=self.g.start(REQ);self.assertRaises(ValueError,self.g.decide,{'run_id':a['view']['run_id'],'ticket':'bad','approve':True});self.assertEqual(self.decide(a)['status'],'awaiting_approval')
 def test_policy_validation(self):
  for p in [{'mode':'auto','adaptive':True,'max_calls':True,'max_units':5,'excluded':[]},{'mode':'review','adaptive':False,'max_calls':5,'max_units':5,'excluded':['unknown']},'unknown']:
   self.assertRaises(ValueError,ExecutionPolicy.parse,p)
  self.assertRaises(ValueError,self.g.start,REQ|{'controlled':False})
 def test_http(self):
  with Server(self.s) as server:
   t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
   try:
    def post(path,body,token=server.token):
     q=urllib.request.Request(server.origin+path,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Origin':server.origin,'X-Nexus-Token':token});return json.load(urllib.request.urlopen(q,timeout=30))
    a=post('/api/guided/start',REQ);payload={'run_id':a['view']['run_id'],'ticket':a['proposal']['ticket'],'approve':True};self.assertRaises(urllib.error.HTTPError,post,'/api/guided/decide',payload,'bad');b=post('/api/guided/decide',payload);c=post('/api/guided/decide',{'run_id':b['view']['run_id'],'ticket':b['proposal']['ticket'],'approve':True});self.assertTrue(c['view']['success'])
   finally:server.shutdown();t.join()
