"""Dependency manifest analysis, contract `guardian-deps-1`.

Two interchangeable providers produce byte-identical canonical output for every input both accept:
* `packaging_parse`: uses pypa/packaging's Requirement parser (PEP 508).
* `strict_parse`: an independent regular-grammar parser for the same PEP 508 subset.
Each provider's output is verified by recomputing it with the *other* implementation. If they disagree
(an input outside the shared subset), verification fails and the mission stops instead of guessing.
Nothing from the inspected project is installed, imported or built.
"""
import re
import tomllib

from . import canon
from .capture import files_of

CONTRACT = 'guardian-deps-1'
_NAME = re.compile(r'[-_.]+')
_OPTION_INCLUDE = re.compile(r'^(-r|--requirement|-c|--constraint)(\s|=|$)')
_OPTION_EDITABLE = re.compile(r'^(-e|--editable)(\s|=|$)')
_HASH = re.compile(r'[ \t]+--hash[= ]\S+')


def canonical_name(n):
    return _NAME.sub('-', n).lower()


def _logical_lines(text):
    """Yield (line_number, text) after joining backslash continuations and removing comments/hashes."""
    buf, start = '', None
    for i, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        if start is None:
            start = i
        if line.endswith('\\'):
            buf += line[:-1] + ' '
            continue
        buf += line
        s = buf
        m = re.search(r'(^|[ \t])#', s)
        if m:
            s = s[:m.start()]
        s = _HASH.sub('', s).strip()
        if s:
            yield start, s
        buf, start = '', None
    if buf.strip():
        yield start, _HASH.sub('', buf).strip()


def _sources(manifests):
    """Return [(path, [(line, requirement_text)]), ...] in path order (contract-defined, parser-independent)."""
    out = []
    for path, data in sorted(manifests.items()):
        text = data.decode('utf-8')
        name = path.rsplit('/', 1)[-1].lower()
        lines = []
        if name == 'pyproject.toml':
            try:
                doc = tomllib.loads(text)
            except tomllib.TOMLDecodeError:
                out.append((path, None)); continue
            proj = doc.get('project') if isinstance(doc.get('project'), dict) else {}
            reqs = list(proj.get('dependencies') or [])
            opt = proj.get('optional-dependencies') or {}
            if isinstance(opt, dict):
                for k in sorted(opt):
                    reqs.extend(opt[k] if isinstance(opt[k], list) else [])
            for i, r in enumerate(reqs, 1):
                lines.append((i, r if isinstance(r, str) else None))
        else:
            lines = list(_logical_lines(text))
        out.append((path, lines))
    return out


def _entry(path, line, kind, name=None, specs=(), marker=False, extras=()):
    specs = sorted([list(s) for s in specs])
    pinned = kind == 'req' and len(specs) == 1 and specs[0][0] in ('==', '===') and '*' not in specs[0][1]
    return {'source': path, 'line': line, 'kind': kind, 'name': name, 'specs': specs, 'pinned': pinned,
            'marker': bool(marker), 'extras': sorted(extras)}


def _classify(text):
    if text is None:
        return 'invalid'
    if _OPTION_INCLUDE.match(text):
        return 'include'
    if _OPTION_EDITABLE.match(text):
        return 'editable'
    if text.startswith('-'):
        return 'option'
    return None


def _analyze(manifests, parse_one):
    files, entries = [], []
    for path, lines in _sources(manifests):
        files.append(path)
        if lines is None:
            entries.append(_entry(path, 0, 'invalid')); continue
        for line, text in lines:
            k = _classify(text)
            if k:
                entries.append(_entry(path, line, k)); continue
            entries.append(parse_one(path, line, text))
    return canon.dumps({'contract': CONTRACT, 'files': files, 'entries': entries})


# ---------------- provider A: pypa/packaging ----------------
def _packaging_one(path, line, text):
    from packaging.requirements import InvalidRequirement, Requirement
    try:
        r = Requirement(text)
    except InvalidRequirement:
        return _entry(path, line, 'invalid')
    if r.url:
        return _entry(path, line, 'url', canonical_name(r.name), (), r.marker is not None, [e.lower() for e in r.extras])
    return _entry(path, line, 'req', canonical_name(r.name), [(s.operator, s.version) for s in r.specifier],
                  r.marker is not None, [e.lower() for e in r.extras])


