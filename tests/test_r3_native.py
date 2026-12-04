"""R³ native Relate tests: provenance isolation, Reuse, Reroute, Recall, Graph Lab causality, Trust Center,
agent/human permission split and owner-thread concurrency. Requires NEXUS_REQUIRE_RELATE=1."""
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from nexus.guardian.capture import validate_project
from nexus.r3 import api as r3api, graph_lab, provenance, trust_center
from nexus.studio import Server, Studio, dispatch

SRC = Path(__file__).resolve().parents[1]
SAMPLE = SRC / 'samples' / 'guardian' / 'acme-billing'
NATIVE = os.environ.get('NEXUS_REQUIRE_RELATE') == '1'


def greq(**kw):
    r = {'kind': 'guardian', 'input': 'acme', 'fail': [], 'controlled': False, 'policy': 'balanced'}
    r.update(kw)
    if r['fail']:
        r['controlled'] = True
    return r


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='r3-native-'))
        self.proj = self.tmp / 'acme'
        shutil.copytree(SAMPLE, self.proj)
        self.st = Studio(self.tmp / 'ws', 'relate', seed=True, projects={'acme': validate_project('acme', self.proj)})
        self.conn = self.st.registry.conn

    def tearDown(self):
        try:
            self.st.close()
        finally:
            shutil.rmtree(self.tmp, ignore_errors=True)

    def fix_notices(self):
        p = self.proj / 'THIRD_PARTY_NOTICES.md'
        p.write_text(p.read_text(encoding='utf-8') + '| httpx | 0.27.2 | BSD-3-Clause |\n', encoding='utf-8', newline='\n')


@unittest.skipUnless(NATIVE, 'real Relate gate not requested')
class R3Native(Base):
    def test_saving_one_run_never_destroys_another(self):
        a = self.st.guided.start(greq())
        rid = a['view']['run_id']
        before = provenance.lineage(self.conn, rid)
        for _ in range(2):
            self.st.guided.start(greq())
        after = provenance.lineage(self.conn, rid)
        self.assertEqual(sorted(x['id'] for x in before['receipts']), sorted(x['id'] for x in after['receipts']))
        self.assertEqual(provenance.run_trust(self.conn, rid)['status'], provenance.TRUSTED)
        from nexus.relate_runs import RelateRunStore
        self.assertIn('rg_report_html', RelateRunStore(self.st.registry, rid).load().artifacts)

    def test_reuse_after_one_file_change_equals_fresh_and_recomputes_less(self):
        first = self.st.guided.start(greq())
        self.fix_notices()
        reuse = self.st.guided.start(greq(reuse='latest'))
        fresh = self.st.guided.start(greq())
        self.assertEqual(reuse['status'], 'complete')
        self.assertEqual(reuse['report'], fresh['report'])
        self.assertNotEqual(reuse['report'], first['report'])
        self.assertLess(len(reuse['view']['calls']), len(fresh['view']['calls']))
        self.assertTrue(reuse['view']['r3']['reused'])
        self.assertEqual(reuse['view']['r3']['reused_from'], first['view']['run_id'])
        self.assertIn('rg_check_license', reuse['view']['calls'])
        self.assertNotIn('rg_check_config', reuse['view']['calls'])

    def test_reuse_never_crosses_profiles_or_projects(self):
        self.st.guided.start(greq())
        with self.assertRaises(ValueError):
            src = self.st.guided.start(greq(fail=['rg_report_direct']))['view']['run_id']
            self.st.guided.start(greq(reuse=src))

    def test_reroute_equals_fresh(self):
        fresh = self.st.guided.start(greq())
        rr = self.st.guided.start(greq(fail=['rg_deps_packaging', 'rg_report_direct']))
        self.assertEqual(rr['status'], 'complete')
        self.assertEqual(rr['report'], fresh['report'])
        self.assertIn('rg_deps_strict', rr['view']['calls'])
        self.assertIn('rg_render', rr['view']['calls'])

    def test_recall_marks_only_dependent_runs_blocks_exports_and_repairs(self):
        a = self.st.guided.start(greq())
        b = self.st.guided.start(greq(fail=['rg_deps_packaging']))  # used the strict parser
        adv = provenance.publish_advisory(self.conn, 'rg_deps_packaging', '1.0.0', 'test advisory')
        ra, rb = a['view']['run_id'], b['view']['run_id']
        self.assertEqual(adv['affected_runs'], [ra])
        self.assertEqual(provenance.run_trust(self.conn, ra)['status'], provenance.STALE)
        self.assertEqual(provenance.run_trust(self.conn, rb)['status'], provenance.TRUSTED)
        srv = type('S', (), {'studio': self.st})()
        with self.assertRaises(ValueError):
            dispatch(srv, '/api/pdf', {'run_id': ra}, 'ui')
        self.assertIsNone(dispatch(srv, '/api/run/inspect', {'run_id': ra}, 'ui')['report'])
        self.assertFalse(r3api.agent(srv, '/api/agent/result', {'run_id': ra})['available'])
        self.assertTrue(r3api.agent(srv, '/api/agent/result', {'run_id': rb})['available'])
        # New runs avoid the advised provider.
        c = self.st.guided.start(greq())
        self.assertNotIn('rg_deps_packaging', c['view']['calls'])
        self.assertIn(['rg_deps_packaging', 'current version has an active advisory'], c['view']['r3']['ignored'])
        rep = r3api.repair(self.st, ra)
        self.assertEqual(rep['status'], 'complete')
        self.assertEqual(rep['report'], a['report'])
        self.assertTrue(rep['view']['r3']['reused'])
        t = provenance.run_trust(self.conn, ra)
        self.assertEqual(t['status'], provenance.STALE)  # history is not rewritten
        self.assertEqual(t['repaired_by'], [rep['view']['run_id']])
        provenance.withdraw_advisory(self.conn, adv['advisory_id'])
        self.assertEqual(provenance.run_trust(self.conn, ra)['status'], provenance.TRUSTED)


