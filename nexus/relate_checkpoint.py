"""Candidate graph-backed snapshot adapter. Real Relate integration gate REQUIRED.
Shares one connection with registry; only one owner, one run per database.
"""
import json
from .checkpoint import Checkpoint, encode, decode

class RelateStore:
    def __init__(self,registry): self.conn=registry.conn
    def load(self):
        rows=self.conn.execute('MATCH (s:NexusState) RETURN s.scope AS scope,s.version AS version,s.blocked AS blocked,s.trace AS trace').fetchall()
        if not rows:return Checkpoint()
        if len(rows)!=1:raise ValueError('ambiguous NexusState')
        s=rows[0]
        arts=[]
        for a in self.conn.execute('MATCH (:NexusState)-[:HAS_ARTIFACT]->(a:NexusArtifact) RETURN a.kind AS kind,a.data AS data,a.digest AS digest,a.producer AS producer ORDER BY kind').fetchall():
            edges=self.conn.execute('MATCH (a:NexusArtifact {kind:$kind})-[r:DEPENDS_ON]->(p:NexusArtifact) RETURN p.kind AS kind,r.digest AS digest ORDER BY kind',{'kind':a['kind']}).fetchall()
            arts.append({k:a[k] for k in ('kind','data','digest','producer')}|{'inputs':[[e['kind'],e['digest']] for e in edges]})
        return decode({'version':s['version'],'scope':s['scope'],'blocked':json.loads(s['blocked']),'trace':json.loads(s['trace']),'artifacts':arts})
    def save(self,state):
        d=encode(state); c=self.conn;c.autocommit=False
        try:
            c.execute('MATCH (s:NexusState) DETACH DELETE s')
            c.execute('MATCH (a:NexusArtifact) DETACH DELETE a')
            c.execute('CREATE (:NexusState {scope:$scope,version:$version,blocked:$blocked,trace:$trace})',{'scope':d['scope'],'version':d['version'],'blocked':json.dumps(d['blocked']),'trace':json.dumps(d['trace'])})
            for a in d['artifacts']:
                c.execute('MATCH (s:NexusState) CREATE (s)-[:HAS_ARTIFACT]->(:NexusArtifact {kind:$kind,data:$data,digest:$digest,producer:$producer})',{k:a[k] for k in ('kind','data','digest','producer')})
            for a in d['artifacts']:
                for kind,digest in a['inputs']:
                    c.execute('MATCH (a:NexusArtifact {kind:$source}),(p:NexusArtifact {kind:$target}) CREATE (a)-[:DEPENDS_ON {digest:$digest}]->(p)',{'source':a['kind'],'target':kind,'digest':digest})
            c.commit()
        except BaseException:
            c.rollback();raise
        finally:c.autocommit=True
