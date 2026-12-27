"""SYS-06 through the same scoped requests as Edge. Only the tests import the answer file."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from threading import Barrier, Event
from unittest.mock import patch
import json
import subprocess
import sys
import unittest

import moa
import policy
import studio
import team_graph as graph
import teams
from test_office import Client,Fixture


class Team(Fixture):
    def plan(self,key='OVER'):
        return self.a.call('team.plan',0,scenario=key)

    def read(self,key=1,rev=None):
        return self.a.call('team.read',id=key,**({'revision':rev} if rev else {}))

    def change(self,key,rev,scenario):
        return self.a.call('team.replay',rev,id=key,scenario=scenario)

    def research(self,statement,values=()):
        with closing(teams.connect(self.folder,'north')) as db,db:
            return [tuple(r) for r in db.execute(statement,values)]

    def test_public_six_immutable_sources(self):
        fixture=graph.load()
        answer=json.loads(moa.INPUT.with_name('team-expected.json').read_text('utf-8'))
        for v in fixture['variants']:
            name=v['id']
            change=name in ('NEW_RECEIPT','STALE')
            key=self.plan('OVER' if change else name)['id']
            if change:
                self.change(key,1,name)
            detail=self.read(key)
            report=detail['result']
            self.assertEqual([report[k] for k in answer['columns']],answer['cases'][name],name)
            self.assertEqual(report['external_actions'],answer['external_actions'])
            self.assertFalse(report['selected_for_purchase'])
            source=detail['plan']['source']
            for field,value in {**fixture['base'],**v['patch']}.items():
                if field=='buyer_paused':
                    self.assertEqual('luki' in source['unavailable'],value)
                else:
                    self.assertEqual(source[field],value)
            if name=='OVER':
                self.assertEqual([report[x] for x in ('over_krw','alternative','alternative_krw','uncovered')],
                                 [20000,4,96000,1])
            if name in ('UNKNOWN','COVERED','PAUSED'):
                self.assertNotIn('draft',report['executed'])
            if name=='PAUSED':
                self.assertEqual(report['missing_role'],'luki')
                self.assertEqual(detail['plan']['rejected'][0]['reason'],'NO_SUBSTITUTE_AUTHORITY')
            if name=='STALE':
                self.fail_as(409,lambda:self.a.call('team.review',2,id=key,digest=detail['digest']))
        self.assertEqual(self.research('SELECT count(*) FROM goal_result'),[(8,)])
        for table in ('jobs','queue','cases','audit','command_receipt'):
            self.assertEqual(self.sql('SELECT count(*) FROM '+table),[(0,)])
        self.assertFalse((self.folder.parent/'practice-demo.sqlite3').exists())

    def test_partial_invalidation_prior_approval_and_second_change(self):
        v=self.plan()
        original=self.read()
        self.a.call('team.review',1,id=1,digest=v['digest'])
        self.assertTrue(self.read()['acknowledged'])
        r=self.change(1,1,'NEW_RECEIPT')
        now=self.read()
        self.assertEqual(now['result']['reused'],['price'])
        self.assertEqual(now['result']['executed'],['stock','draft','audit','brief'])
        self.assertFalse(now['acknowledged'])
        self.assertEqual(now['timeline'][0]['reason'],'NEW_SOURCE')
        self.assertTrue(now['timeline'][0]['invalidated'])
        self.assertEqual(self.read(1,1)['result'],original['result'])
        self.assertTrue(self.read(1,1)['read_only'])
        self.fail_as(409,lambda:self.a.call('team.review',1,id=1,digest=v['digest']),'STALE_REVISION')
        self.fail_as(409,lambda:self.a.call('team.review',2,id=1,digest=v['digest']),'DECISION_NOT_CURRENT')
        self.a.call('team.review',2,id=1,digest=r['digest'])
        self.change(1,2,'PRICE')
        self.assertEqual(self.read()['result']['reused'],['stock'])
        self.assertEqual(self.read()['result']['draft_krw'],100000)
        form=self.a.form('team.replay',3,id=1,scenario='ONE_MORE')
        self.assertEqual(self.a.send(form)['reason'],'REPLAN_LIMIT')
        self.assertEqual(self.a.send(form)['state'],'ESCALATED')
        self.fail_as(409,lambda:self.change(1,3,'ONE_MORE'),'ALREADY_HANDED_OFF')
        self.assertEqual(self.read()['handoff']['remaining'],['unapplied_change'])
        self.assertTrue(self.read()['handoff']['last_good'])
        self.assertEqual(self.research('SELECT count(*) FROM handoff'),[(1,)])
        self.assertEqual(self.research('SELECT count(*) FROM goal_result'),[(3,)])

    def test_staff_departure_restricts_authority(self):
        self.plan()
        self.change(1,1,'AUDITOR_LEFT')
        doc=self.read()
        self.assertEqual(doc['result']['missing_role'],'moa')
        self.assertFalse(doc['result']['verified'])
        self.assertIsNone(doc['result']['draft_krw'])
        self.assertNotIn('audit',[r['node'] for r in doc['steps']])
        self.assertEqual(doc['plan']['assignments']['audit'],None)
        self.fail_as(409,lambda:self.a.call('team.review',2,id=1,digest=doc['digest']))
        self.fail_as(422,lambda:self.a.call('team.plan',0,scenario='OVER',tool='buy'))
        self.fail_as(422,lambda:self.a.call('team.replay',2,id=1,scenario='activate_employee'))

    def test_dag_and_capabilities_before_execution(self):
        tasks=list(graph.TASKS)
        for replacement,reason in [(dict(after=('brief',)),'CYCLE'),(dict(after=('foo',)),'INVALID_EDGE'),
                          (dict(tool='place_order'),'UNAUTHORIZED_STEP'),
                          (dict(role='admin'),'UNAUTHORIZED_STEP'),(dict(substitute=True),'UNAUTHORIZED_STEP'),
                          (dict(timeout_ms=110000),'PLAN_CHANGED'),(dict(fields=('secret',)),'PLAN_CHANGED')]:
            bad=replace(tasks[0],**replacement)
            with self.assertRaises(policy.Problem) as failure:
                graph.graph([bad]+tasks[1:])
            self.assertEqual(failure.exception.code,reason)
        with self.assertRaises(policy.Problem):
            graph.graph(tasks[:-1])
        with self.assertRaises(policy.Problem):
            graph.graph(allowed=['read_scoped_summary','draft','report','pay'])
        for values in [dict(demand='1'),dict(demand=1.1),dict(unit_price_krw=False),dict(reserved=999),
                       dict(unavailable=['proxy']),dict(activate='moa')]:
            self.fail_as(422,lambda:graph.normalize(dict(graph.load()['base'],**values),100000))
        self.assertFalse((self.folder.parent/'team-research.sqlite3').exists())

    def test_authority_isolation_and_idempotency(self):
        a=self.a
        form=a.form('team.plan',0,scenario='OVER')
        first=a.send(form)
        self.assertEqual(a.send(form),first)
        self.fail_as(409,lambda:a.send(dict(form,scenario='UNKNOWN')))
        self.assertEqual(self.research('SELECT count(*) FROM checkpoint'),[(5,)])
        self.assertEqual(self.research('SELECT count(*) FROM goal_result'),[(1,)])
        self.fail_as(403,lambda:self.client('south').call('team.read',id=1))
        self.fail_as(403,lambda:self.client('north','moa').call('team.list'))
        self.fail_as(403,lambda:self.client().call('team.plan',0,scenario='OVER'))
        self.fail_as(403,lambda:self.client().call('team.review',1,id=1,digest=first['digest']))
        self.assertTrue(self.client().call('team.read',id=1)['read_only'])
        self.fail_as(403,lambda:teams.connect(self.folder,'south'))
        self.fail_as(403,lambda:a.call('team.plan',0,scenario='OVER',workspace='south'))
        self.fail_as(422,lambda:a.call('team.plan',0,scenario='NEW_RECEIPT'))

    def test_real_exit_before_audit_and_restart(self):
        # os._exit skips exception handling, transaction cleanup and finalizers.
        code="""import os,sys
