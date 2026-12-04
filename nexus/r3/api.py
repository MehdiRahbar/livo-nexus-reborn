"""HTTP/MCP-facing R³ operations. Every function here runs on the Studio owner thread."""
import hashlib
import json
import re
import time

from .. import studio_exports
from ..run_view import load
from . import fragility, graph_lab, provenance, require_run_id, trust_center
from .missions import mission_goal, mission_list

PRESETS = ('balanced', 'guided', 'economy')
REQ_ID = re.compile(r'^[A-Za-z0-9_.:-]{1,64}$')


def _need_relate(st):
    if st.mode != 'relate':
        raise ValueError('This feature requires the native Relate workspace.')
    return st.registry.conn


def _only(req, keys, name):
    if not isinstance(req, dict) or set(req) != set(keys):
        raise ValueError('invalid ' + name + ' request')
    return req


def annotate_history(st, runs):
    if st.mode != 'relate' or not runs:
        return runs
    conn = st.registry.conn
    for r in runs:
        t = provenance.run_trust(conn, r['run_id'])
        r['trust'] = t['status']
        r['trust_label'] = t['label']
        if t['status'] == provenance.STALE:
            r['exportable'] = False
            r['status_kind'], r['status_label'] = 'stale', 'Under recall review'
            r['status_reason'] = t['explanation']
    return runs


def gate_inspect(st, rid, res):
    if st.mode != 'relate':
        return res
    t = provenance.run_trust(st.registry.conn, rid)
    res['trust'] = t
    if t['status'] == provenance.STALE:
        res['report'] = None
        res['status_kind'], res['status_label'], res['status_reason'] = 'stale', 'Under recall review', t['explanation']
    return res


def route(st, rid):
    require_run_id(rid)
    folder = st.root / rid
    v = load(folder / 'view.json')
    out = {'view': v, 'trust': None, 'lineage': None, 'advisories': []}
    if st.mode == 'relate':
        conn = st.registry.conn
        out['trust'] = provenance.run_trust(conn, rid)
        out['lineage'] = provenance.lineage(conn, rid)
        out['advisories'] = provenance.active_advisories(conn)
    return out


def fragility_for(st, mission, policy):
    conn = _need_relate(st)
    from ..guided import policy_budget
    if mission not in ('guardian', 'csv', 'text', 'config'):
        raise ValueError('unknown mission')
    pol = policy_budget(mission, policy)
    rows = graph_lab.graph_tools(conn)
    result, ignored = graph_lab.mission_view(rows, provenance.advised_tools(conn), mission, pol.excluded, pol.max_units)
    result['ignored'] = [list(x) for x in ignored]
    result['mission'] = mission
    return result


def recall_state(st):
    conn = _need_relate(st)
    adv = provenance.active_advisories(conn)
    for a in adv:
        a['affected_runs'] = provenance.affected_runs(conn, a['tool'], a['version'])
        a['affected_receipts'] = len(provenance.affected_receipts(conn, a['tool'], a['version']))
        for r in a['affected_runs']:
            t = provenance.run_trust(conn, r['id'])
            r['repaired_by'] = t.get('repaired_by', [])
    total = conn.execute('MATCH (r:RunRecord) WHERE r.success = true AND coalesce(r.deleted,false) = false RETURN count(r) AS n').fetchall()[0]['n']
    affected = {r['id'] for a in adv for r in a['affected_runs']}
    versions = conn.execute('MATCH (pv:ProviderVersion) OPTIONAL MATCH (pv)<-[:PRODUCED_BY]-(x:Receipt) RETURN pv.tool AS tool, pv.version AS version, count(x) AS receipts ORDER BY tool').fetchall()
    return {'advisories': adv, 'verified_runs': total, 'affected_run_count': len(affected), 'unaffected_run_count': total - len(affected),
            'provider_versions': [dict(v) for v in versions]}


