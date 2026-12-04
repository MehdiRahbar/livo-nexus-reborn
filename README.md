# LIVO Nexus Reborn

**Reroute. Reuse. Recall.**

LIVO Nexus Reborn is a local, graph-native engine that answers one practical question: *is this project ready to ship?* It keeps that answer honest when a tool breaks, when a file changes, and when a tool later turns out to be wrong. Trusted providers, their versions and every result's receipts live in an embedded **Neo4j Relate** graph (`relate-db==1.5.0`).

> Built for the **Relate by Neo4j Hackathon 2026**. No paid APIs, no cloud services, no model keys. *(Independent project; not affiliated with or endorsed by Neo4j, Inc.)*

Suggested repository slug: `livo-nexus-reborn` (topics: `relate`, `relate-neo4j-hackathon`).

## Demo

The approved demonstration is a 1:55.6 H.264 video at 1920×1080/30 fps. Watch the public, no-login [V2 demonstration on YouTube](https://youtu.be/KFbJO2jA3Xo). The release source is the V2 cut; the earlier video is not the submission version.

## What it does

**Release Guardian (flagship mission).** Six independent checks fan into one verified readiness report:

| Branch | What is checked (bounded heuristics) |
|---|---|
| Dependencies | `requirements*.txt` / `pyproject.toml` parsed by two independent parsers (pypa/packaging and a strict PEP 508 grammar); unpinned, URL, include and conflicting requirements |
| License & notices | LICENSE present and recognised, unresolved placeholders, every declared dependency mentioned in third-party notices |
| README & AI disclosure | Install, usage, license, limitations sections; AI-assistance disclosure that names the tools |
| Secret patterns | AWS/GitHub/Slack/Google key shapes, private keys, secret assignments, local user paths. Values are redacted; raw secrets never leave the scan |
| Test evidence | Existing JUnit reports read with `defusedxml`. Tests are never executed |
| Deployment config | Five deployment policy rules on config JSON |

Verdicts: `NOT READY` (any fail), `INCOMPLETE EVIDENCE` (any unknown), `READY WITH WARNINGS`, `READY`.

The three R³ behaviours:

- **Reroute.** If a provider fails, the planner asks the Relate capability graph for another trusted route to the same report and continues in the same run. If no safe route remains, LIVO stops without a report.
- **Reuse.** After a change, a new run is seeded with the previous run's verified artifacts whose provider versions still match. The engine re-validates every seeded artifact against the new inputs and the independent verifier, so only checks that depend on the change run again.
- **Recall.** Publish an advisory for a provider version. LIVO follows `DEPENDS_ON` receipt lineage (variable-length Cypher) to every verified result that depended on it, marks only those "under recall review", blocks their export, and repairs them while reusing everything else. New runs avoid the advised version.

Also included: three bounded data missions (Sales CSV, Text metrics, Config audit), a **Fragility map** (single points of failure before anything fails), a **Graph lab** (bounded, audited edits of the Relate graph with a before/after preview), a **Recovery arena** (measured comparison of full restart, fixed fallback and LIVO), a **Trust center** (what is stored, forget input, delete run), and an **MCP server** that lets agents submit missions while humans keep the approval.

## Screenshots

These are captures from the verified application session:

![LIVO overview](docs/screenshots/01-overview.png)
![Route map](docs/screenshots/02-route-map.png)
![Fragility map](docs/screenshots/03-fragility-map.png)
![Recall center](docs/screenshots/04-recall-center.png)
![Agents and MCP](docs/screenshots/05-agents-mcp.png)
![Recovery arena](docs/screenshots/06-recovery-arena.png)

## Quickstart (Windows, Python 3.13)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m nexus.studio --mode relate --workspace .\native-workspace --seed --port 8765
```

Open http://127.0.0.1:8765, choose **Missions → Release Guardian → Acme Billing → Check release readiness**. On later launches omit `--seed`. `scripts\quickstart.ps1` and `scripts/quickstart.sh` do the same.

Projects are fixed when the server starts. Two are built in: `acme-billing` (a bundled demo service with known defects) and `livo-self` (this repository). Add your own read-only folder with `--project NAME=C:\path\to\project`. The browser and agents can only pick a name; they never send a path.

## Agents (MCP)

```powershell
.\.venv\Scripts\python.exe -m nexus.studio --mode relate --workspace .\native-workspace --agent-token-file .\agent.token
$env:NEXUS_MCP_TOKEN = Get-Content .\agent.token
.\.venv\Scripts\python.exe -m nexus.mcp_stdio --studio-url http://127.0.0.1:8765
```

Tools: `list_supported_missions`, `submit_mission` (idempotent by `request_id`), `get_mission_status`, `get_verified_result` (only verified, intact and still-trusted results), `is_still_trusted`, plus read-only graph inspection. The agent token is separate from the browser token and is refused (HTTP 403) on approvals, fault injection, Graph lab, advisories and data deletion. The **Agents & MCP** page in the UI shows a ready-to-copy client configuration.

## Relate graph model

- Capability graph: `(:Tool {id, cost, version, enabled})-[:REQUIRES|PRODUCES]->(:Capability)`
- Run checkpoints: `(:NexusRun)-[:HAS_ARTIFACT]->(:NexusRunArtifact)-[:DEPENDS_ON]->(:NexusRunArtifact)` (per run; used for resume and reuse)
- Append-only provenance: `(:RunRecord)-[:USED {mode}]->(:Receipt)-[:PRODUCED_BY]->(:ProviderVersion)-[:HAS_ADVISORY]->(:Advisory)`, `(:Receipt)-[:DEPENDS_ON]->(:Receipt)`, `(:RunRecord)-[:REUSED_FROM|REPAIRS]->(:RunRecord)`. Receipt ids are content addressed (kind, digest, producer, version, input receipts), so identical work in different runs shares one receipt.
- Audit: `(:GraphChange {before, after})-[:CHANGED]->(:Tool)`, `(:AgentRequest {key, digest})`

The trust question is one Cypher query: `MATCH (g:Receipt {id:$g})-[:DEPENDS_ON*0..64]->(x)-[:PRODUCED_BY]->(:ProviderVersion)-[:HAS_ADVISORY]->(a:Advisory {active:true})`.

## Verification

```powershell
$env:NEXUS_REQUIRE_RELATE='1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The suite includes 30 synthetic Guardian repositories with expected findings, a NetworkX oracle over 260 Hypothesis-generated capability graphs for the Fragility map, four native Graph lab causality tests, Recall/Reuse/Reroute equality tests, Trust center tests, agent/human permission tests and owner-thread concurrency tests.

Release evidence also records 176 passed and 1 skipped test in the 177-test native suite, zero disagreements across the 260 fragility scenarios, 17 official MCP SDK checks, 22 UI smoke checks with zero axe violations, and 11 flagship checks. In five measured recovery scenarios, full restart made 141 provider calls and LIVO made 72; this is a provider-call measurement, not a claim about elapsed time or cost.

## Limitations

- Release Guardian is a set of bounded, offline heuristics over a read-only snapshot (at most 200 files, 128 KiB per file, 2 MiB in total, 10 levels). It is not a legal, security or vulnerability audit, and it does not execute tests.
- Only built-in trusted providers from `nexus/providers.manifest.json` can run. The graph decides which of them exist, are enabled and what they cost; it cannot add code.
- Branch-check verification re-derives results with the same declared rules plus invariants; only the dependency parsers, secret scanners and report builders have truly independent second implementations.
- Deleting data in Relate is logical; freed pages may remain in `studio.rl` until compaction. Downloaded reports are outside LIVO's control.
- A provider version change makes graph nodes with the old version untrusted until the graph is re-seeded (fail-closed).
- Verified on Windows 11 with Python 3.13. Linux and macOS were not run for this candidate.

## AI disclosure

This project was designed and implemented with AI assistance: ChatGPT (OpenAI), Gemini (Google), Kiro with Claude Opus (Anthropic), and Antigravity. OpenAI Codex was not used. All code, tests, native Relate runs and measurements were executed and checked locally. Third-party components are listed in `THIRD_PARTY_NOTICES.md`.

## Verification scope

The release was verified on Windows 11 x64 with Python 3.13 and embedded Relate. Linux, macOS and human usability testing were not run for this candidate. The Guardian is a bounded offline heuristic checker, not a legal, security or vulnerability audit.

## License

Apache-2.0 (see `LICENSE`). Copyright 2026 Mehdi Rahbar Matak.
