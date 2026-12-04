# Third-Party Software & Notices — LIVO Nexus Reborn

*Note: This document summarizes installed package metadata and license notices observed in the local build environment (`dist-info` metadata). It is provided for transparency and attribution hygiene and is **not** formal legal advice or compliance sign-off. The source distribution of LIVO Nexus Reborn contains original Python/HTML/CSS/JS source only and does not vendor third-party wheels or browser binaries; users install dependencies directly via `requirements-*.txt`.*

---

## 1. Runtime & Optional Feature Dependencies (Installed Separately via PyPI)

### `relate-db` — `1.5.0`
- **Role:** Core embedded Neo4j Relate graph database engine (required for `--mode relate`).
- **Upstream:** https://github.com/relatedb/relate (`Copyright 2026 Neo4j, Inc.`)
- **License:** Apache License, Version 2.0 (`relate_db-1.5.0.dist-info/licenses/LICENSE`)
- **Notes:** Neo4j and Relate marks remain trademarks of Neo4j, Inc. No endorsement by Neo4j is implied. If binary wheels/bundled components are ever packaged separately, inspect `relate-python.cyclonedx.json` SBOM & upstream Rust notices.

### `Jinja2` — `3.1.6`
- **Role:** Primary direct HTML renderer (`requirements-phase04.txt`, optional fallback exists if absent).
- **Upstream:** https://github.com/pallets/jinja/ (`Copyright 2007 Pallets`)
- **License:** BSD-3-Clause (`jinja2-3.1.6.dist-info/licenses/LICENSE.txt`)

### `MarkupSafe` — `3.0.3`
- **Role:** Transitive dependency of `Jinja2`.
- **Upstream:** https://github.com/pallets/markupsafe/ (`Copyright 2010 Pallets`)
- **License:** BSD-3-Clause (`markupsafe-3.0.3.dist-info/licenses/LICENSE.txt`)

### `reportlab` — `4.4.9`
- **Role:** Optional PDF derivative report exporter (`requirements-phase07-optional.txt`; HTML and core engine work cleanly without it).
- **Upstream:** https://www.reportlab.com/ (`Copyright (c) 2000-2024, ReportLab Inc.`)
- **License:** BSD-3-Clause (`reportlab-4.4.9.dist-info/licenses/LICENSE`)

### `pillow` — `13.0.0`
- **Role:** Transitive runtime dependency of `reportlab`.
- **Upstream:** https://github.com/python-pillow/Pillow (`Copyright © 1997-2011 Secret Labs AB; Copyright © 2010 Jeffrey 'Alex' Clark and contributors`)
- **License:** MIT-CMU (`pillow-13.0.0.dist-info/licenses/LICENSE`, which also includes notices for bundled C imaging codecs such as Brotli, zlib, libjpeg-turbo, libpng, etc. when binary wheels are installed locally).

### `charset-normalizer` — `3.5.3`
- **Role:** Transitive runtime dependency of `reportlab`.
- **Upstream:** https://github.com/jawah/charset_normalizer (`Copyright (c) 2025 TAHRI Ahmed R.`)
- **License:** MIT (`charset_normalizer-3.5.3.dist-info/licenses/LICENSE`)

### `packaging` — `26.4`
- **Role:** Primary Release Guardian dependency parser (`rg_deps_packaging`). If it is missing, the strict-grammar alternative provider is used.
- **Upstream:** https://github.com/pypa/packaging
- **License:** Apache-2.0 OR BSD-2-Clause (dual licensed; `packaging-26.4.dist-info/licenses/`)

### `defusedxml` — `0.7.1`
- **Role:** Safe parsing of observed JUnit XML reports in Release Guardian (DTDs, entities and external references refused).
- **Upstream:** https://github.com/tiran/defusedxml (`Copyright (c) 2013 by Christian Heimes`)
- **License:** PSF-2.0 (Python Software Foundation License)

### Lucide icons (path data embedded in `nexus/studio_assets/r3.js`)
- **Role:** Navigation and mission icons, embedded locally as SVG path data (no network requests).
- **Upstream:** https://lucide.dev / https://github.com/lucide-icons/lucide
- **License:** ISC License.

```
ISC License

Copyright (c) for portions of Lucide are held by Cole Bemis 2013-2022 as part of Feather (MIT).
All other copyright (c) for Lucide are held by Lucide Contributors 2022.

Permission to use, copy, modify, and/or distribute this software for any purpose with or without fee is hereby
granted, provided that the above copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH REGARD TO THIS SOFTWARE INCLUDING
ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY SPECIAL,
DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS,
WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE
USE OR PERFORMANCE OF THIS SOFTWARE.
```

---

## 2. Development, Verification & Optional Benchmark Tooling *(Excluded from Source Packaging)*

| Package / Asset | Version | Scope | License / Copyright Observed | Upstream |
|---|---|---|---|---|
| `playwright` | `1.65.3` | Automated browser verification scripts only (not imported by `nexus/`) | Apache-2.0 (`Microsoft Corporation`) | https://github.com/Microsoft/playwright-python |
| `greenlet` | `3.5.6` | Transitive dependency of `playwright` | MIT + PSF-2.0 (`Armin Rigo, Christian Tismer and contributors`) | https://github.com/python-greenlet/greenlet |
| Playwright Chromium Browser Binary | Chrome `159.0.8154.6` | Installed locally under `%LocalAppData%\ms-playwright` for E2E verification; **never redistributed** | Multi-component Chromium BSD-3-Clause + bundled third-party codecs | https://playwright.dev/ |
| `mcp` | `2.3.0` | Separate interoperability venv only; the official MCP client drives `nexus.mcp_stdio` (mission tools included) | MIT | https://github.com/modelcontextprotocol/python-sdk |
| `langgraph` / `langgraph-checkpoint-sqlite` | `1.2.25` / `3.1.3` | Separate benchmark venv only (`COMPETITOR_MATRIX.csv` actual benchmark) | MIT | https://github.com/langchain-ai/langgraph |
| `networkx` | `3.7` | Test oracle only (`tests/test_r3_fragility_oracle.py`), never imported by `nexus/` | BSD-3-Clause | https://github.com/networkx/networkx |
| `hypothesis` | `6.170.27` | Property-based test generation only | MPL-2.0 | https://github.com/HypothesisWorks/hypothesis |
| `axe-playwright-python` (bundles `axe-core`) | `0.1.10` | Accessibility checks in browser verification only | MPL-2.0 (axe-core: MPL-2.0, Deque Systems) | https://github.com/pamelafox/axe-playwright-python |

---

## 3. Host Platform & Runtime Disclosures
- **Python Runtime:** Python `3.13.17` (`PSF-2.0` License) and standard library (`sqlite3` Public Domain, `http.server`, `csv`, `json`).
- **Demo Video & Audio Tooling (Verification/Production Only, Never Distributed with Code):**
  - `FFmpeg 9.1` (`Gyan.FFmpeg` local winget build) used locally to assemble screen capture + captions + optional voiceover into `demo_final.mp4`.
  - Built-in local Windows OS `System.Speech` English voice synthesizer (`Microsoft Zira Desktop` / `Microsoft Hazel Desktop`) if narration audio is included locally.
- **Public Release Hygiene Reminder:** Never include `.venv/`, `_venv_*`, `*.rl`, `*.sqlite`, `.nexus-owner.lock`, cached downloads, credentials, or browser binaries in a public GitHub repository or submission archive.
