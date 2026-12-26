from pathlib import Path
from datetime import timedelta
from unittest.mock import patch
import unittest,tempfile,local,night

class Tracking(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        for action in ('hire','test','request','approve'):
            self.call(action)

    def call(self,action='state',**fields):
        rev=local.transact(self.root,{'action':'state'})['rev']
        return local.transact(self.root,dict(action=action,version=local.VERSION,rev=rev,**fields))['night']

    def submit(self,text=local.SAMPLE,period='2026-12'):
        return self.call('run',period=period,mode='file',text=text)

    def watch(self):
        first=self.submit()['items'][0]
        self.assertEqual(first['amount'],120000)
        return self.call('follow',id=first['id'])

    def credit(self,qty=5):
        return local.SAMPLE+f'감액,C1,P100,1,부품A,EA,{qty},24000,I11'

    def test_chain(self):
        result=self.watch()
        self.assertFalse(result['items'])
        self.assertEqual(self.submit()['cases'][0]['phase'],'TRACKING')
        v=self.submit(self.credit())
        self.assertEqual(v['cases'][0]['phase'],'CLOSED')
        self.assertFalse(v['items'])
        self.assertEqual(self.submit(self.credit())['cases'],v['cases'])
        v=self.submit()
        self.assertEqual(v['items'][0]['reason'],'REOPENED')
        self.assertIn('C1',v['cases'][0]['detail'])
        self.assertEqual([e['phase'] for e in v['cases'][0]['history']],['OPEN','TRACKING','CLOSED','OPEN'])
        self.assertEqual(self.submit(self.credit())['cases'][0]['phase'],'CLOSED')

    def test_false_zero(self):
        self.watch()
        lost='\n'.join(x for x in local.SAMPLE.splitlines() if not x.startswith('반품,'))
        for text,code in [(lost,'HOLD_EVIDENCE'),(local.SAMPLE.replace('청구,I11,P100,1,부품A,EA,100','청구,I11,P100,1,부품A,EA,95'),'HOLD_REVISION')]:
            item,=self.submit(text)['items']
            self.assertEqual((item['reason'],item['amount']),(code,0))
            self.assertEqual(len(self.submit(text)['items']),1)

    def test_isolation(self):
        self.watch()
        self.submit(self.credit(),'2027-01')
        self.call('run',mode='sample',period='2026-12',scenario='credit')
        self.submit(self.credit().replace('P100','P101'))
        self.assertEqual(self.call()['cases'][0]['phase'],'TRACKING')

    def test_partial_and_stale(self):
        v=self.watch()
        item=self.submit(self.credit(2))['items'][0]
        self.assertEqual(item['amount'],72000)
        self.submit(self.credit(2)+'\n감액,C2,P100,1,부품A,EA,3,24000,I11')
        with self.assertRaises(ValueError):self.call('follow',id=item['id'])
        self.assertEqual(self.call()['cases'][0]['phase'],'CLOSED')

    def test_duplicate_and_pause(self):
        i=self.submit()['items'][0]['id']
        self.call('pause')
        with self.assertRaises(ValueError):self.call('follow',id=i)
        self.call('resume')
        self.call('follow',id=i)
        with self.assertRaises(ValueError):self.call('follow',id=i)

    def test_night(self):
        self.watch()
        at=night.instant()+timedelta(minutes=5)
        for i,source in enumerate([self.credit(),local.SAMPLE]):
            due=at+timedelta(minutes=i)
            self.call('schedule',kind='once',text=source,consent=True,period='2026-12',due=due.strftime('%Y-%m-%dT%H:%M'))
            night.tick(local,self.root,due)
            self.assertEqual(self.call()['cases'][0]['phase'],['CLOSED','OPEN'][i])
        self.assertEqual(self.call()['items'][0]['reason'],'REOPENED')

if __name__=='__main__':unittest.main()
