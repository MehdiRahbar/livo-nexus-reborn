"""Recovery Arena: measured comparison of three recovery strategies on the bundled Release Guardian sample.

Every number comes from a real native execution in a throw-away Relate workspace (never the user's workspace):

* full_restart   - no memory, no in-run rerouting. A run stops at the first provider failure; the operator then
                   swaps in the known alternative and restarts the whole pipeline from scratch.
* fixed_fallback - a hard-coded pipeline with one pre-written single-step backup (rg_deps_packaging -> rg_deps_strict).
                   No reuse, no lineage. Failures without a pre-written backup stop the run.
* livo           - the graph-derived engine: in-run reroute over every trusted provider, Reuse of verified
                   artifacts after a change, and advisory recall that repairs only the runs whose receipts are affected.

The engine is the same for all three strategies; only the provider catalog, reuse and lineage differ, so the
comparison isolates the R³ features. Learning is disabled so one scenario cannot influence the next.
Strategies are restricted with the regular `excluded` execution policy; no test-only code path is used.
"""
import json
import shutil
import tempfile
import time
from pathlib import Path

ALTERNATIVES = {'rg_deps_packaging': ('rg_deps_strict',), 'rg_report_direct': ('rg_summarize', 'rg_render')}
FIXED_BACKUPS = ('rg_deps_strict',)
ALIAS = 'arena'
RESULT_NAME = 'arena.json'
_SAMPLE = Path(__file__).resolve().parents[2] / 'samples' / 'guardian' / 'acme-billing'


def _policy(excluded):
    return {'mode': 'auto', 'adaptive': True, 'max_calls': 20, 'max_units': 40, 'excluded': sorted(excluded)}


class _Bench:
    def __init__(self, st):
        self.st = st
        self.runs = []

    def run(self, *, excluded=(), fail=(), reuse=None):
        req = {'kind': 'guardian', 'input': ALIAS, 'fail': list(fail), 'controlled': bool(fail),
               'policy': _policy(excluded) if excluded else 'balanced'}
        if reuse:
            req['reuse'] = reuse
        t = time.perf_counter()
        r = self.st.guided.start(req, learn=False)
        ms = round((time.perf_counter() - t) * 1000)
        return self._record(r, ms)

    def repair(self, rid):
        from .api import repair
        t = time.perf_counter()
        r = repair(self.st, rid)
        return self._record(r, round((time.perf_counter() - t) * 1000))

    def _record(self, r, ms):
        v = r['view']
        out = {'run_id': v['run_id'], 'success': r['status'] == 'complete', 'error': v.get('error'), 'calls': list(v['calls']),
               'units': v['spent_units'], 'ms': ms, 'reused': list(v['r3']['reused']), 'blocked': list(v['blocked']),
               'report': r.get('report'), 'allowed': sorted(v['r3']['versions'])}
        self.runs.append(out['run_id'])
        return out

    def artifacts(self, rid):
        from ..relate_runs import RelateRunStore
        return RelateRunStore(self.st.registry, rid).load().artifacts


def _prefix(calls, blocked):
    """Calls an abort-on-first-failure pipeline makes: everything up to and including the first failed call."""
    for i, c in enumerate(calls):
        if c in blocked:
            return calls[:i + 1]
    return list(calls)


def _repeated(bench, prev_rid, rid, calls):
    """Calls in `rid` whose every output artifact is byte-identical (same digest) to the output in `prev_rid`."""
    before, after = bench.artifacts(prev_rid), bench.artifacts(rid)
    out = []
    for c in calls:
        produced = [k for k, a in after.items() if a.producer == c]
        if produced and all(k in before and before[k].digest == after[k].digest for k in produced):
            out.append(c)
    return out


def _strategy(name, *, calls, units, success, ms, repeated=None, note='', runs=1, basis='measured'):
    return {'strategy': name, 'success': success, 'calls': calls, 'units': units, 'repeated_work': repeated,
            'ms': ms, 'runs': runs, 'basis': basis, 'note': note}


def _full_restart_failure(bench, primary, everything, fail):
    """Abort at first failure, swap in the known alternative, restart from scratch; repeat until success."""
    known, total_calls, total_units, total_ms, attempts, done = set(), 0, 0, 0, [], None
    for _ in range(len(fail) + 1):
        allowed = (set(primary) - known) | {a for k in known for a in ALTERNATIVES.get(k, ())}
        r = bench.run(excluded=set(everything) - allowed, fail=[f for f in fail if f in allowed])
        cut = r['calls'] if r['success'] else _prefix(r['calls'], set(r['blocked']))
        attempts.append(len(cut)); total_calls += len(cut); total_units += _units(cut); total_ms += _pro(r, cut)
        if r['success']:
            done = r
            break
        first = next((c for c in cut if c in r['blocked']), None)
        if first is None or first not in ALTERNATIVES:
            break
        known.add(first)
    return done, total_calls, total_units, total_ms, attempts


