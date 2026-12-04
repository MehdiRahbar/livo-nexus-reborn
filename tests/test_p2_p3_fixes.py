"""Regression tests for Stage A LIVO branding and approved P2/P3 repairs."""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from nexus.studio import Studio, Server, MAX_BODY
from nexus import studio_exports
from nexus.catalog_meta import BRAND_NAME


class P2P3RepairsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.studio = Studio(self.root, "fixture")
        self.addCleanup(self.studio.close)

    def test_authoritative_field_validation_prevents_history_or_pending_leak(self):
        cases = [
            ("csv", "", "empty"),
            ("csv", "bad,col\nTea,100\n", "header"),
            ("csv", "item,amount_cents\nTea\n", "expected 2 columns"),
            ("csv", "item,amount_cents\n,100\n", "item name cannot be empty"),
            ("csv", "item,amount_cents\nTea,12.5\n", "whole integer"),
            ("csv", "item,amount_cents\n" + "".join("Tea,1\n" for _ in range(2001)), "2,000-row"),
            ("text", "   ", "empty"),
            ("text", " ".join(["ok"] * 16001), "16,000-word"),
            ("text", "a" * 129, "128-character"),
        ]
        for kind, payload, snippet in cases:
            with self.subTest(kind=kind, snippet=snippet):
                with self.assertRaises(ValueError) as ctx:
                    self.studio.guided.start({"kind": kind, "input": payload, "fail": [], "controlled": False, "policy": "guided"})
                self.assertIn(snippet, str(ctx.exception).lower())
        self.assertEqual(studio_exports.history(self.root), [])
        self.assertEqual(self.studio.guided.inbox()["runs"], [])

    def test_guided_recovery_proposal_includes_failure_details_across_restart(self):
        req = {"kind": "csv", "input": "item,amount_cents\nTea,100\n", "fail": ["csv_jinja_direct"], "controlled": True, "policy": "guided"}
        a = self.studio.guided.start(req)
        b = self.studio.guided.decide({"run_id": a["view"]["run_id"], "ticket": a["proposal"]["ticket"], "approve": True})
        self.assertEqual(b["proposal"]["reason"], "recovery")
        self.assertEqual(b["proposal"]["failure_details"][0]["tool"], "csv_jinja_direct")
        self.assertIn("unavailable", b["proposal"]["failure_details"][0]["reason"])
        self.studio.close()
        reopened = Studio(self.root, "fixture")
        self.addCleanup(reopened.close)
        inbox_run = reopened.guided.inbox()["runs"][0]
        self.assertEqual(inbox_run["proposal"]["failure_details"], b["proposal"]["failure_details"])
        self.studio = reopened

    def test_interactive_history_inspect_tamper_stopped_and_legacy_unknown(self):
        ok_run = self.studio.execute({"kind": "csv", "input": "item,amount_cents\nApple,150\nApple,-50\n", "fail": [], "adaptive": False, "controlled": False})
        rid_ok = ok_run["view"]["run_id"]
        stop_a = self.studio.guided.start({"kind": "csv", "input": "item,amount_cents\nTea,10\n", "fail": [], "controlled": False, "policy": "guided"})
        stop_b = self.studio.guided.decide({"run_id": stop_a["view"]["run_id"], "ticket": stop_a["proposal"]["ticket"], "approve": False})
        rid_stop = stop_b["view"]["run_id"]

        # Create a synthetic legacy view.json without an explicit 'error' string
        rid_leg = "a" * 32
        leg_dir = self.root / rid_leg
        leg_dir.mkdir()
        legacy_view = {
            "version": 1,
            "mode": "FIXTURE_TEST_ONLY",
            "goal": "sales_html",
            "success": False,
            "calls": ["csv_clean"],
            "blocked": [],
            "trace": [["csv_clean", "PASS"]],
            "artifacts": [],
            "catalog": [],
            "run_id": rid_leg,
            "profile": "normal-studio-v1",
        }
        (leg_dir / "view.json").write_text(json.dumps(legacy_view), encoding="utf-8")

        hist = {row["run_id"]: row for row in studio_exports.history(self.root)}
        self.assertEqual(hist[rid_ok]["status_kind"], "verified")
        self.assertTrue(hist[rid_ok]["exportable"])
        self.assertEqual(hist[rid_stop]["status_kind"], "stopped_by_user")
        self.assertFalse(hist[rid_stop]["exportable"])
        self.assertEqual(hist[rid_leg]["status_kind"], "legacy_unknown")
        self.assertIn("legacy", hist[rid_leg]["status_label"].lower())

        # Inspect intact run then tamper HTML and verify tamper lockout
        insp_ok = studio_exports.inspect_run(self.root, rid_ok)
        self.assertEqual(insp_ok["status"], "complete")
        self.assertFalse(insp_ok["tampered"])
        self.assertIsNotNone(insp_ok["report"])

        (self.root / rid_ok / "report.html").write_text("<!doctype html><html>tampered</html>", encoding="utf-8")
        insp_bad = studio_exports.inspect_run(self.root, rid_ok)
        self.assertEqual(insp_bad["status"], "tampered")
        self.assertTrue(insp_bad["tampered"])
        self.assertIsNone(insp_bad["report"])
        hist_after = {row["run_id"]: row for row in studio_exports.history(self.root)}
        self.assertEqual(hist_after[rid_ok]["status_kind"], "tampered")
        self.assertFalse(hist_after[rid_ok]["exportable"])

    def test_http_config_inspect_and_livo_branding_and_oversized_rejection(self):
        with Server(self.studio) as srv:
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                with urllib.request.urlopen(srv.origin + "/api/config", timeout=10) as r:
                    cfg_initial = json.load(r)
                self.assertEqual(cfg_initial["brand"], BRAND_NAME)
                # R3: the catalog also lists the installed Release Guardian providers (rg_*).
                self.assertEqual(len([x for x in cfg_initial["catalog"] if not x["id"].startswith("rg_")]), 12)
                self.assertTrue(all(x["label"] and x["description"] for x in cfg_initial["catalog"]))
                self.assertFalse(cfg_initial["has_recent_history"])

                a = self.studio.execute({"kind": "csv", "input": "item,amount_cents\nTea,100\n", "fail": [], "adaptive": False, "controlled": False})
                rid = a["view"]["run_id"]
                with urllib.request.urlopen(srv.origin + "/api/config", timeout=10) as r:
                    cfg_after = json.load(r)
                self.assertTrue(cfg_after["has_recent_history"])

                with urllib.request.urlopen(srv.origin + "/", timeout=10) as r:
                    html = r.read().decode("utf-8")
                self.assertIn("LIVO Nexus Reborn", html)
                self.assertNotIn("Phase 09", html)

                q = urllib.request.Request(
                    srv.origin + "/api/run/inspect",
                    data=json.dumps({"run_id": rid}).encode(),
                    headers={"Content-Type": "application/json", "Origin": srv.origin, "X-Nexus-Token": srv.token},
                )
                with urllib.request.urlopen(q, timeout=10) as r:
                    insp = json.load(r)
                self.assertEqual(insp["view"]["run_id"], rid)
                self.assertFalse(insp["tampered"])

                big_req = urllib.request.Request(
                    srv.origin + "/api/run",
                    data=b"{}",
                    headers={
                        "Content-Type": "application/json",
                        "Content-Length": str(MAX_BODY + 1),
                        "Origin": srv.origin,
                        "X-Nexus-Token": srv.token,
                    },
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(big_req, timeout=10)
                self.assertEqual(ctx.exception.code, 400)
            finally:
                srv.shutdown()
                th.join()