@unittest.skipUnless(NATIVE, 'real Relate gate not requested')
class GraphLabCausality(Base):
    """At least four graph-controlled behaviours, each observed through a real native run or the planner."""

    def test_1_cost_change_reroutes(self):
        req = {'kind': 'text', 'input': 'graph weights decide the route', 'fail': [], 'controlled': False, 'policy': 'economy'}
        self.assertEqual(self.st.guided.start(dict(req))['view']['calls'], ['text_clean', 'text_direct'])
        graph_lab.apply(self.st, [{'op': 'cost', 'tool': 'text_direct', 'value': 9}])
        self.assertEqual(self.st.guided.start(dict(req))['view']['calls'], ['text_clean', 'text_summary', 'text_render'])

    def test_2_disable_removes_provider_from_routes(self):
        graph_lab.apply(self.st, [{'op': 'disable', 'tool': 'rg_deps_packaging'}])
        r = self.st.guided.start(greq())
        self.assertNotIn('rg_deps_packaging', r['view']['calls'])
        self.assertIn('rg_deps_strict', r['view']['calls'])
        self.assertIn(['rg_deps_packaging', 'disabled in graph'], r['view']['r3']['ignored'])
        graph_lab.apply(self.st, [{'op': 'enable', 'tool': 'rg_deps_packaging'}])
        self.assertIn('rg_deps_packaging', self.st.guided.start(greq())['view']['calls'])

    def test_3_installing_trusted_alternative_changes_fragility(self):
        before = r3api.fragility_for(self.st, 'guardian', 'balanced')
        cls = {p['id']: p['classification'] for p in before['providers']}
        self.assertEqual(cls['rg_scan_secrets'], 'critical')
        pv = graph_lab.preview(self.st, [{'op': 'install', 'tool': 'rg_scan_secrets_lines'}])
        self.assertIn('rg_scan_secrets', pv['missions']['guardian']['before']['critical'])
        self.assertNotIn('rg_scan_secrets', pv['missions']['guardian']['after']['critical'])
        graph_lab.apply(self.st, [{'op': 'install', 'tool': 'rg_scan_secrets_lines'}])
        after = {p['id']: p['classification'] for p in r3api.fragility_for(self.st, 'guardian', 'balanced')['providers']}
        self.assertEqual(after['rg_scan_secrets'], 'covered')
        r = self.st.guided.start(greq(fail=['rg_scan_secrets']))
        self.assertEqual(r['status'], 'complete')
        self.assertIn('rg_scan_secrets_lines', r['view']['calls'])
        ev = graph_lab.state(self.st)['events']
        self.assertEqual(ev[0]['field'], 'presence')

    def test_4_advisory_recall_changes_routing_and_trust(self):
        a = self.st.guided.start(greq())
        provenance.publish_advisory(self.conn, 'rg_deps_packaging', '1.0.0', 'recall')
        self.assertEqual(provenance.run_trust(self.conn, a['view']['run_id'])['status'], provenance.STALE)
        self.assertNotIn('rg_deps_packaging', self.st.guided.start(greq())['view']['calls'])

    def test_lab_rejects_untrusted_and_out_of_bounds_changes(self):
        for bad in ([{'op': 'cost', 'tool': 'evil', 'value': 1}], [{'op': 'cost', 'tool': 'text_direct', 'value': 0}],
                    [{'op': 'install', 'tool': 'text_direct'}], [{'op': 'shell', 'tool': 'text_direct'}], [],
                    [{'op': 'cost', 'tool': 'rg_scan_secrets_lines', 'value': 3}]):
            with self.assertRaises(ValueError):
                graph_lab.preview(self.st, bad)


