"""Trust Center: truthful local data inventory and bounded data controls (contract `r3-trust-1`).

What LIVO stores (all local, inside the workspace folder):
* studio.rl (Relate): capability graph; per-run checkpoint artifacts including the run's input and intermediates
  (needed for resume, reuse and independent re-verification); append-only provenance receipts (digests only).
* approvals.sqlite: pending Guided approvals hold the full request (including input) until decided or expired;
  terminal rows keep only the run id. secure_delete is enabled and VACUUM runs after deletions.
* <run>/view.json (redacted receipts, no input bytes) and <run>/report.html (the verified output).
Limits: deletion is logical in Relate (no forensic erase); exported files you downloaded are outside LIVO's control.
"""
import os
import shutil
import sqlite3
from contextlib import closing

from . import require_run_id
from .provenance import mark_deleted, mark_forgotten

STORAGE = [
    {'item': 'Capability graph', 'where': 'studio.rl (Relate)', 'why': 'Decides which trusted providers exist, are enabled and what they cost', 'contains_input': False},
    {'item': 'Run checkpoints', 'where': 'studio.rl: NexusRun / NexusRunArtifact', 'why': 'Resume after crash, Reuse, independent re-verification', 'contains_input': True},
    {'item': 'Provenance receipts', 'where': 'studio.rl: RunRecord / Receipt / ProviderVersion / Advisory', 'why': 'Reroute, Reuse and Recall decisions; digests only', 'contains_input': False},
    {'item': 'Pending approvals', 'where': 'approvals.sqlite', 'why': 'Guided approvals survive restarts for 15 minutes', 'contains_input': True},
    {'item': 'Run evidence', 'where': '<run id>/view.json', 'why': 'Redacted receipts shown in the Evidence vault', 'contains_input': False},
    {'item': 'Verified reports', 'where': '<run id>/report.html', 'why': 'The verified output you can download', 'contains_input': 'derived'},
]


def _count(conn, q, p=None):
    rows = conn.execute(q, p or {}).fetchall()
    return rows[0]['n'] if rows else 0


def inventory(studio):
    root = studio.root
    folders = [p for p in root.iterdir() if p.is_dir() and len(p.name) == 32]
    reports = [p / 'report.html' for p in folders if (p / 'report.html').is_file()]
    out = {'storage': STORAGE, 'workspace': {'run_folders': len(folders), 'reports': len(reports), 'report_bytes': sum(p.stat().st_size for p in reports)}}
    ap = root / 'approvals.sqlite'
    if ap.exists():
        with closing(sqlite3.connect(ap)) as c:
            rows = dict(c.execute('SELECT status, count(*) FROM approvals GROUP BY status').fetchall())
            free = c.execute('PRAGMA freelist_count').fetchone()[0]
            sd = c.execute('PRAGMA secure_delete').fetchone()[0]
        out['approvals'] = {'rows': rows, 'bytes': ap.stat().st_size, 'free_pages': free, 'wal_present': (root / 'approvals.sqlite-wal').exists(), 'secure_delete_default': bool(sd)}
    if studio.mode == 'relate':
        conn = studio.registry.conn
        out['graph'] = {
            'checkpoint_runs': _count(conn, 'MATCH (r:NexusRun) RETURN count(r) AS n'),
            'checkpoint_artifacts': _count(conn, 'MATCH (a:NexusRunArtifact) RETURN count(a) AS n'),
            'artifacts_with_data': _count(conn, "MATCH (a:NexusRunArtifact) WHERE a.data <> '' RETURN count(a) AS n"),
            'stored_data_chars': _count(conn, "MATCH (a:NexusRunArtifact) WHERE a.data <> '' RETURN sum(size(a.data)) AS n") or 0,
            'run_records': _count(conn, 'MATCH (r:RunRecord) RETURN count(r) AS n'),
            'forgotten_runs': _count(conn, 'MATCH (r:RunRecord) WHERE r.forgotten = true RETURN count(r) AS n'),
            'deleted_runs': _count(conn, 'MATCH (r:RunRecord) WHERE r.deleted = true RETURN count(r) AS n'),
            'receipts': _count(conn, 'MATCH (x:Receipt) RETURN count(x) AS n'),
            'active_advisories': _count(conn, 'MATCH (a:Advisory) WHERE a.active = true RETURN count(a) AS n'),
            'graph_changes': _count(conn, 'MATCH (e:GraphChange) RETURN count(e) AS n'),
        }
    out['limits'] = ['Deletion in Relate is logical; freed pages may remain in studio.rl until the database compacts them. This is not forensic erasure.',
                     'Reports you downloaded or exported are outside LIVO and are not deleted.',
                     'Forgetting a run keeps its digests and verified report but makes reuse and re-verification of that run impossible.',
                     'Pending approvals must be decided or expire before their input can be forgotten.']
    return out


def _not_pending(studio, rid):
    status, _ = studio.guided.mail.get(rid)
    if status in ('pending', 'executing'):
        raise ValueError('This run has a pending or active approval; decide it first.')


def forget_input(studio, rid):
    require_run_id(rid)
    if studio.mode != 'relate':
        raise ValueError('Forget input requires the native Relate workspace.')
    _not_pending(studio, rid)
    conn = studio.registry.conn
    if not conn.execute('MATCH (n:NexusRun {id:$r}) RETURN count(n) AS n', {'r': rid}).fetchall()[0]['n']:
        raise ValueError('unknown run')
    goal = conn.execute('MATCH (r:RunRecord {id:$r}) RETURN r.goal AS g', {'r': rid}).fetchall()
    keep = goal[0]['g'] if goal else None
    n = conn.execute("MATCH (a:NexusRunArtifact {run:$r}) WHERE a.kind <> $keep AND a.data <> '' SET a.data = '' RETURN count(a) AS n", {'r': rid, 'keep': keep or ''}).fetchall()[0]['n']
    mark_forgotten(conn, rid)
    return {'run_id': rid, 'artifacts_cleared': n, 'kept': keep, 'note': 'Inputs and intermediates removed from the run checkpoint; digests and the verified report remain. This run can no longer be reused or re-verified.'}


def delete_run(studio, rid):
    require_run_id(rid)
    _not_pending(studio, rid)
    folder = studio.root / rid
    if folder.is_symlink():
        raise ValueError('invalid run folder')
    removed = []
    if studio.mode == 'relate':
        conn = studio.registry.conn
        conn.execute('MATCH (a:NexusRunArtifact {run:$r}) DETACH DELETE a', {'r': rid})
        conn.execute('MATCH (n:NexusRun {id:$r}) DETACH DELETE n', {'r': rid})
        mark_deleted(conn, rid)
        removed.append('checkpoint artifacts')
    if folder.is_dir():
        for name in ('view.json', 'report.html', 'state.json'):
            p = folder / name
            if p.is_file() and not p.is_symlink():
                os.remove(p); removed.append(name)
        try:
            folder.rmdir()
        except OSError:
            shutil.rmtree(folder, ignore_errors=True)
    ap = studio.root / 'approvals.sqlite'
    if ap.exists():
        with closing(sqlite3.connect(ap)) as c:
            c.execute('PRAGMA secure_delete=ON')
            with c:
                c.execute("DELETE FROM approvals WHERE rid=? AND status NOT IN ('pending','executing')", (rid,))
            c.execute('VACUUM')
        removed.append('approval row')
    return {'run_id': rid, 'removed': removed, 'note': 'Provenance receipts (digests only) are kept so other runs that reused this work stay explainable.'}
