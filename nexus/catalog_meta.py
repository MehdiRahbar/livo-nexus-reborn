"""Display metadata, friendly provider descriptions, and honest terminal status classification.
Separates human-readable copy from pure-tool contract definitions and verification logic.
"""

BRAND_NAME = "LIVO Nexus Reborn"
BRAND_SHORT = "LIVO"
BRAND_TAGLINE = "Break the path. Keep the outcome."

WORKFLOW_META = {
    "csv": {
        "id": "csv",
        "title": "Sales CSV -> verified report",
        "short_title": "Sales CSV summary",
        "goal": "sales_html",
        "hint": "Required header: item,amount_cents. Up to 2,000 rows, integers up to 9 digits (negatives allowed), max 128 KB.",
        "example": "item,amount_cents\nTea,100\nCoffee,250\nTea,-25\n",
    },
    "text": {
        "id": "text",
        "title": "Text analysis -> verified report",
        "short_title": "UTF-8 text word metrics",
        "goal": "text_html",
        "hint": "UTF-8 plain text: up to 16,000 words, max 128 characters per word, max 128 KB.",
        "example": "LIVO Nexus Reborn keeps the outcome when a provider fails.",
    },
    "config": {
        "id": "config",
        "title": "Config audit -> verified report",
        "short_title": "JSON config policy audit",
        "goal": "config_html",
        "hint": "JSON object with keys: service, environment (production|staging|development), timeout_ms (1..60000), max_retries (0..10), tls_enabled, endpoints, allowed_tools.",
        "example": "{\n  \"service\": \"receipt-worker\",\n  \"environment\": \"production\",\n  \"timeout_ms\": 4500,\n  \"max_retries\": 2,\n  \"tls_enabled\": true,\n  \"endpoints\": [\"https://api.internal/audit\"],\n  \"allowed_tools\": [\"read_ledger\", \"emit_receipt\"],\n  \"debug\": false\n}\n",
    },
}

PROVIDER_META = {
    "csv_clean": {
        "label": "CSV Normalizer & Validator",
        "role": "Required prep",
        "kind": "csv",
        "description": "Validates header/rows and converts CSV lines into canonical JSON rows.",
    },
    "csv_jinja_direct": {
        "label": "Primary Jinja Sales Renderer",
        "role": "Primary",
        "kind": "csv",
        "description": "Computes sales totals and renders verified HTML directly via Jinja2.",
    },
    "csv_sqlite_summary": {
        "label": "SQLite Sales Aggregator",
        "role": "Fallback step 1",
        "kind": "csv",
        "description": "Aggregates cleaned rows inside an isolated in-memory SQLite query.",
    },
    "csv_render": {
        "label": "Canonical Sales HTML Writer",
        "role": "Fallback step 2",
        "kind": "csv",
        "description": "Formats sales statistics into canonical HTML without Jinja2.",
    },
    "text_clean": {
        "label": "UTF-8 Word Tokenizer",
        "role": "Required prep",
        "kind": "text",
        "description": "Normalizes UTF-8 text into bounded lowercase Unicode word tokens.",
    },
    "text_direct": {
        "label": "Primary Direct Text Report",
        "role": "Primary",
        "kind": "text",
        "description": "Computes word counts and renders verified HTML directly from tokens.",
    },
    "text_summary": {
        "label": "Standalone Text Aggregator",
        "role": "Fallback step 1",
        "kind": "text",
        "description": "Computes word count, unique count, and longest word metrics as JSON.",
    },
    "text_render": {
        "label": "Canonical Text HTML Writer",
        "role": "Fallback step 2",
        "kind": "text",
        "description": "Renders text summary statistics into canonical verified HTML.",
    },
    "config_parse": {
        "label": "Config Schema Normalizer",
        "role": "Required prep",
        "kind": "config",
        "description": "Validates required deployment config fields, numeric bounds, and URLs into canonical JSON.",
    },
    "config_direct_audit": {
        "label": "Primary Jinja Config Auditor",
        "role": "Primary",
        "kind": "config",
        "description": "Evaluates 5 compliance rules directly via Jinja2 into verified audit HTML.",
    },
    "config_policy_eval": {
        "label": "Standalone Compliance Evaluator",
        "role": "Fallback step 1",
        "kind": "config",
        "description": "Independently evaluates TLS, timeout, retries, HTTPS, and tool safety checks into JSON findings.",
    },
    "config_render": {
        "label": "Canonical Audit HTML Writer",
        "role": "Fallback step 2",
        "kind": "config",
        "description": "Renders structured config findings into canonical audit HTML without Jinja2.",
    },
}


