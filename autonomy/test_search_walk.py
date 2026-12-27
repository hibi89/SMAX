"""A11–15 and A37. Search page two must describe the first read, not a new list."""
import unittest

from test_office import Fixture


class Lookup(Fixture):
    def many(self,count=32):
        self.a.activate()
        for n in range(count):
            self.a.run(period=f'{2024+n//12}-{1+n%12:02}')

    def test_late_correction_keeps_previous_page_stable(self):
        self.many()
        a=self.a
        first=a.call('search',query='감액 증빙 필요')
        self.assertEqual([v['id'] for v in first['items']],list(range(32,2,-1)))
        self.assertTrue(first['cursor'])
        a.call('follow',1,id=1,reason='EVIDENCE_CHECK')
        a.run('credit',period='2024-01')
        a.run(period='2028-12')
        second=a.call('search',cursor=first['cursor'],query='감액 증빙 필요')
        self.assertEqual(second['high'],first['high'])
        self.assertEqual([v['id'] for v in second['items']],[2,1])
        last=second['items'][-1]
        self.assertEqual((last['phase'],last['reason'],last['revision'],last['amount'],last['period']),
                         ('OPEN','WAIT_CREDIT',1,120000,'2024-01'))
        self.assertIsNone(second['cursor'])
        self.assertEqual(a.call('search',cursor=first['cursor'],query='감액 증빙 필요'),second)
        case=a.call('case',id=last['id'])
        self.assertEqual((case['phase'],case['amount']),('CLOSED',0))
        self.assertEqual(a.call('search',query='감액 확인')['items'][0]['period'],last['period'])
        self.fail_as(409,lambda:a.call('follow',last['revision'],id=last['id'],reason='EVIDENCE_CHECK'))

    def test_cursor_bound_to_scope_identity_query_and_list(self):
        self.many(31)
        a=self.a
        req=a.call('search',query='p100')
        cursor=req['cursor']
        self.assertTrue(cursor)
        self.assertEqual(a.call('search',query=' P100 ',cursor=cursor)['items'][0]['id'],1)
        cases=[(self.client('south','owner'),'P100',cursor),
               (self.client('north','reviewer'),'P100',cursor),
               (a,'2024',cursor),(a,'P100',a.state['pending_cursor']),
               (a,'P100',cursor[:-5]+'x?z13'),(a,'P100',True)]
        for client,query,value in cases:
            with self.subTest(query=query):
                self.fail_as(403,lambda:client.call('search',query=query,cursor=value),'INVALID_CURSOR')
        self.fail_as(403,lambda:a.call('pending',cursor=cursor),'INVALID_CURSOR')
        self.fail_as(403,lambda:a.call('run.list',cursor=cursor),'INVALID_CURSOR')
        self.assertEqual(a.refresh()['counts']['pending'],31)

    def test_exact_month_and_visible_terms(self):
        self.many(1)
        a=self.a
        for query in ('감액증빙','감액 증빙','필요','wait_credit','p100','2024-01','확인 필요'):
            answer=a.call('search',query=query)
            self.assertEqual(len(answer['items']),1,query)
            self.assertIsNone(answer['cursor'])
            self.assertNotIn('job',answer['items'][0])
            self.assertNotIn('detail',answer['items'][0])
        for query in ('',None,' ',1,'a'*65,'nul\x00'):
            self.fail_as(422,lambda:a.call('search',query=query),'SEARCH_TEXT')
        self.assertEqual(a.call('search',query='2024-02')['items'],[])
        self.assertEqual(a.call('search',query='%')['items'],[])
        a.run('lost',period='2024-01')
        self.assertEqual(a.call('search',query='반품 근거 소실')['items'][0]['amount'],0)
        self.assertFalse(a.call('search',query='감액 증빙 필요')['items'])


if __name__=='__main__':
    unittest.main()
