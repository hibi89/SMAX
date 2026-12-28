"""Offline tests. A local transport double is only a byte string, never a live endpoint."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent)]
import contract
import track
import engine
import report


def fixture():
    return json.loads((HERE/'pilot-example.json').read_bytes())


class Contracts(unittest.TestCase):
    def test_golden(self):
        p=fixture()
        self.assertEqual(contract.canonical(p),(HERE/'pilot-example.json').read_bytes())
        self.assertEqual(contract.identity(p),('ledger/v1/C000/cpu/w01.json',
          'ecc9431f974128e43785ec4785e2f7bdcab6f69482ee70aab4d6584cdd61bacb'))
        self.assertEqual(contract.reconcile(p,None,approved=True),'HOLD')

    def test_private_or_invalid_field(self):
        for key,value in [('note','hidden'),('path','home'),('mode','other'),('lane','../cpu'),
                          ('month_kst','2026-13'),('reviews',True),('wave',0),('wave',53),
                          ('wave',1.0),('measured_ms',float('nan')),('core','unknown'),
                          ('cohort','C001'),('valid_replies',0),('known_tokens',0)]:
            with self.subTest(key=key):
                p=fixture()
                p[key]=value
                with self.assertRaises(ValueError):contract.canonical(p)

    def test_nested_invariants(self):
        for group,arm,k,v in [('arms','R0','calls',1),('arms','P1','user','x'),
                ('arms','P1','tokens',1),('arms','P1','invalid',48),
                ('studies','01','win',-1),('studies','01','both',48),
                ('studies','01','decision','REPLICATE'),('studies','07','extra',123)]:
            p=fixture()
            p[group][arm][k]=v
            with self.assertRaises(ValueError):contract.validate(p)

    def test_local_outcome_after_lost_ack(self):
        # In-memory fixture only. Never export re-labelled pilot data.
        p=dict(fixture(),mode='local',cohort='C009')
        data=contract.canonical(p)
        self.assertEqual(contract.reconcile(p,data),'HOLD')
        self.assertEqual(contract.reconcile(p,None,approved=True),'ABSENT')
        self.assertEqual(contract.reconcile(p,data,approved=True),'MATCH')
        edited=dict(p,measured_ms=p['measured_ms']+1)
        self.assertEqual(contract.identity(p)[0],contract.identity(edited)[0])
        self.assertEqual(contract.reconcile(edited,data,approved=True),'CONFLICT')
        with self.assertRaises(ValueError):contract.reconcile(p,'timeout',approved=True)

    def test_synthetic_model_counts(self):
        p=dict(fixture(),mode='local',cohort='C009',lane='ollama',known_tokens=17,valid_replies=1)
        contract.validate(p)
        p['valid_replies']=p['reviews']+1
        with self.assertRaises(ValueError):contract.validate(p)

    def test_never_mix(self):
        p=fixture()
        with self.assertRaises(ValueError):track.summary([p,p])
        with self.assertRaises(ValueError):track.summary([p,dict(p,mode='local',cohort='C001')])

    def test_tracker_links(self):
        work=json.loads((HERE/'work.json').read_text(encoding='utf-8'))
        seen=set()
        ready=set()
        for item in work['items']:
            self.assertNotIn(item['id'],seen)
            self.assertTrue(set(item['deps'])<=seen)
            self.assertTrue(item['paths'] and item['exit'])
            self.assertTrue(all((HERE.parent/k).is_file() for k in item['evidence']))
            if item['state']=='READY':ready.add(item['id'])
            seen.add(item['id'])
        self.assertEqual(set(work['first_wave']),ready)
        prev=None
        events=set()
        for line in (HERE/'history.jsonl').read_text(encoding='utf-8').splitlines():
            event=json.loads(line)
            self.assertEqual(event['prev'],prev)
            self.assertNotIn(event['id'],events)
            self.assertTrue((HERE.parent/event['evidence']).is_file())
            events.add(event['id'])
            prev=event['id']


class Journal(unittest.TestCase):
    def test_absent_stays_absent(self):
        with tempfile.TemporaryDirectory() as name:
            with self.assertRaises(ValueError):track.collect(Path(name),'C001')
            self.assertFalse(list(Path(name).iterdir()))

    def test_real_v1_export_boundary_and_recovery(self):
        with tempfile.TemporaryDirectory() as name, patch('socket.socket',side_effect=AssertionError):
            root=Path(name)/'테스트 경로'
            root.mkdir()
            log=engine.Log(root)
            try:
                def stop(point):
                    if point=='row':raise KeyboardInterrupt
                with self.assertRaises(KeyboardInterrupt):
                    engine.run(log,engine.CPU,1,checkpoint=stop)
                self.assertEqual(track.collect(root,'C001'),([],[('cpu',1)]))
                end=engine.run(log,engine.CPU,1)
                with self.assertRaises((ValueError,OSError)):track.collect(root,'C001')
                report.publish(log,'cpu',1)
                before=log.verify()
                start=copy.deepcopy(log.one('cpu',1,'start'))
                start['manifest']['model']['name']='private-fixture-string'
                start['manifest']['machine']['path']='private-fixture-string'
                start['note']='private-fixture-string'
                clean=contract.project(start,end,mode='local',cohort='C001')
                self.assertNotIn(b'private-fixture-string',contract.canonical(clean))
                rows,pending=track.collect(root,'C001')
                self.assertEqual(rows,[clean])
                self.assertEqual(pending,[])
                self.assertEqual(before,log.verify())
                with self.assertRaises(ValueError):track.collect(root,'C000')
                path=root/'cpu-01'/'brief.md'
                path.write_bytes(path.read_bytes()+b'!')
                with self.assertRaises(ValueError):track.collect(root,'C001')
                with log.db:log.db.execute("UPDATE events SET data='{}' WHERE tag='row'")
                with self.assertRaises(ValueError):track.collect(root,'C001')
            finally:log.close()


if __name__=='__main__':unittest.main(verbosity=2)
