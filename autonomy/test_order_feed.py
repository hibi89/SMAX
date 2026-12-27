import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import orders
from orders import feed

class FeedTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.inbox=orders.folders(self.root)[1]
        self.db=orders.connect(self.root)
        self.addCleanup(self.db.close)

    def job(self,i,rev=1,hold=True):
        return orders.execute(self.root,dict(orders.EXAMPLE,batch=str(i),revision=rev,
                  retry_key=f'r{i}-{rev}',orders=orders.EXAMPLE['orders'][:1 if hold else 2]))

    def test_snapshot_during_writes(self):
        ids=[self.job(i)['run_id'] for i in range(14)]
        p=feed.page(self.db,'pending',5)
        self.job(7,2,False)
        self.job(14)
        got=[]
        while True:
            got.extend(x['receipt']['run_id'] for x in p['items'])
            if not p['has_more']:break
            p=feed.page(self.db,'pending',5,p['next_cursor'])
        self.assertEqual(ids,got)
        changes=feed.page(self.db,'changes',10,p['changes_cursor'])
        self.assertEqual([x['status'] for x in changes['items']],['MATCH','HOLD'])
        self.assertEqual(feed.audit(self.db)['pending'],14)
        self.assertEqual(feed.page(self.db,'changes',10,changes['next_cursor'])['count'],0)

    def test_files_resolve_and_denied(self):
        for i in range(15):
            (self.inbox/f'bad{i}.ready.json').write_bytes(b'{')
        (self.inbox/'deny.ready.json').write_bytes(b'{"tool":"send"}')
        orders.scan(self.root)
        self.assertEqual(orders.summary(self.root)['errors'],16)
        self.assertEqual(feed.audit(self.db)['file_errors'],16)
        first=feed.consume(self.db,'a',2)
        self.assertEqual(first['pending'],16)
        (self.inbox/'bad0.ready.json').write_text(orders.encode(orders.EXAMPLE),'utf8')
        orders.scan(self.root)
        events=feed.page(self.db,'changes',10,first['changes_cursor'])['items']
        self.assertEqual([r['status'] for r in events],['MATCH','RESOLVED'])
        self.assertEqual(feed.consume(self.db,'a',1)['pending'],15)

    def test_abort_in_middle_of_page(self):
        for i in range(14):self.job(i)
        get=feed.data
        def crash(db,seq):
            if seq==8:raise KeyboardInterrupt()
            return get(db,seq)
        with self.assertRaises(KeyboardInterrupt),closing(orders.connect(self.root)) as db,patch.object(feed,'data',crash):
            feed.consume(db,'bot',5)
        result=feed.consume(self.db,'bot',5)
        self.assertEqual((result['processed'],result['pending']),(9,14))
        self.assertEqual(feed.consume(self.db,'bot',5)['processed'],0)
        self.assertEqual(feed.consume(self.db,'another',5)['processed'],14)

    def test_invalid_cursor(self):
        self.job(1)
        c=feed.page(self.db,'changes',1)['next_cursor']
        for bad in ['bad',c+'.',c.replace('.1.1.','.0.1.')]:
            with self.assertRaises(feed.FeedError):feed.page(self.db,'changes',2,bad)
        with self.assertRaises(feed.FeedError):feed.page(self.db,'pending',2,c)
        with closing(orders.connect(self.root/'other')) as db:
            with self.assertRaises(feed.FeedError):feed.page(db,'changes',1,c)

    def test_duplicate_no_event(self):
        self.job(1);self.job(1)
        self.assertEqual(feed.audit(self.db)['through'],1)
        self.db.execute('INSERT INTO order_events(entity,run_id,state,reason,stamp,fp) SELECT entity,run_id,state,reason,stamp,fp FROM order_events')
        with self.assertRaisesRegex(feed.FeedError,'RUN_MISMATCH'):feed.audit(self.db)

    def test_gap(self):
        self.job(1);self.job(2)
        self.db.execute('DELETE FROM order_events WHERE seq=1')
        with self.assertRaisesRegex(feed.FeedError,'EVENT_GAP'):feed.audit(self.db)

    def test_v10_restore(self):
        self.job(0);self.job(1);self.job(0,2,False)
        (self.inbox/'broken.ready.json').write_bytes(b'{')
        orders.scan(self.root)
        self.db.executescript("""DROP TRIGGER order_new_run; DROP TRIGGER order_file_change;
            DROP TABLE order_stream;
            DROP TABLE order_offsets; DROP TABLE order_events;""")
        for _ in range(2):
            with closing(orders.connect(self.root)) as migrated:
                stats=feed.audit(migrated)
                self.assertEqual((stats['through'],stats['pending']),(4,2))

    def test_agent_restart(self):
        (self.inbox/'file.ready.json').write_bytes(b'{')
        env=dict(os.environ,LOCALAPPDATA=str(self.root/'agent'))
        p=Path(orders.__file__).with_name('order_agent.py')
        def call():
            return json.loads(subprocess.check_output([sys.executable,'-I','-B',str(p)],env=env))
        self.assertEqual(call()['pending'],0)
        store=Path(env['LOCALAPPDATA'])/'IL-LABS/SMAX-Square/orders-v1'
        (store/'inbox/a.ready.json').write_bytes(b'{')
        self.assertEqual(call()['processed'],1)
        self.assertEqual(call()['processed'],0)
        self.assertEqual(json.loads((store/'open-items.json').read_bytes())['pending'],1)
