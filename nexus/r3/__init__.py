"""R³ engine: Reroute, Reuse, Recall over a persistent provenance subgraph in native Relate.

The per-run checkpoint nodes (`NexusRun`, `NexusRunArtifact`) are rewritten on every save by design, so
cross-run facts live in a separate, append-only provenance subgraph of the same `studio.rl` store:

  (:RunRecord {id})-[:USED {kind, mode}]->(:Receipt {id, kind, digest, producer, version})
  (:RunRecord)-[:PRODUCED_RESULT]->(:Receipt)
  (:RunRecord)-[:REUSED_FROM]->(:RunRecord)      (:RunRecord)-[:REPAIRS]->(:RunRecord)
  (:Receipt)-[:DEPENDS_ON {kind}]->(:Receipt)
  (:Receipt)-[:PRODUCED_BY]->(:ProviderVersion {key, tool, version})
  (:ProviderVersion)-[:HAS_ADVISORY]->(:Advisory {id, active})-[:AFFECTS]->(:RunRecord)
  (:GraphChange {id, field, before, after})-[:CHANGED]->(:Tool)

Receipts are content-addressed and immutable; saving one run never deletes another run's provenance.
"""
import re

RUN_ID = re.compile(r'^[0-9a-f]{32}$')
MAX_DEPTH = 64


def require_run_id(rid):
    if not isinstance(rid, str) or not RUN_ID.fullmatch(rid):
        raise ValueError('invalid run id')
    return rid
