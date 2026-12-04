"""Match graph providers to trusted built-in implementations.

The Relate graph decides which providers exist, whether they are enabled and what they cost. Only providers
whose contract (id, requires, produces) matches the trusted manifest can run, and only if the graph's version
property (when present) equals the implemented version. Any other node is ignored and reported, never executed.
Graph costs are accepted as planning weights within fixed bounds.
"""
from .independent_tools import TOOLS
from .manifest import VERSIONS

MIN_COST = 1
MAX_COST = 100
_TRUSTED = {t.id: t for t in TOOLS}


def trust(tools, versions=None, disabled=(), advised=()):
    """Return (runnable providers, ignored [(id, reason)]) for a graph-derived catalog."""
    versions = versions or {}
    kept, ignored = [], []
    for t in tools:
        ref = _TRUSTED.get(t.id)
        v = versions.get(t.id)
        reason = None
        if ref is None:
            reason = 'not in trusted manifest'
        elif tuple(sorted(t.needs)) != tuple(sorted(ref.needs)) or t.gives != ref.gives:
            reason = 'contract does not match trusted manifest'
        elif type(t.cost) is not int or not MIN_COST <= t.cost <= MAX_COST:
            reason = f'cost outside {MIN_COST}-{MAX_COST}'
        elif v not in (None, '') and v != VERSIONS.get(t.id):
            reason = f'graph version {v} differs from implemented version {VERSIONS.get(t.id)}'
        elif t.id in disabled:
            reason = 'disabled in graph'
        elif t.id in advised:
            reason = 'current version has an active advisory'
        if reason:
            ignored.append((t.id, reason))
            continue
        kept.append(t)
    return tuple(sorted(kept, key=lambda t: t.id)), tuple(sorted(ignored))
