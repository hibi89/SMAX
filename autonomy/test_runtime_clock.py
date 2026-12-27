"""No device clock or external job is changed by these tests."""
from datetime import timedelta
from unittest.mock import patch
import unittest

import policy
import probe_clock
import settle_due
import studio
from test_office import Client, Fixture


class Clock(Fixture):
    def test_all_boundaries_including_exact_tie(self):
        for name in probe_clock.CASES:
            with self.subTest(case=name):
                row=probe_clock.inspect_case(name)
                self.assertEqual(row['observed'],'PASS',row)

    def test_checkpoint_after_reopen_holds_new_work_but_not_control(self):
        a=self.a
        a.activate()
        initial=a.run()
        self.now+=timedelta(minutes=10)
        a.call('follow',1,id=1,reason='EVIDENCE_CHECK')
        self.now-=timedelta(minutes=2)
        reopened=studio.Studio(self.root,lambda:self.now)
        other=Client(reopened,reopened.initial)
        other.n=500
        self.assertEqual(other.state['health'],'CLOCK_CHANGED')
        self.assertEqual(other.call('read',id=initial)['lines'][0]['difference'],120000)
        day=other.call('briefing')
        checkpoint=self.sql('SELECT high_water FROM run_clock')
        for op in [
                lambda:other.call('close',0,day=day['day'],snapshot_id=day['snapshot_id']),
                lambda:other.call('source.sample',0,scenario='missing'),
                lambda:other.call('poll_due'),
                lambda:other.call('schedule',due='2026-12-28T09:30',consent=True),
                lambda:other.run('credit')]:
            self.fail_as(409,op,'CLOCK_CHANGED')
        held=settle_due.process(self.root,'north',clock=lambda:self.now)
        self.assertEqual(held['reason'],'CLOCK_CHANGED')
        other.transition('pause')
        self.assertEqual(other.refresh()['state'],'PAUSED')
        self.assertEqual(self.sql('SELECT high_water FROM run_clock'),checkpoint)
        self.assertEqual(self.sql('SELECT count(*) FROM day_close'),[(0,)])
        self.assertEqual(self.sql('SELECT count(*) FROM queue'),[(0,)])
        self.now+=timedelta(minutes=3)
        other.transition('resume')
        other.run('credit')
        self.assertEqual(other.refresh()['counts']['closed'],1)
        self.assertEqual(other.state['counts']['outputs'],2)

    def test_previous_store_without_watermark_uses_verified_times(self):
        self.a.activate()
        self.now+=timedelta(minutes=4)
        self.a.run()
        self.sql('DELETE FROM run_clock')
        self.now-=timedelta(seconds=1)
        self.fail_as(409,lambda:self.a.run('credit'),'CLOCK_CHANGED')
        self.assertEqual(self.sql('SELECT count(*) FROM run_clock'),[(0,)])
        self.now+=timedelta(seconds=1)
        self.a.run('credit')
        self.assertEqual(self.sql('SELECT count(*) FROM run_clock'),[(1,)])

    def test_failed_decision_cannot_move_time(self):
        self.a.activate()
        self.a.run()
        original=self.sql('SELECT high_water FROM run_clock')
        self.now+=timedelta(minutes=10)
        with patch.object(policy.Command,'complete',side_effect=ValueError('reply failed')):
            with self.assertRaisesRegex(ValueError,'reply failed'):
                self.a.call('follow',1,id=1,reason='EVIDENCE_CHECK')
        self.assertEqual(self.sql('SELECT high_water FROM run_clock'),original)
        self.assertEqual(self.sql('SELECT phase FROM cases'),[('OPEN',)])


if __name__=='__main__':
    unittest.main()