def repair(st, rid):
    conn = _need_relate(st)
    require_run_id(rid)
    t = provenance.run_trust(conn, rid)
    if t['status'] != provenance.STALE:
        raise ValueError('Only results under recall review can be repaired.')
    rec = conn.execute('MATCH (r:RunRecord {id:$id}) RETURN r.mission AS mission, r.alias AS alias, r.profile AS profile, r.policy AS policy, r.forgotten AS forgotten', {'id': rid}).fetchall()[0]
    if rec['forgotten']:
        raise ValueError('The input of this run was forgotten; start a new mission instead.')
    if rec['mission'] == 'guardian':
        inp = rec['alias']
    else:
        from ..file_workflow import KINDS
        from ..relate_runs import RelateRunStore
        root = KINDS[rec['mission']][0]
        a = RelateRunStore(st.registry, rid).load().artifacts.get(root)
        if a is None or not a.intact():
            raise ValueError('The stored input of this run is unavailable; start a new mission instead.')
        inp = a.data.decode('utf-8')
    policy = rec['policy'] if rec['policy'] in PRESETS else 'balanced'
    return st.guided.start({'kind': rec['mission'], 'input': inp, 'fail': [], 'controlled': rec['profile'] == 'controlled-studio-v1', 'policy': policy, 'repairs': rid})


def ui(server, path, req):
    st = server.studio
    if path == '/api/missions':
        if req != {}:
            raise ValueError('invalid missions request')
        return {'missions': mission_list(st)}
    if path == '/api/route':
        _only(req, {'run_id'}, 'route')
        return route(st, req['run_id'])
    if path == '/api/fragility':
        _only(req, {'mission', 'policy'}, 'fragility')
        return fragility_for(st, req['mission'], req['policy'])
    if path == '/api/lab/state':
        _need_relate(st)
        if req != {}:
            raise ValueError('invalid lab request')
        return graph_lab.state(st)
    if path == '/api/lab/preview':
        _need_relate(st); _only(req, {'changes'}, 'lab preview')
        return graph_lab.preview(st, req['changes'])
    if path == '/api/lab/apply':
        _need_relate(st); _only(req, {'changes'}, 'lab apply')
        return graph_lab.apply(st, req['changes'])
    if path == '/api/recall/state':
        if req != {}:
            raise ValueError('invalid recall request')
        return recall_state(st)
    if path == '/api/recall/advisory':
        conn = _need_relate(st); _only(req, {'tool', 'version', 'reason'}, 'advisory')
        return provenance.publish_advisory(conn, req['tool'], req['version'], req['reason'])
    if path == '/api/recall/withdraw':
        conn = _need_relate(st); _only(req, {'advisory_id'}, 'withdraw')
        return provenance.withdraw_advisory(conn, req['advisory_id'])
    if path == '/api/recall/repair':
        _only(req, {'run_id'}, 'repair')
        return repair(st, req['run_id'])
    if path == '/api/trust/inventory':
        if req != {}:
            raise ValueError('invalid inventory request')
        return trust_center.inventory(st)
    if path == '/api/trust/forget':
        _only(req, {'run_id'}, 'forget')
        return trust_center.forget_input(st, req['run_id'])
    if path == '/api/trust/delete':
        _only(req, {'run_id'}, 'delete')
        return trust_center.delete_run(st, req['run_id'])
    if path == '/api/arena/run':
        _need_relate(st)
        if req != {}:
            raise ValueError('invalid arena request')
        from .arena import run_arena
        return run_arena(st)
    if path == '/api/arena/last':
        if req != {}:
            raise ValueError('invalid arena request')
        from .arena import last_result
        return last_result(st)
    raise ValueError('unknown endpoint')


# ---------------- agent (MCP) surface ----------------
def _agent_status(st, rid):
    require_run_id(rid)
    status, _ = st.guided.mail.get(rid)
    vpath = st.root / rid / 'view.json'
    if status == 'pending':
        return {'run_id': rid, 'status': 'awaiting_human_approval', 'approval': {'required': True, 'where': 'Approvals view of the LIVO UI (a human must decide; agents cannot approve)'}}
    if status == 'executing' or (status is None and not vpath.exists()):
        return {'run_id': rid, 'status': 'interrupted_or_running' if status else 'unknown'}
    v = load(vpath)
    t = provenance.run_trust(st.registry.conn, rid) if st.mode == 'relate' else None
    r3 = v.get('r3') or {}
    return {'run_id': rid, 'status': 'complete' if v['success'] else 'stopped', 'mission': r3.get('mission'), 'project': r3.get('project'),
            'error': v.get('error'), 'calls': len(v['calls']), 'reused_artifacts': len(r3.get('reused', [])), 'recomputed_providers': r3.get('recomputed', []),
            'blocked_providers': v['blocked'], 'trust': t}