from pathlib import Path
from datetime import datetime
from test_office import Client
import studio, team_graph
portal=studio.Studio(Path(sys.argv[1]),lambda:datetime.fromisoformat(sys.argv[2]))
a=Client(portal,portal.initial)
original=team_graph.step
def interrupt(t,*args):
    if t.name=='audit':
        os._exit(79)
    return original(t,*args)
team_graph.step=interrupt
a.call('team.plan',0,scenario='OVER',request_id='crash01')
"""
        proc=subprocess.run([sys.executable,'-B','-c',code,str(self.root),self.now.isoformat()],
                            cwd=Path(__file__).resolve().parent,timeout=30)
        self.assertEqual(proc.returncode,79)
        self.assertEqual(self.read()['status'],'RUNNING')
        self.assertEqual(self.research('SELECT count(*) FROM checkpoint'),[(3,)])
        self.assertEqual(self.research('SELECT count(*) FROM goal_result'),[(0,)])
        prior=self.read()['steps']
        portal=studio.Studio(self.root,lambda:self.now)
        a=Client(portal,portal.initial)
        used=[]
        invoke=graph.step
        def log(task,*args):
            used.append(task.name)
            return invoke(task,*args)
        with patch.object(graph,'step',log):
            one=a.call('team.resume',1,id=1)
            two=a.call('team.plan',0,scenario='OVER',request_id='crash01')
        self.assertEqual(one,two)
        self.assertEqual(one['state'],'BUDGET_REVIEW')
        self.assertEqual(used,['audit','brief'])
        self.assertEqual(self.read()['steps'][:3],prior)
        self.assertEqual(self.research('SELECT count(*) FROM goal_result'),[(1,)])
        self.assertEqual(self.research('PRAGMA integrity_check'),[('ok',)])

    def test_corrupt_and_clock_or_policy_at_fence(self):
        self.plan()
        self.research("UPDATE checkpoint SET document='{}' WHERE node='price'")
        self.fail_as(409,self.read,'CHECKPOINT_DAMAGED')
        blocked=self.a.call('team.resume',1,id=1)
        self.assertEqual(blocked['reason'],'CHECKPOINT_DAMAGED')
        self.assertIsNone(self.read().get('result'))
        self.plan()
        self.now+=timedelta(hours=1)
        expired=self.a.call('team.resume',1,id=2)
        self.assertEqual(expired['reason'],'DEADLINE')
        self.plan()
        self.now-=timedelta(seconds=3)
        self.assertEqual(self.a.call('team.resume',1,id=3)['reason'],'CLOCK_REGRESSION')
        self.plan()
        with patch.object(teams,'VERSION','new-implementation'):
            self.assertTrue(self.read(4)['read_only'])
            self.assertEqual(self.a.call('team.resume',1,id=4)['reason'],'POLICY_CHANGED')
        self.assertEqual(self.research('SELECT count(*) FROM handoff'),[(4,)])

    def test_real_crosscheck_and_post_tool_deadline(self):
        run=graph.calculate
        def faulty(name,values,parents):
            result=run(name,values,parents)
            if name=='draft':
                result['draft_krw']-=1
            return result
        with patch.object(graph,'calculate',faulty):
            first=self.plan()
        self.assertEqual(first['reason'],'CROSSCHECK_FAILED')
        def late(name,values,parents):
            result=run(name,values,parents)
            if name=='audit':
                self.now+=timedelta(hours=1)
            return result
        with patch.object(graph,'calculate',late):
            second=self.plan()
        self.assertEqual(second['reason'],'DEADLINE')
        self.assertEqual(self.read(2)['handoff']['remaining'],['audit','brief'])
        with patch.object(graph,'perf_counter_ns',side_effect=[1,100_000_002]):
            third=self.plan()
        self.assertEqual(third['reason'],'NODE_DEADLINE')
        self.assertEqual(self.research('SELECT count(*) FROM goal_result'),[(0,)])
        self.assertEqual(self.research('SELECT count(*) FROM handoff'),[(3,)])

    def test_correction_wins_while_old_tool_blocked(self):
        entered,release=Event(),Event()
        slow=graph.step
        def block(task,p,done,reuse):
            result=slow(task,p,done,reuse)
            if p['source']['revision']==1 and task.name=='audit':
                entered.set()
                if not release.wait(15):
                    raise AssertionError('writer did not progress')
            return result
        request=self.a.form('team.plan',0,scenario='OVER')
        with patch.object(graph,'step',block),ThreadPoolExecutor(1) as pool:
            future=pool.submit(self.a.send,request)
            try:
                self.assertTrue(entered.wait(10))
                self.assertEqual(self.change(1,1,'NEW_RECEIPT')['state'],'DRAFT_REVIEW')
            finally:
                release.set()
            self.fail_as(409,future.result,'STALE_REVISION')
        self.assertEqual(self.research('SELECT revision FROM goal_result'),[(2,)])
        self.assertEqual(self.read()['result']['draft_krw'],96000)
        self.assertIsNone(self.read(1,1)['result'])

    def test_concurrent_same_request_single_checkpoint_chain(self):
        start=Barrier(2)
        request=self.a.form('team.plan',0,scenario='OVER')
        def invoke():
            start.wait(10)
            return self.a.send(request)
        with patch.object(graph,'calculate',wraps=graph.calculate) as called,ThreadPoolExecutor(2) as pool:
            one,two=[pool.submit(invoke) for _ in range(2)]
            self.assertEqual(one.result(),two.result())
        self.assertEqual(called.call_count,5)
        for table,n in [('goal',1),('team_request',1),('team_plan',1),
                        ('command_receipt',1),('goal_result',1),('checkpoint',5)]:
            self.assertEqual(self.research('SELECT count(*) FROM '+table),[(n,)])

    def test_batch_barrier_and_shared_order_cap(self):
        with closing(teams.connect(self.folder,'north')) as db,db:
            key=teams.open_pool(db,100000,['one','two'],self.now)
        gate=Barrier(2)
        def submit(label,amount):
            with closing(teams.connect(self.folder,'north')) as db,db:
                gate.wait(10)
                db.execute('BEGIN IMMEDIATE')
                return teams.join_pool(db,key,label,amount,policy.digest([label,amount]))
        with ThreadPoolExecutor(2) as pool:
            first=pool.submit(submit,'one',65000)
            second=pool.submit(submit,'two',50000)
            answers=[first.result(),second.result()]
        self.assertEqual({r['state'] for r in answers},{'COLLECTING','BUDGET_CONFLICT'})
        self.assertTrue(all(r['reviewable']==[] and r['confirmed']==0 for r in answers))
        self.assertEqual(self.research('SELECT total FROM envelope'),[(115000,)])
        with closing(teams.connect(self.folder,'north')) as db,db:
            db.execute('BEGIN IMMEDIATE')
            self.fail_as(409,lambda:teams.join_pool(db,key,'one',0,'changed'))
            self.fail_as(403,lambda:teams.join_pool(db,key,'foreign',1,'other'))
            same=teams.join_pool(db,key,'one',65000,policy.digest(['one',65000]))
            self.assertEqual(same['total'],115000)
        over=self.a.call('team.pool',0,scenario='CONFLICT')
        self.assertEqual((over['total'],over['confirmed']),(168000,0))
        fit=self.a.call('team.pool',0,scenario='FIT')
        self.assertEqual((fit['total'],fit['confirmed'],len(fit['reviewable'])),(96000,0,2))
        self.assertEqual(self.sql('SELECT count(*) FROM jobs'),[(0,)])


if __name__=='__main__':
    unittest.main()
