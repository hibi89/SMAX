"""A18–21. Public regression, separate synthetic cohort, real rollback tables."""
from copy import deepcopy
import json
import sqlite3
import unittest

import bora
import bora_fixtures
import inquiry
import inquiry_evaluation as evaluation
import local
import policy
from test_office import Fixture


class InquiryRules(unittest.TestCase):
    def test_boundary_time_order_attachment_and_identity(self):
        a=dict(workspace='N',customer='C',order='O',second=300,body='배송 조회',attachment=None)
        for t,ok in [(299,False),(300,True),(900,True),(901,False)]:
            b=dict(a,second=t,body='  배송   조회 ')
            self.assertEqual(inquiry.decide(a,b,600)=='LINK',ok)
        for change in [dict(workspace='S'),dict(customer='C2'),dict(customer=None),
                       dict(order=None),dict(order=''),dict(body='환 불'),dict(escalated=True),
                       dict(attachment='receipt'),dict(body='주소 변경'),dict(second=False)]:
            self.assertEqual(inquiry.decide(a,dict(a,**change),600),'MANUAL')
        for text in ('환불','취소 문의','불만','신규 주소','환불 원해요','환 불'):
            self.assertEqual(inquiry.decide(dict(a,body=text),dict(a,body=text),600),'MANUAL')

    def test_train_only_discovery_and_refusal(self):
        past=bora_fixtures.observation('N')
        before=deepcopy(past)
        self.assertEqual(inquiry.propose(past,0)['window'],600)
        self.assertIsNone(inquiry.propose(past,600))
        self.assertIsNone(inquiry.propose(past[:1],0))
        self.assertEqual(before,past)
        small=deepcopy(past)
        for g in small:
            g['followups']=g['followups'][:2]
        self.assertEqual(inquiry.propose(small,0)['window'],180)

    def test_disjoint_identifiers_and_no_gain(self):
        train=bora_fixtures.observation('N')
        test,truth=evaluation.cohort('N')
        before=deepcopy(test)
        same=evaluation.evaluate(train,test,truth,600,600)
        self.assertEqual(same['reason'],'NO_GAIN')
        tiny,answers=evaluation.cohort('N',count=2)
        self.assertEqual(evaluation.evaluate(train,tiny,answers,0,600)['state'],'HOLD')
        self.assertEqual(before,test)
        for k in ('id','order','customer'):
            contaminated=deepcopy(test)
            contaminated[0]['followups'][0][k]=train[2]['anchor'][k]
            with self.assertRaises(ValueError):
                evaluation.check_partition(train,contaminated)
        with self.assertRaises(ValueError):
            evaluation.score({},truth,0)


class Bora(Fixture):
    def propose(self):
        state=self.a.call('proposal.list')['policy']
        return self.a.call('proposal.create',state['revision'])

    def evaluate(self,scenario='normal'):
        row=self.propose()
        return self.a.call('proposal.evaluate',row['revision'],id=row['id'],scenario=scenario)

    def approve(self,row):
        return self.a.call('proposal.approve',row['revision'],id=row['id'],
                           evaluation_digest=row['evaluation_digest'])

    def test_public_19_preserved(self):
        out=self.a.call('inquiry.summary')
        self.assertEqual((out['preserved'],out['added'],out['linked'],out['sent']),(19,18,14,0))
        self.assertEqual(out['manual'],['Q15','Q16','Q17','Q18'])
        with self.assertRaises(sqlite3.IntegrityError):
            self.sql("UPDATE inquiry_original SET body='[]' WHERE cohort='Q00'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.sql("DELETE FROM inquiry_original WHERE cohort='Q00'")
        self.assertEqual(self.a.call('inquiry.summary'),out)

    def test_gated_approval_and_reject(self):
        row=self.propose()
        self.fail_as(409,lambda:self.approve(row))
        self.a.call('proposal.reject',1,id=row['id'])
        self.assertEqual(self.a.call('proposal.list')['policy']['version'],1)
        fresh=self.evaluate()
        self.fail_as(403,lambda:self.client('north','bora').call('proposal.approve',2,id=fresh['id']))
        self.fail_as(409,lambda:self.approve(dict(fresh,evaluation_digest='changed')))
        self.sql('UPDATE bora_head SET revision=revision+1')
        self.fail_as(409,lambda:self.approve(fresh),'BASE_POLICY_CHANGED')

    def test_discovery_score_restore(self):
        sample=self.evaluate()
        self.assertEqual(sample['state'],'EVALUATED')
        detail=self.a.call('proposal.detail',id=sample['id'])
        scores=detail['evaluation']['metrics']
        self.assertEqual([scores[k]['manual'] for k in ('simple','current','candidate')],[160,180,140])
        self.assertEqual(scores['candidate']['risk_misses'],0)
        self.assertEqual(scores['candidate']['risk_n'],50)
        self.assertEqual(scores['candidate']['false_links'],0)
        self.assertIsNone(scores['candidate']['resource_cost_krw'])
        self.assertEqual(self.approve(sample)['state'],'ACTIVE')
        self.assertEqual(self.a.call('proposal.list')['policy']['seconds'],600)
        self.fail_as(409,self.propose,'INSUFFICIENT_GAIN')
        self.a.call('proposal.rollback',3,id=1)
        self.assertEqual(self.a.call('proposal.list')['policy']['seconds'],0)
        self.assertEqual(self.sql('SELECT count(*) FROM bora_log'),[(4,)])

    def test_veto_one_dangerous_link(self):
        proposal=self.evaluate('risk_drill')
        self.assertEqual(proposal['state'],'REJECTED')
        stats=self.a.call('proposal.detail',id=1)['evaluation']['metrics']['candidate']
        self.assertEqual(stats['risk_misses'],1)
        self.fail_as(409,lambda:self.approve(proposal))
        self.assertEqual(self.a.call('proposal.list')['policy']['version'],1)

    def test_monitor_detects_regression_and_reopens_each_link_once(self):
        self.approve(self.evaluate())
        a=self.a
        before=a.call('inquiry.summary')
        a.call('proposal.monitor',3,id=1,scenario='healthy')
        req=a.form('proposal.monitor',4,id=1,scenario='risk_drill')
        first=a.send(req)
        self.assertEqual(first,a.send(req))
        self.assertEqual(first['reason'],'RISK_TRIGGERED_RESTORE')
        stats=a.call('proposal.list')
        self.assertEqual(stats['reopened'],25)
        self.assertEqual(stats['policy']['version'],1)
        self.assertEqual(a.call('inquiry.summary'),before)
        self.assertEqual(self.sql('SELECT count(*) FROM bora_result'),[(108,)])
        self.assertEqual(self.client('south').call('proposal.list')['items'],[])
        self.assertEqual(self.sql('SELECT count(*) FROM jobs'),[(0,)])

    def test_no_rollback_point(self):
        self.approve(self.evaluate())
        self.sql('UPDATE bora_version SET valid=0 WHERE version=1')
        result=self.a.call('proposal.monitor',3,id=1,scenario='risk_drill')
        self.assertEqual(result['state'],'HOLD')
        self.assertIsNone(self.a.call('proposal.list')['policy']['version'])
        self.fail_as(409,self.propose,'NO_VALID_POLICY')
        self.assertEqual(self.a.refresh()['counts']['incidents'],1)


if __name__=='__main__':
    unittest.main()
