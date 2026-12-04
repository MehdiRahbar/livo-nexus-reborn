"""Read-only, bounded capture of a server-configured project alias.

Security boundary (contract `guardian-capture-1`):
* Only aliases configured at server start are accepted. Agents and the browser never send paths.
* Directory entries that are symlinks, Windows junctions or other reparse points are skipped, never
  followed. Every captured file's real path must stay inside the alias root.
* Excluded directories (VCS, virtual environments, caches, credential stores, Nexus workspaces) are
  never descended into. Binary or non-UTF-8 files are recorded as skipped, not scanned.
* Bounded: MAX_FILES files, MAX_FILE bytes per file, MAX_TOTAL bytes in total, MAX_DEPTH levels.
* A file that changes while it is read aborts the capture (CaptureChanged) instead of mixing states.
* No file is executed, imported or installed. No network access.
"""
import base64
import hashlib
import os
import re
import stat
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from . import canon

CONTRACT = 'guardian-capture-1'
MAX_FILES = 200
MAX_FILE = 128 * 1024
MAX_TOTAL = 2 * 1024 * 1024
MAX_DEPTH = 10
MAX_ENTRIES = 5000
EXCLUDED_DIRS = frozenset({
    '.git', '.hg', '.svn', '.venv', 'venv', 'env', 'venv_mcp', 'node_modules', '__pycache__', '.mypy_cache',
    '.pytest_cache', '.ruff_cache', '.tox', '.nox', '.idea', '.vscode', 'dist', 'build', 'site-packages',
    '.ssh', '.aws', '.gnupg', '.azure', '.kube', '.docker', '.cache', '.eggs',
})
WORKSPACE_MARKERS = ('.nexus-owner.lock', 'studio.rl', '.nexus-mode')
SKIP_SUFFIXES = ('.rl', '.sqlite', '.sqlite3', '.db', '.pyc', '.pyo', '.zip', '.whl', '.exe', '.dll', '.so', '.dylib',
                 '.png', '.jpg', '.jpeg', '.gif', '.webp', '.ico', '.pdf', '.mp4', '.wav', '.mp3')
ALIAS_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,31}$')
REPARSE = getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)


class CaptureError(ValueError):
    pass


class CaptureChanged(CaptureError):
    pass


@dataclass(frozen=True)
class Project:
    alias: str
    root: Path
    exclude: tuple = ()
    label: str = ''


@dataclass
class Capture:
    alias: str
    files: dict = field(default_factory=dict)      # posix path -> bytes
    skipped: list = field(default_factory=list)    # [path, reason]
    total: int = 0


def _is_link_or_reparse(st, entry=None):
    if stat.S_ISLNK(st.st_mode):
        return True
    if getattr(st, 'st_file_attributes', 0) & REPARSE:
        return True
    try:
        return bool(entry is not None and entry.is_junction())
    except AttributeError:
        return False


def validate_project(alias, path, exclude=(), label=''):
    if not ALIAS_RE.fullmatch(alias or ''):
        raise CaptureError('project alias must be 1-32 lowercase letters, digits or hyphens')
    p = Path(path)
    try:
        st = os.lstat(p)
    except OSError as e:
        raise CaptureError(f'project {alias!r}: folder not found') from e
    if not stat.S_ISDIR(st.st_mode) or _is_link_or_reparse(st):
        raise CaptureError(f'project {alias!r}: root must be a real folder (not a link or junction)')
    ex = tuple(sorted({e.strip('/').lower() for e in exclude if e.strip('/')}))
    return Project(alias, Path(os.path.realpath(p)), ex, label or alias)


def _inside(root, real):
    try:
        return os.path.commonpath([str(root), real]) == str(root)
    except ValueError:
        return False


def _read_stable(path, size_hint):
    before = os.lstat(path)
    if _is_link_or_reparse(before):
        raise CaptureError('link')
    with open(path, 'rb') as f:
        opened = os.fstat(f.fileno())
        if (opened.st_size, getattr(opened, 'st_ino', 0)) != (before.st_size, getattr(before, 'st_ino', 0)) and getattr(before, 'st_ino', 0):
            raise CaptureChanged('file replaced while opening')
        data = f.read(MAX_FILE + 1)
    after = os.lstat(path)
    if (after.st_size, after.st_mtime_ns) != (before.st_size, before.st_mtime_ns) or len(data) != before.st_size:
        raise CaptureChanged('file changed while reading')
    return data


