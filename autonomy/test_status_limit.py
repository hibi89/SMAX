"""A24. Exhaust the optional local rehearsal while continuing real demo reviews."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from unittest.mock import patch
import json
import unittest

import studio
import status_limit as limit
from test_office import Client,Fixture

TODAY=date(2026,12,28)


def status(n=1,workspace='north'):
    return dict(workspace=workspace,space='office-demo',
                counts=dict(pending=n,tracking=0,closed=0,outputs=n,total=n),
                private='not for the payload',account='secret placeholder')


class WindowTest(unittest.TestCase):
    def test_fields_and_type(self):
        data=status(3)
        self.assertEqual(set(json.loads(limit.sample(data))),set(limit.FIELDS))
        self.assertNotIn(b'private',limit.sample(data))
        for n in (True,'1',-1,None,2**53):
            with self.assertRaises(ValueError):
                limit.sample(status(n))
        data['counts']['closed']=1
        with self.assertRaises(ValueError):
            limit.sample(data)
        with self.assertRaises(ValueError):
            limit.Window(TODAY,1,999).check(TODAY,status(1,'outside'))

    def test_exact_fit_and_clock(self):
        n=len(limit.sample(status()))
        a=limit.Window(TODAY,3,n)
        self.assertEqual(a.check(TODAY,status()),'CHECK_BUDGET')
        self.assertEqual(a.check(TODAY,status()),'UNCHANGED')
        self.assertEqual(a.check(TODAY,status(2)),'BYTE_LIMIT')
        self.assertEqual((a.used_calls,a.used_bytes),(1,n))
        self.assertEqual(a.check(TODAY-timedelta(days=1),status()),'CLOCK_REVERSED')
        self.assertEqual(a.check(TODAY+timedelta(days=1),status(2)),'CHECK_BUDGET')
        self.assertEqual((a.used_calls,a.used_bytes),(1,n))

    def test_final_slot_and_dedup(self):
        a=limit.Window(TODAY,10,3000,used_calls=9)
        self.assertEqual(a.check(TODAY,status(),optional=True),'DEFER_OPTIONAL')
        with ThreadPoolExecutor(2) as pool:
            outcomes=list(pool.map(lambda w:a.check(TODAY,status(1,w)),('north','south')))
        self.assertCountEqual(outcomes,['CHECK_BUDGET','CALL_LIMIT'])
        self.assertEqual(a.used_calls,10)
        a=limit.Window(TODAY,10,3000)
        with ThreadPoolExecutor(2) as pool:
            outcomes=list(pool.map(lambda _:a.check(TODAY,status()),(1,2)))
        self.assertCountEqual(outcomes,['ALLOW','UNCHANGED'])
        self.assertEqual(a.used_calls,1)

    def test_depleted_initial_budget(self):
        for cap,size in ((0,0),(10,0),(0,100)):
            a=limit.Window(TODAY,cap,size)
            self.assertIn(a.check(TODAY,status()),('CALL_LIMIT','BYTE_LIMIT'))
            self.assertEqual((a.used_calls,a.used_bytes),(0,0))

    def test_changed_counts_only(self):
        a=limit.Window(TODAY,60,4096)
        results=[a.check(TODAY,status(i//10)) for i in range(60)]
        self.assertEqual(results.count('UNCHANGED'),54)
        self.assertEqual(a.used_calls,6)


class DuringWork(Fixture):
    def test_no_write_or_outgoing_when_full_and_restart(self):
        a=self.a
        a.activate()
        job=a.run()
        a.call('follow',1,id=1,reason='EVIDENCE_CHECK')
        before=a.refresh()
        work=limit.Window(TODAY,1,1024)
        self.assertEqual(work.check(TODAY,before),'CHECK_BUDGET')
        with patch('socket.socket',side_effect=AssertionError('outbound')), \
             patch('socket.getaddrinfo',side_effect=AssertionError('dns')):
            show=a.call('overview',view='work')
            projection=show['panels']['capacity']
            self.assertEqual(show['snapshot_id'],before['snapshot_id'])
            self.assertEqual([i['result'] for i in projection['scenarios']],
                             ['ALLOW','CHECK_BUDGET','DEFER_OPTIONAL','CALL_LIMIT','BYTE_LIMIT'])
            self.assertEqual((projection['outbound'],projection['waiting']),(0,0))
            self.fail_as(403,lambda:self.client(role='observer').call('overview',view='work'))
            self.fail_as(422,lambda:a.call('overview',view='work',bytes_left=1))
            self.assertEqual(a.refresh()['snapshot_id'],before['snapshot_id'])
            corrected=a.run('credit')
            self.assertEqual(work.check(TODAY,a.state),'CALL_LIMIT')
            reopened=studio.Studio(self.root,lambda:self.now)
            fresh=Client(reopened,reopened.initial)
            self.assertEqual(fresh.state['counts']['closed'],1)
            self.assertEqual(fresh.state['counts']['outputs'],2)
            self.assertEqual(fresh.call('read',id=job)['lines'][0]['difference'],120000)
            self.assertEqual(fresh.call('read',id=corrected)['lines'][0]['difference'],0)
            self.assertEqual(work.used_calls,1)
            self.assertFalse(any('upload' in path.name for path in self.root.rglob('*')))
