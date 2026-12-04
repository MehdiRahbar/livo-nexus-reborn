"""Run-scoped graph persistence; isolated from legacy NexusState nodes. Live gate required."""
import json,re
from .checkpoint import Checkpoint,encode,decode
class RelateRunStore:
    def __init__(self,registry,run_id):
        if not re.fullmatch(r'[a-f0-9]{32}',run_id):raise ValueError('invalid run ID')
        self.conn=registry.conn;self.run_id=run_id
    def load(self):
        p={'run':self.run_id};c=self.conn
        rows=c.execute('MATCH (s:NexusRun {id:$run}) RETURN s.scope AS scope,s.version AS version,s.blocked AS blocked,s.trace AS trace',p).fetchall()
        if not rows:return Checkpoint()
        if len(rows)!=1:raise ValueError('ambiguous run')
        s=rows[0];arts=[]
        for a in c.execute('MATCH (:NexusRun {id:$run})-[:HAS_ARTIFACT]->(a:NexusRunArtifact {run:$run}) RETURN a.kind AS kind,a.data AS data,a.digest AS digest,a.producer AS producer ORDER BY kind',p).fetchall():
            edges=c.execute('MATCH (a:NexusRunArtifact {run:$run,kind:$kind})-[r:DEPENDS_ON]->(b:NexusRunArtifact {run:$run}) RETURN b.kind AS kind,r.digest AS digest ORDER BY kind',p|{'kind':a['kind']}).fetchall()
            arts.append({k:a[k] for k in ('kind','data','digest','producer')}|{'inputs':[[e['kind'],e['digest']] for e in edges]})
        return decode({'version':s['version'],'scope':s['scope'],'blocked':json.loads(s['blocked']),'trace':json.loads(s['trace']),'artifacts':arts})
    def save(self,state):
        d=encode(state);c=self.conn;p={'run':self.run_id};c.autocommit=False
        try:
            c.execute('MATCH (a:NexusRunArtifact {run:$run}) DETACH DELETE a',p)
            c.execute('MATCH (s:NexusRun {id:$run}) DETACH DELETE s',p)
            c.execute('CREATE (:NexusRun {id:$run,scope:$scope,version:$version,blocked:$blocked,trace:$trace})',p|{'scope':d['scope'],'version':d['version'],'blocked':json.dumps(d['blocked']),'trace':json.dumps(d['trace'])})
            for a in d['artifacts']:
                c.execute('MATCH (s:NexusRun {id:$run}) CREATE (s)-[:HAS_ARTIFACT]->(:NexusRunArtifact {run:$run,kind:$kind,data:$data,digest:$digest,producer:$producer})',p|{k:a[k] for k in ('kind','data','digest','producer')})
            for a in d['artifacts']:
                for kind,digest in a['inputs']:
                    c.execute('MATCH (a:NexusRunArtifact {run:$run,kind:$source}),(b:NexusRunArtifact {run:$run,kind:$target}) CREATE (a)-[:DEPENDS_ON {digest:$digest}]->(b)',p|{'source':a['kind'],'target':kind,'digest':digest})
            c.commit()
        except BaseException:c.rollback();raise
        finally:c.autocommit=True
