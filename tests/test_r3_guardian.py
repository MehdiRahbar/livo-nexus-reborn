"""Release Guardian: synthetic repository corpus with expected findings, cross-route equality and capture boundary.

Pure-Python pipeline (no Relate needed): capture -> roots -> every trusted provider -> independent verifier.
The native engine path is covered by test_r3_native.py.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus.guardian import canon, report  # noqa: E402
from nexus.guardian import capture as cap_mod  # noqa: E402
from nexus.guardian.capture import CaptureError, capture, roots, validate_project  # noqa: E402
from nexus.guardian.checks import placeholders  # noqa: E402
from nexus.guardian.verify import run, verify  # noqa: E402

MIT = ('MIT License\n\nCopyright (c) 2026 Example Owner\n\nPermission is hereby granted, free of charge, to any person obtaining a copy\n'
       'of this software and associated documentation files, to deal in the Software without restriction.\n')
APACHE = ('                                 Apache License\n                           Version 2.0, January 2004\n\n'
          'APPENDIX: How to apply the Apache License to your work.\n\n      Copyright [yyyy] [name of copyright owner]\n\n'
          'Licensed under the Apache License, Version 2.0.\n')
README = ('# Example service\n\nSmall example.\n\n## Installation\n\npip install -r requirements.txt\n\n## Usage\n\npython -m example\n\n'
          '## Limitations\n\nNot supported on Python 2.\n\n## License\n\nMIT, see LICENSE.\n\n## AI assistance\n\nAI tools used: ChatGPT and Claude.\n')
CONFIG = {'service': 'receipt-worker', 'environment': 'production', 'timeout_ms': 4500, 'max_retries': 2, 'tls_enabled': True,
          'endpoints': ['https://api.internal/audit'], 'allowed_tools': ['read_ledger', 'emit_receipt'], 'debug': False}
JUNIT = '<?xml version="1.0"?><testsuite name="t" tests="2"><testcase name="a"/><testcase name="b"/></testsuite>'
NOTICES = '# Third-party notices\n\n| Package | Version | License |\n|---|---|---|\n| httpx | 0.27.2 | BSD-3-Clause |\n'


def good():
    return {'README.md': README, 'LICENSE': MIT, 'requirements.txt': 'httpx==0.27.2\n', 'THIRD_PARTY_NOTICES.md': NOTICES,
            'reports/junit.xml': JUNIT, 'config/deploy.json': json.dumps(CONFIG), 'example/__init__.py': 'VERSION = "1.0"\n'}


def variant(**changes):
    files = good()
    for k, v in changes.items():
        k = k.replace('__', '/').replace('_DOT_', '.')
        if v is None:
            files.pop(k, None)
        else:
            files[k] = v
    return files


AWS = 'AKIA' + 'ABCDEFGHIJKLMNOP'
# name -> (files, expected verdict or None, [(check, status), ...] that must appear)
CORPUS = {
    'good': (good(), 'READY', [('license-identified', 'PASS'), ('notices-coverage', 'PASS'), ('readme-ai-disclosure', 'PASS'), ('test-report', 'PASS'), ('config-policy', 'PASS')]),
    'no_license': (variant(LICENSE=None), 'NOT READY', [('license-present', 'FAIL')]),
    'license_placeholder': (variant(LICENSE=MIT.replace('2026 Example Owner', '[year] [copyright holder]')), 'NOT READY', [('license-placeholder', 'FAIL')]),
    'apache_appendix_not_placeholder': (variant(LICENSE=APACHE), None, [('license-identified', 'PASS')]),
    'license_unrecognized': (variant(LICENSE='All rights reserved by nobody in particular.\n'), None, [('license-identified', 'UNKNOWN')]),
    'no_notices': (variant(THIRD_PARTY_NOTICES_DOT_md=None), 'NOT READY', [('notices-present', 'FAIL')]),
    'notice_missing_dep': (variant(requirements_DOT_txt='httpx==0.27.2\nrich==13.7.1\n'), 'NOT READY', [('notices-coverage', 'FAIL')]),
    'notice_placeholder': (variant(THIRD_PARTY_NOTICES_DOT_md=NOTICES + '\n[TODO: confirm licenses]\n'), 'NOT READY', [('notices-placeholder', 'FAIL')]),
    'no_readme': (variant(README_DOT_md=None), 'NOT READY', [('readme-present', 'FAIL')]),
    'readme_no_install': (variant(README_DOT_md=README.replace('## Installation', '## Overview')), 'NOT READY', [('readme-install', 'FAIL')]),
    'readme_no_ai_disclosure': (variant(README_DOT_md=README.replace('## AI assistance\n\nAI tools used: ChatGPT and Claude.\n', '')), 'INCOMPLETE EVIDENCE', [('readme-ai-disclosure', 'UNKNOWN')]),
    'readme_ai_unnamed': (variant(README_DOT_md=README.replace('AI tools used: ChatGPT and Claude.', 'AI tools were used.')), 'READY WITH WARNINGS', [('readme-ai-disclosure', 'WARN')]),
    'readme_placeholder': (variant(README_DOT_md=README + '\nMaintainer: [your name]\n'), 'NOT READY', [('readme-placeholder', 'FAIL')]),
    'readme_no_limitations': (variant(README_DOT_md=README.replace('## Limitations\n\nNot supported on Python 2.\n\n', '')), 'READY WITH WARNINGS', [('readme-limitations', 'WARN')]),
    'unpinned_dep': (variant(requirements_DOT_txt='httpx>=0.27\n'), 'READY WITH WARNINGS', [('requirement-pinned', 'WARN')]),
    'url_dep': (variant(requirements_DOT_txt='httpx @ https://example.invalid/httpx-0.27.2.tar.gz\n'), None, [('requirement-url', 'WARN')]),
    'invalid_requirement': (variant(requirements_DOT_txt='httpx==0.27.2\nthis is not ( a requirement\n'), 'NOT READY', [('requirement-syntax', 'FAIL')]),
    'include_requirement': (variant(requirements_DOT_txt='-r base.txt\nhttpx==0.27.2\n'), None, [('requirement-include', 'WARN')]),
    'conflicting_constraints': (variant(requirements_DOT_txt='httpx==0.27.2\nhttpx==0.26.0\n'), None, [('requirement-conflict', 'WARN')]),
    'no_manifest': (variant(requirements_DOT_txt=None, THIRD_PARTY_NOTICES_DOT_md=None), 'INCOMPLETE EVIDENCE', [('manifest-present', 'UNKNOWN')]),
    'failing_tests': (variant(reports__junit_DOT_xml='<testsuite tests="1"><testcase name="a"><failure>x</failure></testcase></testsuite>'), 'NOT READY', [('test-report', 'FAIL')]),
    'no_test_evidence': (variant(reports__junit_DOT_xml=None), 'INCOMPLETE EVIDENCE', [('test-evidence', 'UNKNOWN')]),
    'malformed_junit': (variant(reports__junit_DOT_xml='<testsuite><testcase'), 'NOT READY', [('test-report', 'FAIL')]),
    'xxe_junit_refused': (variant(reports__junit_DOT_xml='<?xml version="1.0"?><!DOCTYPE t [<!ENTITY x SYSTEM "file:///c:/windows/win.ini">]><testsuite tests="1"><testcase name="&x;"/></testsuite>'), 'NOT READY', [('test-report', 'FAIL')]),
    'debug_in_production': (variant(config__deploy_DOT_json=json.dumps(dict(CONFIG, debug=True))), 'NOT READY', [('config-policy', 'FAIL')]),
    'http_endpoint': (variant(config__deploy_DOT_json=json.dumps(dict(CONFIG, endpoints=['http://api.internal/audit']))), 'NOT READY', [('config-policy', 'FAIL')]),
    'config_invalid_json': (variant(config__deploy_DOT_json='{"service": '), 'NOT READY', [('config-syntax', 'FAIL')]),
    'no_config': (variant(config__deploy_DOT_json=None), 'INCOMPLETE EVIDENCE', [('config-present', 'UNKNOWN')]),
    'aws_key_in_source': (variant(example__keys_DOT_py=f'KEY = "{AWS}"\n'), 'NOT READY', [('secret-pattern', 'FAIL')]),
    'secret_assignment': (variant(example__settings_DOT_py='api_key = "sk_live_0123456789abcdef"\n'), 'NOT READY', [('secret-pattern', 'FAIL')]),
}


def make_repo(base, files):
    for rel, text in files.items():
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding='utf-8', newline='\n')


def pipeline(d, deps='rg_deps_packaging', secrets='rg_scan_secrets', two_step=False):
    """Run the six branches and the report through the trusted providers; every output must verify."""
    d = dict(d)
    order = [deps, 'rg_check_deps', 'rg_check_license', 'rg_check_readme', secrets, 'rg_check_tests', 'rg_check_config']
    order += ['rg_summarize', 'rg_render'] if two_step else ['rg_report_direct']
    produces = {'rg_deps_packaging': 'rg_deps', 'rg_deps_strict': 'rg_deps', 'rg_check_deps': 'rg_f_deps', 'rg_check_license': 'rg_f_license',
                'rg_check_readme': 'rg_f_readme', 'rg_scan_secrets': 'rg_f_secrets', 'rg_scan_secrets_lines': 'rg_f_secrets', 'rg_check_tests': 'rg_f_tests',
                'rg_check_config': 'rg_f_config', 'rg_summarize': 'rg_summary', 'rg_render': 'rg_report_html', 'rg_report_direct': 'rg_report_html'}
    for t in order:
        out = run(t, d)
        if not verify(t, out, d):
            raise AssertionError(f'{t} output failed independent verification')
        d[produces[t]] = out
    return d


def items(d):
    out = set()
    for k in ('rg_f_deps', 'rg_f_license', 'rg_f_readme', 'rg_f_secrets', 'rg_f_tests', 'rg_f_config'):
        out |= {(i['check'], i['status']) for i in canon.loads(d[k])['items']}
    return out


class GuardianCorpus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix='rg-corpus-'))
        cls.results = {}
        for name, (files, _, _) in CORPUS.items():
            base = cls.tmp / name.replace('_', '-')
            make_repo(base, files)
            r = roots(capture(validate_project(name.replace('_', '-')[:32], base)))
            cls.results[name] = (r, pipeline(r))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_corpus_size(self):
        self.assertGreaterEqual(len(CORPUS), 20)

    def test_expected_findings_and_verdicts(self):
        report_rows = {}
        for name, (_, verdict, expected) in CORPUS.items():
            with self.subTest(repo=name):
                d = self.results[name][1]
                found = items(d)
                for e in expected:
                    self.assertIn(e, found, f'{name}: expected {e}')
                summary = canon.loads(report.summarize(d))
                if verdict:
                    self.assertEqual(summary['verdict'], verdict, f'{name}: {sorted(found)}')
                report_rows[name] = {'verdict': summary['verdict'], 'expected': expected, 'issues': len(summary['issues'])}
        out = os.environ.get('LIVO_R3_EVIDENCE')
        if out:
            Path(out, 'GUARDIAN_CORPUS_RESULTS.json').write_text(json.dumps(report_rows, indent=1), encoding='utf-8')

    def test_apache_appendix_is_not_a_placeholder_but_real_ones_are(self):
        self.assertNotIn(('license-placeholder', 'FAIL'), items(self.results['apache_appendix_not_placeholder'][1]))
        self.assertEqual(placeholders('Copyright [yyyy] [name of copyright owner]'), [])
        self.assertTrue(placeholders('Copyright 2026 [CONFIRM OWNER LEGAL NAME]'))

    def test_alternative_routes_give_byte_identical_reports(self):
        for name, (r, d) in self.results.items():
            with self.subTest(repo=name):
                alt = pipeline(r, deps='rg_deps_strict', secrets='rg_scan_secrets_lines', two_step=True)
                self.assertEqual(alt['rg_report_html'], d['rg_report_html'])

    def test_secret_values_never_reach_findings_or_report(self):
        for name in ('aws_key_in_source', 'secret_assignment'):
            d = self.results[name][1]
            blob = d['rg_f_secrets'] + d['rg_report_html']
            self.assertNotIn(AWS.encode(), blob)
            self.assertNotIn(b'sk_live_0123456789abcdef', blob)

    def test_verifier_rejects_tampered_outputs(self):
        r, d = self.results['good']
        for t, kind in (('rg_check_license', 'rg_f_license'), ('rg_report_direct', 'rg_report_html'), ('rg_deps_packaging', 'rg_deps')):
            bad = d[kind].replace(b'PASS', b'FAIL', 1) if b'PASS' in d[kind] else d[kind] + b' '
            self.assertFalse(verify(t, bad, d), t)


class CaptureBoundary(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='rg-cap-'))
        self.root = self.tmp / 'proj'
        make_repo(self.root, good())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def cap(self, exclude=()):
        return capture(validate_project('proj', self.root, exclude))

    def test_alias_and_root_validation(self):
        for bad in ('', 'UPPER', '../x', 'a/b', 'x' * 33, 'c:'):
            with self.assertRaises(CaptureError):
                validate_project(bad, self.root)
        with self.assertRaises(CaptureError):
            validate_project('missing', self.tmp / 'nope')

    def test_excluded_folders_and_workspaces_are_not_read(self):
        make_repo(self.root, {'.git/config': 'secret = "aaaaaaaaaaaaaaaa"', 'node_modules/x/index.js': 'x', '.venv/lib.py': 'x',
                              'ws/studio.rl': 'x', 'ws/notes.txt': 'run data', 'private/a.txt': 'x'})
        c = self.cap(exclude=('private',))
        self.assertFalse(any(p.startswith(('.git/', 'node_modules/', '.venv/', 'ws/', 'private/')) for p in c.files))
        reasons = dict(c.skipped)
        self.assertIn('ws', reasons)
        self.assertIn('private', reasons)

    def test_windows_junction_is_not_followed(self):
        if os.name != 'nt':
            self.skipTest('Windows junction test')
        outside = self.tmp / 'outside'
        make_repo(outside, {'leak.txt': 'api_key = "outside-secret-value-123"'})
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(self.root / 'linked'), str(outside)], check=True, capture_output=True)
        c = self.cap()
        self.assertFalse(any(p.startswith('linked') for p in c.files))
        self.assertIn('linked', dict(c.skipped))
        # The root itself may not be a junction either.
        j = self.tmp / 'rootlink'
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(j), str(self.root)], check=True, capture_output=True)
        with self.assertRaises(CaptureError):
            validate_project('rootlink', j)

    def test_symlink_is_not_followed_when_supported(self):
        outside = self.tmp / 'outside.txt'
        outside.write_text('x', encoding='utf-8')
        try:
            os.symlink(outside, self.root / 'link.txt')
        except (OSError, NotImplementedError):
            self.skipTest('symlinks need privilege on this machine')
        c = self.cap()
        self.assertNotIn('link.txt', c.files)

    def test_limits(self):
        make_repo(self.root, {f'many/f{i:03}.txt': 'x' for i in range(cap_mod.MAX_FILES + 5)})
        (self.root / 'big.txt').write_text('a' * (cap_mod.MAX_FILE + 1), encoding='utf-8')
        (self.root / 'bin.txt').write_bytes(b'ab\0cd')
        (self.root / 'latin.txt').write_bytes('caf\xe9'.encode('latin-1'))
        deep = self.root
        for i in range(cap_mod.MAX_DEPTH + 2):
            deep = deep / f'd{i}'
        make_repo(deep, {'deep.txt': 'x'})
        c = self.cap()
        self.assertLessEqual(len(c.files), cap_mod.MAX_FILES)
        reasons = [r for _, r in c.skipped]
        self.assertTrue(any('file limit' in r for r in reasons))
        self.assertIn('big.txt', dict(c.skipped))
        self.assertEqual(dict(c.skipped).get('bin.txt'), 'binary content')
        self.assertEqual(dict(c.skipped).get('latin.txt'), 'not UTF-8 text')
        self.assertTrue(any('deeper than' in r for r in reasons))
        self.assertLessEqual(c.total, cap_mod.MAX_TOTAL)

    def test_file_changing_during_read_aborts(self):
        orig = cap_mod._read_stable

        def changing(path, size):
            raise cap_mod.CaptureChanged('file changed while reading')
        cap_mod._read_stable = changing
        try:
            with self.assertRaises(cap_mod.CaptureChanged):
                self.cap()
        finally:
            cap_mod._read_stable = orig

    def test_capture_is_deterministic_and_never_writes(self):
        before = sorted((p.relative_to(self.root).as_posix(), p.stat().st_mtime_ns) for p in self.root.rglob('*') if p.is_file())
        a, b = roots(self.cap()), roots(self.cap())
        self.assertEqual(a, b)
        after = sorted((p.relative_to(self.root).as_posix(), p.stat().st_mtime_ns) for p in self.root.rglob('*') if p.is_file())
        self.assertEqual(before, after)


if __name__ == '__main__':
    unittest.main()
