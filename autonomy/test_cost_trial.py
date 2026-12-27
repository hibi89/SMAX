from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

import cost_trial
import team_graph


class QuotaRehearsal(unittest.TestCase):
    def test_oversubscription_stops_work_without_new_cost(self):
        with TemporaryDirectory() as scratch:
            with patch.object(team_graph,'execute',wraps=team_graph.execute) as calls:
                first=cost_trial.run(Path(scratch),10,4,3)
                self.assertEqual(calls.call_count,3)
                replay=cost_trial.run(Path(scratch),10,4,3)
                self.assertEqual(calls.call_count,3)
            self.assertEqual(first['ledger'],replay['ledger'])
            self.assertEqual(first['ledger']['unsettled'],0)
            self.assertEqual(first['ledger']['attempts'],3)
            self.assertEqual(first['ledger']['charged_micro'],0)
            self.assertEqual(sum(r['state']=='RESOURCE_EXHAUSTED' for r in first['outputs']),7)
            self.assertEqual(first['external_actions'],0)

    def test_exception_keeps_reservation_for_investigation(self):
        with TemporaryDirectory() as scratch:
            with patch.object(team_graph,'execute',side_effect=RuntimeError('test')):
                with self.assertRaises(RuntimeError):
                    cost_trial.run(Path(scratch),5)
            replay=cost_trial.run(Path(scratch),5)
            self.assertEqual(replay['ledger']['unsettled'],1)
            self.assertEqual(replay['cost']['blocked'],'UNRESOLVED_USAGE')
            self.assertTrue(all(x['state'] in ('REPLAY_BLOCKED','UNRESOLVED_USAGE')
                                for x in replay['outputs']))


if __name__=='__main__':
    unittest.main()
