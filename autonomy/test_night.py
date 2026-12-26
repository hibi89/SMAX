from pathlib import Path
from datetime import datetime,timedelta
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import local,night,tempfile,unittest,os,subprocess,sys,time
from unittest.mock import patch


class Night(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.start=datetime(2026,12,26,20,0,tzinfo=night.KST)
        self.due=self.start+timedelta(hours=2)
        for a in ('hire','test','request','approve'):
            self.call(a)

    def call(self,action='state',**fields):
        rev=local.transact(self.root,{'action':'state'})['rev']
        with patch.object(night,'instant',return_value=self.start):
            return local.transact(self.root,dict(action=action,version=local.VERSION,rev=rev,**fields))

    def plan(self,kind='demo',text=None,at=None):
        return self.call('schedule',kind=kind,due=(at or self.due).strftime('%Y-%m-%dT%H:%M'),
                         consent=True,period='2026-12',text=text)

    def tick(self,minutes=0):
        return night.tick(local,self.root,self.due+timedelta(minutes=minutes))

    def test_race(self):
        self.plan()
        self.tick(-1)
        self.assertFalse(self.call()['jobs'])
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(self.tick,[0,0]))
        result=self.call()
        self.assertEqual(len(result['jobs']),1)
        item,=result['night']['items']
        self.assertEqual(item['amount'],120000)
        self.assertEqual(self.call('ack',id=item['id'])['night']['items'],[])
        with self.assertRaises(ValueError): self.call('ack',id=item['id'])

    def test_pause_and_cancel(self):
        self.plan()
        self.call('pause')
        self.tick()
        self.assertFalse(self.call()['jobs'])
        self.call('resume')
        self.tick(40)
        self.assertEqual(len(self.call()['jobs']),1)
        self.plan(at=self.due+timedelta(hours=3))
        self.call('cancel',id=2)
        self.tick(200)
        self.assertEqual(len(self.call()['jobs']),1)

    def test_catchup(self):
        self.plan('daily')
        for i in range(3):
            path=self.root/'inbox'/night.dayfile(night.stamp(self.due+timedelta(days=i)))
            path.write_text(local.SAMPLE+'감액,C1,P100,1,부품A,EA,5,24000,I11',encoding='utf8')
        for i in range(5): self.tick(2880)
        result=self.call()
        self.assertEqual(len(result['jobs']),3)
        self.assertFalse(result['night']['items'])
        self.call('stopdaily')
        self.assertFalse(self.tick(4500))

    def test_missing(self):
        self.plan('daily')
        for t in (0,5,30,60,89): self.tick(t)
        self.assertFalse(self.call()['night']['items'])
        self.tick(90)
        self.tick(95)
        item,=self.call()['night']['items']
        self.assertEqual(self.call()['night']['tasks'][0]['attempts'],4)
        (self.root/'inbox'/'2026-12-26.ready.csv').write_text(local.SAMPLE,encoding='utf8')
        self.call('retry',id=item['slot'])
        self.tick(100)
        self.assertEqual(self.call()['night']['items'][0]['amount'],120000)

    def test_bad_file(self):
        self.plan('once','garbage')
        self.tick()
        self.tick(30)
        self.assertEqual(self.call()['night']['tasks'][0]['attempts'],1)
        self.assertFalse(self.call()['jobs'])

    def test_atomic(self):
        self.plan('once',local.SAMPLE)
        with patch.object(local,'report',side_effect=ValueError):
            with self.assertRaises(ValueError): self.tick()
        self.assertFalse(self.call()['jobs'])
        self.tick(1)
        self.assertEqual(len(self.call()['jobs']),1)

    def test_windows_worker(self):
        self.plan()
        with closing(local.connect(self.root)) as db,db:
            db.execute("UPDATE queue SET due='2020-01-01T01:00:00+09:00',next_at='2020-01-01T01:00:00+09:00'")
        script="import local,sys;local.HOME=local.Path(sys.argv[1]);local.worker()"
        proc=subprocess.run([sys.executable,'-B','-c',script,str(self.root)],cwd=local.moa.HERE,timeout=15)
        self.assertEqual(proc.returncode,0)
        self.assertEqual(len(self.call()['jobs']),1)


if __name__=='__main__':unittest.main()