def _units(calls):
    from ..manifest import ENTRIES
    return sum(ENTRIES[c]['cost'] for c in calls)


def _pro(r, cut):
    return round(r['ms'] * len(cut) / max(1, len(r['calls'])))


def _scenarios(bench, project):
    out = []
    # 1. Healthy run
    livo = bench.run()
    everything = livo['allowed']
    primary = list(livo['calls'])
    fixed_ex = set(everything) - set(primary) - set(FIXED_BACKUPS)
    full_ex = set(everything) - set(primary)
    fr = bench.run(excluded=full_ex)
    fx = bench.run(excluded=fixed_ex)
    out.append({'id': 'healthy', 'title': 'Healthy run', 'question': 'Does LIVO cost extra when nothing goes wrong?',
                'results': [_strategy('full_restart', calls=len(fr['calls']), units=fr['units'], success=fr['success'], ms=fr['ms']),
                            _strategy('fixed_fallback', calls=len(fx['calls']), units=fx['units'], success=fx['success'], ms=fx['ms']),
                            _strategy('livo', calls=len(livo['calls']), units=livo['units'], success=livo['success'], ms=livo['ms'])],
                'same_output': fr['report'] == livo['report'] == fx['report'],
                'finding': 'All strategies make the same calls; LIVO adds no overhead on the happy path.'
                if len(fr['calls']) == len(fx['calls']) == len(livo['calls']) else ''})
    reference = fr['report']

    # 2./3. Provider failures
    for sid, title, fail in (('failure_single', 'Dependency parser fails (backup pre-written)', ['rg_deps_packaging']),
                             ('failure_multi', 'Report builder fails (alternative is a two-step route)', ['rg_report_direct'])):
        done, c, u, ms, attempts = _full_restart_failure(bench, primary, everything, fail)
        fx = bench.run(excluded=fixed_ex, fail=fail)
        lv = bench.run(fail=fail)
        out.append({'id': sid, 'title': title, 'question': 'How much work does recovery cost?',
                    'results': [_strategy('full_restart', calls=c, units=u, success=done is not None, ms=ms, runs=len(attempts),
                                          basis='measured runs; aborted attempts counted up to the first failed call (time pro-rated)',
                                          note=f'attempt call counts: {attempts}'),
                                _strategy('fixed_fallback', calls=len(fx['calls']), units=fx['units'], success=fx['success'], ms=fx['ms'],
                                          note='' if fx['success'] else 'no pre-written backup: ' + (fx['error'] or '')),
                                _strategy('livo', calls=len(lv['calls']), units=lv['units'], success=lv['success'], ms=lv['ms'],
                                          note='rerouted in-run via ' + ', '.join(sorted(set(lv['calls']) - set(primary))))],
                    'same_output': lv['success'] and lv['report'] == reference and (not done or done['report'] == reference),
                    'finding': ''})

    # 4. Single-file change
    base = bench.run()
    notices = project / 'THIRD_PARTY_NOTICES.md'
    notices.write_text(notices.read_text(encoding='utf-8') + '| httpx | 0.27.2 | BSD-3-Clause |\n', encoding='utf-8', newline='\n')
    fr = bench.run(excluded=full_ex)
    fx = bench.run(excluded=fixed_ex)
    lv = bench.run(reuse=base['run_id'])  # reuse the run made before the change
    rep = _repeated(bench, base['run_id'], fr['run_id'], fr['calls'])
    out.append({'id': 'file_change', 'title': 'One file changed (third-party notices fixed)', 'question': 'Is unchanged work repeated?',
                'results': [_strategy('full_restart', calls=len(fr['calls']), units=fr['units'], success=fr['success'], ms=fr['ms'], repeated=len(rep)),
                            _strategy('fixed_fallback', calls=len(fx['calls']), units=fx['units'], success=fx['success'], ms=fx['ms'],
                                      repeated=len(_repeated(bench, base['run_id'], fx['run_id'], fx['calls']))),
                            _strategy('livo', calls=len(lv['calls']), units=lv['units'], success=lv['success'], ms=lv['ms'],
                                      repeated=len(_repeated(bench, base['run_id'], lv['run_id'], lv['calls'])),
                                      note=f"reused {len(lv['reused'])} verified artifacts")],
                'same_output': lv['report'] == fr['report'] == fx['report'], 'repeated_providers_full_restart': rep, 'finding': ''})

    # 5. Advisory recall
    from . import provenance
    conn = bench.st.registry.conn
    verified = [r['id'] for r in conn.execute('MATCH (r:RunRecord) WHERE r.success = true RETURN r.id AS id').fetchall()]
    provenance.publish_advisory(conn, 'rg_deps_packaging', '1.0.0', 'Recovery Arena: simulated advisory')
    affected = [r['id'] for r in provenance.affected_runs(conn, 'rg_deps_packaging', '1.0.0')]
    one = bench.run()  # what one blind re-run costs once the advisory is known (planner avoids the advised provider)
    rep_calls = rep_units = rep_ms = 0
    ok = same = True
    for rid in affected:
        r = bench.repair(rid)
        rep_calls += len(r['calls']); rep_units += r['units']; rep_ms += r['ms']; ok = ok and r['success']
        same = same and r['report'] == one['report']
    still_trusted = sum(1 for rid in verified if rid not in affected and provenance.run_trust(conn, rid)['status'] == provenance.TRUSTED)
    blind = _strategy('full_restart', calls=len(one['calls']) * len(verified), units=one['units'] * len(verified), success=one['success'],
                      ms=one['ms'] * len(verified), runs=len(verified), basis=f'{len(verified)} verified runs x one measured re-run',
                      note='no lineage: every verified result must be redone or trusted blindly')
    out.append({'id': 'recall', 'title': 'Advisory published for rg_deps_packaging 1.0.0', 'question': 'Which past results must be redone?',
                'results': [blind, dict(blind, strategy='fixed_fallback'),
                            _strategy('livo', calls=rep_calls, units=rep_units, success=ok, ms=rep_ms, runs=len(affected),
                                      basis='measured repairs of the affected runs only',
                                      note=f'{len(affected)} of {len(verified)} verified runs affected; {still_trusted} unaffected runs stay trusted')],
                'verified_runs': len(verified), 'affected_runs': len(affected), 'unaffected_still_trusted': still_trusted,
                'same_output': same, 'finding': ''})

    for s in out:
        if not s['finding']:
            r = {x['strategy']: x for x in s['results']}
            lv, fr = r['livo'], r['full_restart']
            parts = [f"LIVO {lv['calls']} calls vs full restart {fr['calls']}"]
            if not r['fixed_fallback']['success']:
                parts.append('fixed fallback could not finish')
            s['finding'] = '; '.join(parts) + '.'
    return out


