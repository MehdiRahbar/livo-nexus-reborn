"""Read-only MCP stdio interface (2025-11-25) for LIVO Nexus Reborn.
Supports three mutually exclusive strictly bounded targets:
1) --view <path-to-view.json>: single run receipt & artifact lineage inspection.
2) --workspace <dir> [--mode relate|fixture]: single-owner workspace lease inspection (no concurrent writer).
3) --studio-url http://127.0.0.1:<port> (scoped agent token via NEXUS_MCP_TOKEN env var): loopback bridge through the active
   server owner. Adds the mission tools (submit_mission, get_mission_status, get_verified_result, list_supported_missions,
   is_still_trusted). The agent token cannot approve routes, inject faults, edit the graph or publish advisories.
No arbitrary Cypher, filesystem paths, code execution, or direct database writes.
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

from . import graph_inspect
from .run_view import explain, load

VERSION = "2025-11-25"
MAX_LINE = 65536

VIEW_TOOLS = [
    {
        "name": "inspect_run",
        "description": "Read redacted Nexus run receipt metadata (not an authenticated audit log).",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "explain_artifact",
        "description": "Read recorded lineage of an artifact by kind. No artifact bytes are returned.",
        "inputSchema": {
            "type": "object",
            "properties": {"kind": {"type": "string", "minLength": 1, "maxLength": 128}},
            "required": ["kind"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
]

GRAPH_TOOLS = [
    {
        "name": "list_runs",
        "description": "List bounded run IDs and statuses recorded in the active Nexus workspace.",
        "inputSchema": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 50}},
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "inspect_graph_run",
        "description": "Inspect live redacted graph receipt metadata and trace for a 32-hex run_id.",
        "inputSchema": {
            "type": "object",
            "properties": {"run_id": {"type": "string", "pattern": "^[0-9a-f]{32}$"}},
            "required": ["run_id"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "explain_graph_lineage",
        "description": "Query live DEPENDS_ON artifact lineage by validated run_id and artifact kind.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_id": {"type": "string", "pattern": "^[0-9a-f]{32}$"},
                "kind": {"type": "string", "minLength": 1, "maxLength": 128},
            },
            "required": ["run_id", "kind"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "catalog_status",
        "description": "Inspect active Relate Tool capability graph and isolated failure observation counters.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
]


RUN_ID = {"type": "string", "pattern": "^[0-9a-f]{32}$"}

# Mission tools (only with --studio-url and the scoped agent token). Agents can submit and read;
# approving a guided route, injecting faults, editing the graph or publishing advisories stay human-only.
MISSION_TOOLS = [
    {
        "name": "list_supported_missions",
        "description": "List the missions this LIVO workspace supports, their inputs, the configured project aliases and policies.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "submit_mission",
        "description": (
            "Submit a mission. Release Guardian ('guardian') takes a project alias from list_supported_missions; csv/text/config take input text. "
            "With policy 'guided' the run pauses until a human approves the route in the LIVO UI; agents cannot approve. "
            "request_id makes the call idempotent: repeating it returns the same run."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mission": {"type": "string", "enum": ["guardian", "csv", "text", "config"]},
                "policy": {"type": "string", "enum": ["guided", "balanced", "economy"]},
                "request_id": {"type": "string", "pattern": "^[A-Za-z0-9_.:-]{1,64}$"},
                "project": {"type": "string", "minLength": 1, "maxLength": 64},
                "input": {"type": "string", "maxLength": 131072},
            },
            "required": ["mission", "policy", "request_id"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "get_mission_status",
        "description": "Status of a submitted mission: awaiting_human_approval, complete, stopped, or interrupted_or_running.",
        "inputSchema": {"type": "object", "properties": {"run_id": RUN_ID}, "required": ["run_id"], "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "get_verified_result",
        "description": "The verified HTML report of a completed mission, only if it passed integrity checks and is still trusted (not under recall).",
        "inputSchema": {"type": "object", "properties": {"run_id": RUN_ID}, "required": ["run_id"], "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "is_still_trusted",
        "description": "Whether a past result is still trusted: checks its receipts against active provider advisories, deletion and repair lineage.",
        "inputSchema": {"type": "object", "properties": {"run_id": RUN_ID}, "required": ["run_id"], "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
]
MISSION_PATHS = {
    "list_supported_missions": "/api/agent/missions",
    "submit_mission": "/api/agent/submit",
    "get_mission_status": "/api/agent/status",
    "get_verified_result": "/api/agent/result",
    "is_still_trusted": "/api/agent/trust",
}


def _mission_args(name, args):
    """Validate mission tool arguments locally (the server validates again)."""
    if name == "list_supported_missions":
        return {} if not args else None
    if name != "submit_mission":
        if set(args) != {"run_id"} or not isinstance(args["run_id"], str) or not re.fullmatch(r"[0-9a-f]{32}", args["run_id"]):
            return None
        return {"run_id": args["run_id"]}
    keys = set(args)
    if not {"mission", "policy", "request_id"} <= keys or not keys <= {"mission", "policy", "request_id", "project", "input"}:
        return None
    if args["mission"] not in ("guardian", "csv", "text", "config") or args["policy"] not in ("guided", "balanced", "economy"):
        return None
    if not isinstance(args["request_id"], str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", args["request_id"]):
        return None
    if args["mission"] == "guardian":
        if "input" in args or not isinstance(args.get("project"), str) or not 0 < len(args["project"]) <= 64:
            return None
    elif "project" in args or not isinstance(args.get("input"), str) or len(args["input"]) > 131072:
        return None
    return dict(args)


def _loopback_post(origin, token, path, payload):
    parsed = urllib.parse.urlparse(origin)
    if parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost") or parsed.path not in ("", "/"):
        raise ValueError("studio_url must be a loopback http://127.0.0.1:<port> origin")
    base = f"http://{parsed.netloc}"
    req = urllib.request.Request(
        base + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Origin": base, "X-Nexus-Token": token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.load(r)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            body = json.loads(exc.read(4096) or b"{}")
            if isinstance(body, dict) and isinstance(body.get("error"), str):
                detail = ": " + body["error"][:300]
        except (ValueError, OSError):
            pass
        raise ValueError(f"owner bridge HTTP {exc.code}{detail}") from exc


class Session:
    def __init__(self, path=None, *, studio=None, studio_url=None, studio_token=None):
        self.path = path
        self.studio = studio
        self.studio_url = studio_url
        self.studio_token = studio_token
        self.graph_mode = studio is not None or studio_url is not None
        self.mission_mode = studio_url is not None
        self.tools = (GRAPH_TOOLS + MISSION_TOOLS if self.mission_mode else GRAPH_TOOLS) if self.graph_mode else VIEW_TOOLS
        self.phase = 0

    def _call_graph_tool(self, name, args):
        if name == "list_runs":
            if not set(args) <= {"limit"}:
                return None, (-32602, "Unexpected arguments")
            limit = args.get("limit", 30)
            if type(limit) is not int or not 1 <= limit <= 50:
                return None, (-32602, "Invalid limit")
            if self.studio is not None:
                return graph_inspect.list_runs(self.studio, limit), None
            return _loopback_post(self.studio_url, self.studio_token, "/api/graph/runs", {"limit": limit}), None

        if name == "inspect_graph_run":
            if set(args) != {"run_id"} or not isinstance(args["run_id"], str) or not re.fullmatch(r"[0-9a-f]{32}", args["run_id"]):
                return None, (-32602, "Invalid run_id")
            if self.studio is not None:
                return graph_inspect.inspect_run_graph(self.studio, args["run_id"]), None
            return _loopback_post(self.studio_url, self.studio_token, "/api/graph/run", {"run_id": args["run_id"]}), None

        if name == "explain_graph_lineage":
            if (
                set(args) != {"run_id", "kind"}
                or not isinstance(args["run_id"], str)
                or not re.fullmatch(r"[0-9a-f]{32}", args["run_id"])
                or not isinstance(args["kind"], str)
                or not 0 < len(args["kind"]) <= 128
            ):
                return None, (-32602, "Invalid run_id or kind")
            if self.studio is not None:
                return graph_inspect.explain_artifact_lineage(self.studio, args["run_id"], args["kind"]), None
            return _loopback_post(
                self.studio_url,
                self.studio_token,
                "/api/graph/lineage",
                {"run_id": args["run_id"], "kind": args["kind"]},
            ), None

        if name == "catalog_status":
            if args:
                return None, (-32602, "Unexpected arguments")
            if self.studio is not None:
                return graph_inspect.catalog_status(self.studio), None
            return _loopback_post(self.studio_url, self.studio_token, "/api/graph/catalog", {}), None

        return None, (-32602, "Unknown tool or arguments")

    def handle(self, r):
        def err(code, msg):
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": msg}}

        if not isinstance(r, dict):
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
        rid = r.get("id")
        has_id = "id" in r
        if has_id and (rid is None or type(rid) not in (int, str)):
            rid = None
            return err(-32600, "Invalid id")
        if r.get("jsonrpc") != "2.0" or not isinstance(r.get("method"), str):
            return err(-32600, "Invalid request")
        m = r["method"]
        p = r.get("params", {})
        if not has_id:
            if m == "notifications/initialized" and self.phase == 1:
                self.phase = 2
            return None
        if not isinstance(p, dict):
            return err(-32602, "Invalid params")

        def ok(v):
            return {"jsonrpc": "2.0", "id": rid, "result": v}

        if m == "ping":
            return ok({})
        if m == "initialize":
            if (
                self.phase
                or not isinstance(p.get("protocolVersion"), str)
                or not isinstance(p.get("capabilities"), dict)
                or not isinstance(p.get("clientInfo"), dict)
            ):
                return err(-32602, "Invalid initialize")
            self.phase = 1
            return ok(
                {
                    "protocolVersion": VERSION,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "livo-nexus-reborn-mcp", "version": "1.0.0"},
                }
            )
        if self.phase != 2:
            return err(-32002, "Not initialized")
        if m == "tools/list":
            return ok({"tools": self.tools})
        if m != "tools/call":
            return err(-32601, "Method not found")

        name = p.get("name")
        args = p.get("arguments", {})
        if not isinstance(args, dict):
            return err(-32602, "Unknown tool or arguments")

        if self.mission_mode and name in MISSION_PATHS:
            clean = _mission_args(name, args)
            if clean is None:
                return err(-32602, "Invalid arguments for " + name)
            try:
                result = _loopback_post(self.studio_url, self.studio_token, MISSION_PATHS[name], clean)
                return ok({"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=True, sort_keys=True)}], "isError": False})
            except (OSError, ValueError, KeyError, TypeError) as exc:
                return ok({"content": [{"type": "text", "text": f"Mission request failed: {exc}"}], "isError": True})

        if self.graph_mode:
            allowed = {t["name"] for t in GRAPH_TOOLS}
            if name not in allowed:
                return err(-32602, "Unknown tool or arguments")
            try:
                result, rpc_err = self._call_graph_tool(name, args)
                if rpc_err is not None:
                    return err(rpc_err[0], rpc_err[1])
                return ok({"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=True, sort_keys=True)}], "isError": False})
            except (OSError, ValueError, KeyError, TypeError) as exc:
                return ok({"content": [{"type": "text", "text": f"Graph inspection unavailable: {exc}"}], "isError": True})

        if name not in ("inspect_run", "explain_artifact"):
            return err(-32602, "Unknown tool or arguments")
        if name == "inspect_run" and args:
            return err(-32602, "Unexpected arguments")
        if name == "explain_artifact" and (set(args) != {"kind"} or not isinstance(args["kind"], str) or not 0 < len(args["kind"]) <= 128):
            return err(-32602, "Invalid kind")
        try:
            view = load(self.path)
            result = view if name == "inspect_run" else explain(view, args["kind"])
            return ok({"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=True, sort_keys=True)}], "isError": False})
        except (OSError, ValueError, KeyError, TypeError):
            return ok({"content": [{"type": "text", "text": "Evidence unavailable or invalid artifact"}], "isError": True})


def main():
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--view")
    g.add_argument("--workspace")
    g.add_argument("--studio-url")
    p.add_argument("--mode", choices=("relate", "fixture"), default="relate")
    a = p.parse_args()

    studio = None
    try:
        if a.workspace:
            from .studio import Studio
            studio = Studio(a.workspace, a.mode)
            s = Session(studio=studio)
        elif a.studio_url:
            tok = os.environ.get("NEXUS_MCP_TOKEN", "")
            if not tok:
                print("NEXUS_MCP_TOKEN required for --studio-url", file=sys.stderr)
                return 2
            s = Session(studio_url=a.studio_url, studio_token=tok)
        else:
            s = Session(a.view)

        while True:
            b = sys.stdin.buffer.readline(MAX_LINE + 1)
            if not b:
                break
            if len(b) > MAX_LINE:
                # Bound memory even when a sender never terminates an oversized message.
                return 2
            try:
                r = json.loads(b)
            except (ValueError, UnicodeError):
                response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
            else:
                response = s.handle(r)
            if response is not None:
                print(json.dumps(response, ensure_ascii=True), flush=True)
        return 0
    finally:
        if studio is not None:
            studio.close()


if __name__ == "__main__":
    raise SystemExit(main())
