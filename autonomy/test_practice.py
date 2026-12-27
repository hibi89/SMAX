from hashlib import sha256
from pathlib import Path
import unittest

from test_office import Fixture
import studio


class Practice(Fixture):
    def test_zero_requires_evidence(self):
        a=self.a
        a.activate()
        a.run()
        path=self.folder/'company.sqlite3'
        before=sha256(path.read_bytes()).hexdigest()
        first=a.call('practice.list',lesson=1)
        self.assertNotIn('answer',str(first))
        self.assertNotIn('feedback',str(first))
        self.assertEqual(first['attempts'],[])
        self.assertEqual(first['question']['today']['difference'],0)
        req=a.form('practice.submit',0,lesson=1,answer='resolve',reason='zero')
        wrong=a.send(req)
        self.assertEqual(a.send(req),wrong)
        self.assertFalse(wrong['correct'])
        right=a.call('practice.submit',1,lesson=1,answer='resolve',reason='credit')
        self.assertTrue(right['correct'])
        self.assertEqual(right['try_index'],2)
        for n,reason in [(2,'lost'),(3,'rewrite')]:
            other=a.call('practice.list',lesson=n)
            self.assertEqual(other['question']['today']['difference'],0)
            result=a.call('practice.submit',n,lesson=n,answer='hold',reason=reason)
            self.assertTrue(result['correct'])
        form=a.call('practice.copy',4,attempt=wrong['attempt'])
        self.assertEqual(set(form),{'source','title','goal'})
        self.assertNotIn('approval',form)
        a.call('practice.reset',4)
        self.assertEqual(a.call('practice.list')['attempts'],[])
        self.fail_as(403,lambda:a.call('practice.copy',5,attempt=wrong['attempt']))
        self.assertEqual(sha256(path.read_bytes()).hexdigest(),before)
        self.assertEqual(a.refresh()['counts']['outputs'],1)
        self.assertEqual(a.state['state'],'ACTIVE')

    def test_no_implicit_activation_or_cross_tenant(self):
        a=self.a
        self.fail_as(422,lambda:a.call('practice.submit',0,lesson=1,answer='hold',reason='lost',approval=True))
        self.fail_as(403,lambda:a.call('practice.submit',0,lesson=1,answer='hold',reason='lost',path='private'))
        r=a.call('practice.submit',0,lesson=2,answer='hold',reason='lost')
        b=self.client('south','owner')
        self.fail_as(403,lambda:b.call('practice.copy',0,attempt=r['attempt']))
        draft=a.call('practice.copy',1,attempt=r['attempt'])
        self.fail_as(422,lambda:a.call('draft',0,**draft))
        d=a.call('draft',0,confirmation=True,**draft)
        self.assertEqual(d['state'],'DRAFT')
        self.fail_as(403,lambda:a.run())


if __name__=='__main__':
    unittest.main()