def packaging_parse(manifests):
    return _analyze(manifests, _packaging_one)


# ---------------- provider B: independent strict grammar ----------------
_IDENT = r'[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?'
_VERSION = r'(?:v?(?:\d+!)?\d+(?:\.\d+)*(?:[-_.]?(?:a|b|c|rc|alpha|beta|pre|preview)[-_.]?\d*)?(?:(?:-\d+)|(?:[-_.]?(?:post|rev|r)[-_.]?\d*))?(?:[-_.]?dev[-_.]?\d*)?(?:\+[a-z0-9]+(?:[-_.][a-z0-9]+)*)?)'
_SPEC = re.compile(r'\s*(~=|===|==|!=|<=|>=|<|>)\s*([^\s,;)]+)\s*')
_REQ = re.compile(r'^(' + _IDENT + r')\s*(\[\s*(?:' + _IDENT + r'(?:\s*,\s*' + _IDENT + r')*)?\s*\])?\s*(.*?)\s*$', re.S)


def _version_ok(op, v):
    if op == '===':
        return bool(v) and not any(c.isspace() for c in v)
    if v.endswith('.*'):
        return op in ('==', '!=') and re.fullmatch(_VERSION, v[:-2], re.I) is not None and '+' not in v
    if op == '~=' and '.' not in v.split('+')[0]:
        return False
    if op not in ('==', '!=', '===') and '+' in v:
        return False
    return re.fullmatch(_VERSION, v, re.I) is not None


_MARKER_VAR = r'(?:python_version|python_full_version|os_name|sys_platform|platform_release|platform_system|platform_version|platform_machine|platform_python_implementation|implementation_name|implementation_version|extra)'
_MARKER_STR = r'(?:"[^"]*"|\'[^\']*\')'
_MARKER_OP = r'(?:===|==|!=|<=|>=|~=|<|>|not\s+in|in)'
_MARKER_ATOM = r'(?:' + _MARKER_VAR + r'|' + _MARKER_STR + r')\s*' + _MARKER_OP + r'\s*(?:' + _MARKER_VAR + r'|' + _MARKER_STR + r')'


def _marker_ok(m):
    s = m.strip()
    if not s:
        return False
    tok = re.sub(_MARKER_ATOM, 'A', s)
    prev = None
    while prev != tok:
        prev = tok
        tok = re.sub(r'\(\s*A\s*\)', 'A', tok)
        tok = re.sub(r'A\s+(?:and|or)\s+A', 'A', tok)
    return tok.strip() == 'A'


def _strict_one(path, line, text):
    req_part, marker = text, None
    if ';' in text:
        req_part, marker = text.split(';', 1)
        if not _marker_ok(marker):
            return _entry(path, line, 'invalid')
    if re.search(r'\s@\s|^\S+@\s', req_part) or ' @' in req_part:
        name, _, url = req_part.partition('@')
        name = name.strip()
        m = re.fullmatch(r'(' + _IDENT + r')\s*(\[[^\]]*\])?', name)
        if not m or not re.match(r'^\s*[A-Za-z][A-Za-z0-9+.-]*://\S+\s*$', url):
            return _entry(path, line, 'invalid')
        extras = [e.strip().lower() for e in (m.group(2) or '[]')[1:-1].split(',') if e.strip()]
        return _entry(path, line, 'url', canonical_name(m.group(1)), (), marker is not None, extras)
    m = _REQ.match(req_part.strip())
    if not m:
        return _entry(path, line, 'invalid')
    name, extras_s, rest = m.group(1), m.group(2), m.group(3)
    extras = [e.strip().lower() for e in (extras_s or '[]')[1:-1].split(',') if e.strip()]
    rest = rest.strip()
    if rest.startswith('(') and rest.endswith(')'):
        rest = rest[1:-1].strip()
    specs = []
    if rest:
        for part in rest.split(','):
            sm = _SPEC.fullmatch(part)
            if not sm or not _version_ok(sm.group(1), sm.group(2)):
                return _entry(path, line, 'invalid')
            specs.append((sm.group(1), sm.group(2)))
    return _entry(path, line, 'req', canonical_name(name), specs, marker is not None, extras)


def strict_parse(manifests):
    return _analyze(manifests, _strict_one)


def run_packaging(bundle):
    return packaging_parse(files_of(bundle))


def run_strict(bundle):
    return strict_parse(files_of(bundle))
