"""Bounded JSON configuration compliance audit domain logic and independent verification.
Pure, deterministic, offline; no external network or filesystem side effects.
"""
import json

ALLOWED_KEYS = {
    "service",
    "environment",
    "timeout_ms",
    "max_retries",
    "tls_enabled",
    "endpoints",
    "allowed_tools",
    "debug",
}
REQUIRED_KEYS = ALLOWED_KEYS - {"debug"}
ENVIRONMENTS = {"production", "staging", "development"}
TOTAL_CHECKS = 5
CONFIG_REPORT_KEYS = {"Passed checks", "Total checks", "Warnings"}


def parse_config_bytes(raw):
    """Parse and strictly validate bounded config JSON bytes into normalized dictionary."""
    if not isinstance(raw, bytes):
        raise ValueError("Config input must be encoded bytes.")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("Config input must be valid UTF-8 JSON.") from exc
    if not text.strip():
        raise ValueError("Config JSON input cannot be empty.")
    def _no_duplicates(pairs):
        seen = {}
        for key, value in pairs:
            if key in seen:
                # Parsers disagree on duplicate keys (first vs last wins); an audit must not guess.
                raise ValueError(f"Duplicate config field '{key[:40]}' is not allowed.")
            seen[key] = value
        return seen

    try:
        obj = json.loads(text, object_pairs_hook=_no_duplicates)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON syntax at line {exc.lineno}, column {exc.colno}: {exc.msg}.") from exc
    if not isinstance(obj, dict):
        raise ValueError("Config root must be a JSON object {...}.")
    unknown = sorted(set(obj) - ALLOWED_KEYS)
    if unknown:
        raise ValueError(f"Unsupported config field(s): {', '.join(unknown)}.")
    missing = sorted(REQUIRED_KEYS - set(obj))
    if missing:
        raise ValueError(f"Missing required config field(s): {', '.join(missing)}.")

    service = obj["service"]
    if not isinstance(service, str) or not service.strip() or len(service) > 80:
        raise ValueError("Field 'service' must be a non-empty string up to 80 characters.")
    env = obj["environment"]
    if not isinstance(env, str) or env not in ENVIRONMENTS:
        raise ValueError("Field 'environment' must be one of: production, staging, development.")
    timeout_ms = obj["timeout_ms"]
    if type(timeout_ms) is not int or not 1 <= timeout_ms <= 60000:
        raise ValueError("Field 'timeout_ms' must be an integer between 1 and 60000.")
    max_retries = obj["max_retries"]
    if type(max_retries) is not int or not 0 <= max_retries <= 10:
        raise ValueError("Field 'max_retries' must be an integer between 0 and 10.")
    tls_enabled = obj["tls_enabled"]
    if type(tls_enabled) is not bool:
        raise ValueError("Field 'tls_enabled' must be a boolean (true or false).")
    debug = obj.get("debug", False)
    if type(debug) is not bool:
        raise ValueError("Optional field 'debug' must be a boolean (true or false).")

    endpoints = obj["endpoints"]
    if not isinstance(endpoints, list) or not 1 <= len(endpoints) <= 50:
        raise ValueError("Field 'endpoints' must be a list of 1 to 50 URL strings.")
    norm_endpoints = []
    for idx, ep in enumerate(endpoints, start=1):
        if not isinstance(ep, str) or not (ep.startswith("https://") or ep.startswith("http://")) or len(ep) > 256:
            raise ValueError(f"Endpoint #{idx} must be an http:// or https:// URL up to 256 characters.")
        norm_endpoints.append(ep)

    tools = obj["allowed_tools"]
    if not isinstance(tools, list) or len(tools) > 50:
        raise ValueError("Field 'allowed_tools' must be a list of at most 50 tool strings.")
    norm_tools = []
    for idx, t in enumerate(tools, start=1):
        if not isinstance(t, str) or not t.strip() or len(t) > 80:
            raise ValueError(f"allowed_tools entry #{idx} must be a non-empty string up to 80 characters.")
        norm_tools.append(t.strip())

    return {
        "service": service.strip(),
        "environment": env,
        "timeout_ms": timeout_ms,
        "max_retries": max_retries,
        "tls_enabled": tls_enabled,
        "endpoints": norm_endpoints,
        "allowed_tools": norm_tools,
        "debug": debug,
    }


def evaluate_rules_independent(cfg):
    """Independent compliance verifier computing aggregate integer check metrics."""
    warnings = 0
    if cfg["tls_enabled"] is not True:
        warnings += 1
    if any(not ep.startswith("https://") for ep in cfg["endpoints"]):
        warnings += 1
    if cfg["timeout_ms"] > 10000:
        warnings += 1
    if cfg["max_retries"] > 3:
        warnings += 1
    if "*" in cfg["allowed_tools"] or (cfg["environment"] == "production" and cfg["debug"]):
        warnings += 1
    return {
        "Total checks": TOTAL_CHECKS,
        "Passed checks": TOTAL_CHECKS - warnings,
        "Warnings": warnings,
    }
