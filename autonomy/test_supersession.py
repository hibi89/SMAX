"""Fresh submission, committed replay and unacknowledged retry are distinct."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from unittest.mock import patch
import unittest

import local
import policy
import runtime
from probe_supersession import CASES, sample
from test_office import Fixture


class Supersession(Fixture):
    def test_reordered_publication_and_replay(self):
        for case in CASES:
            with self.subTest(case=case):
                row=sample(case)
                self.assertEqual(row['observed'],'PASS',row)

    def test_receipt_failure_rolls_back_cancellation(self):
        a=self.a
        a.activate()
        a.run()
        a.call('follow',1,id=1,reason='EVIDENCE_CHECK')
        before=self.sql('SELECT count(*) FROM command_receipt')
        gate,finish=Event(),Event()
        original=local.compute

        def delayed(text):
            gate.set()
            if not finish.wait(12):
                raise TimeoutError()
            return original(text)

        req=a.form('run',mode='sample',period='2026-12',scenario='credit')
        with ThreadPoolExecutor(1) as workers:
            try:
                with patch.object(local,'compute',delayed):
                    future=workers.submit(a.send,req)
                    self.assertTrue(gate.wait(6))
                self.now+=timedelta(seconds=3)
                self.fail_as(409,lambda:a.send(req),'IN_PROGRESS')
                with patch.object(policy.Command,'complete',side_effect=ValueError('receipt unavailable')):
                    with self.assertRaisesRegex(ValueError,'receipt unavailable'):
                        a.run()
                self.assertEqual(self.sql("SELECT state FROM run_slot ORDER BY id"),
                                 [('PUBLISHED',),('RUNNING',)])
                self.assertEqual(self.sql('SELECT count(*) FROM command_receipt')[0][0],before[0][0]+1)
                self.assertEqual(self.sql("SELECT count(*) FROM run_event WHERE reason_code='SUPERSEDED'"),[(0,)])
            finally:
                finish.set()
            self.assertEqual(future.result(7),a.send(req))
        self.assertEqual(self.sql('SELECT phase FROM cases'),[('CLOSED',)])

    def test_expired_manual_cannot_replace_newly_accepted_receipt(self):
        a=self.a
        a.activate()
        a.run()
        req=a.form('run',mode='sample',period='2026-12',scenario='credit')
        # A terminated caller left a slot and an unanswered command.
        with patch.object(runtime,'execute',side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                a.send(req)
        a.run('lost')
        self.now+=timedelta(seconds=65)
        self.fail_as(409,lambda:a.send(req),'SUPERSEDED')
        self.assertEqual(self.sql('SELECT reason FROM cases'),[('HOLD_EVIDENCE',)])
        self.assertEqual(a.refresh()['counts']['outputs'],2)
        # A new, deliberate choice still works.
        self.assertTrue(a.run('credit'))
        self.assertEqual(self.sql('SELECT count(*) FROM run_attempt WHERE ended_at IS NULL'),[(0,)])

    def test_unanswered_request_can_resume_without_competing_work(self):
        a=self.a
        a.activate()
        req=a.form('run',mode='sample',period='2026-12',scenario='base')
        with patch.object(runtime,'execute',side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                a.send(req)
        self.fail_as(409,lambda:a.send(req),'IN_PROGRESS')
        self.now+=timedelta(seconds=61)
        initial=a.send(req)
        self.assertEqual(initial,a.send(req))
        self.assertEqual(self.sql('SELECT count(*) FROM run_output'),[(1,)])
        self.assertEqual(self.sql('SELECT state FROM run_slot ORDER BY id'),[('CANCELLED',),('PUBLISHED',)])

    def test_other_workspace_cannot_fence_or_borrow_output(self):
        a=self.a
        b=self.client('south','owner')
        a.activate()
        b.activate()
        a.run()
        original=b.run()
        req=a.form('run',mode='sample',period='2026-12',scenario='credit')
        with patch.object(runtime,'execute',side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                a.send(req)
        self.assertEqual(b.run(),original)
        self.assertEqual(self.sql('SELECT state FROM run_slot ORDER BY id'),[('PUBLISHED',),('RUNNING',)])
        self.now+=timedelta(seconds=61)
        self.assertTrue(a.send(req))
        self.assertEqual(b.refresh()['counts']['outputs'],1)
        self.assertEqual(a.refresh()['counts']['outputs'],2)


if __name__=='__main__':
    unittest.main()
