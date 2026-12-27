"""Version, simulation receipt and approval fences at claim and publish."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from unittest.mock import patch
import unittest

import local
import policy
import runtime
from test_office import Fixture


class Authority(Fixture):
    def test_stale_overview_ref_cannot_fall_through_to_bootstrap(self):
        a=self.a
        self.assertEqual(a.send(dict(action='overview'))['workspace'],'north')
        for view in ({},{'view':'desk'}):
            for value in ('other',None):
                self.fail_as(403,lambda:a.send(dict(action='overview',scope_ref=value,**view)))

    def test_revoked_receipt_cannot_approve_or_execute(self):
        a=self.a
        a.call('draft',0)
        a.transition('simulate')
        a.transition('request')
        g=a.grant()
        op=a.form('approve',g['revision'],id=g['id'],simulation_ref=g['simulation_ref'],
                  scope_digest=g['scope_digest'])
        issued=a.send(op)
        self.assertEqual(a.send(op),issued)
        self.sql("UPDATE simulation SET verified_at='torn'")
        self.fail_as(409,lambda:a.send(op),'REAPPROVAL_REQUIRED')
        self.assertEqual(a.grant()['reason'],'SIMULATION_CHANGED')
        self.fail_as(403,lambda:a.run())

    def test_paused_approval_actor_mismatch(self):
        a=self.a
        a.activate()
        a.transition('pause')
        self.sql("UPDATE delegation SET approved_by='another'")
        self.fail_as(409,lambda:a.transition('resume'))
        self.assertEqual(a.grant()['reason'],'APPROVAL_CHANGED')
        self.assertEqual(a.refresh()['counts']['incidents'],1)

    def test_clock_before_approval(self):
        self.a.activate()
        self.now-=timedelta(seconds=1)
        self.assertEqual(self.a.grant()['reason'],'APPROVAL_CHANGED')
        self.fail_as(403,lambda:self.a.run())

    def test_authority_must_outlive_compute(self):
        a=self.a
        a.activate()
        start,finish=Event(),Event()
        compute=local.compute
        def hold(text):
            start.set()
            if not finish.wait(10):
                raise TimeoutError('not released')
            return compute(text)
        with patch.object(local,'compute',hold),ThreadPoolExecutor(1) as pool:
            pending=pool.submit(a.run)
            try:
                self.assertTrue(start.wait(7))
                self.sql("UPDATE simulation SET input_digest='torn'")
            finally:
                finish.set()
            with self.assertRaises(runtime.Fenced):
                pending.result(10)
        self.assertEqual(self.sql('SELECT count(*) FROM jobs'),[(0,)])
        self.assertEqual(self.sql('SELECT count(*) FROM case_log'),[(0,)])
        self.assertEqual(a.grant()['reason'],'SIMULATION_CHANGED')
        self.assertEqual(a.activate()['state'],'ACTIVE')
        a.run()
        self.assertEqual(a.state['counts']['outputs'],1)

    def test_market_release_change_before_tick_and_recovery(self):
        a=self.a
        a.activate()
        a.call('schedule',due='2026-12-28T10:00',consent=True)
        self.now+=timedelta(hours=2)
        with patch.object(policy,'studio_revision',return_value='new-decision-code'):
            self.portal.tick('north')
            self.assertEqual(a.grant()['reason'],'POLICY_CHANGED')
            self.assertEqual(a.refresh()['counts']['queued'],0)
            self.assertEqual(a.state['counts']['outputs'],0)
            self.assertEqual(a.state['counts']['incidents'],1)
            self.assertEqual(a.activate()['state'],'ACTIVE')
            a.run()
            self.assertEqual(a.state['counts']['outputs'],1)
        self.assertEqual(a.grant(2)['state'],'BLOCKED')

    def test_damaged_scope_shown_as_blocked(self):
        self.a.activate()
        self.sql("UPDATE delegation SET spec='not-a-policy'")
        state=self.a.call('overview',view='desk')
        bad=state['panels']['grants'][0]
        self.assertEqual((bad['reason'],bad['allowed']),('POLICY_CHANGED',[]))
        self.fail_as(403,lambda:self.a.run())
