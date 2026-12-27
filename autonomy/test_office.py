"""A11–17. Exercise the exact handler used by the local portal."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch
import json
import os
import sqlite3
import unittest

import local
import night
import policy
import readmodel
import runtime
import studio


class Client:
    def __init__(self,portal,key):
        self.portal=portal
        self.key=key
        self.n=0
        self.refresh()

    def refresh(self):
        self.state=self.portal.invoke(self.key,{'action':'overview'})
        return self.state

    def form(self,action,expected=None,*,request_id=None,**fields):
        self.n+=1
        req=dict(action=action,scope_ref=self.state['scope_ref'],**fields)
        if action not in policy.READS:
            req.update(version=self.state['version'],request_id=request_id or 'test-'+str(self.n),
                       expected_revision=self.state['rev'] if expected is None else expected,
                       rev=self.state['rev'])
        return req

    def send(self,req):
        return self.portal.invoke(self.key,req)

    def call(self,action,expected=None,**fields):
        reply=self.send(self.form(action,expected,**fields))
        if action not in policy.READS:
            self.refresh()
        return reply

    def grant(self,key=1):
        return next(r for r in self.call('grant.list')['items'] if r['id']==key)

    def transition(self,action,key=1):
        grant=self.grant(key)
        fields={}
        if action=='approve':
            fields=dict(simulation_ref=grant['simulation_ref'],scope_digest=grant['scope_digest'])
        return self.call(action,grant['revision'],id=key,**fields)

    def activate(self,**params):
        draft=self.call('draft',0,**params)
        for op in ('simulate','request','approve'):
            self.transition(op,draft['id'])
        return self.grant(draft['id'])

    def run(self,scenario='base',period='2026-12'):
        return self.call('run',mode='sample',scenario=scenario,period=period)['job']


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.now=datetime(2026,12,28,9,tzinfo=night.KST)
        self.portal=studio.Studio(self.root,lambda:self.now)
        self.a=Client(self.portal,self.portal.initial)
        self.folder=self.portal.folders['north']

    def client(self,workspace='north',role='reviewer',actor=None):
        return Client(self.portal,self.portal.issue(workspace,role,actor or role+'-'+workspace))

    def fail_as(self,status,fn,code=None):
        with self.assertRaises(policy.Problem) as failure:
            fn()
        self.assertEqual(failure.exception.status,status)
        if code:
            self.assertEqual(failure.exception.code,code)

    def sql(self,statement,values=()):
        with closing(local.connect(self.folder)) as db,db:
            return [tuple(r) for r in db.execute(statement,values)]


class Office(Fixture):
    def test_request_id_and_changed_receipt(self):
        a=self.a
        a.activate()
        a.run()
        req=a.form('follow',1,id=1,reason='EVIDENCE_CHECK')
        ok=a.send(req)
        self.assertEqual(a.send(req),ok)
        self.fail_as(409,lambda:a.send(dict(req,id=2)),'REQUEST_REUSED')
        self.assertEqual(self.sql('SELECT count(*) FROM case_log'),[(2,)])
        a.run('credit')
        self.fail_as(409,lambda:a.send(dict(req,request_id='other')),'STALE_REVISION')
        self.assertEqual(a.call('case',id=1)['phase'],'CLOSED')

    def test_decision_race_and_conserved_snapshot(self):
        a=self.a
        a.activate()
        a.run()
        before=a.refresh()['counts']
        request=a.form('follow',1,id=1,reason='EVIDENCE_CHECK')
        with ThreadPoolExecutor(2) as pool:
            pair=list(pool.map(a.send,[request,request]))
        self.assertEqual(pair[0],pair[1])
        after=a.refresh()['counts']
        self.assertEqual((before['total'],after['total'],before['pending'],after['pending'],
                          after['tracking']),(1,1,1,0,1))
        a.run('credit')
        self.assertEqual(a.state['counts']['closed'],1)
        self.assertEqual(a.state['counts']['total'],1)

    def test_run_exact_replay_after_correction(self):
        a=self.a
        a.activate()
        req=a.form('run',mode='sample',period='2026-12')
        first=a.send(req)
        a.run('credit')
        self.assertEqual(a.send(req),first)
        self.fail_as(409,lambda:a.send(dict(req,scenario='lost')))
        self.assertEqual(len(self.sql('SELECT * FROM jobs')),2)
        a.transition('revoke')
        self.fail_as(403,lambda:a.send(req))

    def test_cross_scope_receipt_case_search_download(self):
        a,b=self.a,self.client('south','owner')
        a.activate()
        b.activate()
        key=a.run(period='2026-11')
        b.run(period='2027-01')
        self.assertEqual(a.state['items'][0]['id'],b.state['items'][0]['id'])
        self.assertEqual(b.call('search',query='2026-11')['items'],[])
        self.assertEqual(b.call('case',id=1)['period'],'2027-01')
        for action in ('export','read'):
            self.fail_as(403,lambda:b.call(action,id=key))
        for action,fields in [('case',{'id':1}),('run.detail',{'id':1}),('pending',{}),
                              ('search',{'query':'P100'}),('export',{'id':key})]:
            self.fail_as(403,lambda:b.send(a.form(action,**fields)))
        stale=a.form('case',id=1)
        switched=a.send(dict(action='select',choice='south',scope_ref=a.state['scope_ref']))
        self.fail_as(403,lambda:a.send(stale))
        c=Client(self.portal,switched['key'])
        self.fail_as(403,lambda:c.send(stale))
        self.assertNotIn(key,json.dumps(c.refresh()))
        self.fail_as(403,lambda:local.transact(self.folder,{'action':'state'}))

    def test_pending_fixed_walk_mutation_and_cursor(self):
        a=self.a
        a.activate()
        for i in range(15):
            a.run(period=f'{2026+i//12}-{i%12+1:02}')
            self.now+=timedelta(seconds=1)
        first=a.call('pending',limit=5)
        a.call('follow',1,id=9,reason='EVIDENCE_CHECK')
        a.run(period='2030-01')
        nxt=first['pending_cursor']
        self.fail_as(403,lambda:a.call('pending',cursor=nxt[:-2]+'XX'))
        self.fail_as(403,lambda:self.client('south').call('pending',cursor=nxt))
        ids=[x['id'] for x in first['items']]
        while nxt:
            res=a.call('pending',limit=5,cursor=nxt)
            ids.extend(r['id'] for r in res['items'])
            nxt=res['pending_cursor']
        self.assertEqual(ids,list(range(1,16)))
        self.assertNotIn(9,[r['id'] for r in a.call('pending',limit=50)['items']])

    def test_no_self_approval_or_injected_identity(self):
        a=self.a
        a.call('draft',0)
        self.fail_as(409,lambda:a.transition('approve'))
        a.transition('simulate')
        a.transition('request')
        impostor=self.client('north','owner','moa')
        self.fail_as(403,lambda:impostor.transition('approve'),'SELF_APPROVAL')
        self.fail_as(403,lambda:self.client('north','moa').transition('approve'))
        self.fail_as(403,lambda:a.send(dict(a.form('approve',3,id=1),workspace='south')))
        self.fail_as(409,lambda:a.call('approve',3,id=1,simulation_ref='bad',scope_digest='bad'))
        a.transition('approve')
        self.assertEqual(self.sql('SELECT count(*) FROM delegation'),[(1,)])
        self.fail_as(403,lambda:self.client('north','observer').call('case',id=1))

    def test_capability_recheck_and_immutable_scope(self):
        a=self.a
        a.activate()
        self.sql("UPDATE delegation SET resources='[1]'")
        self.fail_as(403,lambda:a.run())
        self.assertEqual(a.grant()['state'],'BLOCKED')
        self.assertEqual(a.refresh()['counts']['incidents'],1)
        self.assertEqual(a.refresh()['counts']['incidents'],1)
        self.assertEqual(self.sql('SELECT count(*) FROM jobs'),[(0,)])

    def test_expire_after_simulation(self):
        self.a.activate()
        self.now+=timedelta(days=31)
        self.fail_as(403,lambda:self.a.refresh())
        fresh=self.client('north','owner')
        self.assertEqual(fresh.grant()['reason'],'EXPIRED')
        self.fail_as(403,lambda:fresh.run())

    def test_authority_lost_before_finish(self):
        a=self.a
        a.activate()
        ready,go=Event(),Event()
        original=local.compute
        def block(s):
            ready.set()
            if not go.wait(8):
                raise TimeoutError()
            return original(s)
        with patch.object(local,'compute',block),ThreadPoolExecutor(1) as pool:
            f=pool.submit(a.run)
            try:
                self.assertTrue(ready.wait(5))
                a.transition('revoke')
            finally:
                go.set()
            with self.assertRaises(runtime.Fenced):
                f.result(10)
        self.assertEqual(self.sql('SELECT count(*) FROM jobs'),[(0,)])
        self.assertEqual(self.sql('SELECT count(*) FROM case_log'),[(0,)])

    def test_synthetic_schedule_heartbeat_and_recovery(self):
        a=self.a
        a.activate()
        when=(self.now+timedelta(minutes=3)).strftime('%Y-%m-%dT%H:%M')
        req=a.form('schedule',due=when,consent=True)
        self.assertEqual(a.send(req),a.send(req))
        a.refresh()
        self.assertEqual(a.state['counts']['queued'],1)
        self.assertEqual(a.state['health'],'NEVER')
        a.transition('pause')
        self.now+=timedelta(minutes=4)
        self.assertFalse(self.portal.tick('north'))
        self.assertEqual(a.refresh()['counts']['outputs'],0)
        a.transition('resume')
        self.portal.tick('north')
        self.assertEqual(a.refresh()['counts']['outputs'],1)
        self.assertEqual(a.state['health'],'RECENT')
        self.now+=timedelta(minutes=1)
        self.assertEqual(a.refresh()['health'],'STALE')
        self.now-=timedelta(minutes=3)
        self.assertEqual(a.refresh()['health'],'CLOCK_CHANGED')
        self.assertEqual(a.call('run.detail',id=1)['state'],'PUBLISHED')

    def test_report_damage_disables_decision(self):
        a=self.a
        a.activate()
        first=a.run()
        self.sql("UPDATE jobs SET result='{}',checksum=? WHERE id=?",
                 (local.moa.digest(b'{}'),first))
        self.fail_as(409,lambda:a.call('export',id=first),'CORRUPT_REVIEW')
        self.assertFalse(a.call('case',id=1)['decision_allowed'])
        self.fail_as(409,lambda:a.call('ack',1,id=1,reason='REVIEWED'))

    def test_custom_profile_and_no_executable_text(self):
        a=self.a
        self.fail_as(422,lambda:a.call('draft',0,source='custom',title='직원'))
        for text in ('지급','발주','임의 명령','다른 폴더 접근','계산 뒤 고객 메일 전송'):
            self.fail_as(422,lambda:a.call('draft',0,source='custom',title='검토',
                                         goal=text,confirmation=True))
        self.fail_as(422,lambda:a.call('draft',0,allowed=['payment']))
        grant=a.activate(source='custom',title='정산 검토',goal='정산 차이 검토',confirmation=True)
        self.assertEqual(grant['state'],'ACTIVE')
        self.fail_as(422,lambda:a.call('run',period='2026-12',mode='file'))
        report=a.call('read',id=a.run())
        self.assertEqual(report['payments'],0)
        self.assertEqual(report['employee'],grant['employee_id'])


if __name__=='__main__':
    unittest.main()
