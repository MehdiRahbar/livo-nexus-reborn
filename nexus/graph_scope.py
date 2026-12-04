"""Goal-directed catalog scope. Relate query path is mandatory in real mode."""
from .contracts import Tool

# One-hop expansion per capability (bounded closure below). Also returns graph-controlled metadata:
# version (validated against the trusted manifest) and enabled (operator switch in Graph Lab).
QUERY = ('MATCH (t:Tool)-[:PRODUCES]->(g:Capability {id:$goal}) OPTIONAL MATCH (t)-[:REQUIRES]->(c:Capability) '
         'RETURN t.id AS id,t.cost AS cost,g.id AS gives,c.id AS need,t.version AS version,coalesce(t.enabled,true) AS enabled ORDER BY id,need')


def _closure(goal, providers, limit=256):
    pending = [goal]; seen = set(); tools = {}
    while pending:
        k = pending.pop()
        if k in seen:
            continue
        seen.add(k)
        if len(seen) > limit:
            raise ValueError('graph scope limit exceeded')
        for t in providers(k):
            if t.gives != k:
                raise ValueError('inconsistent graph provider')
            if t.id in tools and tools[t.id] != t:
                raise ValueError('conflicting provider')
            tools[t.id] = t; pending.extend(t.needs)
            if len(tools) > limit:
                raise ValueError('tool scope limit exceeded')
    return tuple(sorted(tools.values(), key=lambda t: t.id))


class GoalRegistry:
    def __init__(self, registry, goal, *, live):
        self.registry = registry; self.goal = goal; self.live = live
        self.versions = {}; self.disabled = set()

    def tools(self):
        if not self.live:
            catalog = tuple(self.registry.tools())
            if len({t.id for t in catalog}) != len(catalog):
                raise ValueError('duplicate tool')
            return _closure(self.goal, lambda k: (t for t in catalog if t.gives == k))

        def providers(k):
            groups = {}
            for r in self.registry.conn.execute(QUERY, {'goal': k}).fetchall():
                entry = groups.setdefault(r['id'], [r['cost'], r['gives'], []])
                if entry[:2] != [r['cost'], r['gives']]:
                    raise ValueError('conflicting graph row')
                if r['need'] is not None:
                    entry[2].append(r['need'])
                row = dict(r)
                self.versions[r['id']] = row.get('version')
                if row.get('enabled') is False:
                    self.disabled.add(r['id'])
            out = []
            for i, (c, g, ns) in groups.items():
                try:
                    out.append(Tool(i, tuple(sorted(ns)), g, c))
                except (ValueError, TypeError):
                    self.disabled.add(i)  # malformed graph node: never runnable
            return tuple(out)
        return _closure(self.goal, providers)
