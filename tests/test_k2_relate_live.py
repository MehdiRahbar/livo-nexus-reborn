"""KIRO-OPUS-002: native Relate proof that graph cost edits and unknown graph nodes are handled by the planner."""
import os
import tempfile
import unittest
from pathlib import Path

from nexus.studio import Studio

REQ = {"kind": "text", "input": "graph weights decide the route", "fail": [], "controlled": False, "policy": "economy"}


@unittest.skipUnless(os.environ.get("NEXUS_REQUIRE_RELATE") == "1", "real Relate gate not requested")
class LiveGraphCostCausality(unittest.TestCase):
    def test_cypher_cost_edit_reroutes_and_unknown_nodes_are_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            s = Studio(root, "relate", seed=True)
            try:
                first = s.guided.start(dict(REQ))
            finally:
                s.close()
            self.assertEqual(first["view"]["calls"], ["text_clean", "text_direct"])
            import relate
            c = relate.connect(str(root / "studio.rl"))
            try:
                c.execute("MATCH (t:Tool {id:'text_direct'}) SET t.cost = 9")
                c.execute("MATCH (g:Capability {id:'text_html'}) CREATE (t:Tool {id:'untrusted_renderer', cost:1})-[:PRODUCES]->(g)")
            finally:
                c.close()
            s = Studio(root, "relate")
            try:
                second = s.guided.start(dict(REQ))
                catalog_ids = {t["id"] for t in s.catalog_metadata()}
            finally:
                s.close()
            self.assertEqual(second["status"], "complete")
            self.assertEqual(second["view"]["calls"], ["text_clean", "text_summary", "text_render"])
            self.assertEqual(second["report"], first["report"])
            self.assertNotIn("untrusted_renderer", second["view"]["calls"])
            self.assertNotIn("untrusted_renderer", catalog_ids)
            self.assertEqual({t["id"]: t["cost"] for t in second["view"]["catalog"]}["text_direct"], 9)


if __name__ == "__main__":
    unittest.main()
