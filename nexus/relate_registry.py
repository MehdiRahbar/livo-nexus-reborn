"""Candidate embedded Relate adapter, based on documented API; live test REQUIRED.
No fallback. The graph is the authoritative tool catalog in this mode.
One owner process; no cross-process writer concurrency.
"""
from .contracts import Tool

class RelateRegistry:
    def __init__(self,path):
        import relate
        self.conn=relate.connect(str(path))
    def close(self): self.conn.close()
    def seed(self,tools):
        tools=tuple(tools)
        if len({t.id for t in tools})!=len(tools): raise ValueError('duplicate tool')
        # Only call on a fresh, disposable store during the spike.
        self.conn.autocommit=False
        try:
            count=self.conn.execute('MATCH (t:Tool) RETURN count(t) AS n').fetchall()[0]['n']
            if count: raise ValueError('seed requires an empty Tool catalog')
            from .manifest import VERSIONS
            for t in tools:
                self.conn.execute('CREATE (t:Tool {id:$id,cost:$cost,version:$version,enabled:true}) MERGE (g:Capability {id:$gives}) CREATE (t)-[:PRODUCES]->(g)',{'id':t.id,'cost':t.cost,'gives':t.gives,'version':VERSIONS.get(t.id,'')})
                for need in t.needs:
                    self.conn.execute('MATCH (t:Tool {id:$id}) MERGE (c:Capability {id:$need}) CREATE (t)-[:REQUIRES]->(c)',{'id':t.id,'need':need})
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise
        finally:
            self.conn.autocommit=True
    def tools(self):
        rows=self.conn.execute('MATCH (t:Tool)-[:PRODUCES]->(g:Capability) RETURN t.id AS id,t.cost AS cost,g.id AS gives ORDER BY id').fetchall()
        result=[]
        for r in rows:
            needs=self.conn.execute('MATCH (:Tool {id:$id})-[:REQUIRES]->(c:Capability) RETURN c.id AS need ORDER BY need',{'id':r['id']}).fetchall()
            result.append(Tool(r['id'],tuple(n['need'] for n in needs),r['gives'],r['cost']))
        return tuple(result)
