"""Regression tests for 3rd workflow (Config JSON compliance audit) and live workspace/owner-bridge MCP."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from nexus.contracts import FixtureRegistry
from nexus.graph_scope import GoalRegistry
from nexus.independent_tools import TOOLS
from nexus.mcp_stdio import Session
from nexus.studio import Server, Studio
from nexus import studio_exports

ROOT = Path(__file__).resolve().parent.parent

VALID_PROD_CONFIG = json.dumps({
    "service": "سرویس-پرداخت",
    "environment": "production",
    "timeout_ms": 4000,
    "max_retries": 2,
    "tls_enabled": True,
    "endpoints": ["https://api.internal/pay"],
    "allowed_tools": ["fetch_rate", "emit_receipt"],
    "debug": False,
})

WARN_CONFIG = json.dumps({
    "service": "legacy-agent",
    "environment": "production",
    "timeout_ms": 15000,
    "max_retries": 6,
    "tls_enabled": False,
    "endpoints": ["http://insecure.local/hook"],
    "allowed_tools": ["*"],
    "debug": True,
})


class ConfigWorkflowAndMcpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.studio = Studio(self.root, "fixture")
        self.addCleanup(self.studio.close)

    def test_config_goal_scope_recovery_and_identical_report_and_pdf(self):
        scoped = GoalRegistry(FixtureRegistry(TOOLS), "config_html", live=False).tools()
        self.assertEqual({t.id for t in scoped}, {"config_parse", "config_direct_audit", "config_policy_eval", "config_render"})

        normal = self.studio.execute({"kind": "config", "input": VALID_PROD_CONFIG, "fail": [], "adaptive": False, "controlled": False})
        rebuilt = self.studio.execute({"kind": "config", "input": VALID_PROD_CONFIG, "fail": ["config_direct_audit"], "adaptive": False, "controlled": True})
        self.assertTrue(normal["view"]["success"])
        self.assertTrue(rebuilt["view"]["success"])
        self.assertEqual(normal["view"]["calls"], ["config_parse", "config_direct_audit"])
        self.assertEqual(rebuilt["view"]["calls"], ["config_parse", "config_direct_audit", "config_policy_eval", "config_render"])
        self.assertEqual(normal["report"], rebuilt["report"])
        self.assertIn("<th>Passed checks</th><td>5</td>", normal["report"])
        self.assertIn("<th>Warnings</th><td>0</td>", normal["report"])

        warn_res = self.studio.execute({"kind": "config", "input": WARN_CONFIG, "fail": [], "adaptive": False, "controlled": False})
        self.assertTrue(warn_res["view"]["success"])
        self.assertIn("<th>Passed checks</th><td>0</td>", warn_res["report"])
        self.assertIn("<th>Warnings</th><td>5</td>", warn_res["report"])

        if studio_exports.available():
            pdf_bytes = studio_exports.pdf(self.root, normal["view"]["run_id"])
            self.assertTrue(pdf_bytes.startswith(b"%PDF-"))

    def test_config_safe_stop_limits_and_invalid_inputs(self):
        stopped = self.studio.execute({
            "kind": "config",
            "input": VALID_PROD_CONFIG,
            "fail": ["config_direct_audit", "config_render"],
            "adaptive": False,
            "controlled": True,
        })
        self.assertFalse(stopped["view"]["success"])
        self.assertIsNone(stopped["report"])

        bad_inputs = [
            "",
            "{bad json",
            "[]",
            json.dumps({"service": "x"}),
            json.dumps({"service": "x", "environment": "production", "timeout_ms": -5, "max_retries": 1, "tls_enabled": True, "endpoints": ["https://a"], "allowed_tools": []}),
            json.dumps({"service": "x", "environment": "production", "timeout_ms": True, "max_retries": 1, "tls_enabled": True, "endpoints": ["https://a"], "allowed_tools": []}),
            json.dumps({"service": "x", "environment": "production", "timeout_ms": 1000, "max_retries": -1, "tls_enabled": True, "endpoints": ["https://a"], "allowed_tools": []}),
            json.dumps({"service": "x", "environment": "production", "timeout_ms": 1000, "max_retries": 1, "tls_enabled": True, "endpoints": ["ftp://bad"], "allowed_tools": []}),
        ]
        for raw in bad_inputs:
            with self.assertRaises(ValueError):
                self.studio.execute({"kind": "config", "input": raw, "fail": [], "adaptive": False, "controlled": False})

    def test_config_guided_restart_survival(self):
        req = {"kind": "config", "input": VALID_PROD_CONFIG, "fail": ["config_direct_audit"], "controlled": True, "policy": "guided"}
        a = self.studio.guided.start(req)
        self.assertEqual(a["status"], "awaiting_approval")
        b = self.studio.guided.decide({"run_id": a["view"]["run_id"], "ticket": a["proposal"]["ticket"], "approve": True})
        self.assertEqual(b["proposal"]["reason"], "recovery")
        self.assertEqual(b["proposal"]["failure_details"][0]["tool"], "config_direct_audit")
        self.studio.close()
        s2 = Studio(self.root, "fixture")
        self.addCleanup(s2.close)
        c = s2.guided.decide({"run_id": b["view"]["run_id"], "ticket": b["proposal"]["ticket"], "approve": True})
        self.assertTrue(c["view"]["success"])
        self.assertEqual(c["view"]["calls"].count("config_parse"), 1)
        self.studio = s2

    def test_mcp_workspace_single_owner_and_live_owner_bridge(self):
        a = self.studio.execute({"kind": "config", "input": VALID_PROD_CONFIG, "fail": ["config_direct_audit"], "adaptive": False, "controlled": True})
        rid = a["view"]["run_id"]

        # While Studio holds owner lock, opening a separate --workspace MCP process must fail closed (no concurrent writer!).
        busy = subprocess.run(
            [sys.executable, "-m", "nexus.mcp_stdio", "--workspace", str(self.root), "--mode", "fixture"],
            input="",
            capture_output=True,
            text=True,
            cwd=ROOT,
            timeout=10,
        )
        self.assertNotEqual(busy.returncode, 0)
        self.assertIn("already open", busy.stderr)

        # While Studio owns workspace, --studio-url MCP bridge queries live owner securely over authenticated loopback HTTP.
        with Server(self.studio) as srv:
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                env = dict(os.environ, NEXUS_MCP_TOKEN=srv.token)
                reqs = [
                    {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
                    {"jsonrpc": "2.0", "method": "notifications/initialized"},
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                    {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "list_runs", "arguments": {}}},
                    {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "inspect_graph_run", "arguments": {"run_id": rid}}},
                    {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "explain_graph_lineage", "arguments": {"run_id": rid, "kind": "config_html"}}},
                    {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "catalog_status", "arguments": {}}},
                    {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "inspect_graph_run", "arguments": {"run_id": "../etc"}}},
                ]
                proc = subprocess.run(
                    [sys.executable, "-m", "nexus.mcp_stdio", "--studio-url", srv.origin],
                    input="\n".join(map(json.dumps, reqs)) + "\n",
                    capture_output=True,
                    text=True,
                    env=env,
                    cwd=ROOT,
                    timeout=15,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                msgs = {m["id"]: m for m in map(json.loads, proc.stdout.splitlines())}
                # R3: --studio-url also exposes the five mission tools after the four read-only graph tools.
                self.assertEqual([t["name"] for t in msgs[2]["result"]["tools"]], ["list_runs", "inspect_graph_run", "explain_graph_lineage", "catalog_status",
                                                                                   "list_supported_missions", "submit_mission", "get_mission_status", "get_verified_result", "is_still_trusted"])
                runs_data = json.loads(msgs[3]["result"]["content"][0]["text"])
                self.assertEqual(runs_data["runs"][0]["run_id"], rid)
                run_data = json.loads(msgs[4]["result"]["content"][0]["text"])
                self.assertEqual(run_data["goal"], "config_html")
                lin = json.loads(msgs[5]["result"]["content"][0]["text"])
                self.assertEqual({x["kind"] for x in lin["lineage"]}, {"config", "config_entries", "config_findings", "config_html"})
                cat = json.loads(msgs[6]["result"]["content"][0]["text"])
                # R3: the seeded graph also holds the installed Release Guardian providers (rg_*).
                self.assertEqual(len([t for t in cat["catalog"] if not t["id"].startswith("rg_")]), 12)
                self.assertEqual(msgs[7]["error"]["code"], -32602)
            finally:
                srv.shutdown()
                th.join()

        # After closing Studio, direct --workspace MCP acquires clean single-owner lease and exits cleanly.
        self.studio.close()
        reqs_ws = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "list_runs", "arguments": {}}},
        ]
        proc2 = subprocess.run(
            [sys.executable, "-m", "nexus.mcp_stdio", "--workspace", str(self.root), "--mode", "fixture"],
            input="\n".join(map(json.dumps, reqs_ws)) + "\n",
            capture_output=True,
            text=True,
            cwd=ROOT,
            timeout=15,
        )
        self.assertEqual(proc2.returncode, 0, proc2.stderr)
        rows2 = list(map(json.loads, proc2.stdout.splitlines()))
        self.assertEqual(json.loads(rows2[-1]["result"]["content"][0]["text"])["runs"][0]["run_id"], rid)
