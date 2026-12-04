"""Relate-native telemetry candidate. Mandatory live tests; no SQLite fallback."""
from .evolution import key,Stats

class RelateHistory:
    def __init__(self,registry,profile,revision):
        if not profile or not revision or len(profile)>128 or len(revision)>128:raise ValueError('invalid history namespace')
        self.conn=registry.conn;self.profile=profile;self.revision=revision
    def record(self,t,ok,elapsed_ns):
        if type(ok) is not bool or type(elapsed_ns) is not int or not 0<=elapsed_ns<=10**15:raise ValueError('invalid observation')
        p={'id':t.id,'profile':self.profile,'revision':self.revision,'contract':key(t),'ok':int(ok),'elapsed':elapsed_ns}
        q='MATCH (t:Tool {id:$id}) RETURN count(t) AS n'
        if self.conn.execute(q,{'id':t.id}).fetchall()[0]['n']!=1:raise ValueError('history provider missing or ambiguous')
        self.conn.execute('MATCH (t:Tool {id:$id}) CREATE (t)-[:HAS_OBSERVATION]->(:NexusObservation {profile:$profile,revision:$revision,contract:$contract,ok:$ok,elapsed:$elapsed})',p)
    def snapshot(self):
        q='MATCH (:Tool)-[:HAS_OBSERVATION]->(o:NexusObservation {profile:$profile,revision:$revision}) RETURN o.contract AS contract,count(o) AS n,sum(o.ok) AS ok,sum(o.elapsed) AS elapsed'
        rows=self.conn.execute(q,{'profile':self.profile,'revision':self.revision}).fetchall()
        return {r['contract']:Stats(r['ok'],r['n']-r['ok'],r['elapsed']) for r in rows}
