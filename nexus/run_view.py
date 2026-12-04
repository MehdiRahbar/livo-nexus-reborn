"""Redacted, bounded evidence view; no artifact data exported. Not a signature."""
from hashlib import sha256
from html import escape
import json
from pathlib import Path

MAX_VIEW=1_000_000

def build(state,mode,tools,calls,goal,success):
    if mode not in ('RELATE','FIXTURE_TEST_ONLY'):raise ValueError('mode')
    return {'version':1,'mode':mode,'goal':goal,'success':bool(success),'calls':list(calls),'blocked':sorted(state.blocked),'trace':[list(x) for x in state.trace],
            'artifacts':[{'kind':k,'sha256':a.digest,'producer':a.producer,'intact':a.intact(),'depends_on':[{'kind':p,'sha256':d} for p,d in a.inputs]} for k,a in sorted(state.artifacts.items())],
            'catalog':[{'id':t.id,'requires':list(t.needs),'produces':t.gives,'cost':t.cost} for t in tools]}

def load(path):
    with Path(path).open('rb') as f: b=f.read(MAX_VIEW+1)
    if len(b)>MAX_VIEW:raise ValueError('view limit')
    v=json.loads(b)
    if not isinstance(v,dict) or v.get('version')!=1 or v.get('mode') not in ('RELATE','FIXTURE_TEST_ONLY') or type(v.get('success')) is not bool:raise ValueError('invalid view')
    if any(not isinstance(v.get(k),list) for k in ('calls','blocked','trace','artifacts','catalog')):raise ValueError('invalid view lists')
    return v

def save_new(path,data):
    b=json.dumps(data,ensure_ascii=True,indent=2,sort_keys=True).encode()
    if len(b)>MAX_VIEW:raise ValueError('view limit')
    with Path(path).open('xb') as f:f.write(b)

def explain(v,kind):
    by={a['kind']:a for a in v['artifacts']};pending=[kind];seen=set();result=[]
    if kind not in by:raise ValueError('unknown artifact')
    while pending:
        k=pending.pop()
        if k in seen:continue
        seen.add(k)
        if k not in by:raise ValueError('dangling evidence edge')
        a=by[k];result.append(a);pending.extend(e['kind'] for e in a['depends_on'])
    return {'mode':v['mode'],'artifact':kind,'lineage':result,'notice':'Recorded receipt metadata; not independently verified by this view.'}

def dashboard(v):
    e=lambda x:escape(str(x),quote=True)
    traces=''.join(f'<tr><td>{e(i+1)}</td><td>{e(t)}</td><td class="{("ok" if s=="PASS" else "bad")}">{e(s)}</td></tr>' for i,(t,s) in enumerate(v['trace']))
    arts=''.join(f'<article><h3>{e(a["kind"])}</h3><p>Producer: {e(a["producer"])}</p><code>{e(a["sha256"])}</code><p>Depends on: {e(", ".join(d["kind"] for d in a["depends_on"]) or "trusted input")}</p></article>' for a in v['artifacts'])
    catalog=''.join(f'<tr><td>{e(t["id"])}</td><td>{e(", ".join(t["requires"]))}</td><td>{e(t["produces"])}</td><td>{e(t["cost"])}</td></tr>' for t in v['catalog'])
    # Layout by dependency depth; graph is the actual recorded receipt graph.
    by={a['kind']:a for a in v['artifacts']};depth={};pending=set(by)
    while pending:
        ready=sorted(k for k in pending if all(d['kind'] in depth for d in by[k]['depends_on']))
        if not ready:break
        for k in ready:depth[k]=max((depth[d['kind']]+1 for d in by[k]['depends_on']),default=0);pending.remove(k)
    for k in sorted(pending):depth[k]=0
    coords={};counts={}
    for k in sorted(by,key=lambda k:(depth[k],k)):
        x=depth[k]*205+20;y=counts.get(depth[k],0)*76+20;counts[depth[k]]=counts.get(depth[k],0)+1;coords[k]=(x,y)
    w=max((x+200 for x,y in coords.values()),default=220);h=max((y+66 for x,y in coords.values()),default=86)
    edges='';nodes=''
    for k,a in by.items():
        x,y=coords[k]
        for d in a['depends_on']:
            if d['kind'] in coords:
                dx,dy=coords[d['kind']];edges+=f'<path d="M{dx+176} {dy+24} L{x} {y+24}" stroke="#8aa4bb" stroke-width="2" fill="none" marker-end="url(#a)"/>'
        nodes+=f'<rect x="{x}" y="{y}" width="176" height="48" rx="8" fill="#183b44" stroke="#64d8b5"/><text x="{x+88}" y="{y+29}" text-anchor="middle" fill="white" font-size="12">{e(k)}</text>'
    graph=f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="Recorded dependency graph"><defs><marker id="a" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto"><path d="M0 0L6 3L0 6" fill="#8aa4bb"/></marker></defs>{edges}{nodes}</svg>'
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';"><title>LIVO Nexus Reborn | Evidence</title><style>body{{background:#101923;color:#e3edf4;font:16px system-ui;margin:0}}main{{max-width:1050px;margin:auto;padding:28px}}h1{{font-size:34px;margin-bottom:4px}}h2{{margin-top:36px}}.tag{{color:#f4c77b}}.ok{{color:#64d8b5}}.bad{{color:#f4a59b}}table{{width:100%;border-collapse:collapse}}td,th{{text-align:left;border-bottom:1px solid #344452;padding:10px}}article{{background:#182632;padding:14px;border-radius:9px;margin:10px 0}}code{{overflow-wrap:anywhere;color:#9cd7cc}}svg{{width:100%;background:#182632;border-radius:10px}}.muted{{color:#9aabb9}}small{{color:#9aabb9}}</style><main><p class="tag">{e(v['mode'])} · OFFLINE EVIDENCE SNAPSHOT</p><h1>LIVO NEXUS REBORN</h1><p class="muted">Goal: {e(v['goal'])} · Recorded outcome: {'SUCCESS' if v['success'] else 'FAILED'} · Calls this invocation: {len(v['calls'])}</p><p>Blocked providers: {e(', '.join(v['blocked']) or 'none')}</p><small>Receipt metadata, not a cryptographically authenticated audit log or live database connection.</small><h2>Artifact lineage</h2>{graph}<h2>Execution trace (historical)</h2><table><thead><tr><th>#</th><th>Provider / artifact</th><th>Status</th></tr></thead><tbody>{traces}</tbody></table><h2>Evidence receipts</h2>{arts}<h2>Goal-scoped catalog</h2><table><thead><tr><th>Provider</th><th>Requires</th><th>Produces</th><th>Cost</th></tr></thead><tbody>{catalog}</tbody></table></main></html>'''.encode()
