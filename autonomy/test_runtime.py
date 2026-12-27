"""SYS-01/02 integration faults, all files and child processes under a private temp root."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch
import json
import os
import sqlite3
import subprocess
import sys
import unittest

import local
import night
import runtime
from probe_runtime import approve, probe


class Runtime(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rev, self.due = approve(self.root)
        self.engine = local

    def call(self, action='state', **kw):
        obj = local.transact(self.root, dict(action=action, version=local.VERSION, rev=self.rev, **kw))
        self.rev = obj['rev']
        return obj

    def db(self):
        return closing(local.connect(self.root))

    def rows(self, sql):
        with self.db() as db:
            return [tuple(r) for r in db.execute(sql)]

    def tick(self, seconds=0, **kw):
        return night.tick(local, self.root, self.due+timedelta(seconds=seconds), **kw)

    def counts(self):
        with self.db() as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
            return tuple(db.execute('SELECT count(*) FROM '+t).fetchone()[0]
                         for t in ('run_output','jobs','case_log'))

    def claim(self, sec=0):
        with self.db() as db, db:
            db.execute('BEGIN IMMEDIATE')
            return runtime.claim_due(db, local, self.due+timedelta(seconds=sec))[0]

    def daily(self):
        self.call('cancel', id=1)
        self.due += timedelta(minutes=5)
        with patch.object(night,'instant', return_value=self.due-timedelta(hours=1)):
            self.call('schedule', kind='daily', consent=True, due=self.due.strftime('%Y-%m-%dT%H:%M'))
        return self.root/'inbox'/night.dayfile(night.stamp(self.due))

    def test_request_reuses_only_an_idle_connection(self):
        opened=[]
        real=local.connect
        compute=local.compute
        def connect(folder):
            conn=real(folder)
            opened.append(conn)
            return conn
        def inspect(text):
            self.assertEqual(len(opened),1)
            self.assertFalse(opened[0].in_transaction)
            with closing(real(self.root)) as competitor, competitor:
                competitor.execute('PRAGMA busy_timeout=0')
                competitor.execute('BEGIN IMMEDIATE')
            return compute(text)
        with patch.object(local,'connect',connect), patch.object(local,'compute',inspect):
            self.call('run',period='2026-11',mode='file',text=local.SAMPLE)
            self.assertEqual(len(opened),1)
            opened.clear()
            # The preceding manual request used the real clock. Run the due
            # booking at or after that instant, even years past the fixture.
            night.tick(local,self.root,max(self.due,runtime.utc()))
            self.assertEqual(len(opened),1)
        self.assertEqual(self.counts(),(2,2,2))

    def test_borrowed_handle_must_belong_to_scope_without_open_transaction(self):
        with self.db() as borrowed:
            with self.assertRaisesRegex(ValueError,'scope mismatch'):
                with runtime.local_connection(local,self.root/'other',borrowed):
                    self.fail('wrong file')
            borrowed.execute('BEGIN IMMEDIATE')
            with self.assertRaisesRegex(ValueError,'transaction'):
                with runtime.local_connection(local,self.root,borrowed):
                    self.fail('outer lock')
            self.assertTrue(borrowed.in_transaction)
            borrowed.rollback()
            with runtime.local_connection(local,self.root,borrowed) as same:
                self.assertIs(same,borrowed)
            self.assertEqual(borrowed.execute('SELECT 7').fetchone()[0],7)

    def test_disposable_dbs_same_tick_do_not_share_job_ids(self):
        keys=[]
        for i in range(4):
            folder=self.root/('separate-%d'%i)
            rev,_=approve(folder,False)
            text=local.SAMPLE.replace('P100','PO-%d'%(i%2))
            req=dict(action='run',rev=rev,version=local.VERSION,period='2026-12',mode='file',text=text)
            key=runtime.manual(local,folder,req,clock=lambda:self.due)
            self.assertEqual(key,runtime.manual(local,folder,req,clock=lambda:self.due))
            with closing(local.connect(folder)) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM jobs').fetchone()[0],1)
                self.assertEqual(local.read_job(db,key)['lines'][0]['order'],'PO-%d'%(i%2))
            keys.append(key)
        self.assertEqual(len(set(keys)),4)

    def test_second_writer_and_pause_first(self):
        for name in ('manual','scheduled'):
            with self.subTest(path=name):
                self.assertEqual(probe(name, 'writer')['begin'], 'ACQUIRED')
                row = probe(name, 'pause', 2000)
                self.assertTrue(row['pause_first'])
                self.assertEqual((row['jobs'],row['case_log']),(0,0))

    def test_publish_first_keeps_result(self):
        self.tick()
        self.call('pause')
        self.assertEqual(self.counts(),(1,1,1))
        self.assertFalse(self.tick(1))
        self.call('resume')
        self.assertFalse(self.tick(2))
        self.assertEqual(self.counts(),(1,1,1))

    def test_two_workers_and_resume_before_old_worker(self):
        claimed, release = Event(), Event()
        saved = local.compute

        def gated(text):
            claimed.set()
            if not release.wait(15):
                raise TimeoutError()
            return saved(text)
        with ThreadPoolExecutor(2) as pool:
            with patch.object(local,'compute',gated):
                f = pool.submit(self.tick)
                try:
                    self.assertTrue(claimed.wait(10))
                    self.assertTrue(self.tick(1))  # no theft of live lease
                    self.call('pause')
                    self.assertEqual(self.counts(),(0,0,0))
                    self.assertFalse(self.tick(2))
                    self.call('resume')
                except BaseException:
                    release.set()
                    raise
            try:
                self.tick(3)
            finally:
                release.set()
            f.result(10)
        self.assertEqual(self.counts(),(1,1,1))
        self.assertEqual(self.rows('SELECT generation, fail_code FROM run_attempt ORDER BY generation'),
                         [(1,'PAUSED'),(2,None)])
        self.assertEqual(self.rows('SELECT attempts FROM queue'), [(1,)])

    def test_cancel_during_work(self):
        t = self.claim()
        self.call('cancel',id=1)
        self.assertIsNone(runtime.execute(local,self.root,t,lambda:self.due,False))
        self.assertEqual(self.counts(),(0,0,0))
        self.assertEqual(self.rows('SELECT state FROM run_slot'),[('CANCELLED',)])

    def test_expire_reclaim_and_stale_owner(self):
        old = self.claim()
        self.assertIsNone(self.claim(59))
        current = self.claim(60)
        self.assertNotEqual(old.owner,current.owner)
        self.assertEqual(old.job_id,current.job_id)
        self.assertEqual(current.generation,2)
        clock = lambda:self.due+timedelta(seconds=61)
        self.assertFalse(runtime.renew(local,self.root,old,clock))
        self.assertIsNone(runtime.execute(local,self.root,old,clock,False))
        self.assertEqual(self.counts(),(0,0,0))
        self.assertEqual(runtime.execute(local,self.root,current,clock,False),current.job_id)
        self.assertEqual(self.counts(),(1,1,1))
        self.assertEqual(self.rows('SELECT attempts FROM queue'),[(1,)])

    def test_expired_without_takeover_and_time_reversal(self):
        for offset, expected in [(60,'EXPIRED'),(-1,'CLOCK_REVERSED')]:
            t=self.claim()
            self.assertIsNone(runtime.execute(local,self.root,t,
                              lambda:self.due+timedelta(seconds=offset),False))
            self.assertEqual(self.rows('SELECT reason_code FROM run_slot'),[(expected,)])
        self.tick(120)
        self.assertEqual(self.counts(),(1,1,1))

    def test_renewal_is_owner_specific(self):
        t = self.claim()
        self.assertTrue(runtime.renew(local,self.root,t,lambda:self.due+timedelta(seconds=20)))
        self.assertIsNone(self.claim(61))
        self.assertFalse(runtime.renew(local,self.root,t,lambda:self.due+timedelta(seconds=80)))
        self.tick(80)
        self.assertEqual(self.counts(),(1,1,1))

    def test_repeated_process_exit(self):
        # A process dies with a committed claim, again inside the output
        # transaction, then after commit. No sleep or clean shutdown.
        code = """import local, runtime, night, os, sys, datetime
