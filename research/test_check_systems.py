"""Negative cases for local, unprivileged evidence replay."""
from unittest.mock import patch
import unittest

import check_systems as c


class Replay(unittest.TestCase):
    def test_saved_only(self):
        with (patch('socket.socket',side_effect=AssertionError('network')),
              patch('subprocess.Popen',side_effect=AssertionError('child')),
              patch('sqlite3.connect',side_effect=AssertionError('store'))):
            report=c.check()
        self.assertEqual(len(report['locks']['current']),12)
        self.assertEqual(report['device']['desktop_status'],'hold')
        model=report['device']['transfer']['results']['intent']
        self.assertEqual(model['missed'],['R57','R62'])
        self.assertFalse(model['screen'])

    def test_rewind_recovers_without_reviving_a_stale_owner(self):
        rows=c.source('clock')
        self.assertEqual(c.check_clock(rows),[5,0])
        for k,invalid in [(0,dict(phase_after='CLOSED')),(6,dict(accepted=False)),
                          (7,dict(outputs=2)),(9,dict(extra_renewal=True)),
                          (10,dict(reason='VERIFIED')),(11,dict(accepted=0))]:
            with self.subTest(case=k),self.assertRaises(ValueError):
                c.check_clock(rows[:k]+[dict(rows[k],**invalid)]+rows[k+1:])
        with self.assertRaises(ValueError):
            c.check_clock(rows[:-1])

    def test_lock_precedence_is_not_a_speed_claim(self):
        rows=c.source('load2','locks.jsonl')
        check=lambda x:c.check_locks(x,c.REVISIONS['load2'])
        pause=next(i for i,r in enumerate(rows) if r['variant']=='new' and r['case']=='pause')
        for wrong in [dict(jobs=1,case_log=1),dict(jobs=False),dict(gate_ms=0),
                      dict(worker_ms=float('inf')),dict(pause_first=False),dict(block=True)]:
            with self.subTest(wrong=wrong),self.assertRaises(ValueError):
                check(rows[:pause]+[dict(rows[pause],**wrong)]+rows[pause+1:])
        for altered in [rows[1:],rows+[rows[-1]],rows[:1]*2+rows[2:],rows[::-1]]:
            with self.assertRaises(ValueError):
                check(altered)

    def test_superseded_credit_must_not_reset_on_retry(self):
        before=c.source('revision')
        self.assertEqual(c.check_revisions(before,c.REVISIONS['revision']),[4,0])
        for invalid in (dict(outputs=2),dict(final='CLOSED'),dict(retry='new'),dict(live=1),
                        dict(corrupt=0),dict(after_retry=True),dict(case='other'),dict(observed='FAIL')):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                changed=before.copy()
                changed[8]=dict(before[8],**invalid)
                c.check_revisions(changed,c.REVISIONS['revision'])

    def test_restore_is_not_a_virtual_clock_conclusion(self):
        rows=c.source('due')
        recovery,=c.source('due','recovery.jsonl')
        self.assertEqual(c.check_bookings(rows,recovery)['unapproved'],[6,0])
        for invalid in (dict(real_lease=False),dict(restart_after_exit_s=1),dict(lease_s=0),
                        dict(browser_and_server_closed=1),dict(reopened_reports=0),dict(attempts=6),
                        dict(confirmed=6,workers=recovery['workers']*2),dict(third_process='DONE'),
                        dict(external=1),dict(lease_s=60.1),dict(premature_attempt='IDLE')):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                c.check_bookings(rows,dict(recovery,**invalid))
        for invalid in (dict(outputs=1),dict(incidents=0),dict(sha='0'),dict(status='done')):
            changed=rows[:-1]+[dict(rows[-1],**invalid)]
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                c.check_bookings(changed,recovery)

    def test_unexpected_data(self):
        for raw in ('{"n":1,"n":2}','NaN','Infinity','-Infinity'):
            with self.assertRaises(ValueError):
                c.parse(raw)
        for wrong in ({},{'unexpected':'0'}):
            with patch.object(c,'snapshot',return_value=wrong),self.assertRaisesRegex(ValueError,'inventory'):
                c.check()

    def test_physical_pc_and_screen_count_cannot_be_inferred(self):
        read=c.source
        def substitute(key,file='metrics.jsonl'):
            records=read(key,file)
            if file=='kit.jsonl':
                records[0]['physical_second_pc']='PASS'
            return records
        with patch.object(c,'source',side_effect=substitute),self.assertRaisesRegex(ValueError,'scope'):
            c.check_studio()
        screens=read('zoom')
        screens[-1]=screens[-2].copy()
        with self.assertRaisesRegex(ValueError,'coverage'):
            c.screen_results(screens,False)

    def test_counterfactual_summary(self):
        read=c.source
        def swap(key,file='metrics.jsonl'):
            records=read(key,file)
            if key=='load1' and file=='metrics.jsonl':
                records.pop()
            return records
        with patch.object(c,'source',side_effect=swap),self.assertRaisesRegex(ValueError,'load aggregate'):
            c.check_load()
