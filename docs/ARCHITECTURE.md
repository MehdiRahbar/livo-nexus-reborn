# LIVO Nexus Reborn R³ — Architecture

## Process model

One local process. `nexus.studio` runs a `ThreadingHTTPServer` on 127.0.0.1. Handler threads only parse, authenticate and
bound requests; every workspace operation is queued to the **owner thread** (the thread running `serve_forever`, which
is also the thread that opened the Relate connection). Relate connections are thread-affine (DB-API threadsafety 1),
so this is a correctness requirement, not an optimisation. `Server.call(fn)` enqueues a job; `service_actions` runs
queued jobs on the owner every 20 ms. Idle or slow clients therefore never block the owner (socket timeout 10 s,
at most 32 concurrent connections, bodies bounded).

```
browser (UI token) ─┐                       ┌─ Studio ── RelateRegistry ── studio.rl (Relate)
                    ├─ handler threads ─ job queue ─ owner thread ─┤
MCP stdio (agent ───┘   auth, bounds              dispatch()        └─ GuidedRuns ── approvals.sqlite
 token, loopback)                                                      └─ isolated worker processes (providers)
```

## Planning and execution

* `nexus/providers.manifest.json` is the only source of runnable providers (24 entries; id, version, requires,
  produces, cost, mission, install). Relate decides which manifest providers are present, enabled, and their cost.
* `GoalRegistry` reads the goal's backward closure from the graph (`MATCH (t:Tool)-[:PRODUCES]->(g:Capability {id:$goal}) …`).
* `trusted_catalog.trust()` keeps only providers whose contract matches the manifest, whose cost is 1-100, whose graph
  version equals the implemented version, that are enabled, and whose current version has no active advisory. Every
  ignored node is reported with a reason.
* `planner.plan` is a bounded uniform-cost search over capability sets (exact cheapest route; `SearchLimit` is reported
  as unknown, never as safe).
* `DurableEngine` (phase4/phase6) executes the route provider by provider in isolated worker processes, checkpoints
  after every artifact, verifies every artifact with `file_verify` (structure) and `independent_tools`/`guardian.verify`
  (semantics), blocks failing providers and re-plans in the same run (Reroute).

## Release Guardian

`guardian.capture` takes a bounded read-only snapshot of a server-configured alias (no links, junctions or reparse
points followed; real-path containment; excluded VCS/env/credential/workspace folders; 200 files, 128 KiB per file,
2 MiB total, depth 10, 5000 entries; a file changing during the read aborts the capture). The snapshot becomes seven
root artifacts. Six branches fan into `rg_report_html`:

```
rg_manifests ─ rg_deps_packaging | rg_deps_strict ─ rg_deps ─ rg_check_deps ─ rg_f_deps ───────────┐
rg_licenses + rg_deps ─ rg_check_license ─ rg_f_license ──────────────────────────────────────────┤
rg_readmes ─ rg_check_readme ─ rg_f_readme ───────────────────────────────────────────────────────┤
rg_texts ─ rg_scan_secrets | rg_scan_secrets_lines (installable) ─ rg_f_secrets ─────────────────┼─ rg_report_direct ─┐
rg_tests ─ rg_check_tests ─ rg_f_tests ───────────────────────────────────────────────────────────┤   or              ├─ rg_report_html
rg_configs ─ rg_check_config ─ rg_f_config ───────────────────────────────────────────────────────┘ rg_summarize → rg_render
rg_capture ───────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

## Provenance (R³)

Per-run checkpoints (`NexusRun`/`NexusRunArtifact`) are owned by one run and are replaced when that run saves. They
are therefore *not* used for cross-run reasoning. Instead `r3.provenance.record_run` writes an append-only subgraph in
one transaction at the end of each run:

* `Receipt {id = sha256(kind, digest, producer, version, input receipt ids)}` — content addressed, shared by identical work.
* `(:RunRecord)-[:USED {kind, mode: input|computed|reused}]->(:Receipt)`, `(:Receipt)-[:DEPENDS_ON]->(:Receipt)`,
  `(:Receipt)-[:PRODUCED_BY]->(:ProviderVersion {key: tool@version})`, `(:RunRecord)-[:PRODUCED_RESULT]->(:Receipt)`.
* `(:RunRecord)-[:REUSED_FROM]->(:RunRecord)`, `(:RunRecord)-[:REPAIRS]->(:RunRecord)`.
* `(:ProviderVersion)-[:HAS_ADVISORY]->(:Advisory {active})-[:AFFECTS]->(:RunRecord)`.

**Reuse**: `seed_state` copies the source run's artifacts whose receipt digest and provider version still match into
the new run's checkpoint (blocked set and trace are never carried over). The engine then re-validates each seeded
artifact against the new roots, the current catalog and the verifier; anything invalidated is recomputed.
Reuse never crosses missions, projects, or normal/controlled profiles, and never uses forgotten or deleted runs.

**Trust**: `run_trust` is one variable-length query from the result receipt through `DEPENDS_ON*0..64` to active
advisories. States: trusted, stale (under recall review; exports and agent results blocked), not_verified, deleted,
legacy_unknown. History is not rewritten: a repaired run stays stale and lists `repaired_by`.

## Fragility map and Graph lab

`r3.fragility.analyze` removes each relevant provider in turn and asks the same planner whether a verified route
remains (or remains within the policy budget). Capabilities are unavoidable when removing all of their providers
breaks the goal. Verified against a NetworkX AND/OR oracle on 260 generated graphs.

`r3.graph_lab` allows four operations on manifest providers only: cost (1-100), enable, disable, install from the
manifest. `preview` evaluates route and fragility before and after on a virtual copy; `apply` writes the change and a
`GraphChange {before, after, actor}` audit node in one transaction.

## Recovery arena

`r3.arena` creates a private temporary workspace and project copy and runs five scenarios (healthy, single failure
with pre-written backup, failure needing a two-step route, one-file change, advisory recall) with three strategies that
share the same engine but differ in catalog, reuse and lineage. Results are saved to `<workspace>/arena.json`.

## UI

Static HTML/CSS/JS served by the studio (strict CSP: `default-src 'none'; script-src 'self'`). `studio.js` (K2) handles
workflows, approvals, evidence; `r3.js` adds Missions, Verified result, Recall center, Trust center, Route map,
Fragility map, Graph lab, Recovery arena and Agents & MCP. Icons are Lucide path data embedded in `r3.js`.
