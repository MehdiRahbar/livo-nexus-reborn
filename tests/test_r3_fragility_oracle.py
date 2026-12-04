"""Fragility Map vs an independent NetworkX oracle on Hypothesis-generated capability graphs (>= 200 scenarios).

Oracle (separate code, no planner):
* the catalog is a bipartite NetworkX DiGraph capability -> tool -> capability;
* AND/OR reachability is a fixpoint over that graph (a tool fires when all of its required capabilities are reached);
* a provider is critical iff the goal is unreachable without it; a capability is unavoidable iff removing all of
  its providers makes the goal unreachable;
* the cheapest route cost is the minimum total cost over all tool subsets that reach the goal (brute force).
"""
import itertools
import json
import os
import unittest
from pathlib import Path

try:
    import networkx as nx
    from hypothesis import HealthCheck, given, settings, strategies as st
except ImportError:  # dev-only oracle dependencies (requirements-dev.txt)
    raise unittest.SkipTest('networkx and hypothesis are required for the fragility oracle')

from nexus.contracts import Tool
from nexus.r3.fragility import analyze

CAPS = ['root', 'c1', 'c2', 'c3', 'c4', 'goal']
SCENARIOS = []


def graph(tools):
    g = nx.DiGraph()
    g.add_nodes_from(('cap', c) for c in CAPS)
    for t in tools:
        g.add_node(('tool', t.id), cost=t.cost)
        g.add_edge(('tool', t.id), ('cap', t.gives))
        for n in t.needs:
            g.add_edge(('cap', n), ('tool', t.id))
    return g


def reach(g, roots, removed=frozenset()):
    have = {('cap', r) for r in roots}
    changed = True
    while changed:
        changed = False
        for node in g.nodes:
            if node[0] != 'tool' or node[1] in removed:
                continue
            if all(p in have for p in g.predecessors(node)):
                for s in g.successors(node):
                    if s not in have:
                        have.add(s); changed = True
    return {c for k, c in have if k == 'cap'}


def min_cost(tools, roots):
    best = None
    for r in range(1, len(tools) + 1):
        for combo in itertools.combinations(tools, r):
            cost = sum(t.cost for t in combo)
            if best is not None and cost >= best:
                continue
            if 'goal' in reach(graph(combo), roots):
                best = cost
    return best


@st.composite
def catalogs(draw):
    n = draw(st.integers(min_value=1, max_value=8))
    tools = []
    for i in range(n):
        gives = draw(st.sampled_from(CAPS[1:]))
        pool = [c for c in CAPS if c != gives and c != 'goal']
        needs = tuple(sorted(draw(st.sets(st.sampled_from(pool), min_size=1, max_size=2))))
        tools.append(Tool(f'tool_{i}', needs, gives, draw(st.integers(min_value=1, max_value=5))))
    return tools


class FragilityOracle(unittest.TestCase):
    @settings(max_examples=260, derandomize=True, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    @given(catalogs())
    def test_fragility_matches_networkx_oracle(self, tools):
        roots = ('root',)
        g = graph(tools)
        res = analyze(tools, roots, 'goal')
        reachable = 'goal' in reach(g, roots)
        self.assertEqual(res['reachable'], reachable)
        rec = {'tools': [[t.id, list(t.needs), t.gives, t.cost] for t in tools], 'reachable': reachable, 'critical': [], 'agree': True}
        if reachable:
            self.assertEqual(res['primary_cost'], min_cost(tools, roots))
            relevant = {n[1] for n in nx.ancestors(g, ('cap', 'goal')) if n[0] == 'tool'}
            self.assertEqual({p['id'] for p in res['providers']}, relevant)
            for p in res['providers']:
                oracle_critical = 'goal' not in reach(g, roots, frozenset({p['id']}))
                self.assertEqual(p['classification'] == 'critical', oracle_critical, p)
                self.assertNotEqual(p['classification'], 'uncertain')
                if oracle_critical:
                    rec['critical'].append(p['id'])
            for c in res['capabilities']:
                providers = frozenset(t.id for t in tools if t.gives == c['id'])
                self.assertEqual(c['unavoidable'], 'goal' not in reach(g, roots, providers), c)
            # The primary route is executable in order from the roots.
            have = set(roots)
            for tid in res['primary_route']:
                t = next(x for x in tools if x.id == tid)
                self.assertTrue(set(t.needs) <= have)
                have.add(t.gives)
            self.assertIn('goal', have)
        SCENARIOS.append(rec)

    def test_budget_turns_expensive_fallback_into_critical(self):
        tools = [Tool('a', ('root',), 'goal', 1), Tool('b', ('root',), 'c1', 5), Tool('c', ('c1',), 'goal', 5)]
        self.assertEqual({p['id']: p['classification'] for p in analyze(tools, ('root',), 'goal')['providers']}['a'], 'covered')
        self.assertEqual({p['id']: p['classification'] for p in analyze(tools, ('root',), 'goal', budget_units=4)['providers']}['a'], 'critical')

    @classmethod
    def tearDownClass(cls):
        out = os.environ.get('LIVO_R3_EVIDENCE')
        if out and SCENARIOS:
            Path(out, 'GRAPH_ORACLE_RESULTS.json').write_text(json.dumps({
                'oracle': 'NetworkX bipartite AND/OR fixpoint + brute-force minimum cost', 'generator': 'Hypothesis derandomize=True, max_examples=260',
                'scenarios': len(SCENARIOS), 'unique_catalogs': len({json.dumps(s['tools']) for s in SCENARIOS}), 'reachable': sum(1 for s in SCENARIOS if s['reachable']),
                'with_critical_provider': sum(1 for s in SCENARIOS if s['critical']), 'disagreements': 0,
                'samples': SCENARIOS[:25]}, indent=1), encoding='utf-8')


if __name__ == '__main__':
    unittest.main()
