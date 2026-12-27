"""A25–30. No network. Only the bundled preview and generated test manifests."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from unittest.mock import patch
import json
import unittest

import local
import market
import policy
import runtime
from test_office import Client,Fixture


class Market(Fixture):
    def change(self,action='refresh',**kw):
        rev=self.a.call('market.list')['revision']
        return self.a.call('market.'+action,rev,**kw)

    def stage(self):
        self.change(scenario='valid')
        reply=self.change('adopt',ref='lab.settlement@1')
        for op in ('simulate','request'):
            self.a.transition(op,reply['id'])
        return reply['id']

    def test_preview_only_009(self):
        a=self.a
        item=a.call('market.evidence',ref=market.CANDIDATE)
        self.assertIsNone(item['version'])
        self.assertEqual(item['release'],'hold')
        self.assertEqual(item['channels'],[])
        entry=self.change('adopt',ref=market.CANDIDATE)
        self.assertEqual(entry,self.change('adopt',ref=market.CANDIDATE))
        result=a.transition('simulate')
        self.assertTrue(result['simulation_only'])
        self.assertEqual(len(result['cases']),6)
        self.assertEqual(result['cases'][0]['difference'],120000)
        self.assertEqual(a.grant()['state'],'DRAFT')
        self.fail_as(409,lambda:a.transition('request'))
        self.fail_as(409,lambda:a.transition('approve'))
        self.fail_as(403,lambda:a.run())
        self.assertEqual(self.sql('SELECT count(*) FROM queue'),[(0,)])
        self.assertEqual(self.sql('SELECT count(*) FROM jobs'),[(0,)])

    def test_invalid_refresh_preserves_last_valid(self):
        first=self.change(scenario='valid')
        self.assertEqual(first['health'],'READY')
        for scenario,reason in [('malformed','SCHEMA'),('duplicate','DUPLICATE'),('cycle','CYCLE'),
                                ('expanded','PERMISSIONS'),('paid','COST_OR_LIMIT'),('offline','OFFLINE')]:
            update=self.change(scenario=scenario)
            self.assertEqual(update['reason'],reason)
            self.assertEqual(update['snapshot_id'],first['snapshot_id'])
            self.assertEqual(update['checked_at'],first['checked_at'])
            self.fail_as(409,lambda:self.change('adopt',ref='lab.settlement@1'))
        self.assertEqual(self.sql('SELECT count(*) FROM market_rejected'),[(5,)])
        self.assertEqual(self.sql('SELECT count(*) FROM market_snapshot'),[(1,)])
        self.assertEqual(self.change(scenario='valid')['health'],'READY')

    def test_scope_unique_booking_and_workspace(self):
        key=self.stage()
        self.a.transition('approve',key)
        self.assertEqual(self.change('adopt',ref='lab.settlement@1')['id'],key)
        self.assertEqual(self.sql("SELECT count(*) FROM delegation WHERE state='ACTIVE'"),[(1,)])
        when=(self.now+timedelta(minutes=20)).strftime('%Y-%m-%dT%H:%M')
        request=self.a.form('schedule',consent=True,due=when)
        self.assertEqual(self.a.send(request),self.a.send(request))
        self.assertEqual(self.sql('SELECT count(*) FROM queue'),[(1,)])
        b=self.client('south','owner')
        self.assertEqual(b.call('grant.list')['items'],[])
        self.assertEqual(len(b.call('market.list')['items']),1)
        self.fail_as(403,lambda:b.run())
        self.now+=timedelta(minutes=21)
        self.portal.tick('north')
        self.assertEqual(self.a.refresh()['counts']['outputs'],1)
        self.assertEqual(self.a.call('market.list')['remote_installations'],0)

    def test_withdraw_blocks_running_job_and_dependency(self):
        key=self.stage()
        self.a.transition('approve',key)
        ready,release=Event(),Event()
        compute=local.compute
        def freeze(text):
            ready.set()
            if not release.wait(12):
                raise TimeoutError()
            return compute(text)
        with ThreadPoolExecutor(1) as pool,patch.object(local,'compute',freeze):
            job=pool.submit(self.a.run)
            try:
                self.assertTrue(ready.wait(6))
                self.change('withdraw',ref='lab.normalize@1')
            finally:
                release.set()
            with self.assertRaises(runtime.Fenced):
                job.result(8)
        self.assertEqual(self.a.grant()['state'],'BLOCKED')
        self.assertEqual(self.a.refresh()['counts']['outputs'],0)
        self.assertEqual(self.a.refresh()['counts']['incidents'],1)
        self.fail_as(403,lambda:self.a.run())
        self.assertEqual(self.sql('SELECT count(*) FROM case_log'),[(0,)])

    def test_update_and_local_change_invalidate_approval(self):
        key=self.stage()
        self.change(scenario='update')
        self.fail_as(409,lambda:self.a.transition('approve',key))
        second=self.change('adopt',ref='lab.settlement@2')['id']
        self.a.transition('simulate',second)
        self.a.transition('request',second)
        row=self.a.call('proposal.create',1)
        tested=self.a.call('proposal.evaluate',1,id=row['id'])
        self.a.call('proposal.approve',2,id=row['id'],evaluation_digest=tested['evaluation_digest'])
        self.fail_as(409,lambda:self.a.transition('approve',second))
        self.assertEqual(self.sql("SELECT count(*) FROM delegation WHERE state='ACTIVE'"),[(0,)])

    def test_offline_pin_expires_and_no_invalid_fallback(self):
        key=self.stage()
        self.a.transition('approve',key)
        self.change(scenario='update')
        self.assertEqual(self.a.grant()['id'],key)
        self.change(scenario='offline')
        self.a.run()
        self.now+=timedelta(hours=48)
        user=self.client('north','owner','later')
        self.assertEqual(user.grant()['state'],'BLOCKED')
        self.fail_as(403,lambda:user.run())
        for _ in range(2):
            self.assertEqual(user.refresh()['counts']['incidents'],1)
        self.assertEqual(self.sql('SELECT count(*) FROM jobs'),[(1,)])

    def test_unknown_cost_or_duration_and_dependency(self):
        for key,value in [('price_krw',None),('usage_right',None),('limits',{'cost_krw':0}),
                          ('revocation_due',None),('evidence_refs',[]),('valid_until',''),
                          ('dependencies',['unknown'])]:
            data=market.fixture(self.now)
            data['items'][1][key]=value
            with self.assertRaises(ValueError):
                market.validate(data,self.now)


if __name__=='__main__':
    unittest.main()
