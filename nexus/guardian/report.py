"""Aggregate Guardian branch findings into the release-readiness summary and canonical HTML report.
Contract `guardian-report-1`. Overall verdicts: NOT READY (any FAIL), INCOMPLETE EVIDENCE (any UNKNOWN),
READY WITH WARNINGS (any WARN), READY (all PASS).
"""
from html import escape

from . import BRANCHES, canon, worst

CONTRACT = 'guardian-report-1'
TITLE = 'Release readiness report'
FINDING_FOR = {'deps': 'rg_f_deps', 'license': 'rg_f_license', 'readme': 'rg_f_readme', 'secrets': 'rg_f_secrets', 'tests': 'rg_f_tests', 'config': 'rg_f_config'}
VERDICT = {'FAIL': 'NOT READY', 'UNKNOWN': 'INCOMPLETE EVIDENCE', 'WARN': 'READY WITH WARNINGS', 'PASS': 'READY'}
LABEL = {'deps': 'Dependencies', 'license': 'License & notices', 'readme': 'README & disclosure', 'secrets': 'Secret patterns', 'tests': 'Test evidence', 'config': 'Deployment config'}


def summarize(d):
    """d: mapping kind -> bytes for rg_capture and the six rg_f_* findings."""
    cap = canon.loads(d['rg_capture'])
    branches, items = [], []
    for b in BRANCHES:
        f = canon.loads(d[FINDING_FOR[b]])
        if f.get('branch') != b:
            raise ValueError('finding branch mismatch')
        counts = {s: sum(1 for i in f['items'] if i['status'] == s) for s in ('PASS', 'WARN', 'FAIL', 'UNKNOWN')}
        branches.append({'branch': b, 'status': f['status'], 'counts': counts})
        items.extend(dict(i, branch=b) for i in f['items'] if i['status'] != 'PASS')
    overall = worst(x['status'] for x in branches)
    return canon.dumps({'contract': CONTRACT, 'project': cap['project'], 'verdict': VERDICT[overall], 'status': overall,
                        'branches': branches, 'issues': items, 'capture': cap['totals'],
                        'skipped': cap['skipped'][:100]})


def render(summary_bytes):
    s = canon.loads(summary_bytes)
    e = lambda x: escape(str(x), quote=True)
    head = [('Verdict', s['verdict']), ('Project', s['project']), ('Files analysed', s['capture']['files']),
            ('Files skipped', s['capture']['skipped']), ('Issues', len(s['issues']))]
    rows = ''.join(f'<tr><th>{e(k)}</th><td>{e(v)}</td></tr>' for k, v in head)
    br = ''.join(f"<tr><td>{e(LABEL[b['branch']])}</td><td>{e(b['status'])}</td><td>{b['counts']['PASS']}</td><td>{b['counts']['WARN']}</td><td>{b['counts']['FAIL']}</td><td>{b['counts']['UNKNOWN']}</td></tr>" for b in s['branches'])
    iss = ''.join(f"<li><b>{e(i['status'])}</b> {e(LABEL[i['branch']])} · {e(i['check'])}{(' · ' + e(i['path'])) if i['path'] else ''}{(':' + e(i['line'])) if i['line'] else ''} — {e(i['message'])}</li>" for i in s['issues'])
    sk = ''.join(f"<li>{e(x['path'])} — {e(x['reason'])}</li>" for x in s['skipped'])
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><title>' + TITLE + '</title><h1>' + TITLE + '</h1>'
            '<table class="summary">' + rows + '</table>'
            '<h2>Branches</h2><table class="branches"><tr><td>Branch</td><td>Status</td><td>Pass</td><td>Warn</td><td>Fail</td><td>Unknown</td></tr>' + br + '</table>'
            '<h2>Issues</h2><ul>' + (iss or '<li>None</li>') + '</ul>'
            '<h2>Skipped files</h2><ul>' + (sk or '<li>None</li>') + '</ul>'
            '<p>Bounded, offline heuristics over a read-only capture. Not a legal, security or vulnerability audit. '
            'Test evidence is observed from existing reports; no tests were executed.</p></html>\n').encode()


def direct(d):
    return render(summarize(d))
