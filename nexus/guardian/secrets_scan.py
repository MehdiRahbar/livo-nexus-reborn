"""Redacted secret-pattern scan, contract `guardian-secrets-1`.

The rule table is the contract. Two interchangeable scanners apply it with different mechanics:
* `scan_text`  : whole-file regex search, line numbers derived from offsets.
* `scan_lines` : line-by-line search over '\n'-split lines.
Rules never span lines, so both must produce identical canonical findings. Raw secret values are never
stored or returned: only rule id, path, line and a redacted preview (first 4 characters + length).
This is a bounded pattern check, not a complete secret-detection or security audit.
"""
import re

from .capture import files_of
from .checks import _item, finding

CONTRACT = 'guardian-secrets-1'
RULES = (
    ('aws-access-key-id', 'FAIL', re.compile(r'\b(?:AKIA|ASIA)[0-9A-Z]{16}\b')),
    ('private-key-block', 'FAIL', re.compile(r'-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----')),
    ('github-token', 'FAIL', re.compile(r'\bgh[pousr]_[A-Za-z0-9]{36,255}\b')),
    ('slack-token', 'FAIL', re.compile(r'\bxox[baprs]-[A-Za-z0-9-]{10,200}')),
    ('google-api-key', 'FAIL', re.compile(r'\bAIza[0-9A-Za-z_-]{35}\b')),
    ('secret-assignment', 'FAIL', re.compile(r'(?i)\b(?:api[_-]?key|secret|password|passwd|access[_-]?key|auth[_-]?token)\b[ \t]*[:=][ \t]*["\']([^"\'\s]{12,200})["\']')),
    ('local-user-path', 'WARN', re.compile(r'\b[A-Za-z]:\\\\?Users\\\\?[A-Za-z0-9._-]{2,64}|(?<![A-Za-z0-9_])/home/[a-z_][a-z0-9_-]{1,31}/|(?<![A-Za-z0-9_])/Users/[A-Za-z0-9._-]{2,64}/')),
)


def redact(value):
    return f'{value[:4]}… ({len(value)} chars)'


def _hit(rule, sev, path, line, m):
    value = m.group(1) if m.groups() and m.group(1) else m.group(0)
    return {'rule': rule, 'severity': sev, 'path': path, 'line': line, 'preview': redact(value)}


def scan_text(files):
    hits = []
    for path, data in sorted(files.items()):
        text = data.decode('utf-8')
        for rule, sev, rx in RULES:
            for m in rx.finditer(text):
                hits.append(_hit(rule, sev, path, text.count('\n', 0, m.start()) + 1, m))
    return hits


def scan_lines(files):
    hits = []
    for path in sorted(files):
        for n, line in enumerate(files[path].decode('utf-8').split('\n'), 1):
            for rule, sev, rx in RULES:
                m = rx.search(line)
                while m:
                    hits.append(_hit(rule, sev, path, n, m))
                    m = rx.search(line, m.end() if m.end() > m.start() else m.start() + 1)
    return hits


def to_finding(hits, files_scanned):
    items = [_item('secret-pattern', h['severity'], f"{h['rule']} matched: {h['preview']}", h['path'], h['line']) for h in hits]
    if not items:
        items.append(_item('secret-pattern', 'PASS', f'No configured secret patterns matched in {files_scanned} text file(s) (bounded pattern check).'))
    return finding('secrets', items)


def run_primary(bundle):
    files = files_of(bundle)
    return to_finding(scan_text(files), len(files))


def run_lines(bundle):
    files = files_of(bundle)
    return to_finding(scan_lines(files), len(files))


def leaked_values(files):
    """Raw matched values (for verification only; never persisted)."""
    out = set()
    for h_path, data in files.items():
        for _, _, rx in RULES:
            for m in rx.finditer(data.decode('utf-8')):
                v = m.group(1) if m.groups() and m.group(1) else m.group(0)
                if len(v) >= 12:
                    out.add(v)
    return out
