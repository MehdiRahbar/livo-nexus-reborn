"""Cross-run provenance, trust, recall and reuse seeding on native Relate (contract `r3-contract-1`)."""
import json
import time
import uuid
from hashlib import sha256

from ..checkpoint import Checkpoint
from ..manifest import CONTRACT_VERSION, VERSIONS
from . import MAX_DEPTH, require_run_id

VERIFIER_VERSIONS = {'rg': 'guardian-verify-1', 'default': 'file-verify-2'}
TRUSTED, STALE, LEGACY, NOT_VERIFIED, DELETED = 'trusted', 'stale', 'legacy_unknown', 'not_verified', 'deleted'


def verifier_version(producer):
    return VERIFIER_VERSIONS['rg' if producer.startswith('rg_') else 'default']


def receipt_id(kind, digest, producer, version, inputs):
    return sha256(json.dumps([CONTRACT_VERSION, kind, digest, producer, version, verifier_version(producer), sorted(inputs)],
                             separators=(',', ':')).encode()).hexdigest()


def receipts_for(state):
    """Compute stable receipt identities for every artifact of a checkpoint (dependency order)."""
    arts = state.artifacts
    rid = {}

    def visit(k, stack):
        if k in rid:
            return rid[k][0]
        if k in stack:
            return None  # cycle guard; checkpoints are DAGs by construction
        a = arts[k]
        deps = []
        for dk, dd in a.inputs:
            src = arts.get(dk)
            if src is not None and src.digest == dd:
                r = visit(dk, stack | {k})
                if r:
                    deps.append((dk, r))
        version = 'input' if a.producer == 'input' else VERSIONS.get(a.producer, 'unknown')
        rid[k] = (receipt_id(k, a.digest, a.producer, version, deps), version, deps)
        return rid[k][0]

    for k in sorted(arts):
        visit(k, frozenset())
    return rid


def record_run(conn, run_id, *, mission, alias, goal, success, profile, policy, state, calls, reused_from=None, repairs=None):
    """Append-only provenance write for one finished (or stopped) run. One transaction."""
    require_run_id(run_id)
    rids = receipts_for(state)
    computed = set(calls)
    now = int(time.time() * 1000)
    conn.autocommit = False
    try:
        conn.execute('MERGE (r:RunRecord {id:$id}) SET r.mission=$mission, r.alias=$alias, r.goal=$goal, r.success=$success, r.profile=$profile, '
                     'r.policy=$policy, r.finished=$now, r.contract=$contract, r.deleted=false',
                     {'id': run_id, 'mission': mission, 'alias': alias or '', 'goal': goal, 'success': bool(success), 'profile': profile,
                      'policy': policy, 'now': now, 'contract': CONTRACT_VERSION})
        for kind, (rec, version, deps) in sorted(rids.items()):
            a = state.artifacts[kind]
            conn.execute('MERGE (x:Receipt {id:$id}) ON CREATE SET x.kind=$kind, x.digest=$digest, x.producer=$producer, x.version=$version, '
                         'x.contract=$contract, x.verifier=$verifier, x.created=$now',
                         {'id': rec, 'kind': kind, 'digest': a.digest, 'producer': a.producer, 'version': version,
                          'contract': CONTRACT_VERSION, 'verifier': verifier_version(a.producer), 'now': now})
            mode = 'input' if a.producer == 'input' else ('computed' if a.producer in computed else 'reused')
            conn.execute('MATCH (r:RunRecord {id:$run}),(x:Receipt {id:$id}) MERGE (r)-[u:USED {kind:$kind}]->(x) SET u.mode=$mode',
                         {'run': run_id, 'id': rec, 'kind': kind, 'mode': mode})
            if a.producer != 'input':
                key = f'{a.producer}@{version}'
                conn.execute('MERGE (pv:ProviderVersion {key:$key}) ON CREATE SET pv.tool=$tool, pv.version=$version', {'key': key, 'tool': a.producer, 'version': version})
                conn.execute('MATCH (x:Receipt {id:$id}),(pv:ProviderVersion {key:$key}) MERGE (x)-[:PRODUCED_BY]->(pv)', {'id': rec, 'key': key})
            for dk, drec in deps:
                conn.execute('MATCH (x:Receipt {id:$a}),(y:Receipt {id:$b}) MERGE (x)-[:DEPENDS_ON {kind:$k}]->(y)', {'a': rec, 'b': drec, 'k': dk})
        if success and goal in rids:
            conn.execute('MATCH (r:RunRecord {id:$run}),(x:Receipt {id:$id}) MERGE (r)-[:PRODUCED_RESULT]->(x) SET r.goal_receipt=$id',
                         {'run': run_id, 'id': rids[goal][0]})
        if reused_from:
            conn.execute('MERGE (s:RunRecord {id:$src}) WITH s MATCH (r:RunRecord {id:$run}) MERGE (r)-[:REUSED_FROM]->(s)', {'src': reused_from, 'run': run_id})
        if repairs:
            conn.execute('MATCH (r:RunRecord {id:$run}),(s:RunRecord {id:$src}) MERGE (r)-[:REPAIRS]->(s)', {'src': repairs, 'run': run_id})
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.autocommit = True
    return {k: v[0] for k, v in rids.items()}