def capture(project):
    """Walk the alias root deterministically and return a Capture (raises CaptureError on violations)."""
    root = project.root
    st = os.lstat(root)
    if _is_link_or_reparse(st) or os.path.realpath(root) != str(root):
        raise CaptureError('project root changed into a link; refusing to read')
    cap = Capture(project.alias)
    seen = 0
    stack = [(root, PurePosixPath(), 0)]
    while stack:
        folder, rel, depth = stack.pop()
        try:
            entries = sorted(os.scandir(folder), key=lambda e: e.name, reverse=True)
        except OSError:
            cap.skipped.append([str(rel) or '.', 'folder not readable']); continue
        if any(e.name in WORKSPACE_MARKERS for e in entries) and depth > 0:
            cap.skipped.append([str(rel), 'Nexus workspace (contains run data) not read']); continue
        for e in entries:
            seen += 1
            if seen > MAX_ENTRIES:
                cap.skipped.append([str(rel), f'entry limit {MAX_ENTRIES} reached; remaining entries not read'])
                stack.clear(); break
            r = rel / e.name
            rp = str(r)
            try:
                est = e.stat(follow_symlinks=False)
            except OSError:
                cap.skipped.append([rp, 'not readable']); continue
            if _is_link_or_reparse(est, e):
                cap.skipped.append([rp, 'symbolic link, junction or reparse point (not followed)']); continue
            if any(rp.lower() == x or rp.lower().startswith(x + '/') for x in project.exclude):
                cap.skipped.append([rp, 'excluded by project alias policy']); continue
            if stat.S_ISDIR(est.st_mode):
                if e.name.lower() in EXCLUDED_DIRS or e.name.lower().endswith('.egg-info'):
                    cap.skipped.append([rp + '/', 'excluded folder (VCS, environment, cache or credentials)']); continue
                if depth + 1 > MAX_DEPTH:
                    cap.skipped.append([rp + '/', f'deeper than {MAX_DEPTH} levels']); continue
                stack.append((Path(e.path), r, depth + 1)); continue
            if not stat.S_ISREG(est.st_mode):
                cap.skipped.append([rp, 'not a regular file']); continue
            if not _inside(root, os.path.realpath(e.path)):
                cap.skipped.append([rp, 'resolves outside the project root']); continue
            if e.name.lower().endswith(SKIP_SUFFIXES):
                cap.skipped.append([rp, 'binary or database file type']); continue
            if est.st_size > MAX_FILE:
                cap.skipped.append([rp, f'larger than {MAX_FILE // 1024} KiB']); continue
            if len(cap.files) >= MAX_FILES:
                cap.skipped.append([rp, f'file limit {MAX_FILES} reached']); continue
            if cap.total + est.st_size > MAX_TOTAL:
                cap.skipped.append([rp, f'total size limit {MAX_TOTAL // 1024} KiB reached']); continue
            try:
                data = _read_stable(e.path, est.st_size)
            except CaptureChanged:
                raise
            except (OSError, CaptureError):
                cap.skipped.append([rp, 'not readable']); continue
            if b'\0' in data[:8192]:
                cap.skipped.append([rp, 'binary content']); continue
            try:
                data.decode('utf-8')
            except UnicodeDecodeError:
                cap.skipped.append([rp, 'not UTF-8 text']); continue
            cap.files[rp] = data
            cap.total += len(data)
    cap.skipped.sort()
    return cap


# ---------- grouping into root artifacts (contract guardian-roots-1) ----------
def _name(p):
    return PurePosixPath(p).name.lower()


def _top(p):
    return len(PurePosixPath(p).parts) == 1


def group(path):
    """Return the set of branch input groups a captured file belongs to (every text file is scanned)."""
    n = _name(path)
    parts = [x.lower() for x in PurePosixPath(path).parts]
    g = {'rg_texts'}
    if (n.startswith('requirements') and n.endswith('.txt') and (len(parts) == 1 or (len(parts) == 2 and parts[0] == 'requirements'))) or (n == 'pyproject.toml' and _top(path)):
        g.add('rg_manifests')
    if _top(path) and re.match(r'^(license|licence|copying|notice|third[-_]party[-_]notices)', n):
        g.add('rg_licenses')
    if _top(path) and n.startswith('readme'):
        g.add('rg_readmes')
    if n.endswith('.xml') and (re.search(r'junit|test', n) or any(x in ('reports', 'test-results', 'test_reports', 'test-reports') for x in parts[:-1])):
        g.add('rg_tests')
    if n.endswith('.json') and n not in ('package.json', 'package-lock.json', 'tsconfig.json', 'composer.json') and (
            any(x in ('config', 'configs', 'deploy', 'deployment') for x in parts[:-1]) or re.search(r'(^|[._-])(config|deploy|deployment|settings)([._-]|\.json$)', n)):
        g.add('rg_configs')
    return g


def bundle(cap, kind):
    files = [{'path': p, 'sha256': hashlib.sha256(d).hexdigest(), 'b64': base64.b64encode(d).decode('ascii')}
             for p, d in sorted(cap.files.items()) if kind in group(p)]
    return canon.dumps({'contract': 'guardian-roots-1', 'files': files})


def roots(cap):
    """Seven root artifacts: per-branch file bundles plus a capture manifest (paths, digests, skips)."""
    out = {k: bundle(cap, k) for k in ('rg_manifests', 'rg_licenses', 'rg_readmes', 'rg_texts', 'rg_tests', 'rg_configs')}
    out['rg_capture'] = canon.dumps({
        'contract': CONTRACT, 'project': cap.alias,
        'files': [{'path': p, 'bytes': len(d), 'sha256': hashlib.sha256(d).hexdigest()} for p, d in sorted(cap.files.items())],
        'skipped': [{'path': p, 'reason': r} for p, r in cap.skipped],
        'limits': {'max_files': MAX_FILES, 'max_file_bytes': MAX_FILE, 'max_total_bytes': MAX_TOTAL, 'max_depth': MAX_DEPTH},
        'totals': {'files': len(cap.files), 'bytes': cap.total, 'skipped': len(cap.skipped)},
    })
    return out


def files_of(bundle_bytes):
    d = canon.loads(bundle_bytes)
    if d.get('contract') != 'guardian-roots-1' or not isinstance(d.get('files'), list):
        raise ValueError('invalid guardian bundle')
    return {f['path']: base64.b64decode(f['b64'], validate=True) for f in d['files']}
