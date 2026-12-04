"""Regression tests for KIRO-OPUS-002 proposed corrections (K2-F02/F03/F04/F06/F07/F09/F10/F11)."""
import importlib.util
import json
import socket
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

from nexus.contracts import Tool
from nexus.file_tools import rows, words
from nexus.file_verify import verify, valid
from nexus.evidence import Artifact
from nexus.independent_tools import TOOLS
from nexus.input_validation import validate_csv_bytes, tokenize_words
from nexus.config_audit import parse_config_bytes
from nexus.trusted_catalog import trust
from nexus.studio import Studio, Server
from nexus import studio_exports

BY_ID = {t.id: t for t in TOOLS}


def text_clean_verified(text):
    raw = text.encode("utf-8")
    out = json.dumps(words(raw), ensure_ascii=True, separators=(",", ":"), sort_keys=True).encode()
    return words(raw), verify(BY_ID["text_clean"], out, {"text": Artifact.make("text", raw)})


class K2Corrections(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    # K2-F04
    def test_csv_trailing_and_inner_blank_lines_are_ignored(self):
        data = b"item,amount_cents\nTea,100\n\nCoffee,250\n\n"
        validate_csv_bytes(data)
        self.assertEqual(rows(data), [["Tea", 100], ["Coffee", 250]])
        self.assertTrue(valid("csv", data))
        with self.assertRaises(ValueError):
            validate_csv_bytes(b"item,amount_cents\nTea\n")

    # K2-F03
    def test_unicode_words_keep_combining_marks_and_joiners(self):
        cases = {
            "नमस्ते दुनिया": 2,
            "كَتَبَ الوَلَدُ": 2,
            "من می\u200cخواهم کتاب بخوانم": 4,
            "İstanbul": 1,
            "LIVO Nexus Reborn keeps the outcome when a provider fails.": 10,
            "don't snake_case": 4,
            "a\u200c\u200cb": 2,
            "\u0301abc": 1,
        }
        for text, n in cases.items():
            with self.subTest(text=text):
                tokens, ok = text_clean_verified(text)
                self.assertEqual(len(tokens), n)
                self.assertTrue(ok, "independent verifier must agree with the tool")
                self.assertEqual(tokenize_words(text), tokens)

    def test_text_verifier_still_rejects_wrong_tokens(self):
        raw = "नमस्ते दुनिया".encode()
        bad = json.dumps(["न", "मस", "त", "द", "नय"]).encode()
        self.assertFalse(verify(BY_ID["text_clean"], bad, {"text": Artifact.make("text", raw)}))

    # K2-F09
    def test_duplicate_config_keys_rejected(self):
        base = '{"service":"a","environment":"production","timeout_ms":1,"max_retries":0,"tls_enabled":true,"endpoints":["https://x"],"allowed_tools":[],"debug":true,"debug":false}'
        with self.assertRaises(ValueError) as ctx:
            parse_config_bytes(base.encode())
        self.assertIn("Duplicate", str(ctx.exception))

    # K2-F02
    def test_trusted_catalog_accepts_graph_cost_and_ignores_unknown_nodes(self):
        graph = [Tool("text_direct", ("words",), "text_html", 5), Tool("community_renderer", ("words",), "text_html", 1),
                 Tool("text_render", ("text_stats",), "text_html", 2), Tool("text_summary", ("rows",), "text_stats", 2),
                 Tool("text_clean", ("text",), "words", 101)]
        kept, ignored = trust(graph)
        self.assertEqual([t.id for t in kept], ["text_direct", "text_render"])
        self.assertEqual(kept[0].cost, 5)
        # R3: ignored entries now carry the reason (id, reason); ids are unchanged.
        self.assertEqual(tuple(i for i, _ in ignored), ("community_renderer", "text_clean", "text_summary"))

    # K2-F10
    def test_refused_admission_leaves_no_orphan_folder(self):
        s = Studio(self.root, "fixture")
        self.addCleanup(s.close)
        for i in range(8):
            s.guided.start({"kind": "text", "input": f"pending {i}", "fail": [], "controlled": False, "policy": "guided"})
        before = {p.name for p in self.root.iterdir() if p.is_dir()}
        with self.assertRaises(ValueError):
            s.guided.start({"kind": "text", "input": "ninth", "fail": [], "controlled": False, "policy": "guided"})
        self.assertEqual({p.name for p in self.root.iterdir() if p.is_dir()}, before)

    # K2-F07 + K2-F11
    def test_interrupted_rows_close_after_window_and_inputs_are_scrubbed(self):
        now = [time.time()]
        s = Studio(self.root, "fixture")
        self.addCleanup(s.close)
        s.guided.clock = lambda: now[0]
        a = s.guided.start({"kind": "text", "input": "secretmarker words", "fail": [], "controlled": False, "policy": "guided"})
        rid = a["view"]["run_id"]
        con = sqlite3.connect(self.root / "approvals.sqlite")
        con.execute("UPDATE approvals SET status='executing' WHERE rid=?", (rid,)); con.commit(); con.close()
        self.assertIn(rid, s.guided.inbox()["interrupted_or_active"])
        now[0] += 901
        self.assertNotIn(rid, s.guided.inbox()["interrupted_or_active"])
        self.assertNotIn(b"secretmarker", (self.root / "approvals.sqlite").read_bytes())

    # K2-F06 (mitigation): the server stays single-threaded; an idle client now stalls others by ~2 s, not 10+ s.
    def test_idle_connection_stall_is_bounded(self):
        s = Studio(self.root, "fixture")
        self.addCleanup(s.close)
        srv = Server(s, 0)
        t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)
        idle = socket.create_connection(("127.0.0.1", srv.server_port)); self.addCleanup(idle.close)
        idle.send(b"POST /api/history HTTP/1.1\r\nHost: x\r\n")
        start = time.time()
        with urllib.request.urlopen(srv.origin + "/api/config", timeout=10) as r:
            self.assertEqual(r.status, 200)
        self.assertLess(time.time() - start, 3.5)


if __name__ == "__main__":
    unittest.main()
