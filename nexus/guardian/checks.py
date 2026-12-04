"""Release Guardian branch checks (contract `guardian-findings-1`).

Every branch emits {contract, branch, status, items:[{check,status,path,line,message}]} as canonical JSON.
Status semantics: PASS (evidence present and acceptable), WARN (acceptable with caveat), FAIL (defect found),
UNKNOWN (required evidence missing or unverifiable; never shown as green).
These checks are bounded heuristics. They are not a legal, security or vulnerability audit.
"""
import re
from pathlib import PurePosixPath

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

from . import canon, worst
from .capture import files_of
from .deps import canonical_name
from ..config_audit import parse_config_bytes, evaluate_rules_independent

CONTRACT = 'guardian-findings-1'


def _item(check, status, message, path=None, line=None):
    return {'check': check, 'status': status, 'path': path, 'line': line, 'message': message[:240]}


def finding(branch, items):
    items = sorted(items, key=lambda i: (i['check'], i['path'] or '', i['line'] or 0, i['status'], i['message']))
    return canon.dumps({'contract': CONTRACT, 'branch': branch, 'status': worst(i['status'] for i in items), 'items': items})


# ---------------- deps findings ----------------
def check_deps(deps_bytes):
    d = canon.loads(deps_bytes)
    items = []
    if not d['files']:
        items.append(_item('manifest-present', 'UNKNOWN', 'No requirements*.txt or pyproject.toml found; dependencies could not be evaluated.'))
        return finding('deps', items)
    seen = {}
    for e in d['entries']:
        loc = (e['source'], e['line'])
        if e['kind'] == 'invalid':
            items.append(_item('requirement-syntax', 'FAIL', 'Requirement line could not be parsed (or the two independent parsers disagree).', *loc))
        elif e['kind'] == 'include':
            items.append(_item('requirement-include', 'WARN', 'Included requirement file is not followed by this check.', *loc))
        elif e['kind'] in ('editable', 'option'):
            items.append(_item('requirement-option', 'WARN', 'Installer option or editable install; not evaluated.', *loc))
        elif e['kind'] == 'url':
            items.append(_item('requirement-url', 'WARN', f"Dependency {e['name']} is installed from a direct URL.", *loc))
        else:
            if not e['pinned']:
                items.append(_item('requirement-pinned', 'WARN', f"Dependency {e['name']} is not pinned to an exact version.", *loc))
            prev = seen.get(e['name'])
            if prev is not None and prev != e['specs'] and not e['marker']:
                items.append(_item('requirement-conflict', 'WARN', f"Dependency {e['name']} is declared with different version constraints.", *loc))
            seen.setdefault(e['name'], e['specs'])
    reqs = sorted({e['name'] for e in d['entries'] if e['kind'] in ('req', 'url')})
    items.append(_item('manifest-present', 'PASS', f"{len(d['files'])} manifest file(s), {len(reqs)} dependency name(s)."))
    return finding('deps', items)


def dependency_names(deps_bytes):
    d = canon.loads(deps_bytes)
    return sorted({e['name'] for e in d['entries'] if e['kind'] in ('req', 'url') and e['name']})


# ---------------- license + notices ----------------
APACHE_TEMPLATE = 'copyright [yyyy] [name of copyright owner]'
_PLACEHOLDER = re.compile(r'\[[^\]\n]{0,80}\b(owner|copyright holder|confirm|todo|tbd|fixme|your name|author|year|yyyy)\b[^\]\n]{0,80}\]|<\s*(year|copyright holders?|owner|name of author)\s*>', re.I)
LICENSE_MARKERS = (
    ('Apache-2.0', ('apache license', 'version 2.0')),
    ('MIT', ('permission is hereby granted, free of charge',)),
    ('BSD-3-Clause', ('redistribution and use in source and binary forms', 'neither the name')),
    ('BSD-2-Clause', ('redistribution and use in source and binary forms',)),
    ('MPL-2.0', ('mozilla public license', 'version 2.0')),
    ('GPL-3.0', ('gnu general public license', 'version 3')),
    ('LGPL-3.0', ('gnu lesser general public license', 'version 3')),
    ('ISC', ('permission to use, copy, modify, and/or distribute this software',)),
)


