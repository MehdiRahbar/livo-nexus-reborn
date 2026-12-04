"""Relate-native multi-run telemetry candidate. No fixture fallback. Live gate required."""
import time,uuid
from .recent_history import Policy,validate,observation,summarize
from .evolution import key

class RelateRecentHistory:
    def __init__(self,registry,profile,revision,policy=Policy(),clock=None):
        validate(profile,revision);self.conn=registry.conn;self.profile=profile;self.revision=revision;self.policy=policy;self.clock=clock or (lambda:time.time_ns()//1_000_000)
    def record(self,t,ok,elapsed_ns):
        observation(ok,elapsed_ns);p={'id':t.id,'profile':self.profile,'revision':self.revision,'contract':key(t),'ok':int(ok),'elapsed':elapsed_ns,'stamp':self.clock(),'uid':uuid.uuid4().hex}
        c=self.conn;c.autocommit=False
        try:
            if c.execute('MATCH (t:Tool {id:$id}) RETURN count(t) AS n',{'id':t.id}).fetchall()[0]['n']!=1:raise ValueError('missing or ambiguous provider')
            scope={k:p[k] for k in ('id','profile','revision','contract')}
            prev=c.execute('MATCH (:Tool {id:$id})-[:HAS_RECENT_OBSERVATION]->(o:NexusRecent {profile:$profile,revision:$revision,contract:$contract}) RETURN max(o.seq) AS seq',scope).fetchall()[0]['seq']
            p['seq']=(prev or 0)+1
            c.execute('MATCH (t:Tool {id:$id}) CREATE (t)-[:HAS_RECENT_OBSERVATION]->(:NexusRecent {profile:$profile,revision:$revision,contract:$contract,ok:$ok,elapsed:$elapsed,stamp:$stamp,uid:$uid,seq:$seq})',p)
            rows=c.execute('MATCH (:Tool {id:$id})-[:HAS_RECENT_OBSERVATION]->(o:NexusRecent {profile:$profile,revision:$revision,contract:$contract}) RETURN o.uid AS uid ORDER BY o.seq DESC', {k:p[k] for k in ('id','profile','revision','contract')}).fetchall()
            for r in rows[100:]:c.execute('MATCH (o:NexusRecent {uid:$uid}) DETACH DELETE o',{'uid':r['uid']})
            c.commit()
        except BaseException:c.rollback();raise
        finally:c.autocommit=True
    def snapshot(self):
        rows=self.conn.execute('MATCH (:Tool)-[:HAS_RECENT_OBSERVATION]->(o:NexusRecent {profile:$profile,revision:$revision}) RETURN o.contract AS contract,o.ok AS ok,o.elapsed AS elapsed,o.stamp AS stamp ORDER BY o.seq DESC',{'profile':self.profile,'revision':self.revision}).fetchall()
        return summarize(((r['contract'],r['ok'],r['elapsed'],r['stamp']) for r in rows),self.policy,self.clock())
