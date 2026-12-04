# Security and privacy review — LIVO Nexus Reborn R³ candidate

Scope: the local studio server, Release Guardian capture, the Relate workspace, the MCP bridge and the browser UI.
Method: design review plus the automated tests named below. No external penetration test was performed.

## Trust boundaries

| Boundary | Threat | Control | Evidence |
|---|---|---|---|
| Browser → server | Cross-site requests, DNS rebinding | Loopback bind; `Host` and `Origin` must equal the server origin; per-start random UI token; strict CSP (`default-src 'none'`, no inline script); `X-Frame-Options: DENY`; no CORS | K2 tests `test_p2_p3_fixes`, `phase09_http_gate` |
| Agent → server | Agent approves its own plan, edits graph, deletes data | Separate agent token limited to `AGENT_PATHS`; every other path returns 403 "human-only action"; no approve tool exists in MCP | `test_r3_native.AgentAndConcurrency`, `_ops/mcp_sdk_missions.py` (17/17) |
| Agent → workspace | Duplicate or replayed submissions | `request_id` idempotency stored as `AgentRequest {key, digest}`; mismatched reuse → 400; 20 submits/minute | same |
| Project folder → capture | Path traversal, symlink/junction escape, huge or binary files, TOCTOU | Server-fixed aliases only (browser/agents send a name, never a path); links, junctions and reparse points skipped; realpath containment; excluded VCS/env/credential/workspace folders; size, count, depth and entry limits; changed-during-read aborts | `test_r3_guardian.CaptureBoundary` (junction via `mklink /J`, limits, mutation) |
| Project content → providers | Code execution from the checked project | Nothing from the project is executed, imported or installed. JUnit parsed with `defusedxml` (DTD, entities, external refs refused) | `xxe_junit_refused` corpus case |
| Graph → execution | Malicious graph node runs code | Only manifest providers can run; graph may only choose presence, enabled flag, cost (1-100) and must match the implemented version | `test_k2_relate_live`, `GraphLabCausality.test_lab_rejects_untrusted_and_out_of_bounds_changes` |
| Providers → output | Wrong or tampered output | Independent verification of every artifact; isolated worker processes with output size limits and timeouts | `test_r3_guardian.test_verifier_rejects_tampered_outputs` |
| HTTP resource use | Slowloris, oversized bodies | Socket timeout 10 s; 32 concurrent connections; body limit; oversized/rejected bodies drained at most 4 MiB with a 1 s read timeout; owner job timeout 180 s | `test_idle_connection_does_not_block_other_clients`, `test_http_config_inspect_and_livo_branding_and_oversized_rejection` |

## Secrets

* Secret scan results contain only rule id, path, line and a redacted preview (first 4 characters + length). The
  verifier rejects any secret-scan output that contains a matched raw value. Tests assert raw values never reach
  findings or the report.
* Tokens are random per server start (`secrets.token_urlsafe(32)`), compared in constant time, never logged.
  The agent token is hidden on the Agents page until the operator presses "Show agent token".
* No credentials are stored. The project has no network dependency at runtime.

## Privacy (data stored locally)

See the Trust center page and `nexus/r3/trust_center.py`. Inputs and intermediates are kept in the Relate checkpoint
for resume, reuse and re-verification. Provenance stores digests only. Operators can **forget input** (clears stored
data, keeps digests and report, blocks reuse) or **delete** a run (removes folder, checkpoint and approval row; approval
DB uses `secure_delete` + `VACUUM`). Limits stated in the UI: Relate deletion is logical (no forensic erase); exported
files are outside LIVO's control; pending approvals must be decided first.

## Known residual risks

1. Any local process that can read `GET /api/config` on loopback obtains the UI token (same as K2; loopback-only design).
2. Capture is best-effort against concurrent modification: a change between directory scan and read is detected per
   file, not as a snapshot of the whole tree.
3. Branch-check verification is a determinism/consistency check (same rules), not an independent implementation.
4. Secret patterns are heuristics: false negatives are expected for unknown token formats.
5. macOS/Linux symlink and permission behaviour was not executed for this candidate.
