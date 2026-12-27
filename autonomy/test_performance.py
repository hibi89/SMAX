"""Small corruption checks for the offline report code."""
from copy import deepcopy
import unittest

import performance as p


def fixture():
    for i in range(6):
        for v in ('old','new'):
            for status,phase in enumerate(('compute','write','committed'),31):
                completed=phase=='committed'
                yield dict(repeat=i,variant=v,phase=phase,warmup=i==0,exit=status,
                        before=int(completed),jobs=1,simulated_advance_s=1 if completed else 60,
                        lease_to_wait_s=60 if v=='new' and not completed else 0,
                        sha=p.BASE if v=='old' else 'provisional',
                        tick_ns=500000,restart_ns=(i+1)*1000000)


class Validation(unittest.TestCase):
    def test_recovery_selection(self):
        rows=list(fixture())
        report=p.reboots(rows,'provisional')
        self.assertEqual(len(report),6)
        for item in report:
            self.assertEqual(item['n'],5)
            self.assertEqual(item['restart_ms'],[4.0,6.0])
        for broken in (rows[:-1],rows+[rows[0]]):
            with self.assertRaises(ValueError):
                p.reboots(broken,'provisional')
        for key,value in [('jobs',2),('tick_ns',-1),('exit',0),('simulated_advance_s',0),
                          ('lease_to_wait_s',1),('sha','other')]:
            bad=deepcopy(rows)
            bad[-1][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                p.reboots(bad,'provisional')


if __name__=='__main__':
    unittest.main()
