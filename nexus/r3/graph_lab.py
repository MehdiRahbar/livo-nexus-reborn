"""Professional Graph Lab: bounded, audited edits of the Relate capability graph (contract `r3-graphlab-1`).

Allowed operations (operator/UI token only, never the agent token):
  cost    : set a trusted provider's planning cost (1-100)
  enable  : enable a trusted provider node
  disable : disable a trusted provider node (kept in the graph, ignored by planning)
  install : add a trusted alternative from the manifest that is not yet in the graph
Every applied change writes (:GraphChange {before, after})-[:CHANGED]->(:Tool). No change can introduce code:
only manifest providers with matching contracts can ever execute.
"""
import time
import uuid

from ..contracts import Tool
from ..manifest import ENTRIES, VERSIONS, tool as manifest_tool
from ..trusted_catalog import trust
from . import fragility
from .missions import mission_goal
from .provenance import advised_tools

OPS = ('cost', 'enable', 'disable', 'install')
MAX_CHANGES = 20


def graph_tools(conn):
    rows = conn.execute('MATCH (t:Tool)-[:PRODUCES]->(g:Capability) OPTIONAL MATCH (t)-[:REQUIRES]->(c:Capability) '
                        'RETURN t.id AS id, t.cost AS cost, g.id AS gives, c.id AS need, t.version AS version, coalesce(t.enabled,true) AS enabled ORDER BY id, need').fetchall()
    out = {}
    for r in rows:
        e = out.setdefault(r['id'], {'id': r['id'], 'cost': r['cost'], 'gives': r['gives'], 'needs': [], 'version': r['version'], 'enabled': r['enabled']})
        if r['need'] is not None:
            e['needs'].append(r['need'])
    return out


def _catalog(rows, advised):
    tools, versions, disabled = [], {}, set()
    for r in rows.values():
        try:
            tools.append(Tool(r['id'], tuple(sorted(r['needs'])), r['gives'], r['cost']))
        except (ValueError, TypeError):
            continue
        versions[r['id']] = r['version']
        if r['enabled'] is False:
            disabled.add(r['id'])
    kept, ignored = trust(tools, versions, disabled, advised)
    return kept, ignored


def mission_view(rows, advised, mission, excluded=(), budget=None):
    goal, roots = mission_goal(mission)
    kept, ignored = _catalog(rows, advised)
    cat = [t for t in kept if t.id not in excluded]
    return fragility.analyze(cat, roots, goal, budget), ignored


def state(studio):
    conn = studio.registry.conn
    rows = graph_tools(conn)
    advised = advised_tools(conn)
    providers = []
    for pid, e in sorted(ENTRIES.items()):
        g = rows.get(pid)
        providers.append({'id': pid, 'mission': e['mission'], 'manifest_version': e['version'], 'requires': sorted(e['requires']), 'produces': e['produces'],
                          'in_graph': g is not None, 'graph_version': g['version'] if g else None, 'cost': g['cost'] if g else e['cost'],
                          'enabled': bool(g['enabled']) if g else False, 'advised': pid in advised, 'installable': g is None})
    unknown = sorted(k for k in rows if k not in ENTRIES)
    events = conn.execute('MATCH (e:GraphChange) RETURN e.id AS id, e.at AS at, e.tool AS tool, e.field AS field, e.before AS before, e.after AS after, e.actor AS actor '
                          'ORDER BY at DESC LIMIT 50').fetchall()
    missions = {}
    for m in ('guardian', 'csv', 'text', 'config'):
        f, ignored = mission_view(rows, advised, m)
        missions[m] = {'route': f['primary_route'], 'cost': f['primary_cost'], 'reachable': f['reachable'], 'critical': [p['id'] for p in f['providers'] if p['classification'] == 'critical']}
    return {'providers': providers, 'untrusted_graph_nodes': unknown, 'events': [dict(e) for e in events], 'missions': missions}


