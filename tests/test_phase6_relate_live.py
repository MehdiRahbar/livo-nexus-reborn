import os,tempfile,unittest
from pathlib import Path
from nexus.studio import Studio
from nexus.relate_registry import RelateRegistry
from nexus.relate_runs import RelateRunStore
@unittest.skipUnless(os.getenv('NEXUS_REQUIRE_RELATE')=='1','real Relate gate not requested')
class LivePhase6(unittest.TestCase):
    def test_multi_run_graph_and_shared_learning(self):
        with tempfile.TemporaryDirectory() as d:
            s=Studio(d,'relate',seed=True);req={'kind':'csv','input':'item,amount_cents\nTea,100\n','fail':['csv_jinja_direct'],'adaptive':False,'controlled':True}
            try:
                runs=[s.execute(req) for _ in range(3)];a=s.execute(req|{'adaptive':True,'fail':[]});self.assertTrue(a['view']['success']);self.assertNotIn('csv_jinja_direct',a['view']['calls']);self.assertEqual(a['report'],runs[0]['report']);ids=[x['view']['run_id'] for x in runs]+[a['view']['run_id']]
            finally:s.close()
            r=RelateRegistry(Path(d)/'studio.rl')
            try:
                for i in ids:self.assertIn(b'>100<',RelateRunStore(r,i).load().artifacts['sales_html'].data)
                self.assertEqual(r.conn.execute('MATCH (s:NexusRun) RETURN count(s) AS n').fetchall()[0]['n'],4)
                self.assertGreater(r.conn.execute('MATCH (:Tool)-[:HAS_RECENT_OBSERVATION]->(o:NexusRecent) RETURN count(o) AS n').fetchall()[0]['n'],0)
            finally:r.close()