def agent(server, path, req):
    st = server.studio
    if path == '/api/agent/missions':
        if req != {}:
            raise ValueError('invalid request')
        return {'missions': [{k: m[k] for k in ('id', 'title', 'tagline', 'input', 'description', 'projects')} for m in mission_list(st)],
                'policies': list(PRESETS), 'note': 'Guided missions pause for a human decision in the LIVO UI. Agents cannot approve, inject faults or edit the graph.'}
    if path == '/api/agent/submit':
        conn = _need_relate(st)
        if not isinstance(req, dict) or not {'mission', 'policy', 'request_id'} <= set(req) or not set(req) <= {'mission', 'policy', 'request_id', 'input', 'project'}:
            raise ValueError('submit requires mission, policy, request_id and input or project')
        m, pol, key = req['mission'], req['policy'], req['request_id']
        if not isinstance(key, str) or not REQ_ID.fullmatch(key):
            raise ValueError('request_id must be 1-64 characters [A-Za-z0-9_.:-]')
        if pol not in PRESETS:
            raise ValueError('policy must be balanced, guided or economy')
        if m == 'guardian':
            if 'project' not in req or 'input' in req:
                raise ValueError('guardian missions take a project alias, not input text')
            inp = req['project']
        elif m in ('csv', 'text', 'config'):
            if 'input' not in req or 'project' in req or not isinstance(req['input'], str):
                raise ValueError('this mission takes input text')
            inp = req['input']
        else:
            raise ValueError('unknown mission')
        digest = hashlib.sha256(json.dumps([m, pol, inp], sort_keys=True).encode()).hexdigest()
        prior = conn.execute('MATCH (q:AgentRequest {key:$k}) RETURN q.run AS run, q.digest AS digest', {'k': key}).fetchall()
        if prior:
            if prior[0]['digest'] != digest:
                raise ValueError('request_id was already used for a different mission request')
            return dict(_agent_status(st, prior[0]['run']), duplicate=True)
        r = st.guided.start({'kind': m, 'input': inp, 'fail': [], 'controlled': False, 'policy': pol, 'origin': 'agent', **({'reuse': 'latest'} if m == 'guardian' else {})})
        rid = r['view']['run_id']
        conn.execute('CREATE (:AgentRequest {key:$k, run:$r, digest:$d, at:$at})', {'k': key, 'r': rid, 'd': digest, 'at': int(time.time() * 1000)})
        return dict(_agent_status(st, rid), duplicate=False)
    if path == '/api/agent/status':
        _only(req, {'run_id'}, 'status')
        return _agent_status(st, req['run_id'])
    if path == '/api/agent/result':
        _only(req, {'run_id'}, 'result')
        s = _agent_status(st, req['run_id'])
        if s['status'] != 'complete':
            return {'run_id': req['run_id'], 'available': False, 'reason': f"no verified result (status: {s['status']})", 'status': s}
        if s['trust'] and s['trust']['status'] != provenance.TRUSTED:
            return {'run_id': req['run_id'], 'available': False, 'reason': 'result is not currently trusted: ' + s['trust']['explanation'], 'status': s}
        res = studio_exports.inspect_run(st.root, req['run_id'])
        if res['tampered'] or res['report'] is None:
            return {'run_id': req['run_id'], 'available': False, 'reason': 'report failed integrity verification', 'status': s}
        return {'run_id': req['run_id'], 'available': True, 'report_html': res['report'], 'sha256': hashlib.sha256(res['report'].encode()).hexdigest(), 'trust': s['trust']}
    if path == '/api/agent/trust':
        _only(req, {'run_id'}, 'trust')
        conn = _need_relate(st)
        t = provenance.run_trust(conn, req['run_id'])
        lin = provenance.lineage(conn, req['run_id']) if t['status'] != provenance.LEGACY else None
        t['lineage_summary'] = None if not lin else {
            'receipts': len(lin['receipts']), 'reused_from': lin['reused_from'],
            'providers': sorted({f"{r['producer']}@{r['version']}" for r in lin['receipts'] if r['producer'] != 'input'})}
        return t
    raise ValueError('unknown agent endpoint')
