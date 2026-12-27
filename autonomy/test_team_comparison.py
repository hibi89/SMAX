"""Independent arithmetic and negative controls for the 120-case comparison."""
from copy import deepcopy
import unittest

import probe_teams as bench
import team_cases


class Comparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=bench.compare()

    def test_common_denominator_and_coverage(self):
        summary=bench.verify(self.rows)
        for name,data in summary.items():
            self.assertEqual((data['n'],data['timeouts'],data['missed_risks']),(120,0,0))
            self.assertEqual(data['correct_hold']+data['correct_ready'],120)
            self.assertEqual(data['model_calls'],0)
        self.assertEqual(summary['fixed']['reused'],0)
        self.assertGreater(summary['replan']['reused'],0)
        self.assertEqual(summary['fixed']['executed'],
                         summary['replan']['executed']+summary['replan']['reused'])
        for method in bench.METHODS:
            rows=[x for x in self.rows[1:] if x['method']==method and not x['warmup']]
            self.assertEqual({r['change'] for r in rows},set(team_cases.CHANGES))
            self.assertEqual([sum(r['position']==i for r in rows) for i in range(3)],[40,40,40])

    def test_tamper_duplicate_omission_and_false_risk_fail(self):
        with self.assertRaises(ValueError):
            bench.verify(self.rows[:-1])
        broken=deepcopy(self.rows)
        broken[7]=broken[6]
        with self.assertRaises(ValueError):
            bench.verify(broken)
        broken=deepcopy(self.rows)
        risk=next(x for x in broken[1:] if x['change']=='missing' and not x['warmup'])
        risk['observations'][1].update(state='DRAFT_REVIEW',output=['DRAFT_REVIEW',0,0,0,0,0,0])
        with self.assertRaises(ValueError):
            bench.verify(broken)
        broken=deepcopy(self.rows)
        broken[8]['observations'][0]['external_actions']=1
        with self.assertRaises(ValueError):
            bench.verify(broken)


if __name__=='__main__':
    unittest.main()