# ---------------- advisories ----------------
def active_advisories(conn):
    rows = conn.execute('MATCH (pv:ProviderVersion)-[:HAS_ADVISORY]->(a:Advisory) WHERE a.active = true '
                        'RETURN a.id AS id, pv.tool AS tool, pv.version AS version, a.reason AS reason, a.created AS created ORDER BY created').fetchall()
    return [dict(r) for r in rows]


def advised_tools(conn):
    """Tool ids whose *current* implementation version has an active advisory (excluded from new routes)."""
    return {a['tool'] for a in active_advisories(conn) if VERSIONS.get(a['tool']) == a['version']}


def affected_receipts(conn, tool, version):
    key = f'{tool}@{version}'
    rows = conn.execute(f'MATCH (pv:ProviderVersion {{key:$key}})<-[:PRODUCED_BY]-(x:Receipt) MATCH (d:Receipt)-[:DEPENDS_ON*0..{MAX_DEPTH}]->(x) '
                        'RETURN DISTINCT d.id AS id', {'key': key}).fetchall()
    return sorted(r['id'] for r in rows)


def affected_runs(conn, tool, version):
    ids = affected_receipts(conn, tool, version)
    if not ids:
        return []
    rows = conn.execute('MATCH (r:RunRecord)-[:PRODUCED_RESULT]->(g:Receipt) WHERE g.id IN $ids AND coalesce(r.deleted,false) = false '
                        'RETURN DISTINCT r.id AS id, r.mission AS mission, r.alias AS alias, r.finished AS finished ORDER BY finished', {'ids': ids}).fetchall()
    return [dict(r) for r in rows]


def publish_advisory(conn, tool, version, reason):
    if tool not in VERSIONS:
        raise ValueError('advisories can only target trusted manifest providers')
    if not isinstance(version, str) or not 0 < len(version) <= 32:
        raise ValueError('invalid provider version')
    if not isinstance(reason, str) or not 3 <= len(reason.strip()) <= 240:
        raise ValueError('advisory reason must be 3-240 characters')
    key = f'{tool}@{version}'
    existing = conn.execute('MATCH (pv:ProviderVersion {key:$key})-[:HAS_ADVISORY]->(a:Advisory) WHERE a.active = true RETURN a.id AS id', {'key': key}).fetchall()
    if existing:
        return {'advisory_id': existing[0]['id'], 'duplicate': True, 'affected_runs': [r['id'] for r in affected_runs(conn, tool, version)]}
    aid = uuid.uuid4().hex
    runs = affected_runs(conn, tool, version)
    conn.autocommit = False
    try:
        conn.execute('MERGE (pv:ProviderVersion {key:$key}) ON CREATE SET pv.tool=$tool, pv.version=$version', {'key': key, 'tool': tool, 'version': version})
        conn.execute('MATCH (pv:ProviderVersion {key:$key}) CREATE (pv)-[:HAS_ADVISORY]->(:Advisory {id:$id, tool:$tool, version:$version, reason:$reason, created:$now, active:true})',
                     {'key': key, 'id': aid, 'tool': tool, 'version': version, 'reason': reason.strip(), 'now': int(time.time() * 1000)})
        for r in runs:
            conn.execute('MATCH (a:Advisory {id:$id}),(r:RunRecord {id:$run}) MERGE (a)-[:AFFECTS]->(r)', {'id': aid, 'run': r['id']})
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.autocommit = True
    return {'advisory_id': aid, 'duplicate': False, 'affected_runs': [r['id'] for r in runs]}


def withdraw_advisory(conn, advisory_id):
    if not isinstance(advisory_id, str) or len(advisory_id) != 32:
        raise ValueError('invalid advisory id')
    rows = conn.execute('MATCH (a:Advisory {id:$id}) SET a.active=false, a.withdrawn=$now RETURN a.id AS id', {'id': advisory_id, 'now': int(time.time() * 1000)}).fetchall()
    if not rows:
        raise ValueError('unknown advisory')
    return {'advisory_id': advisory_id, 'active': False}


