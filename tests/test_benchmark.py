import unittest
from nexus.benchmark import run
class Benchmark(unittest.TestCase):
    def test_all_availability_combinations(self):
        r=run();self.assertEqual(r['scenarios'],128);d=r['modes']['dynamic'];self.assertEqual(d['success'],r['feasible']);self.assertEqual(d['false_success'],0);self.assertEqual(d['infeasible_correctly_rejected'],r['infeasible']);self.assertGreater(d['success'],r['modes']['fallback']['success'])
