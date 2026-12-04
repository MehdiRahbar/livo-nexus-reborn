"""Fragility Map: single points of failure *before* anything fails (contract `r3-fragility-1`).

A provider is critical when removing it makes the mission goal unreachable from the mission's inputs under
the current trusted, enabled, advisory-free catalog and policy exclusions, or pushes the cheapest remaining
route above the policy cost budget. A capability is unavoidable when removing all of its providers makes the
goal unreachable. Classification uses the same bounded planner that executes missions; a planner search-limit
result is reported as `uncertain`, never as safe. Nodes are never classified by edge counts.
"""
from ..contracts import FixtureRegistry
from ..planner import NoPlan, SearchLimit, plan

MAX_STATES = 20000


def _route(catalog, roots, goal, blocked=()):
    try:
        r = plan(FixtureRegistry(tuple(catalog)), set(roots), goal, set(blocked), MAX_STATES)
        return 'ok', [t.id for t in r], sum(t.cost for t in r)
    except NoPlan:
        return 'unreachable', [], None
    except SearchLimit:
        return 'uncertain', [], None


def relevant(catalog, goal):
    """Providers in the goal's backward closure (only those can matter)."""
    by_gives = {}
    for t in catalog:
        by_gives.setdefault(t.gives, []).append(t)
    need, seen, out = [goal], set(), {}
    while need:
        c = need.pop()
        if c in seen:
            continue
        seen.add(c)
        for t in by_gives.get(c, ()):
            out[t.id] = t
            need.extend(t.needs)
    return [out[k] for k in sorted(out)], seen


def analyze(catalog, roots, goal, budget_units=None):
    catalog = list(catalog)
    tools, caps = relevant(catalog, goal)
    status, primary, cost = _route(catalog, roots, goal)
    result = {'contract': 'r3-fragility-1', 'goal': goal, 'reachable': status == 'ok', 'status': status,
              'primary_route': primary, 'primary_cost': cost, 'budget_units': budget_units,
              'providers': [], 'capabilities': [], 'unreachable_capabilities': [], 'critical_count': 0, 'uncertain': status == 'uncertain'}
    if status != 'ok':
        return result
    producers = {}
    for t in tools:
        producers.setdefault(t.gives, []).append(t.id)
    for t in tools:
        s, alt, alt_cost = _route(catalog, roots, goal, {t.id})
        if s == 'uncertain':
            cls, why = 'uncertain', 'planner search bound reached; not classified as safe'
        elif s == 'unreachable':
            cls, why = 'critical', f'no other trusted route produces {goal} without {t.id}'
        elif budget_units is not None and alt_cost > budget_units:
            cls, why = 'critical', f'cheapest route without it costs {alt_cost} units, above the {budget_units}-unit budget'
        else:
            cls, why = 'covered', 'a verified alternative route exists'
        result['providers'].append({'id': t.id, 'produces': t.gives, 'on_primary_route': t.id in primary, 'classification': cls,
                                    'reason': why, 'alternatives': sorted(x for x in producers.get(t.gives, []) if x != t.id),
                                    'fallback_route': alt, 'fallback_cost': alt_cost})
    for c in sorted(caps):
        if c in roots:
            continue
        p = producers.get(c, [])
        if not p:
            result['unreachable_capabilities'].append(c); continue
        s, _, _ = _route(catalog, roots, goal, set(p))
        result['capabilities'].append({'id': c, 'providers': sorted(p), 'unavoidable': s == 'unreachable',
                                       'uncertain': s == 'uncertain', 'single_provider': len(p) == 1})
    result['critical_count'] = sum(1 for p in result['providers'] if p['classification'] == 'critical')
    result['uncertain'] = any(p['classification'] == 'uncertain' for p in result['providers'])
    return result