def _validate(changes, rows):
    if not isinstance(changes, list) or not 1 <= len(changes) <= MAX_CHANGES:
        raise ValueError(f'provide 1-{MAX_CHANGES} changes')
    seen = set()
    out = []
    for c in changes:
        if not isinstance(c, dict) or c.get('op') not in OPS or not set(c) <= {'op', 'tool', 'value'}:
            raise ValueError('invalid graph change')
        t = c.get('tool')
        if t not in ENTRIES:
            raise ValueError('only trusted manifest providers can be changed')
        if (t, c['op']) in seen:
            raise ValueError('duplicate change for the same provider')
        seen.add((t, c['op']))
        if c['op'] == 'cost':
            v = c.get('value')
            if type(v) is not int or not 1 <= v <= 100:
                raise ValueError('cost must be an integer between 1 and 100')
            if t not in rows:
                raise ValueError(f'{t} is not in the graph; install it first')
        elif c['op'] == 'install':
            if t in rows:
                raise ValueError(f'{t} is already in the graph')
        elif t not in rows:
            raise ValueError(f'{t} is not in the graph')
        out.append(c)
    return out


def _apply_virtual(rows, changes):
    rows = {k: dict(v, needs=list(v['needs'])) for k, v in rows.items()}
    for c in changes:
        t = c['tool']
        if c['op'] == 'install':
            e = ENTRIES[t]
            rows[t] = {'id': t, 'cost': e['cost'], 'gives': e['produces'], 'needs': sorted(e['requires']), 'version': e['version'], 'enabled': True}
        elif c['op'] == 'cost':
            rows[t]['cost'] = c['value']
        else:
            rows[t]['enabled'] = c['op'] == 'enable'
    return rows


def preview(studio, changes):
    conn = studio.registry.conn
    rows = graph_tools(conn)
    changes = _validate(changes, rows)
    advised = advised_tools(conn)
    after_rows = _apply_virtual(rows, changes)
    affected = {ENTRIES[c['tool']]['mission'] for c in changes}
    out = {}
    for m in sorted(affected):
        b, _ = mission_view(rows, advised, m)
        a, _ = mission_view(after_rows, advised, m)
        out[m] = {'before': {'route': b['primary_route'], 'cost': b['primary_cost'], 'reachable': b['reachable'], 'critical': [p['id'] for p in b['providers'] if p['classification'] == 'critical']},
                  'after': {'route': a['primary_route'], 'cost': a['primary_cost'], 'reachable': a['reachable'], 'critical': [p['id'] for p in a['providers'] if p['classification'] == 'critical']}}
    return {'changes': changes, 'missions': out}


def apply(studio, changes):
    conn = studio.registry.conn
    pv = preview(studio, changes)
    rows = graph_tools(conn)
    now = int(time.time() * 1000)
    conn.autocommit = False
    try:
        for c in pv['changes']:
            t = c['tool']
            if c['op'] == 'install':
                tl = manifest_tool(t)
                conn.execute('CREATE (n:Tool {id:$id,cost:$cost,version:$v,enabled:true}) MERGE (g:Capability {id:$gives}) CREATE (n)-[:PRODUCES]->(g)',
                             {'id': t, 'cost': tl.cost, 'v': VERSIONS[t], 'gives': tl.gives})
                for need in tl.needs:
                    conn.execute('MATCH (n:Tool {id:$id}) MERGE (c:Capability {id:$need}) CREATE (n)-[:REQUIRES]->(c)', {'id': t, 'need': need})
                before, after, field = 'absent', f'installed {VERSIONS[t]}', 'presence'
            elif c['op'] == 'cost':
                conn.execute('MATCH (n:Tool {id:$id}) SET n.cost=$v', {'id': t, 'v': c['value']})
                before, after, field = str(rows[t]['cost']), str(c['value']), 'cost'
            else:
                conn.execute('MATCH (n:Tool {id:$id}) SET n.enabled=$v', {'id': t, 'v': c['op'] == 'enable'})
                before, after, field = str(bool(rows[t]['enabled'])).lower(), str(c['op'] == 'enable').lower(), 'enabled'
            conn.execute('MATCH (n:Tool {id:$id}) CREATE (e:GraphChange {id:$eid, at:$at, tool:$id, field:$f, before:$b, after:$a, actor:$actor})-[:CHANGED]->(n)',
                         {'id': t, 'eid': uuid.uuid4().hex, 'at': now, 'f': field, 'b': before, 'a': after, 'actor': 'operator (Graph Lab)'})
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.autocommit = True
    return {'applied': pv['changes'], 'preview': pv['missions'], 'state': state(studio)}