def placeholders(text):
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        if line.strip().lower() == APACHE_TEMPLATE:
            continue  # unmodified official Apache-2.0 appendix boilerplate
        for m in _PLACEHOLDER.finditer(line):
            out.append((i, m.group(0)[:60]))
    return out


def identify_license(text):
    low = ' '.join(text.lower().split())
    for spdx, marks in LICENSE_MARKERS:
        if all(m in low for m in marks):
            return spdx
    return None


def _is_license(p):
    return re.match(r'^(license|licence|copying)', PurePosixPath(p).name.lower()) is not None


def _is_notice(p):
    return re.match(r'^(notice|third[-_]party[-_]notices)', PurePosixPath(p).name.lower()) is not None


def check_license(licenses_bundle, deps_bytes):
    files = files_of(licenses_bundle)
    items = []
    lic = {p: d.decode('utf-8') for p, d in files.items() if _is_license(p)}
    notices = {p: d.decode('utf-8') for p, d in files.items() if _is_notice(p)}
    if not lic:
        items.append(_item('license-present', 'FAIL', 'No LICENSE / COPYING file at the project root.'))
    for p, text in sorted(lic.items()):
        spdx = identify_license(text)
        items.append(_item('license-identified', 'PASS' if spdx else 'UNKNOWN',
                           f'License text matches {spdx} markers (heuristic, not legal review).' if spdx else 'License text not recognized.', p))
        for line, frag in placeholders(text):
            items.append(_item('license-placeholder', 'FAIL', f'Unresolved placeholder in license text: "{frag}".', p, line))
    names = dependency_names(deps_bytes)
    if names and not notices:
        items.append(_item('notices-present', 'FAIL', f'{len(names)} dependencies declared but no THIRD_PARTY_NOTICES / NOTICE file.'))
    elif notices:
        blob = canonical_name(' '.join(notices.values()))
        missing = [n for n in names if n not in blob]
        for n in missing:
            items.append(_item('notices-coverage', 'FAIL', f'Dependency {n} is not mentioned in third-party notices.', sorted(notices)[0]))
        if not missing:
            items.append(_item('notices-coverage', 'PASS', f'All {len(names)} declared dependencies are mentioned in third-party notices.', sorted(notices)[0]))
        for p, text in sorted(notices.items()):
            for line, frag in placeholders(text):
                items.append(_item('notices-placeholder', 'FAIL', f'Unresolved placeholder: "{frag}".', p, line))
    else:
        items.append(_item('notices-present', 'PASS', 'No dependencies declared; third-party notices not required.'))
    return finding('license', items)


# ---------------- README ----------------
_AI_TOOLS = ('chatgpt', 'openai', 'claude', 'anthropic', 'gemini', 'antigravity', 'copilot', 'codex', 'kiro', 'cursor', 'llama', 'mistral', 'grok', 'deepseek', 'windsurf')
README_SECTIONS = (
    ('readme-install', re.compile(r'^\s{0,3}#{1,6}.*\b(install(?:ation|ing)?|setup|set up|quick ?start|getting started)\b', re.I | re.M), 'FAIL', 'installation or quickstart'),
    ('readme-usage', re.compile(r'^\s{0,3}#{1,6}.*\b(usage|run|running|quick ?start|how to use|demo)\b', re.I | re.M), 'WARN', 'usage'),
    ('readme-license', re.compile(r'\blicen[cs]e\b', re.I), 'WARN', 'license reference'),
    ('readme-limitations', re.compile(r'\b(limitation|known issue|not supported|caveat)', re.I), 'WARN', 'limitations or known issues'),
)
_AI_USE = re.compile(r'\b(ai[- ]assisted|ai tools?|ai assistance|generated (with|by) ai|large language model|llm|ai[- ]generated|artificial intelligence)\b', re.I)