@unittest.skipUnless(NATIVE, 'real Relate gate not requested')
class TrustCenter(Base):
    def test_forget_and_delete(self):
        a = self.st.guided.start(greq())
        b = self.st.guided.start(greq())
        ra, rb = a['view']['run_id'], b['view']['run_id']
        f = trust_center.forget_input(self.st, ra)
        self.assertGreater(f['artifacts_cleared'], 0)
        with self.assertRaises(ValueError):
            self.st.guided.start(greq(reuse=ra))
        inv = trust_center.inventory(self.st)
        self.assertEqual(inv['graph']['forgotten_runs'], 1)
        trust_center.delete_run(self.st, rb)
        self.assertFalse((self.st.root / rb).exists())
        self.assertEqual(provenance.run_trust(self.conn, rb)['status'], provenance.DELETED)
        self.assertEqual(provenance.run_trust(self.conn, ra)['status'], provenance.TRUSTED)
        # latest reuse source skips forgotten and deleted runs
        self.assertIsNone(provenance.latest_source(self.conn, 'guardian', 'acme', 'normal-studio-v1'))


def post(origin, token, path, body, timeout=60):
    req = urllib.request.Request(origin + path, data=json.dumps(body).encode(), method='POST',
                                 headers={'Content-Type': 'application/json', 'Origin': origin, 'X-Nexus-Token': token})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b'{}')


