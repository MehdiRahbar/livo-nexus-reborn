# Interface contracts (r3-contract-1)

All HTTP endpoints are `POST` JSON on `http://127.0.0.1:<port>` and require `Host` and `Origin` equal to the server
origin and `X-Nexus-Token`. Unknown keys are rejected (`400`). Errors: `{"error": "..."}`.

## Tokens

| Token | Source | Allowed paths |
|---|---|---|
| UI token | `GET /api/config` (same-origin) | every path below |
| Agent token | `--agent-token-file`, or shown on the Agents & MCP page | `/api/agent/*`, `/api/graph/runs|run|lineage|catalog` only. Any other path → `403 human-only action` |

Agent submissions are rate limited to 20 per minute (`429`).

## Missions and runs (UI)

| Path | Body | Result |
|---|---|---|
| `/api/missions` | `{}` | `{missions:[{id,title,tagline,input,description,projects:[{alias,label}]}]}` |
| `/api/guided/start` | `{kind, input, fail:[], controlled, policy}` + optional `reuse` (`"latest"` or run id), `repairs` (run id) | `{status: complete|stopped|awaiting_approval, view, report, trust}`. For `kind:"guardian"`, `input` is a project alias. |
| `/api/guided/decide` | `{run_id, ticket, approve}` | as above (human only) |
| `/api/route` | `{run_id}` | `{view, trust, lineage:{receipts,edges,reused_from}, advisories}` |
| `/api/pdf` | `{run_id}` | PDF bytes; `400` if the result is under recall review |

`view.r3 = {mission, project, origin, reused_from, repairs, reused:[kinds], recomputed:[providers], invalidated:[kinds],
seed_dropped:[[kind, reason]], ignored:[[provider, reason]], versions:{provider: version}}`.

## Recall

| Path | Body | Result |
|---|---|---|
| `/api/recall/state` | `{}` | `{advisories:[{id,tool,version,reason,created,affected_runs:[{id,mission,alias,finished,repaired_by}],affected_receipts}], verified_runs, affected_run_count, unaffected_run_count, provider_versions}` |
| `/api/recall/advisory` | `{tool, version, reason (3-240 chars)}` | `{advisory_id, duplicate, affected_runs}` |
| `/api/recall/withdraw` | `{advisory_id}` | `{advisory_id, active:false}` |
| `/api/recall/repair` | `{run_id}` (must be stale) | a new run (`/api/guided/start` result) that `REPAIRS` the old one and reuses unaffected work |

Trust states: `trusted`, `stale` ("Under recall review"), `not_verified`, `deleted`, `legacy_unknown`.

## Fragility map and Graph lab

| Path | Body | Result |
|---|---|---|
| `/api/fragility` | `{mission, policy}` | `{reachable, primary_route, primary_cost, providers:[{id, classification: critical|covered|uncertain, reason, fallback_route, fallback_cost, on_primary_route}], capabilities:[{id, providers, unavoidable, single_provider}], ignored}` |
| `/api/lab/state` | `{}` | `{providers:[{id, mission, manifest_version, graph_version, cost, enabled, advised, installable}], events, missions}` |
| `/api/lab/preview` | `{changes:[{op: cost|enable|disable|install, tool, value?}]}` (1-20) | `{changes, missions:{m:{before, after}}}` |
| `/api/lab/apply` | same | `{applied, preview, state}` and one `GraphChange` node per change |

## Trust center and arena

| Path | Body | Result |
|---|---|---|
| `/api/trust/inventory` | `{}` | storage table, counts, limits |
| `/api/trust/forget` | `{run_id}` | clears stored input and intermediates (keeps digests and report) |
| `/api/trust/delete` | `{run_id}` | removes run folder, checkpoint and approval row; provenance marked deleted |
| `/api/arena/run` | `{}` | `livo-recovery-arena-v1` result (about one minute; runs in a private temporary workspace) |
| `/api/arena/last` | `{}` | last saved result or `{available:false}` |

## Agent endpoints (MCP bridge)

| Path | Body | Result |
|---|---|---|
| `/api/agent/missions` | `{}` | missions, policies, note |
| `/api/agent/submit` | `{mission, policy: guided|balanced|economy, request_id, project | input}` | status object; same `request_id` + same request → same run (`duplicate:true`); different request → `400` |
| `/api/agent/status` | `{run_id}` | `awaiting_human_approval` (with where to approve), `complete`, `stopped`, `interrupted_or_running`, `unknown` |
| `/api/agent/result` | `{run_id}` | `{available:true, report_html, sha256, trust}` only when complete, intact and trusted |
| `/api/agent/trust` | `{run_id}` | trust object + `lineage_summary {receipts, reused_from, providers}` |

MCP tools (`nexus.mcp_stdio --studio-url`): `list_supported_missions`, `submit_mission`, `get_mission_status`,
`get_verified_result`, `is_still_trusted`, plus `list_runs`, `inspect_graph_run`, `explain_graph_lineage`,
`catalog_status`. Arguments are validated locally (JSON-RPC `-32602`) and again by the server.

## Guardian artifact contracts

* `guardian-capture-1` (`rg_capture`): project, files (path, bytes, sha256), skipped (path, reason), limits, totals.
* `guardian-roots-1` (six bundles): files with path, sha256, base64 content.
* `guardian-deps-1` (`rg_deps`): files, entries (source, line, kind, name, specs, pinned, marker).
* `guardian-findings-1` (`rg_f_*`): branch, status (worst item), items (check, status PASS|WARN|FAIL|UNKNOWN, path, line, message).
* `guardian-secrets-1`: same item shape; only rule id, path, line and a redacted preview (first 4 chars + length).
* `guardian-report-1` (`rg_summary`, `rg_report_html`): verdict, status, branches with counts, issues, capture totals, skipped.

Verification (`guardian-verify-1`): dependency parsers and secret scanners are cross-checked against the other
implementation; the summary/report verdict is re-derived by separate code; branch checks are re-derived with the same
rules plus schema and consistency invariants (this is a determinism check, not an independent second implementation).

## Provider versioning

A change to a provider's behaviour must bump its manifest version. Receipts record `tool@version`; seeding drops
artifacts whose producer version changed; graph nodes with a different version are ignored (fail-closed) until the
graph is re-seeded. Example in this candidate: `rg_check_readme 1.0.1` (the install-section rule now accepts
"Installation").
