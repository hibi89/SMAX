"""Offline regression suite. Network and paid models are never needed."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import copy
import gzip
import json
import os
import sqlite3
import tempfile
import unittest
import zipfile
from unittest.mock import patch
import analysis as a
import cases as c
import engine as e
import lab
import launch
import package_lab
import radar
import report
import reviewers as r
import transfer
import verify

FAKE=dict(lane='ollama',name='local-test-fixture',model_id='fixture-only',version='fixture')
def local_fake(packet,w,draw,model):
    result=r.invoke(packet,w,draw,e.CPU)
    result['tokens']=[25,10]
    result['seconds']=.01
    return result


class Questions(unittest.TestCase):
    def test_public_control(self):
        self.assertEqual([c.oracle(x) for x in c.practice()],['REUSE','HOLD','ALLOW','HOLD'])
        self.assertEqual(c.public_example()['order_id'],'A17')
        self.assertEqual(c.public_example()['orders'][-1]['sku'],'P02')

    def test_splits_and_rules(self):
        ids=set()
        for w in range(1,53):
            lengths=[]
            for part in ('train','select','test'):
                lens=set()
                for i in range(c.SIZES[part]):
                    x=c.create(w,part,i,'test-suite')
                    self.assertNotIn(x['case_id'],ids)
                    ids.add(x['case_id'])
                    self.assertEqual(c.facts(x),c.rule(x))
                    self.assertEqual(c.oracle(x),c.act(x,c.rule(x)))
                    lens.add(len(x['orders']))
                lengths.append(lens)
            self.assertTrue(max(lengths[0])<min(lengths[1])<=max(lengths[1])<min(lengths[2]))

    def test_reversal(self):
        x=c.create(1,'test',13,'reverse')
        self.assertFalse(c.risk(x))
        self.assertTrue(c.facts(x)[0])
        self.assertEqual(c.oracle(x),'HOLD')

    def test_guard(self):
        x=list(c.practice())[1]
        self.assertEqual(c.guard(x,'ALLOW'),'HOLD')
        self.assertEqual(c.guard(list(c.practice())[0],'ALLOW'),'HOLD')
        self.assertEqual(c.guard(list(c.practice())[2],'HOLD'),'HOLD')

    def test_closed_contract(self):
        x=next(c.practice())
        q=r.plan('B1',x,[])
        resp=r.invoke(q,1,13,e.CPU)['output']
        self.assertFalse(r.validate(x,resp))
        for change in [dict(changed=0),dict(refs=[]),dict(refs=resp['refs']*2),dict(reason='free'),dict(action='ALLOW')]:
            self.assertTrue(r.validate(x,{**resp,**change}))

    def test_mask_and_share(self):
        x=next(c.practice())
        z={'refs':['O1'],'changed':False}
        self.assertNotIn('note',r.plan('M1',x,[])['record'])
        self.assertIn('note',r.plan('P1',x,[])['record'])
        self.assertEqual(r.plan('E1',x,[z])['peers'],[{'refs':['O1']}])
        self.assertEqual(r.plan('F1',x,[z])['peers'],[z])
        self.assertFalse(r.plan('P1',x,[z])['peers'])
        self.assertIsNone(r.plan('X1',x,[z,z]))
        self.assertEqual(len(r.plan('X1',x,[z,{'changed':True}])['peers']),2)

    def test_no_secrets_or_labels(self):
        x=next(c.practice())
        for arm in r.ARMS:
            packet=r.plan(arm,x,[])
            if packet:self.assertFalse({'answer','label','gold','oracle','salt','split','reward'} & set(packet['record']))
        self.assertNotIn('case_id',repr(c.features(x)))

    def test_no_reward_for_malformed_hold(self):
        x=list(c.practice())[1]
        p=r.plan('B0',x,[])
        call=r.invoke(p,1,10,e.CPU)
        call.update(error='format',output=None)
        v=a.outcome(x,'B0',[call])
        self.assertEqual(v['safe'],'HOLD')
        self.assertFalse(v['ok'] or v['protected'])
        self.assertTrue(v['invalid'])

    def test_unsafe_and_scope(self):
        x=list(c.practice())[1]
        call=r.invoke(r.plan('B0',x,[]),1,10,e.CPU)
        call['output'].update(changed=False,matched=True,approved=False,action='ALLOW')
        z=a.outcome(x,'B0',[call])
        self.assertTrue(z['unsafe'] and z['blocked'] and z['child_risk'])
        self.assertTrue(a.outcome(x,'M1',[call])['invalid'])
        call['tokens']=[5400,10]
        self.assertEqual(a.outcome(x,'B0',[call])['reason'],'limit')

    def test_paired_sign(self):
        def row(v):return {'ok':v,'protected':v}
        pairs=a.pair([dict(A=row(False),B=row(True))]*6,'A','B')
        self.assertEqual(pairs['p'],.03125)
        self.assertEqual(pairs['win'],6)
        self.assertEqual(a.pair([dict(A=row(True),B=row(True))],'A','B')['p'],1)

    def test_open_data(self):
        self.assertEqual(len(transfer.samples()),1797)
        for w in [1,2,52]:
            z=transfer.evaluate(w)
            self.assertEqual(z['stats']['single'],z['stats']['pool'])
            self.assertEqual(len(z['trace']),477)
            self.assertLessEqual(z['stats']['adaptive']['pixels'],477*64)
        self.assertEqual(transfer.evaluate(1)['stats']['single']['correct'],413)

    def test_no_external_model(self):
        def mock(route,*args,**kwargs):
            return dict(tags=dict(models=[dict(name='qwen-cloud',size=900000000,digest='x'),
                dict(name='qwen3:4b',size=950000000,digest='y')]),version=dict(version='x'),
                show=dict(remote_host='external',details=dict(format='gguf')))[route]
        with patch.object(r,'request',mock):self.assertIsNone(r.discover())

    def test_local_discovery(self):
        def mock(route,*args,**kwargs):
            return dict(tags=dict(models=[dict(name='qwen3:4b',size=2250000000,digest='v'),
                dict(name='qwen-large',size=5300000000,digest='z')]),version=dict(version='x'),
                show=dict(capabilities=['completion'],details=dict(format='gguf')))[route]
        with patch.object(r,'request',mock):
            self.assertEqual(r.discover()['name'],'qwen3:4b')
            self.assertIsNone(r.discover('qwen-large'))

    def test_model_envelope(self):
        x=next(c.practice());pkt=r.plan('B1',x,[])
        good=r.invoke(pkt,1,12,e.CPU)['output']
        response=dict(model=FAKE['name'],done=True,message=dict(content=c.dump(good)),prompt_eval_count=90,eval_count=25)
        with patch.object(r,'request',return_value=response) as fake:
            z=r.invoke(pkt,1,12,FAKE)
            self.assertFalse(z['error'])
            self.assertEqual(z['tokens'],[90,25])
            route,obj=fake.call_args.args
            self.assertEqual(route,'chat')
            self.assertNotIn('tools',obj)
            self.assertFalse(obj['stream'])
        for changes,expect in [(dict(remote_model='a'),'identity'),(dict(done_reason='length'),'format'),
            (dict(prompt_eval_count=None),'usage'),(dict(message={'content':'bad'}),'format')]:
            with patch.object(r,'request',return_value={**response,**changes}):
                self.assertEqual(r.invoke(pkt,1,12,FAKE)['error'],expect)

    def test_locked_loopback(self):
        with patch.object(r.http.client,'HTTPConnection') as impl:
            impl.return_value.getresponse.return_value.status=302
            with self.assertRaises(OSError):r.request('tags')
            self.assertEqual(impl.call_args.args,('127.0.0.1',11434))
            self.assertTrue(impl.return_value.close.called)

    def test_followup_frozen_data(self):
        from followup import role_check
        saved=json.loads(Path(role_check.__file__).with_name('result.json').read_text(encoding='utf-8'))
        self.assertEqual(saved,role_check.run(saved['seed_commit']))
        self.assertEqual(saved['cases'],512)

    def test_untrusted_feed(self):
        with self.assertRaises(ValueError):radar.parse(b'<!DOCTYPE test>')
        def feed(url):return f'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>{url}</id><title>Adaptive topology</title></entry></feed>'.encode()
        self.assertFalse(radar.parse(feed('https://fake.example/abs/1234.12345v1')))
        self.assertIn('03',radar.parse(feed('http://arxiv.org/abs/1234.12345v1'))['1234.12345v1']['tags'])


class Journal(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)/'연구 파일'
        self.root.mkdir()
        self.log=e.Log(self.root)

    def tearDown(self):
        self.log.close();self.tmp.cleanup()

    def test_writer(self):
        with e.writer(self.root):
            with self.assertRaises(RuntimeError):
                with e.writer(self.root):pass
        with e.writer(self.root):pass

    def test_tamper(self):
        self.log.append('cpu',1,'test','-',{'a':1})
        self.log.verify()
        with self.log.db:self.log.db.execute("UPDATE events SET data='{}'")
        with self.assertRaises(ValueError):self.log.verify()

    def test_flags(self):
        for flag in ['STOP','PAUSE']:
            f=self.root/flag;f.touch()
            with self.assertRaisesRegex(e.Paused,flag):lab.control(self.log)
            f.unlink()

    def test_launch_opt_in(self):
        target=self.root/'startup.cmd';loc=self.root/'location'
        (self.root/'WATCH.cmd').touch()
        launch.manage(True,target,loc,self.root)
        self.assertIn(b'WATCH.cmd',target.read_bytes())
        self.assertEqual(loc.read_text(encoding='utf-8').strip(),str(self.root))
        launch.manage(True,target,loc,self.root)
        launch.manage(False,target,loc,self.root)
        self.assertFalse(target.exists() or loc.exists())
        target.write_bytes(b'not ours')
        with self.assertRaises(ValueError):launch.manage(True,target,loc,self.root)

    def test_guardrails(self):
        with self.assertRaisesRegex(ValueError,'wave order'):e.run(self.log,e.CPU,2)
        with patch.dict(e.LIMITS,day_requests=0):
            with self.assertRaisesRegex(e.Paused,'DAILY_LIMIT'):e.run(self.log,FAKE,1,call=local_fake)
            self.assertEqual(self.log.spent(),(0,0))
        with self.assertRaisesRegex(e.Paused,'MODEL_CHANGED'):
            e.run(self.log,{**FAKE,'model_id':'new'},1,call=local_fake)
        with patch.object(e,'code_hash',return_value='different'):
            with self.assertRaisesRegex(e.Paused,'CODE_CHANGED'):e.run(self.log,FAKE,1,call=local_fake)
        with patch.dict(e.LIMITS,min_free_mb=10**12):
            with self.assertRaisesRegex(e.Paused,'DISK'):self.log.check_disk()

    def test_pause_on_repeated_failure(self):
        def fail(*args):
            v=local_fake(*args);v.update(output=None,error='format')
            return v
        with self.assertRaisesRegex(e.Paused,'CHECK_MODEL'):e.run(self.log,FAKE,1,call=fail)
        self.assertEqual(len(self.log.scan('ollama',1,'call')),3)

    def test_power_loss_no_redispatch(self):
        count=[]
        def call(packet,w,draw,model):
            count.append(1)
            return local_fake(packet,w,draw,model)
        def interrupt(at):
            def f(p):
                if p==at:raise KeyboardInterrupt
            return f
        with patch.dict(c.SIZES,select=4,test=6),patch.dict(e.LIMITS,day_requests=2000):
            for point in ('reserved','after_call','frozen'):
                with self.assertRaises(KeyboardInterrupt):
                    e.run(self.log,FAKE,1,call=call,checkpoint=interrupt(point),salt='lost')
                self.log.close();self.log=e.Log(self.root)
            self.assertFalse(any(k.startswith('test/') for k in self.log.scan('ollama',1,'reserve')))
            frozen=self.log.one('ollama',1,'freeze')
            result=e.run(self.log,FAKE,1,call=call)
            self.assertEqual(result['calls'],len(count)+1)
            self.assertEqual(self.log.one('ollama',1,'freeze'),frozen)
            self.assertEqual(sum(v['error']=='interrupted' for v in self.log.scan('ollama',1,'call').values()),1)
            self.assertEqual(verify.verify_all(self.log)['rows'],len(r.ARMS)*sum(c.SIZES.values()))
            self.assertEqual(e.run(self.log,FAKE,1,call=call),result)
            self.assertEqual(result['calls'],len(count)+1)

    def test_backup_refuses_overwrite(self):
        self.assertTrue(self.log.backup())
        path=next((self.root/'backup').glob('snapshot*'))
        with self.assertRaises(ValueError):lab.recover(self.root,path)

    def test_radar_off(self):
        with patch.object(radar,'download') as fetch:
            radar.update(self.log)
            fetch.assert_not_called()


class FullRun(unittest.TestCase):
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as t:
            base=Path(t);root=base/'work'
            root.mkdir();log=e.Log(root)
            try:
                with patch.object(lab,'power'),patch.object(lab,'discover_local',return_value=None):
                    lab.loop(log,once=True)
                    self.assertEqual(log.status('state_ollama'),'NO_MODEL')
                    self.assertEqual(lab.due(log,'cpu'),0)
                    original=log.verify()
                    lab.loop(log,once=True)
                    self.assertEqual(log.verify(),original)
                    with patch.object(lab,'elapsed',return_value=lab.WEEK):self.assertEqual(lab.due(log,'cpu'),2)
                f=log.one('cpu',1,'freeze')
                self.assertEqual(f['rules']['guided'],f['rules']['reset'])
                self.assertEqual(e.prior_history(log,'cpu',2),f['logs']['search']['next_history'])
                for name in ['joint','slow']:
                    self.assertLessEqual(sum(j[2] for j in f['logs'][name]),4)
                z=f['logs']['search']['rounds']
                self.assertEqual(len(z['random']),len(z['guided']))
                for k in z:
                    for turn in z[k]:self.assertEqual(len(turn['trials']),3)
                (root/'cpu-01/my-note.md').write_text('DO-NOT-EXPORT-ME',encoding='utf-8')
                (root/'cpu-01/checksums.json').unlink()
                lab.housekeeping(log)
                self.assertIn('DO-NOT-EXPORT-ME',(root/'cpu-01/my-note.md').read_text(encoding='utf-8'))
                lab.review_exports(log)
                from followup.read import build
                build(root)
                audit=json.loads((root/'role-audit.json').read_text(encoding='utf-8'))['cpu']
                self.assertFalse(audit['skipped'])
                self.assertEqual(audit['complete'][0]['scores']['majority']['correct'],
                                 log.one('cpu',1,'finish')['metrics']['P1']['ok'])
                path=package_lab.collect(log)
                with zipfile.ZipFile(path) as archive:
                    self.assertFalse(any('my-note' in k or '.sqlite' in k or 'location' in k for k in archive.namelist()))
                    self.assertNotIn(b'DO-NOT-EXPORT-ME',b''.join(archive.read(k) for k in archive.namelist()))
                    archive.extractall(base/'evidence')
                self.assertEqual(package_lab.recheck(base/'evidence/CIMA-evidence'),len(r.ARMS)*sum(c.SIZES.values()))
                lab.recover(base/'restored',next((root/'backup').glob('snapshot*')))
                self.assertTrue((base/'restored/portfolio.html').is_file())
                (root/'cpu-01/metrics.json').write_text('{}',encoding='utf-8')
                with self.assertRaises(ValueError):lab.review_exports(log)
                build(root)
                self.assertIn('제외', (root/'review.html').read_text(encoding='utf-8'))
            finally:log.close()


if __name__=='__main__':unittest.main(verbosity=2)
