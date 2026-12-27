"""SYS-04. Long histories, concurrent corrections and visible stop controls."""
from contextlib import closing
from datetime import timedelta
import unittest

import local
import policy
import runtime
from test_office import Fixture


def populate(portal,a,at):
    """A long-lived owner. Only deterministic synthetic activity."""
    a.activate()
    for i in range(34):
        a.run('base' if not i%2 else 'credit')
    for i in reversed(range(18)):
        a.call('schedule',due=f'2026-12-28T10:{i:02d}',consent=True)
    with closing(local.connect(portal.folders['north'])) as db,db:
        identity=portal.sessions[a.key][0]
        for i in range(105):
            policy.draft(db,identity,dict(title='장기 검토 '+str(i),goal='정산 차이 검토',
                         confirmation=True),local.VERSION,at,'custom')


class Walk(Fixture):
    def test_newer_activity_not_in_original_walk(self):
        a=self.a
        populate(self.portal,a,self.now)
        page=a.refresh()
        a.run('base')
        self.assertEqual(a.state['counts']['outputs'],35)
        ids=[r['id'] for r in page['recent']]
        cursor=page['runs_cursor']
        while cursor:
            step=a.call('run.list',cursor=cursor)
            self.assertLessEqual(len(step['items']),15)
            ids.extend(r['id'] for r in step['items'])
            cursor=step['cursor']
        self.assertEqual(ids,list(range(34,0,-1)))
        self.assertEqual(a.state['recent'][0]['id'],35)
        self.fail_as(403,lambda:a.call('booking.list',cursor=page['runs_cursor']))
        self.fail_as(403,lambda:a.call('pending',cursor=page['runs_cursor']))
        self.fail_as(403,lambda:self.client('south','owner').call('run.list',cursor=page['runs_cursor']))
        self.fail_as(403,lambda:self.client(role='observer').call('run.list'))

    def test_bookings_order_and_stale_continuation(self):
        a=self.a
        a.activate()
        for i in reversed(range(19)):
            a.call('schedule',due=f'2026-12-28T10:{i:02d}',consent=True)
        start=a.state['tasks']
        cursor=a.state['tasks_cursor']
        self.assertEqual(len(start),15)
        second=a.call('booking.list',cursor=cursor)
        self.assertIsNone(second['cursor'])
        all_rows=start+second['items']
        self.assertEqual([r['id'] for r in all_rows],list(range(19,0,-1)))
        self.assertFalse(any('source' in row for row in all_rows))
        a.call('cancel',id=1)
        self.fail_as(409,lambda:a.call('booking.list',cursor=cursor),'LIST_CHANGED')
        self.assertEqual(len(a.call('booking.list',cursor=a.state['tasks_cursor'])['items']),3)

    def test_active_and_paused_controls_visible_after_105_drafts(self):
        a=self.a
        populate(self.portal,a,self.now)
        start=a.call('grant.list')
        more=a.call('grant.list',cursor=start['cursor'])
        self.assertEqual(start['items'][0]['state'],'ACTIVE')
        self.assertEqual(len(start['items']),100)
        self.assertEqual(len(more['items']),6)
        self.assertIsNone(more['cursor'])
        self.assertCountEqual([r['id'] for r in start['items']+more['items']],range(1,107))
        a.transition('pause')
        self.fail_as(409,lambda:a.call('grant.list',cursor=start['cursor']),'LIST_CHANGED')
        latest=a.call('overview',view='desk')
        self.assertEqual(latest['panels']['grants'][0]['state'],'PAUSED')
        self.assertTrue(latest['panels']['grant_cursor'])

    def test_corrected_run_before_next_page_cannot_reveal_output(self):
        a=self.a
        a.activate()
        a.call('schedule',due='2026-12-28T10:00',consent=True)
        self.now+=timedelta(hours=1)
        with closing(local.connect(self.folder)) as conn,conn:
            conn.execute('BEGIN IMMEDIATE')
            ticket,_=runtime.claim_due(conn,local,self.now)
        self.assertIsNotNone(ticket)
        for i in range(15):
            a.run('base' if not i%2 else 'credit')
        prior=a.state['runs_cursor']
        self.assertIsNotNone(prior)
        runtime.execute(local,self.folder,ticket,lambda:self.now,False)
        self.assertEqual(a.call('run.detail',id=ticket.run_id)['state'],'PUBLISHED')
        front=a.call('run.list')
        then=a.call('run.list',cursor=prior)['items']
        now=a.call('run.list',cursor=front['cursor'])['items']
        self.assertEqual([r['id'] for r in then],[ticket.run_id])
        self.assertEqual(then[0]['state'],'RUNNING')
        self.assertIsNone(then[0]['checked_at'])
        self.assertIsNone(then[0]['job_id'])
        self.assertEqual(now[0]['state'],'PUBLISHED')
        self.assertEqual(now[0]['job_id'],ticket.job_id)
