import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import orders

class Orders(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.box=orders.folders(self.root)[1]
        self.sample=orders.EXAMPLE

    def check_order(self,**kw):
        return orders.execute(self.root,dict(self.sample,**kw))

    def test_missing_and_corrected(self):
        self.assertEqual(orders.summary(self.root)['status'],'WAITING')
        old=self.check_order(orders=self.sample['orders'][:1])
        self.assertEqual((old['status'],old['delta_krw']),('HOLD',-9000))
        new=self.check_order(revision=2,retry_key='fix')
        self.assertEqual((new['status'],new['prior_run'],new['line_count']),('MATCH',old['run_id'],2))
        self.assertEqual(orders.summary(self.root)['hold'],0)
        self.assertEqual(self.check_order(orders=self.sample['orders'][:1])['reason'],'STALE_REVISION')

    def test_replay(self):
        x=self.check_order()
        for r in [self.check_order(),self.check_order(retry_key='other',orders=self.sample['orders'][::-1])]:
            self.assertTrue(r['reused'])
            self.assertEqual(r['run_id'],x['run_id'])
        self.assertEqual(self.check_order(deposits=[['0003',20]])['reason'],'KEY_REUSED')
        self.assertEqual(self.check_order(deposits=[['0003',20]],retry_key='other2')['reason'],'REVISION_CHANGED')

    def test_cancellation_of_deltas(self):
        x=self.check_order(orders=[['a','1',40],['b','1',60]],deposits=[['a',60],['b',40]])
        self.assertEqual((x['delta_krw'],x['status'],len(x['issues'])),(0,'HOLD',2))

    def test_duplicate(self):
        r=self.check_order(orders=[['a','1',10]]*2,deposits=[['a',10]]*2)
        self.assertEqual([i['code'] for i in r['issues']],['DUPLICATE_LINE','DUPLICATE_DEPOSIT'])

    def test_csv(self):
        r=self.check_order(orders='order_id,line_id,amount\n0003,A,15000\n0003,B,9000\n',
                           deposits='order_id,amount\n0003,24000\n')
        self.assertEqual(r['status'],'MATCH')
        self.assertTrue(self.check_order()['reused'])
        self.assertEqual(self.check_order(retry_key='k2',batch='b',deposits=[['3',24000]])['status'],'HOLD')

    def test_reject(self):
        for bad in [[],[['a','b',True]],[['a','c',-1]],[['a','b',1.0]],[['=SUM','a',1]],
                    [['a','b',1]]*501,'badheader\n','order_id,line_id,amount\n0001,A,1.2']:
            self.assertEqual(self.check_order(orders=bad)['status'],'INVALID')
        self.assertEqual(self.check_order(tool='refund.execute')['status'],'DENIED')
        self.assertEqual(self.check_order(path='other')['status'],'INVALID')
        self.assertEqual(self.check_order(as_of='2099-01-01T00:00:00Z')['status'],'INVALID')
        self.assertEqual(orders.submit(self.root,b'{"a":1,"a":2}')['status'],'INVALID')
        self.assertEqual(orders.summary(self.root)['status'],'WAITING')

    def test_files(self):
        raw=orders.encode(self.sample)
        p=self.box/'a.tmp'
        p.write_text(raw,'utf8')
        self.assertFalse(orders.scan(self.root)['processed'])
        p=p.rename(self.box/'a.ready.json')
        (self.box/'b.ready.json').write_text('{','utf8')
        orders.scan(self.root)
        s=orders.summary(self.root)
        self.assertEqual((s['match'],s['errors']),(1,1))
        self.assertFalse(orders.scan(self.root)['processed'])
        self.assertEqual(p.read_text('utf8'),raw)
        (self.box/'b.ready.json').write_text(raw,'utf8')
        orders.scan(self.root)
        self.assertEqual(orders.summary(self.root)['errors'],0)

    def test_hardlink(self):
        p=self.root/'external'
        p.write_text(orders.encode(self.sample),'utf8')
        os.link(p,self.box/'a.ready.json')
        self.assertEqual(orders.scan(self.root)['processed'][0]['status'],'ERROR')
        self.assertEqual(orders.summary(self.root)['match'],0)

    def test_late(self):
        (self.box/'a.ready.json').write_text(orders.encode(dict(self.sample,revision=2,retry_key='fix')),'utf8')
        self.assertEqual(orders.scan(self.root)['processed'][0]['reason'],'REVISION_GAP')
        self.check_order()
        self.assertEqual(orders.scan(self.root)['processed'][0]['status'],'MATCH')

    def test_auto_retry_ceiling_and_recovery(self):
        path=self.box/'late.ready.json'
        path.write_text(orders.encode(dict(self.sample,revision=2,retry_key='next')),'utf8')
        for _ in range(3):
            self.assertEqual(orders.scan(self.root)['processed'][0]['reason'],'REVISION_GAP')
        self.assertFalse(orders.scan(self.root)['processed'])
        self.check_order()
        self.assertEqual(orders.scan(self.root)['processed'][0]['status'],'MATCH')

    def test_demo_isolation(self):
        import order_demo
        server,_,finish=order_demo.demo(self.root)
        try:
            r=orders.summary(self.root)
            self.assertEqual((r['match'],r['hold'],r['errors']),(1,1,0))
        finally:finish()

    def test_concurrent(self):
        with ThreadPoolExecutor(6) as pool:
            rs=list(pool.map(lambda i:self.check_order(retry_key='x'+str(i)),range(12)))
        self.assertEqual(len({r['run_id'] for r in rs}),1)
        self.assertEqual(sum(not r['reused'] for r in rs),1)

    def test_process_restart(self):
        def call(*cmd):
            r=subprocess.run([sys.executable,'-I','-B',orders.__file__,*cmd],check=True,
                env=dict(os.environ,LOCALAPPDATA=str(self.root)),input=orders.encode(self.sample).encode(),capture_output=True)
            return json.loads(r.stdout)
        x=call('check')
        self.assertTrue(call('check')['reused'])
        self.assertEqual(call('read',x['run_id']),x)

if __name__=='__main__':unittest.main()
