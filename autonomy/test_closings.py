from datetime import timedelta
import sqlite3
import unittest

from test_office import Client,Fixture
import closings
import studio

MINUTES=dict(manual=40,prepare=10,review=15,repair=20)


class Closing(Fixture):
    def close(self,minutes=None,**fields):
        state=self.a.refresh()
        report=self.a.call('briefing')
        self.assertEqual(report['snapshot_id'],state['snapshot_id'])
        self.assertEqual(report['counts'],state['counts'])
        body=dict(day=report['day'],minutes=minutes,snapshot_id=state['snapshot_id'])
        body.update(fields)
        return self.a.call('close',report['revision'],**body)

    def test_late_credit_reopen_and_amend(self):
        a=self.a
        a.activate()
        a.run()
        a.call('follow',1,id=1,reason='EVIDENCE_CHECK')
        d=self.close()
        before=a.call('close.read',id=d['id'])
        self.assertEqual(before['carry_ids'],[1])
        self.assertEqual(before['counts']['tracking'],1)
        self.now+=timedelta(days=1)
        self.a=self.client('north','owner','second-day')
        a=self.a
        self.assertEqual(a.call('briefing')['carried'],[1])
        a.run('credit')
        brief=a.call('briefing')
        self.assertEqual(brief['changes'][0]['phase'],'CLOSED')
        self.assertFalse(brief['carried'])
        amended=a.call('close',1,day=d['day'],snapshot_id=brief['snapshot_id'])
        self.assertEqual(amended['revision'],2)
        self.assertEqual(a.call('close.read',id=amended['id'])['prior_close'],d['id'])
        self.assertEqual(a.call('close.read',id=d['id']),before)
        a.run()
        self.assertEqual(a.call('briefing')['changes'][0]['reason'],'REOPENED')
        self.assertEqual(a.call('case',id=1)['revision'],4)
        with self.assertRaises(sqlite3.IntegrityError):
            self.sql("UPDATE day_close SET revision=44")

    def test_missing_zero_idempotent_carry_and_restart(self):
        a=self.a
        a.activate()
        a.run()
        a.call('source.sample',0,scenario='missing')
        first=self.close()
        self.assertEqual(first,self.close())
        partial=a.call('close.read',id=first['id'])
        self.assertTrue(partial['partial'])
        self.assertIsNone(partial['branch']['total_krw'])
        self.assertEqual(partial['gaps'],['branch'])
        self.now+=timedelta(days=1)
        self.portal=studio.Studio(self.root,lambda:self.now)
        self.a=Client(self.portal,self.portal.initial)
        self.assertEqual(self.a.call('briefing')['prior_gaps'],['branch'])
        self.assertEqual(self.a.call('briefing')['carried'],[1])
        self.a.call('source.sample',0,scenario='empty')
        second=self.close()
        result=self.a.call('close.read',id=second['id'])
        self.assertEqual(result['branch']['total_krw'],0)
        self.assertFalse(result['partial'])
        self.assertEqual(self.sql('SELECT count(*) FROM carry_gap'),[(1,)])
        self.assertEqual(self.sql('SELECT count(*) FROM carry'),[(2,)])
        self.assertEqual(self.a.call('weekly')['unique_cases'],1)

    def test_negative_savings_and_denominators(self):
        self.a.activate()
        self.a.run()
        self.assertIsNone(self.a.call('weekly')['net_minutes'])
        receipt=self.close(minutes=MINUTES)
        record=self.a.call('close.read',id=receipt['id'])
        self.assertEqual(record['minutes']['net'],-5)
        self.assertEqual(record['cases'][0]['amount'],120000)
        self.assertIsNone(record['confirmed_profit_krw'])
        self.assertIsNone(record['resource_cost_krw'])
        amended=self.close(dict(MINUTES,manual=45))
        self.assertEqual(amended['revision'],2)
        week=self.a.call('weekly')
        self.assertEqual((week['net_minutes'],week['closed_days'],week['timed_days'],week['days']),(0,1,1,7))
        self.assertEqual(len(week['missing_days']),6)
        self.assertEqual(week['fee_krw'],0)
        self.assertIsNone(week['resource_cost_krw'])

    def test_replay_and_stale_snapshot(self):
        a=self.a
        a.activate()
        state=a.refresh()
        a.run()
        day=closings.day_at(self.now)
        self.fail_as(409,lambda:a.call('close',0,day=day,snapshot_id=state['snapshot_id']))
        cmd=a.form('close',0,day=day,snapshot_id=a.state['snapshot_id'])
        self.assertEqual(a.send(cmd),a.send(cmd))
        self.fail_as(409,lambda:a.send(dict(cmd,minutes=MINUTES)))
        self.assertEqual(len(a.call('close.list')['items']),1)
        self.fail_as(403,lambda:self.client('south').call('close.read',id=1))

    def test_prior_day_damaged_review_stops_new_close(self):
        self.a.activate()
        self.a.run()
        d=self.close()
        self.now+=timedelta(days=1)
        self.a=self.client('north','owner','next')
        self.sql("UPDATE jobs SET period='1999-01'")
        self.fail_as(409,self.close,'CORRUPT_REVIEW')
        self.assertEqual(len(self.a.call('close.list')['items']),1)
        self.assertEqual(self.a.call('close.read',id=d['id'])['carry_ids'],[1])

    def test_kst_midnight(self):
        self.now=self.now.replace(hour=23,minute=59)
        self.a=self.client('north','owner','late')
        self.a.activate()
        self.a.run()
        d=self.close()
        snapshot=self.a.call('briefing')['snapshot_id']
        self.now+=timedelta(minutes=1)
        result=self.a.call('briefing')
        self.assertNotEqual(result['snapshot_id'],snapshot)
        self.fail_as(409,lambda:self.a.call('close',1,day=d['day'],snapshot_id=snapshot),'SNAPSHOT_CHANGED')
        self.assertEqual(result['previous_day'],d['day'])
        self.assertEqual(result['carried'],[1])
        self.assertNotEqual(result['day'],d['day'])


if __name__=='__main__':
    unittest.main()
