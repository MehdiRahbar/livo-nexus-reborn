"""Mandatory native Relate tests for Config JSON workflow graph causality and live MCP inspection."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request

from nexus.studio import Server, Studio
from test_config_and_live_mcp import ROOT, VALID_PROD_CONFIG


@unittest.skipUnless(os.getenv("NEXUS_REQUIRE_RELATE") == "1", "real Relate gate not requested")
class LiveConfigAndMcpRelate(unittest.TestCase):
    def test_config_cypher_causality_and_live_relate_mcp(self):
        with tempfile.TemporaryDirectory(prefix="nexus-live-cfg-") as d:
            s = Studio(d, "relate", seed=True)
            try:
                normal = s.execute({"kind": "config", "input": VALID_PROD_CONFIG, "fail": [], "adaptive": False, "controlled": False})
                rid = normal["view"]["run_id"]
                self.assertEqual(normal["view"]["mode"], "RELATE")
                self.assertEqual(normal["view"]["calls"], ["config_parse", "config_direct_audit"])

                # Mutate Relate graph via Cypher with ZERO fault injection; route shifts to alternate 3-step path.
                s.registry.conn.execute("MATCH (t:Tool {id:$id}) DETACH DELETE t", {"id": "config_direct_audit"})
                shifted = s.execute({"kind": "config", "input": VALID_PROD_CONFIG, "fail": [], "adaptive": False, "controlled": False})
                rid_shift = shifted["view"]["run_id"]
                self.assertEqual(shifted["view"]["calls"], ["config_parse", "config_policy_eval", "config_render"])
                self.assertEqual(normal["report"], shifted["report"])
            finally:
                s.close()

            # Reopen on a dedicated single owner thread hosting Server (matching Relate thread-affinity).
            ready = threading.Event()
            holder = {}

            def run_owner():
                st = Studio(d, "relate")
                try:
                    with Server(st) as srv:
                        holder["srv"] = srv
                        holder["origin"] = srv.origin
                        holder["token"] = srv.token
                        ready.set()
                        srv.serve_forever()
                finally:
                    st.close()

            th = threading.Thread(target=run_owner, daemon=True)
            th.start()
            self.assertTrue(ready.wait(timeout=15))
            try:
                origin = holder["origin"]
                token = holder["token"]

                # Reopened workspace still uses shifted 3-step route over HTTP without fault injection!
                post_req = urllib.request.Request(
                    origin + "/api/run",
                    data=json.dumps({"kind": "config", "input": VALID_PROD_CONFIG, "fail": [], "adaptive": False, "controlled": False}).encode(),
                    headers={"Content-Type": "application/json", "Origin": origin, "X-Nexus-Token": token},
                )
                with urllib.request.urlopen(post_req, timeout=20) as r:
                    reopened = json.load(r)
                self.assertEqual(reopened["view"]["calls"], ["config_parse", "config_policy_eval", "config_render"])
                self.assertEqual(normal["report"], reopened["report"])

                # Live read-only MCP bridge queries running Server owner on its single Relate thread.
                env = dict(os.environ, NEXUS_MCP_TOKEN=token)
                reqs = [
                    {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "native", "version": "1"}}},
                    {"jsonrpc": "2.0", "method": "notifications/initialized"},
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "list_runs", "arguments": {}}},
                    {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "explain_graph_lineage", "arguments": {"run_id": rid_shift, "kind": "config_html"}}},
                    {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "catalog_status", "arguments": {}}},
                ]
                proc = subprocess.run(
                    [sys.executable, "-m", "nexus.mcp_stdio", "--studio-url", origin],
                    input="\n".join(map(json.dumps, reqs)) + "\n",
                    capture_output=True,
                    text=True,
                    env=env,
                    cwd=ROOT,
                    timeout=15,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                by_id = {m["id"]: m for m in map(json.loads, proc.stdout.splitlines())}
                runs_payload = json.loads(by_id[2]["result"]["content"][0]["text"])
                self.assertEqual(runs_payload["mode"], "RELATE")
                self.assertIn(rid, [x["run_id"] for x in runs_payload["runs"]])
                lin_payload = json.loads(by_id[3]["result"]["content"][0]["text"])
                self.assertEqual(lin_payload["mode"], "RELATE")
                self.assertEqual({a["kind"] for a in lin_payload["lineage"]}, {"config", "config_entries", "config_findings", "config_html"})
                cat_payload = json.loads(by_id[4]["result"]["content"][0]["text"])
                self.assertNotIn("config_direct_audit", [t["id"] for t in cat_payload["catalog"]])
            finally:
                holder["srv"].shutdown()
                th.join(timeout=10)