def check_readme(readmes_bundle):
    files = files_of(readmes_bundle)
    items = []
    if not files:
        items.append(_item('readme-present', 'FAIL', 'No README at the project root.'))
        return finding('readme', items)
    p, data = sorted(files.items(), key=lambda kv: (not kv[0].lower().endswith('.md'), kv[0]))[0]
    text = data.decode('utf-8')
    items.append(_item('readme-present', 'PASS', f'README found ({len(text.split())} words).', p))
    for check, rx, sev, label in README_SECTIONS:
        ok = rx.search(text) is not None
        items.append(_item(check, 'PASS' if ok else sev, f"{'Has' if ok else 'Missing'} {label} section.", p))
    low = text.lower()
    named = sorted({t for t in _AI_TOOLS if re.search(r'\b' + t + r'\b', low)})
    if _AI_USE.search(text):
        items.append(_item('readme-ai-disclosure', 'PASS' if named else 'WARN',
                           f"AI use disclosed; tools named: {', '.join(named)}." if named else 'AI use mentioned but no specific AI tools are named.', p))
    else:
        items.append(_item('readme-ai-disclosure', 'UNKNOWN', 'No AI-assistance disclosure found (required by some competitions; confirm whether AI tools were used).', p))
    for line, frag in placeholders(text):
        items.append(_item('readme-placeholder', 'FAIL', f'Unresolved placeholder: "{frag}".', p, line))
    return finding('readme', items)


# ---------------- tests (observed reports only) ----------------
MAX_XML = 128 * 1024


def _int(v):
    try:
        return max(0, int(float(v)))
    except (TypeError, ValueError):
        return None


def junit_counts(data):
    if len(data) > MAX_XML:
        raise ValueError('report too large')
    root = SafeET.fromstring(data, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    suites = [root] if root.tag == 'testsuite' else list(root.iter('testsuite')) if root.tag == 'testsuites' else []
    if not suites:
        raise ValueError('not a JUnit report')
    tot = {'tests': 0, 'failures': 0, 'errors': 0, 'skipped': 0}
    for s in suites:
        cases = list(s.iter('testcase'))
        counted = {'tests': len(cases), 'failures': sum(1 for c in cases if c.find('failure') is not None),
                   'errors': sum(1 for c in cases if c.find('error') is not None), 'skipped': sum(1 for c in cases if c.find('skipped') is not None)}
        for k in tot:
            attr = _int(s.get(k)) if s.get(k) is not None else None
            tot[k] += counted[k] if cases or attr is None else attr
    return tot


def check_tests(tests_bundle):
    files = files_of(tests_bundle)
    items = []
    if not files:
        items.append(_item('test-evidence', 'UNKNOWN', 'No observed JUnit test report found. Tests were not executed by this mission.'))
        return finding('tests', items)
    for p, data in sorted(files.items()):
        try:
            c = junit_counts(data)
        except (ValueError, SafeET.ParseError, DefusedXmlException):
            items.append(_item('test-report', 'FAIL', 'Test report is unreadable or not a JUnit file.', p)); continue
        bad = c['failures'] + c['errors']
        msg = f"Observed report (not executed now): {c['tests']} tests, {c['failures']} failures, {c['errors']} errors, {c['skipped']} skipped."
        items.append(_item('test-report', 'FAIL' if bad else ('UNKNOWN' if c['tests'] == 0 else 'PASS'), msg, p))
    return finding('tests', items)


# ---------------- deployment configuration ----------------
_CONFIG_KEYS = {'service', 'environment', 'timeout_ms', 'max_retries', 'tls_enabled', 'endpoints', 'allowed_tools'}
RULES = ('TLS enabled', 'HTTPS-only endpoints', 'timeout <= 10 s', 'retries <= 3', 'no wildcard tools / no debug in production')


def check_config(configs_bundle):
    import json
    files = files_of(configs_bundle)
    items = []
    audited = 0
    for p, data in sorted(files.items()):
        try:
            obj = json.loads(data.decode('utf-8'))
        except ValueError:
            items.append(_item('config-syntax', 'FAIL', 'Configuration file is not valid JSON.', p)); continue
        if not isinstance(obj, dict) or not _CONFIG_KEYS & set(obj):
            continue
        try:
            cfg = parse_config_bytes(data)
        except ValueError as e:
            items.append(_item('config-schema', 'FAIL', f'Deployment config does not match the supported schema: {e}', p)); continue
        audited += 1
        r = evaluate_rules_independent(cfg)
        items.append(_item('config-policy', 'PASS' if r['Warnings'] == 0 else 'FAIL',
                           f"{r['Passed checks']}/{r['Total checks']} deployment policy rules passed ({'; '.join(RULES)}).", p))
    if not audited and not any(i['status'] == 'FAIL' for i in items):
        items.append(_item('config-present', 'UNKNOWN', 'No deployment configuration in the supported schema was found.'))
    return finding('config', items)
