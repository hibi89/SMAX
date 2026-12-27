"""Real synthetic bookings only. No resident worker or user scheduler."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch
import unittest

import local
import probe_booking
import runtime
import settle_due
from test_office import Fixture


class Bookings(Fixture):
    def book(self,minutes=2,client=None):
        when=(self.now+timedelta(minutes=minutes)).strftime('%Y-%m-%dT%H:%M')
        return (client or self.a).call('schedule',due=when,consent=True)

    def drain(self,**kw):
        return settle_due.process(self.root,'north',clock=lambda:self.now,**kw)

    def test_cap_pause_reopen_and_future(self):
        a=self.a
        a.activate()
        for m in (3,1,2,60):
            self.book(m)
        self.assertEqual(self.drain()['status'],'IDLE')
        a.transition('pause')
        self.now+=timedelta(minutes=5)
        self.assertEqual(self.drain()['reason'],'PAUSED')
        self.assertEqual(a.refresh()['counts']['outputs'],0)
        a.transition('resume')
        first=self.drain(limit=2)
        self.assertEqual((first['status'],first['confirmed'],first['due_remaining']),
                         ('PARTIAL',2,1))
        second=self.drain()
        self.assertEqual((second['status'],second['confirmed'],second['due_remaining']),
                         ('DONE',1,0))
        self.assertEqual(self.drain()['status'],'IDLE')
        self.assertEqual(self.sql('SELECT queue_id FROM run_slot ORDER BY id'),[(2,),(3,),(1,)])
        self.assertEqual(a.refresh()['counts']['queued'],1)
        self.assertEqual(a.state['counts']['outputs'],3)
        self.assertEqual(a.state['counts']['pending'],1)
        for limit in (0,17,True,1.5):
            with self.assertRaises(ValueError):
                self.drain(limit=limit)

    def test_worker_only_visits_named_synthetic_company(self):
        self.a.activate()
        b=self.client('south','owner')
        b.activate()
        self.book()
        self.book(client=b)
        self.now+=timedelta(minutes=5)
        self.assertEqual(self.drain()['confirmed'],1)
        self.assertEqual(b.refresh()['counts']['outputs'],0)
        with TemporaryDirectory() as scratch:
            root=Path(scratch).resolve()
            with self.assertRaises(ValueError):
                settle_due.process(root,'north')
            self.assertEqual(list(root.iterdir()),[])
            (root/'.synthetic-smax').write_bytes(b'SMAX-DEMO-1')
            with self.assertRaises(ValueError):
                settle_due.process(root,'north')
            self.assertFalse((root/'north').exists())
        for other in ('south/..','../north','LOCAL',''):
            with self.assertRaises(ValueError):
                settle_due.process(self.root,other)
        self.sql("UPDATE runtime_binding SET workspace='south'")
        self.assertEqual(self.drain()['reason'],'WRONG_SCOPE')

    def test_receipt_and_queue_mutations_agree(self):
        for case,sql in probe_booking.CHANGES.items():
            with self.subTest(case=case):
                item=probe_booking.trial(case,sql)
                self.assertEqual(item['observed'],'PASS',item)

    def test_clock_and_approval_boundaries(self):
        self.a.activate()
        self.book(2)
        self.fail_as(422,lambda:self.a.call('schedule',consent=True,due='2026-12-28T9:03'),'DUE_FORMAT')
        self.now+=timedelta(minutes=4)
        time=iter([self.now,self.now-timedelta(seconds=2)])
        result=settle_due.process(self.root,'north',clock=lambda:next(time))
        self.assertEqual(result['reason'],'CLOCK_CHANGED')
        self.now+=timedelta(days=31)
        self.assertEqual(self.drain()['reason'],'RECHECK_APPROVAL')
        self.assertEqual(self.sql('SELECT count(*) FROM jobs'),[(0,)])

    def test_concurrent_drain_and_pause_before_publication(self):
        self.a.activate()
        self.book()
        self.now+=timedelta(minutes=3)
        start,release=Event(),Event()
        compute=local.compute
        def calculate(text):
            start.set()
            if not release.wait(12):
                raise TimeoutError()
            return compute(text)
        with ThreadPoolExecutor(1) as pool, patch.object(local,'compute',calculate):
            running=pool.submit(self.drain)
            try:
                self.assertTrue(start.wait(5))
                self.assertEqual(self.drain()['reason'],'IN_PROGRESS')
                self.a.transition('pause')
            finally:
                release.set()
            self.assertEqual(running.result(6)['confirmed'],0)
        self.assertEqual(self.sql('SELECT count(*) FROM jobs'),[(0,)])
        self.a.transition('resume')
        self.assertEqual(self.drain()['confirmed'],1)
        self.assertEqual(self.sql('SELECT generation FROM run_slot'),[(2,)])
        self.assertEqual(self.sql('SELECT count(*) FROM run_output'),[(1,)])

    def test_recover_only_expired_manual_work(self):
        self.a.activate()
        req=self.a.form('run',mode='sample',period='2026-12')
        with patch.object(runtime,'execute',side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                self.a.send(req)
        self.assertEqual(self.drain()['expired_manual'],0)
        self.now+=timedelta(seconds=61)
        self.assertEqual(self.drain()['expired_manual'],1)
        self.assertEqual(self.drain()['expired_manual'],0)
        self.assertEqual(self.a.refresh()['counts']['outputs'],0)
        self.assertEqual(self.a.state['counts']['in_progress'],0)
        self.assertEqual(self.sql('SELECT reason_code FROM run_slot'),[('EXPIRED',)])
        self.assertTrue(self.a.send(req))
        self.assertEqual(self.a.refresh()['counts']['outputs'],1)

    def test_missing_approval_and_changed_after_claim(self):
        self.a.activate()
        self.book(2)
        self.book(4)
        self.now+=timedelta(minutes=5)
        self.sql("DELETE FROM audit WHERE verb='schedule' AND target='1'")
        self.assertEqual(self.drain()['reason'],'BOOKING_CHANGED')
        with closing(local.connect(self.folder)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            ticket,_=runtime.claim_due(db,local,self.now)
        self.assertIsNotNone(ticket)
        self.sql("UPDATE command_receipt SET body_digest='broken' WHERE action='schedule'")
        self.assertIsNone(runtime.execute(local,self.folder,ticket,lambda:self.now,False))
        self.assertEqual(self.drain()['status'],'IDLE')
        self.assertEqual(self.sql("SELECT count(*) FROM queue WHERE status='issue'"),[(2,)])
        self.assertEqual(self.sql('SELECT state,reason_code FROM run_slot'),[('CANCELLED','BOOKING_CHANGED')])
        self.assertEqual(self.sql('SELECT count(*) FROM run_attempt WHERE ended_at IS NULL'),[(0,)])
        self.assertEqual(self.a.refresh()['counts']['incidents'],2)
        self.assertEqual(self.a.state['counts']['outputs'],0)

    def test_explicit_output_retry_and_zero_future_selection(self):
        self.a.activate()
        self.book(1)
        self.book(3)
        self.now+=timedelta(minutes=2)
        with patch.object(runtime,'prepare',side_effect=ValueError('write error')):
            with self.assertRaisesRegex(ValueError,'write error'):
                self.drain()
        self.assertEqual(self.drain()['status'],'IDLE')
        self.now+=timedelta(seconds=11)
        original=local.compute
        def slow(text):
            self.now+=timedelta(seconds=50)
            return original(text)
        with patch.object(local,'compute',slow):
            self.assertEqual(self.drain()['confirmed'],1)
        self.assertEqual(self.a.refresh()['counts']['queued'],1)
        self.assertEqual(self.drain()['confirmed'],1)
        self.assertEqual(self.sql('SELECT count(*) FROM run_output'),[(2,)])


if __name__=='__main__':
    unittest.main()
