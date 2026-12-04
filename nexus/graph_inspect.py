"""Bounded read-only graph & workspace inspection helpers executed strictly by the single workspace owner.
Exposes no arbitrary Cypher, filesystem paths, artifact payload bytes, or private user inputs.
"""
import json
import re

from .catalog_meta import annotate_catalog
from .independent_tools import TOOLS
from .phase6 import REVISION
from .recent_history import Policy, RecentHistory
from .run_view import build, explain, load
from .studio_exports import history as export_history


def _validate_run_id(run_id):
    if not isinstance(run_id, str) or not re.fullmatch(r"[0-9a-f]{32}", run_id):
        raise ValueError("invalid run_id: expected 32 lowercase hex characters")
    return run_id


def list_runs(studio, limit=30):
    """List workspace runs from Relate graph + redacted metadata (no user input)."""
    studio.ensure_open()
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("limit must be an integer between 1 and 50")
    meta_by_id = {row["run_id"]: row for row in export_history(studio.root, limit=100)}
    if studio.mode != "relate":
        return {"mode": "FIXTURE_TEST_ONLY", "runs": export_history(studio.root, limit=limit)}

    rows = studio.registry.conn.execute(
        "MATCH (r:NexusRun) RETURN r.id AS run_id, r.scope AS scope, r.blocked AS blocked ORDER BY run_id"
    ).fetchall()
    out = []
    # Preserve mtime order for runs that also have view.json, then append graph-only runs safely.
    seen = set()
    for rid, meta in meta_by_id.items():
        if len(out) >= limit:
            break
        out.append(meta)
        seen.add(rid)
    for row in rows:
        rid = row["run_id"]
        if rid in seen or len(out) >= limit:
            continue
        blocked = json.loads(row["blocked"]) if row["blocked"] else []
        out.append({
            "run_id": rid,
            "mode": "RELATE",
            "goal": None,
            "success": None,
            "profile": None,
            "status_kind": "graph_recorded",
            "status_label": "Recorded in Relate",
            "status_reason": f"Live NexusRun node with {len(blocked)} blocked tool(s).",
            "exportable": False,
            "blocked_count": len(blocked),
        })
    return {"mode": "RELATE", "runs": out}


def inspect_run_graph(studio, run_id):
    """Return redacted run receipt and graph lineage structure from studio.rl or saved view."""
    studio.ensure_open()
    rid = _validate_run_id(run_id)
    vpath = studio.root / rid / "view.json"
    view_meta = None
    if vpath.exists() and not vpath.is_symlink():
        try:
            view_meta = load(vpath)
        except (ValueError, OSError):
            view_meta = None

    if studio.mode == "relate":
        from .relate_runs import RelateRunStore
        state = RelateRunStore(studio.registry, rid).load()
        if not state.artifacts and not state.trace and view_meta is None:
            raise ValueError("unknown run_id")
        if state.artifacts or state.trace:
            goal = view_meta.get("goal") if view_meta else None
            success = view_meta.get("success") if view_meta else False
            calls = view_meta.get("calls", [t for t, _ in state.trace]) if view_meta else [t for t, _ in state.trace]
            catalog = [t for t in studio.registry.tools() if t.id in {x.id for x in TOOLS}]
            summary = build(state, "RELATE", catalog, calls, goal or "unknown", success)
            summary["run_id"] = rid
            if view_meta:
                for k in ("profile", "adaptive", "error", "decisions", "execution_mode"):
                    if k in view_meta:
                        summary[k] = view_meta[k]
            return summary
    if view_meta is None:
        raise ValueError("unknown run_id")
    return view_meta


def explain_artifact_lineage(studio, run_id, kind):
    """Trace recorded dependency lineage for a specific artifact kind inside a run."""
    if not isinstance(kind, str) or not 0 < len(kind) <= 128:
        raise ValueError("invalid artifact kind")
    view = inspect_run_graph(studio, run_id)
    return explain(view, kind) | {"run_id": run_id}


def catalog_status(studio):
    """Return live tool catalog graph edges and per-profile recent failure telemetry."""
    studio.ensure_open()
    allowed = {t.id for t in TOOLS}
    tools = [t for t in (studio.registry.tools() if studio.mode == "relate" else TOOLS) if t.id in allowed]
    annotated = annotate_catalog(tools)
    profiles = {}
    if studio.mode == "relate":
        from .relate_recent import RelateRecentHistory
        for prof in ("normal-studio-v1", "controlled-studio-v1"):
            snap = RelateRecentHistory(studio.registry, prof, REVISION, Policy()).snapshot()
            profiles[prof] = {k: {"ok": s.ok, "failed": s.failed, "elapsed_ms": round(s.elapsed_ns / 1e6, 2)} for k, s in snap.items()}
    else:
        hp = studio.root / "history.sqlite"
        for prof in ("normal-studio-v1", "controlled-studio-v1"):
            snap = RecentHistory(hp, prof, REVISION, Policy()).snapshot() if hp.exists() else {}
            profiles[prof] = {k: {"ok": s.ok, "failed": s.failed, "elapsed_ms": round(s.elapsed_ns / 1e6, 2)} for k, s in snap.items()}
    return {
        "mode": "RELATE" if studio.mode == "relate" else "FIXTURE_TEST_ONLY",
        "catalog": annotated,
        "recent_observations": profiles,
    }
