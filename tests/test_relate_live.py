"""Run separately with NEXUS_REQUIRE_RELATE=1; no fixture fallback."""
import os, tempfile,unittest
from pathlib import Path
from nexus.demo import TOOLS
from nexus.durable_demo import engine
from nexus.relate_registry import RelateRegistry
from nexus.relate_checkpoint import RelateStore

@unittest.skipUnless(os.getenv('NEXUS_REQUIRE_RELATE')=='1','real Relate gate not requested')
class LiveRelate(unittest.TestCase):
    def test_persistence_graph_edges_and_resume(self):
        with tempfile.TemporaryDirectory() as t:
            path=str(Path(t)/'test.rl');r=RelateRegistry(path)
            try:
                r.seed(TOOLS);self.assertEqual(set(r.tools()),set(TOOLS));o=engine(r,RelateStore(r),True).run('report',{'raw':b'[4,2,9]'})
                self.assertEqual(o.artifact.data,b'REPORT:3:15');self.assertEqual(r.conn.execute('MATCH (:NexusArtifact)-[r:DEPENDS_ON]->(:NexusArtifact) RETURN count(r) AS n').single()['n'],3)
            finally:r.close()
            r=RelateRegistry(path);calls=[]
            try:
                o=engine(r,RelateStore(r),calls=calls).run('report',{'raw':b'[4,2,9]'});self.assertEqual(calls,[]);self.assertEqual(o.artifact.data,b'REPORT:3:15')
            finally:r.close()

@unittest.skipUnless(os.getenv('NEXUS_REQUIRE_RELATE')=='1','real Relate gate not requested')
class LiveFileRelate(unittest.TestCase):
    def test_file_graph_and_rollback(self):
        from nexus.file_tools import TOOLS as FILE_TOOLS
        from nexus.file_workflow import engine as file_engine
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'file.rl';r=RelateRegistry(path)
            try:
                r.seed(FILE_TOOLS);store=RelateStore(r)
                raw=b'item,amount_cents\nTea,100\nCoffee,250\n'
                o=file_engine(r,store,['csv_direct']).run('sales_html',{'csv':raw})
                self.assertIn(b'>350<',o.artifact.data)
                q='MATCH (:NexusArtifact {kind:$kind})-[:DEPENDS_ON*1..8]->(a:NexusArtifact) RETURN DISTINCT a.kind AS kind'
                self.assertEqual({x['kind'] for x in r.conn.execute(q,{'kind':'sales_html'}).fetchall()},{'csv','rows','sales_stats'})
                r.conn.autocommit=False
                try:
                    r.conn.execute('MATCH (a:NexusArtifact) DETACH DELETE a');r.conn.rollback()
                finally:r.conn.autocommit=True
                self.assertEqual(store.load().artifacts['sales_html'].digest,o.artifact.digest)
            finally:r.close()
            r=RelateRegistry(path);calls=[]
            try:
                b=file_engine(r,RelateStore(r),calls=calls).run('sales_html',{'csv':raw});self.assertEqual(b.artifact.digest,o.artifact.digest);self.assertEqual(calls,[])
            finally:r.close()

@unittest.skipUnless(os.getenv('NEXUS_REQUIRE_RELATE')=='1','real Relate gate not requested')
class LivePhase4Relate(unittest.TestCase):
    def test_goal_graph_controls_provider_and_resume(self):
        from nexus.independent_tools import TOOLS as V4
        from nexus.graph_scope import GoalRegistry
        from nexus.contracts import FixtureRegistry
        from nexus.phase4 import engine
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'v4.rl';r=RelateRegistry(p)
            try:
                r.seed(V4);scope=GoalRegistry(r,'sales_html',live=True);expected=GoalRegistry(FixtureRegistry(V4),'sales_html',live=False).tools();self.assertEqual(scope.tools(),expected)
                # A graph edit (not a hardcoded failure flag) removes the direct provider from the route.
                r.conn.execute('MATCH (t:Tool {id:$id}) DETACH DELETE t',{'id':'csv_jinja_direct'})
                catalog=scope.tools();self.assertNotIn('csv_jinja_direct',{t.id for t in catalog});calls=[]
                o=engine(FixtureRegistry(catalog),RelateStore(r),calls=calls).run('sales_html',{'csv':b'item,amount_cents\nTea,100\n'})
                self.assertEqual(calls,['csv_clean','csv_sqlite_summary','csv_render']);self.assertIn(b'>100<',o.artifact.data)
                self.assertEqual(r.conn.execute('MATCH (:NexusArtifact)-[e:DEPENDS_ON]->(:NexusArtifact) RETURN count(e) AS n').single()['n'],3)
            finally:r.close()
            r=RelateRegistry(p)
            try:
                calls=[];catalog=GoalRegistry(r,'sales_html',live=True).tools();b=engine(FixtureRegistry(catalog),RelateStore(r),calls=calls).run('sales_html',{'csv':b'item,amount_cents\nTea,100\n'});self.assertEqual(calls,[]);self.assertEqual(b.artifact.digest,o.artifact.digest)
            finally:r.close()

@unittest.skipUnless(os.getenv('NEXUS_REQUIRE_RELATE')=='1','real Relate gate not requested')
class LivePhase5Relate(unittest.TestCase):
    def test_graph_learning_and_catalog_repair(self):
        from nexus.independent_tools import TOOLS as V4
        from nexus.graph_scope import GoalRegistry
        from nexus.contracts import FixtureRegistry
        from nexus.phase5 import engine,REVISION
        from nexus.relate_history import RelateHistory
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'v5.rl';r=RelateRegistry(p)
            try:
                r.seed(V4);store=RelateStore(r);h=RelateHistory(r,'test',REVISION);raw={'csv':b'item,amount_cents\nTea,100\n'};scope=GoalRegistry(r,'sales_html',live=True)
                a=engine(FixtureRegistry(scope.tools()),store,h).run('sales_html',raw)
                self.assertEqual(sum(s.ok for s in h.snapshot().values()),2)
                r.conn.execute('MATCH (t:Tool {id:$id}) DETACH DELETE t',{'id':'csv_jinja_direct'})
                calls=[];b=engine(FixtureRegistry(scope.tools()),store,h,calls=calls).run('sales_html',raw)
                self.assertEqual(calls,['csv_sqlite_summary','csv_render']);self.assertEqual(a.artifact.digest,b.artifact.digest)
            finally:r.close()
            r=RelateRegistry(p)
            try:
                h=RelateHistory(r,'test',REVISION);calls=[];c=engine(FixtureRegistry(GoalRegistry(r,'sales_html',live=True).tools()),RelateStore(r),h,calls=calls).run('sales_html',raw);self.assertEqual(calls,[]);self.assertEqual(c.artifact.digest,b.artifact.digest);self.assertEqual(sum(s.ok for s in h.snapshot().values()),3)
            finally:r.close()