@unittest.skipUnless(NATIVE, 'real Relate gate not requested')
class AgentAndConcurrency(unittest.TestCase):
    """Relate connections are thread-affine: the Studio is opened on the thread that serves (the owner)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='r3-http-'))
        self.proj = self.tmp / 'acme'
        shutil.copytree(SAMPLE, self.proj)
        ready = threading.Event()
        self.box = {}

        def owner():
            st = Studio(self.tmp / 'ws', 'relate', seed=True, projects={'acme': validate_project('acme', self.proj)})
            srv = Server(st)
            self.box.update(st=st, srv=srv)
            ready.set()
            try:
                srv.serve_forever()
            finally:
                srv.server_close()
                st.close()
        self.th = threading.Thread(target=owner, daemon=True)
        self.th.start()
        self.assertTrue(ready.wait(60))
        self.srv = self.box['srv']
        self.o = self.srv.origin

    def tearDown(self):
        self.srv.shutdown()
        self.th.join(20)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_agent_cannot_approve_or_change_the_graph(self):
        tok = self.srv.agent_token
        for path, body in (('/api/guided/decide', {'run_id': '0' * 32, 'ticket': 'x', 'approve': True}),
                           ('/api/lab/apply', {'changes': [{'op': 'disable', 'tool': 'rg_check_readme'}]}),
                           ('/api/recall/advisory', {'tool': 'rg_check_deps', 'version': '1.0.0', 'reason': 'agent'}),
                           ('/api/guided/start', greq()), ('/api/trust/delete', {'run_id': '0' * 32}), ('/api/arena/run', {})):
            code, body = post(self.o, tok, path, body)
            self.assertEqual(code, 403, path)
            self.assertIn('human-only', body['error'])
        self.assertEqual(post(self.o, 'wrong', '/api/agent/missions', {})[0], 403)

    def test_agent_submit_waits_for_human_then_reads_verified_trusted_result(self):
        tok, ui = self.srv.agent_token, self.srv.token
        code, m = post(self.o, tok, '/api/agent/missions', {})
        self.assertEqual(code, 200)
        self.assertIn('acme', [p['alias'] for p in m['missions'][0]['projects']])
        req = {'mission': 'guardian', 'policy': 'guided', 'request_id': 'agent-1', 'project': 'acme'}
        code, s = post(self.o, tok, '/api/agent/submit', req)
        self.assertEqual((code, s['status']), (200, 'awaiting_human_approval'))
        rid = s['run_id']
        code, dup = post(self.o, tok, '/api/agent/submit', req)
        self.assertEqual((dup['run_id'], dup['duplicate']), (rid, True))
        self.assertEqual(post(self.o, tok, '/api/agent/submit', dict(req, policy='balanced'))[0], 400)
        self.assertFalse(post(self.o, tok, '/api/agent/result', {'run_id': rid})[1]['available'])
        code, inbox = post(self.o, ui, '/api/guided/inbox', {})
        ticket = [r for r in inbox['runs'] if r['view']['run_id'] == rid][0]['proposal']['ticket']
        code, done = post(self.o, ui, '/api/guided/decide', {'run_id': rid, 'ticket': ticket, 'approve': True})
        self.assertEqual((code, done['status']), (200, 'complete'))
        self.assertEqual(post(self.o, tok, '/api/agent/status', {'run_id': rid})[1]['status'], 'complete')
        res = post(self.o, tok, '/api/agent/result', {'run_id': rid})[1]
        self.assertTrue(res['available'])
        self.assertIn('NOT READY', res['report_html'])
        t = post(self.o, tok, '/api/agent/trust', {'run_id': rid})[1]
        self.assertEqual(t['status'], 'trusted')
        self.assertIn('rg_deps_packaging@1.0.0', t['lineage_summary']['providers'])

    def test_parallel_requests_during_a_mission_are_serialized_on_the_owner(self):
        ui = self.srv.token
        results, errors = [], []

        def worker(path, body):
            try:
                results.append((path, post(self.o, ui, path, body)[0]))
            except Exception as e:  # noqa: BLE001
                errors.append(repr(e))
        ths = [threading.Thread(target=worker, args=('/api/guided/start', greq()))]
        ths += [threading.Thread(target=worker, args=(p, {})) for p in ('/api/history', '/api/guided/inbox', '/api/recall/state', '/api/missions', '/api/trust/inventory') * 4]
        for t in ths:
            t.start()
        for t in ths:
            t.join(90)
        self.assertEqual(errors, [])
        self.assertEqual(sorted(set(c for _, c in results)), [200])
        self.assertEqual(len(results), len(ths))

    def test_idle_connection_does_not_block_other_clients(self):
        import socket
        s = socket.create_connection(('127.0.0.1', self.srv.server_port))
        try:
            t0 = time.monotonic()
            self.assertEqual(post(self.o, self.srv.token, '/api/missions', {}, timeout=5)[0], 200)
            self.assertLess(time.monotonic() - t0, 3)
        finally:
            s.close()


if __name__ == '__main__':
    unittest.main()