_RG = {
    "rg_deps_packaging": ("Dependency parser (pypa/packaging)", "Primary", "Parses requirements files and pyproject dependencies with pypa/packaging."),
    "rg_deps_strict": ("Dependency parser (strict grammar)", "Alternative", "Independent PEP 508 subset parser; cross-checks the primary parser."),
    "rg_check_deps": ("Dependency policy check", "Required", "Flags unparsable, unpinned, URL and conflicting requirements."),
    "rg_check_license": ("License & notices check", "Required", "License presence, unresolved placeholders, and third-party notice coverage."),
    "rg_check_readme": ("README & AI disclosure check", "Required", "Install, usage, license, limitations and named AI-tool disclosure."),
    "rg_scan_secrets": ("Secret pattern scan", "Primary", "Redacted secret and local-path pattern scan (whole-file search)."),
    "rg_scan_secrets_lines": ("Secret pattern scan (line engine)", "Alternative", "Same rule set, independent line-by-line engine. Available to install from the manifest."),
    "rg_check_tests": ("Test evidence check", "Required", "Reads existing JUnit reports safely (defusedxml); never runs tests."),
    "rg_check_config": ("Deployment config check", "Required", "Applies five deployment policy rules to config JSON files."),
    "rg_report_direct": ("Readiness report (direct)", "Primary", "Builds the verified readiness report from all six branches."),
    "rg_summarize": ("Readiness summary", "Fallback step 1", "Aggregates the six branches into a canonical summary."),
    "rg_render": ("Readiness report renderer", "Fallback step 2", "Renders the canonical summary as the verified report."),
}
for _k, (_l, _r, _d) in _RG.items():
    PROVIDER_META[_k] = {"label": _l, "role": _r, "kind": "guardian", "description": _d}


def workflow_for_goal(goal):
    """Map goal artifact kind back to workflow id when known."""
    if goal == "rg_report_html":
        return "guardian"
    for wid, meta in WORKFLOW_META.items():
        if meta["goal"] == goal:
            return wid
    return None


def annotate_catalog(tools):
    """Return sorted tool metadata enriched with friendly display labels and roles."""
    out = []
    for t in sorted(tools, key=lambda x: x.id):
        meta = PROVIDER_META.get(t.id, {})
        out.append({
            "id": t.id,
            "requires": list(t.needs),
            "produces": t.gives,
            "cost": t.cost,
            "label": meta.get("label", t.id),
            "role": meta.get("role", "Provider"),
            "kind": meta.get("kind", ""),
            "description": meta.get("description", ""),
        })
    return out


def classify_terminal_status(view, *, tampered=False):
    """Classify a saved run's terminal state strictly from recorded metadata."""
    if tampered:
        return (
            "tampered",
            "Integrity check failed",
            "Verified HTML report was altered or missing on disk; export disabled.",
        )
    if view.get("success"):
        wf = workflow_for_goal(view.get("goal"))
        wname = "Release Guardian report" if wf == "guardian" else (WORKFLOW_META[wf]["short_title"] if wf else str(view.get("goal", "")))
        return (
            "verified",
            "Verified",
            f"{wname} verified across {len(view.get('calls', []))} tool call(s).",
        )
    err = view.get("error")
    if isinstance(err, str) and err.strip():
        low = err.lower()
        if "rejected by user" in low:
            return ("stopped_by_user", "Stopped by user", "Operator declined proposed execution route.")
        if "expired" in low:
            return ("expired", "Approval expired", "Pending approval exceeded the 15-minute window.")
        if "budget" in low:
            return ("budget_exceeded", "Budget limit", err)
        if "no declared pure-tool path" in low or "no path" in low or "empty route" in low:
            return ("no_valid_route", "No valid route", "No trusted route remained after failures or policy exclusions.")
        if "catalog changed" in low or "interrupted" in low:
            return ("interrupted", "Stopped (state changed)", err)
        return ("failed", "Failed", err)
    return (
        "legacy_unknown",
        "Stopped / failed (legacy)",
        "Historical run without recorded terminal reason.",
    )