# ---------------- trust ----------------
def run_trust(conn, run_id):
    require_run_id(run_id)
    rows = conn.execute('MATCH (r:RunRecord {id:$id}) RETURN r.success AS success, r.goal_receipt AS goal, r.deleted AS deleted, r.forgotten AS forgotten, '
                        'r.mission AS mission, r.alias AS alias', {'id': run_id}).fetchall()
    if not rows:
        return {'status': LEGACY, 'label': 'Not traceable', 'explanation': 'This run predates versioned provenance; its trust cannot be evaluated.', 'advisories': [], 'path': []}
    r = rows[0]
    base = {'mission': r['mission'], 'project': r['alias'] or None, 'forgotten': bool(r['forgotten'])}
    if r['deleted']:
        return dict(base, status=DELETED, label='Deleted', explanation='Run evidence was deleted by the operator.', advisories=[], path=[])
    if not r['success'] or not r['goal']:
        return dict(base, status=NOT_VERIFIED, label='No verified result', explanation='The run stopped without a verified result.', advisories=[], path=[])
    hits = conn.execute(f'MATCH (g:Receipt {{id:$g}})-[:DEPENDS_ON*0..{MAX_DEPTH}]->(x:Receipt)-[:PRODUCED_BY]->(pv:ProviderVersion)-[:HAS_ADVISORY]->(a:Advisory) '
                        'WHERE a.active = true RETURN DISTINCT x.kind AS kind, pv.key AS provider, a.id AS advisory, a.reason AS reason', {'g': r['goal']}).fetchall()
    if not hits:
        return dict(base, status=TRUSTED, label='Trusted', explanation='No active advisory affects any receipt in this result\'s lineage.', advisories=[], path=[], goal_receipt=r['goal'])
    hits = [dict(h) for h in hits]
    rep = conn.execute('MATCH (n:RunRecord)-[:REPAIRS]->(:RunRecord {id:$id}) WHERE n.success = true RETURN n.id AS id ORDER BY n.finished DESC', {'id': run_id}).fetchall()
    return dict(base, status=STALE, label='Under recall review',
                explanation='Result depends on ' + ', '.join(sorted({h['provider'] for h in hits})) + ' which has an active advisory: ' + '; '.join(sorted({h['reason'] for h in hits})),
                advisories=sorted({h['advisory'] for h in hits}), path=sorted({f"{h['kind']} <- {h['provider']}" for h in hits}),
                repaired_by=[x['id'] for x in rep], goal_receipt=r['goal'])


def trust_many(conn, run_ids):
    return {rid: run_trust(conn, rid)['status'] for rid in run_ids}


# ---------------- reuse ----------------
def latest_source(conn, mission, alias, profile, exclude=None):
    rows = conn.execute('MATCH (r:RunRecord {mission:$m, profile:$p}) WHERE r.alias = $a AND coalesce(r.deleted,false) = false AND coalesce(r.forgotten,false) = false '
                        'RETURN r.id AS id, r.finished AS f ORDER BY f DESC', {'m': mission, 'a': alias or '', 'p': profile}).fetchall()
    for row in rows:
        if row['id'] != exclude:
            return row['id']
    return None


def source_versions(conn, run_id):
    rows = conn.execute('MATCH (:RunRecord {id:$id})-[u:USED]->(x:Receipt) RETURN u.kind AS kind, x.producer AS producer, x.version AS version, x.digest AS digest',
                        {'id': run_id}).fetchall()
    return {r['kind']: (r['producer'], r['version'], r['digest']) for r in rows}


def seed_state(conn, source_run, source_state, excluded_tools=()):
    """Checkpoint for a new run: source artifacts whose receipts match current provider versions.
    Blocked set and trace are never carried over. DurableEngine re-validates every seeded artifact
    against the new roots, the current catalog and the independent verifier before reuse."""
    meta = source_versions(conn, source_run)
    keep = {}
    dropped = []
    for k, a in source_state.artifacts.items():
        m = meta.get(k)
        if m is None or m[2] != a.digest or not a.intact():
            dropped.append([k, 'no matching receipt']); continue
        if a.producer != 'input' and (VERSIONS.get(a.producer) != m[1] or a.producer in excluded_tools):
            dropped.append([k, 'provider version changed or under advisory']); continue
        keep[k] = a
    return Checkpoint(keep, set(), [], source_state.scope), dropped


def mark_forgotten(conn, run_id):
    conn.execute('MATCH (r:RunRecord {id:$id}) SET r.forgotten=true', {'id': run_id})


def mark_deleted(conn, run_id):
    conn.autocommit = False
    try:
        conn.execute('MATCH (r:RunRecord {id:$id}) SET r.deleted=true', {'id': run_id})
        conn.execute('MATCH (r:RunRecord {id:$id})-[u:USED]->() DELETE u', {'id': run_id})
        conn.execute('MATCH (r:RunRecord {id:$id})-[p:PRODUCED_RESULT]->() DELETE p', {'id': run_id})
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.autocommit = True


def lineage(conn, run_id):
    """Receipt lineage (for Route Map / MCP explanations): nodes and DEPENDS_ON edges of one run."""
    require_run_id(run_id)
    nodes = conn.execute('MATCH (:RunRecord {id:$id})-[u:USED]->(x:Receipt) RETURN x.id AS id, u.kind AS kind, u.mode AS mode, x.producer AS producer, x.version AS version, x.digest AS digest',
                         {'id': run_id}).fetchall()
    ids = [n['id'] for n in nodes]
    edges = conn.execute('MATCH (a:Receipt)-[d:DEPENDS_ON]->(b:Receipt) WHERE a.id IN $ids AND b.id IN $ids RETURN a.id AS src, b.id AS dst, d.kind AS kind', {'ids': ids}).fetchall() if ids else []
    src = conn.execute('MATCH (:RunRecord {id:$id})-[:REUSED_FROM]->(s:RunRecord) RETURN s.id AS id', {'id': run_id}).fetchall()
    return {'receipts': [dict(n) for n in nodes], 'edges': [dict(e) for e in edges], 'reused_from': src[0]['id'] if src else None}