root = local.Path(sys.argv[1])
at = datetime.datetime.fromisoformat(sys.argv[2])
phase = sys.argv[3]
orig=runtime.transition
def crash(db, slot, after, reason, at, **fields):
    orig(db,slot,after,reason,at,**fields)
    if after=='PUBLISHED': os._exit(22)
if phase=='claim': local.compute=lambda text:os._exit(21)
if phase=='write': runtime.transition=crash
night.tick(local,root,at)
os._exit(23)
"""
        for seq, phase in enumerate(('claim','write','done')):
            at=self.due+timedelta(seconds=seq*60)
            result=subprocess.run([sys.executable,'-B','-c',code,str(self.root),at.isoformat(),phase],
                                  timeout=20,cwd=local.moa.HERE)
            self.assertEqual(result.returncode,21+seq)
            n=int(phase=='done')
            self.assertEqual(self.counts(),(n,n,n))
        self.tick(220)
        self.assertEqual(self.rows('SELECT generation FROM run_slot'),[(3,)])
        self.assertEqual(self.counts(),(1,1,1))

    def test_source_replaced_between_read_and_commit(self):
        path = self.daily()
        path.write_text(local.SAMPLE,encoding='utf8')
        original = local.compute

        def replace(text):
            temp = path.with_suffix('.partial')
            temp.write_text(text.replace('24000','22000'),encoding='utf8')
            os.replace(temp,path)
            return original(text)
        with patch.object(local,'compute',replace):
            self.tick()
        self.assertEqual(self.counts(),(0,0,0))
        self.assertEqual(self.rows('SELECT state FROM run_slot'), [('CHANGED',)])
        with patch.object(night,'instant',return_value=self.due+timedelta(seconds=1)):
            self.call('retry',id=2)
        self.tick(1)
        self.assertEqual(self.counts(),(1,1,1))
        self.assertEqual(self.rows('SELECT prior_run FROM run_slot ORDER BY id'),[(None,),(1,)])
        self.assertEqual(self.call()['night']['items'][0]['amount'],110000)

    def test_daily_stop_fences_work(self):
        path = self.daily()
        path.write_text(local.SAMPLE,encoding='utf8')
        t=self.claim()
        self.call('stopdaily')
        self.assertIsNone(runtime.execute(local,self.root,t,lambda:self.due,False))
        self.assertEqual(self.counts(),(0,0,0))

    def test_waiting_empty_invalid_failed_are_distinct(self):
        path=self.daily()
        self.tick()
        self.assertEqual(self.rows('SELECT state FROM run_slot'),[('WAITING_SOURCE',)])
        path.write_text(','.join(local.HEADERS)+'\n',encoding='utf8')
        self.tick(1800)
        self.assertEqual(self.counts(),(1,1,0))
        for i, raw in enumerate((b'', b'bad', b'\xff', b'x'*250001, local.SAMPLE.encode()),1):
            target = path.with_name(night.dayfile(night.stamp(self.due+timedelta(days=i))))
            target.write_bytes(raw)
        for day in range(1,5):
            self.tick(86400*day)
        with patch.object(local,'compute',side_effect=RuntimeError('private')):
            self.tick(86400*5)
        self.tick(86400*5+2000)
        self.assertEqual(self.rows('SELECT state FROM run_slot ORDER BY id'),
                         [('EMPTY',)]+[('INVALID',)]*4+[('FAILED',)])
        self.assertEqual(self.counts(),(1,1,0))
        self.assertNotIn('private',str(self.rows('SELECT * FROM run_event')))
        self.assertEqual(len(self.call()['night']['items']),5)

    def test_link_change_is_not_a_valid_input(self):
        path=self.daily()
        original=path.with_suffix('.outside')
        original.write_text(local.SAMPLE,encoding='utf8')
        os.link(original,path)
        self.tick()
        self.assertEqual(self.counts(),(0,0,0))
        self.assertEqual(self.rows('SELECT state FROM run_slot'),[('INVALID',)])

    def test_deadline_before_retry_limit(self):
        self.daily()
        self.tick(13*3600)  # 11:05 KST on the next day
        self.tick(13*3600+2)
        self.assertEqual(self.rows('SELECT state,reason_code FROM run_slot'),[('MISSING','DEADLINE')])
        self.assertEqual(self.rows('SELECT count(*) FROM inbox'),[(1,)])

    def test_version_change_never_carries_approval(self):
        t=self.claim()
        with patch.object(local,'VERSION','new-version'):
            self.assertEqual(self.call()['state'],'DRAFT')
            self.assertEqual(self.rows('SELECT status FROM queue'),[('cancelled',)])
        self.assertIsNone(runtime.execute(local,self.root,t,lambda:self.due,False))
        self.assertEqual(self.counts(),(0,0,0))

    def test_disk_failure_rollback_follow_and_output(self):
        original = runtime.transition
        def fail(db, slot, after, reason, at, **kw):
            original(db,slot,after,reason,at,**kw)
            if after=='PUBLISHED':
                raise sqlite3.OperationalError('simulated disk write failure')
        with patch.object(runtime,'transition',fail),self.assertRaises(sqlite3.OperationalError):
            self.tick()
        self.assertEqual(self.counts(),(0,0,0))
        self.assertEqual(self.rows('SELECT state FROM run_slot'),[('RETRY_OUTPUT',)])
        self.tick(10)
        self.assertEqual(self.counts(),(1,1,1))

    def test_state_reader_does_not_require_writer(self):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            try:
                self.assertEqual(self.call()['state'],'ACTIVE')
            finally:
                db.rollback()

    def test_later_revision_blocks_old_manual(self):
        entered, release = Event(), Event()
        compute = local.compute
        def first(text):
            entered.set()
            if not release.wait(15):
                raise TimeoutError()
            return compute(text)
        with ThreadPoolExecutor(1) as pool:
            with patch.object(local,'compute',first):
                f=pool.submit(self.call,'run',mode='file',period='2026-12',text=local.SAMPLE)
                self.assertTrue(entered.wait(5))
            try:
                self.call('run',mode='file',period='2026-12',text=local.SAMPLE.replace('24000','19000'))
            finally:
                release.set()
            with self.assertRaises(runtime.Fenced):
                f.result(5)
        self.assertEqual(self.counts(),(1,1,1))
        self.assertEqual(self.call()['night']['items'][0]['amount'],95000)

    def test_events_are_scoped_and_redacted(self):
        self.tick()
        rows = self.rows('SELECT * FROM run_event')
        self.assertGreaterEqual(len(rows),2)
        for word in ('P100', '부품A', str(self.root), 'I11', self.rows('SELECT owner FROM run_attempt')[0][0]):
            self.assertNotIn(word,json.dumps(rows,ensure_ascii=False))
        self.assertEqual(self.rows('SELECT count(distinct trace_id) FROM run_event'),[(1,)])


if __name__=='__main__':
    unittest.main()