def run_arena(st=None, keep=None):
    """Run all scenarios in a private temporary native workspace; save and return the result."""
    from ..guardian.capture import validate_project
    from ..studio import Studio
    tmp = Path(tempfile.mkdtemp(prefix='livo-arena-'))
    started = time.time()
    try:
        project = tmp / 'project'
        shutil.copytree(_SAMPLE, project)
        bench_st = Studio(tmp / 'ws', 'relate', seed=True, projects={ALIAS: validate_project(ALIAS, project)})
        try:
            scen = _scenarios(_Bench(bench_st), project)
        finally:
            bench_st.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    totals = {}
    for s in scen:
        for r in s['results']:
            t = totals.setdefault(r['strategy'], {'calls': 0, 'units': 0, 'failed_scenarios': 0})
            t['calls'] += r['calls']; t['units'] += r['units']; t['failed_scenarios'] += 0 if r['success'] else 1
    result = {'schema': 'livo-recovery-arena-v1', 'generated_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(started)),
              'duration_s': round(time.time() - started, 1), 'project': 'bundled acme-billing sample (private temporary copy)',
              'strategies': {'full_restart': 'No memory; stop at first failure, swap in the alternative, restart from scratch.',
                             'fixed_fallback': 'Hard-coded pipeline with one pre-written backup (dependency parser). No reuse or lineage.',
                             'livo': 'Graph-derived reroute, Reuse of verified artifacts, advisory recall of affected runs only.'},
              'scenarios': scen, 'totals': totals, 'all_outputs_match': all(s['same_output'] for s in scen)}
    target = keep or (st.root / RESULT_NAME if st is not None else None)
    if target is not None:
        Path(target).write_text(json.dumps(result, indent=1), encoding='utf-8')
    return result


def last_result(st=None):
    p = st.root / RESULT_NAME if st is not None else None
    if p is None or not p.is_file():
        return {'available': False}
    return dict(json.loads(p.read_text(encoding='utf-8')), available=True)
