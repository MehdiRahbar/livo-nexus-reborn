"""Independent verification for Release Guardian artifacts (`guardian-verify-1`).

* rg_deps_*        : cross-checked against the *other* parser implementation (packaging vs strict grammar).
* rg_scan_secrets* : cross-checked against the *other* scanner; output must not contain any raw matched value.
* rg_summarize / rg_report_direct : the verdict is re-derived here with separate code, then re-rendered.
* branch checks    : re-derived from the same declared rules plus schema and consistency invariants
                     (status == worst item status, paths limited to captured files). This is a determinism and
                     consistency check, not a second independent rule implementation; see INTERFACE_CONTRACTS.md.
"""
from . import BRANCHES, FINDING_KINDS, canon
from . import checks, deps, report, secrets_scan
from .capture import files_of

_RANK = ('FAIL', 'UNKNOWN', 'WARN', 'PASS')
_VERDICT = ('NOT READY', 'INCOMPLETE EVIDENCE', 'READY WITH WARNINGS', 'READY')


def _finding_ok(b, branch, allowed_paths=None):
    f = canon.loads(b)
    if f.get('contract') != checks.CONTRACT or f.get('branch') != branch or not isinstance(f.get('items'), list) or not f['items']:
        return False
    sts = [i['status'] for i in f['items']]
    if any(s not in _RANK for s in sts) or f['status'] != _RANK[min(_RANK.index(s) for s in sts)]:
        return False
    if allowed_paths is not None and any(i['path'] is not None and i['path'] not in allowed_paths for i in f['items']):
        return False
    return True


def _independent_summary(d):
    cap = canon.loads(d['rg_capture'])
    worst_idx = 3
    branches, issues = [], []
    for b, kind in zip(sorted(BRANCHES, key=BRANCHES.index), [report.FINDING_FOR[x] for x in BRANCHES]):
        f = canon.loads(d[kind])
        c = {'PASS': 0, 'WARN': 0, 'FAIL': 0, 'UNKNOWN': 0}
        for i in f['items']:
            c[i['status']] += 1
            if i['status'] != 'PASS':
                issues.append(dict(i, branch=b))
        idx = min((_RANK.index(s) for s, n in c.items() if n), default=1)
        worst_idx = min(worst_idx, idx)
        branches.append({'branch': b, 'status': _RANK[idx], 'counts': c})
    return canon.dumps({'contract': report.CONTRACT, 'project': cap['project'], 'verdict': _VERDICT[worst_idx], 'status': _RANK[worst_idx],
                        'branches': branches, 'issues': issues, 'capture': cap['totals'], 'skipped': cap['skipped'][:100]})


def verify(tool_id, b, d):
    """d: kind -> bytes of declared dependencies. Returns True only for a verified output."""
    if tool_id == 'rg_deps_packaging':
        return b == deps.run_strict(d['rg_manifests'])
    if tool_id == 'rg_deps_strict':
        return b == deps.run_packaging(d['rg_manifests'])
    if tool_id in ('rg_scan_secrets', 'rg_scan_secrets_lines'):
        other = secrets_scan.run_lines if tool_id == 'rg_scan_secrets' else secrets_scan.run_primary
        if b != other(d['rg_texts']):
            return False
        text = b.decode('ascii')
        return not any(v in text for v in secrets_scan.leaked_values(files_of(d['rg_texts'])))
    if tool_id == 'rg_check_deps':
        return _finding_ok(b, 'deps') and b == checks.check_deps(d['rg_deps'])
    if tool_id == 'rg_check_license':
        return _finding_ok(b, 'license', set(files_of(d['rg_licenses']))) and b == checks.check_license(d['rg_licenses'], d['rg_deps'])
    if tool_id == 'rg_check_readme':
        return _finding_ok(b, 'readme', set(files_of(d['rg_readmes']))) and b == checks.check_readme(d['rg_readmes'])
    if tool_id == 'rg_check_tests':
        return _finding_ok(b, 'tests', set(files_of(d['rg_tests']))) and b == checks.check_tests(d['rg_tests'])
    if tool_id == 'rg_check_config':
        return _finding_ok(b, 'config', set(files_of(d['rg_configs']))) and b == checks.check_config(d['rg_configs'])
    if tool_id == 'rg_summarize':
        return b == _independent_summary(d)
    if tool_id == 'rg_render':
        return b == report.render(d['rg_summary'])
    if tool_id == 'rg_report_direct':
        return b == report.render(_independent_summary(d))
    return False


def valid(kind, b):
    """Structural validator for Guardian artifact kinds (used before semantic verification)."""
    if not isinstance(b, bytes) or len(b) > 6_000_000:
        return False
    try:
        if kind == 'rg_report_html':
            return b.startswith(b'<!doctype html>') and len(b) <= 1_000_000
        d = canon.loads(b)
        if kind == 'rg_capture':
            return d.get('contract') == 'guardian-capture-1' and isinstance(d.get('files'), list)
        if kind in ('rg_manifests', 'rg_licenses', 'rg_readmes', 'rg_texts', 'rg_tests', 'rg_configs'):
            files_of(b); return True
        if kind == 'rg_deps':
            return d.get('contract') == deps.CONTRACT and isinstance(d.get('entries'), list)
        if kind in FINDING_KINDS:
            return d.get('contract') == checks.CONTRACT and d.get('branch') == kind[5:]
        if kind == 'rg_summary':
            return d.get('contract') == report.CONTRACT
    except (ValueError, KeyError, TypeError, UnicodeError):
        return False
    return False


def run(tool_id, d):
    """Trusted provider implementations (dispatched from the isolated worker)."""
    if tool_id == 'rg_deps_packaging':
        return deps.run_packaging(d['rg_manifests'])
    if tool_id == 'rg_deps_strict':
        return deps.run_strict(d['rg_manifests'])
    if tool_id == 'rg_check_deps':
        return checks.check_deps(d['rg_deps'])
    if tool_id == 'rg_check_license':
        return checks.check_license(d['rg_licenses'], d['rg_deps'])
    if tool_id == 'rg_check_readme':
        return checks.check_readme(d['rg_readmes'])
    if tool_id == 'rg_scan_secrets':
        return secrets_scan.run_primary(d['rg_texts'])
    if tool_id == 'rg_scan_secrets_lines':
        return secrets_scan.run_lines(d['rg_texts'])
    if tool_id == 'rg_check_tests':
        return checks.check_tests(d['rg_tests'])
    if tool_id == 'rg_check_config':
        return checks.check_config(d['rg_configs'])
    if tool_id == 'rg_report_direct':
        return report.direct(d)
    if tool_id == 'rg_summarize':
        return report.summarize(d)
    if tool_id == 'rg_render':
        return report.render(d['rg_summary'])
    raise ValueError('unknown guardian tool')
