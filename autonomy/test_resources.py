from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
import sqlite3
import unittest

import policy
from resources import Meter,Usage,Rate

# Fictional, deliberately nonzero tariff. No callable service exists.
RATE=Rate('simulated','2026-01',100,3,5,1)
MAX=Usage(1,8,5,10)
BUDGET=159
ACTUAL=Usage(1,3,1,4)


class ExecutionBudget(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def meter(self,quota=MAX,micro=BUDGET,workspace='north',rate=RATE):
        return Meter(self.root,workspace,quota,micro,(rate,))

    def claim(self,meter,name='one',attempt=1,usage=MAX,revision='2026-01',task='work'):
        return meter.reserve(name,attempt,'simulated',revision,usage,policy.digest(task))

    def denied(self,reason,action):
        with self.assertRaises(policy.Problem) as exc:
            action()
        self.assertEqual(exc.exception.code,reason)

    def test_concurrent_reservations_and_receipt(self):
        meter=self.meter()
        gate=Barrier(2)
        def claim(k):
            gate.wait(10)
            try:
                return self.claim(meter,k)['acquired']
            except policy.Problem as ex:
                self.assertEqual(ex.code,'RESOURCE_EXHAUSTED')
                return False
        with ThreadPoolExecutor(2) as workers:
            results=list(workers.map(claim,['x','y']))
        self.assertEqual(sum(results),1)
        key='x' if results[0] else 'y'
        self.assertEqual(meter.audit()['unsettled'],1)
        self.assertEqual(meter.status()['remaining'],[0,0,0,0,0])
        self.assertFalse(self.claim(meter,key)['acquired'])
        self.assertFalse(self.claim(self.meter(),key)['acquired'])
        self.denied('REQUEST_REUSED',lambda:self.claim(meter,key,task='other'))
        first=meter.complete(key,1,ACTUAL)
        self.assertEqual(first['actual_micro'],118)
        self.assertEqual(first,meter.complete(key,1,ACTUAL))
        self.assertEqual(self.meter().audit()['remaining'],[0,5,4,6,41])
        self.denied('OUTCOME_CONFLICT',lambda:meter.complete(key,1,MAX))
        self.denied('INVALID_RETRY',lambda:self.claim(meter,key,2))
        self.assertEqual(self.meter(workspace='south').audit()['attempts'],0)

    def test_no_partial_debit_in_any_dimension(self):
        for i,q in enumerate((Usage(0,8,5,10),Usage(1,7,5,10),Usage(1,8,4,10),
                              Usage(1,8,5,9),MAX)):
            m=self.meter(q,BUDGET-int(i==4),workspace='w'+str(i))
            self.denied('RESOURCE_EXHAUSTED',lambda:self.claim(m))
            self.assertEqual(m.audit()['attempts'],0)
        meter=self.meter()
        self.denied('UNKNOWN_PRICE',lambda:self.claim(meter,revision='other'))
        self.denied('INVALID_RETRY',lambda:self.claim(meter,attempt=2))
        self.denied('INVALID_RESOURCE',lambda:Usage(1,True,0,1))
        self.denied('INVALID_RESOURCE',lambda:Usage(1,0,0,-1))
        self.denied('QUOTA_CHANGED',lambda:self.meter(micro=BUDGET+1))
        self.denied('RATE_CHANGED',lambda:self.meter(workspace='third',rate=Rate('simulated','2026-01',0,0,0,0)))
        self.assertEqual(meter.status()['remaining'],[1,8,5,10,159])

    def test_unknown_result_stays_reserved_and_blocks_retry(self):
        make=lambda:self.meter(Usage(3,30,50,100),900)
        meter=make()
        self.claim(meter)
        meter.complete('one',1,state='UNCERTAIN')
        self.assertEqual(make().audit()['unsettled'],1)
        self.denied('UNRESOLVED_USAGE',lambda:self.claim(meter,name='next'))
        self.denied('UNRESOLVED_USAGE',lambda:self.claim(meter,attempt=2))
        self.assertFalse(self.claim(meter)['acquired'])
        self.denied('ACTUAL_USAGE_REQUIRED',lambda:meter.complete('one',1))
        meter.complete('one',1,ACTUAL,state='FAILED')
        self.assertTrue(self.claim(meter,attempt=2)['acquired'])
        meter.complete('one',2,MAX)
        audit=make().audit()
        self.assertEqual((audit['retry_micro'],audit['charged_micro'],audit['unsettled']),(159,277,0))
        self.assertEqual(audit['remaining'],[1,19,44,86,623])

    def test_overrun_persists_instead_of_silent_refund(self):
        m=self.meter()
        self.claim(m)
        data=m.complete('one',1,Usage(1,8,6,11))
        self.assertEqual(data['reason'],'OVERRUN')
        self.assertEqual(m.audit()['remaining'],[0,0,-1,-1,-6])
        self.denied('QUOTA_BLOCKED',lambda:self.claim(self.meter(),'two'))

    def test_transaction_failure_and_tamper(self):
        m=self.meter()
        initial=m.status()
        delta=m.delta
        def after_update(*args):
            delta(*args)
            raise sqlite3.OperationalError('synthetic failure')
        with patch.object(m,'delta',after_update), self.assertRaises(sqlite3.OperationalError):
            self.claim(m)
        self.assertEqual(initial,m.status())
        self.claim(m)
        m.complete('one',1,Usage(0,0,0,0),state='NOT_STARTED')
        self.assertEqual(initial['remaining'],m.audit()['remaining'])
        with m.transaction() as (db,account):
            db.execute("UPDATE reservation SET actual_micro=1")
        self.denied('INVALID_BILL',m.audit)


if __name__=='__main__':
    unittest.main()
