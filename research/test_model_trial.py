"""Only in-memory responses. This suite must not contact the local service."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

import model_trial as m


def reply(value='{"review":false}'):
    return dict(message=dict(content=value), done_reason='stop', done=True, model=m.MODEL,
                prompt_eval_count=200, eval_count=7, eval_duration=18, load_duration=2)


def resident():
    return dict(name=m.MODEL, digest=m.PIN, details=dict(format='gguf', quantization_level=m.QUANT))


def emulate(endpoint, payload=None):
    if endpoint == 'version':
        return {'version':'test'}
    if endpoint == 'chat':
        return reply()
    if endpoint == 'ps':
        return dict(models=[resident()])
    raise AssertionError('unregistered mock')


class LocalTrial(unittest.TestCase):
    @patch('http.client.HTTPConnection')
    def test_fixed_loopback_transport_and_no_redirect(self, constructor):
        client=constructor.return_value
        reply=client.getresponse.return_value
        reply.status=200
        reply.read.return_value=b'{"version":"test"}'
        self.assertEqual(m.rpc('version'),{'version':'test'})
        constructor.assert_called_once_with('127.0.0.1',11434,timeout=70)
        self.assertEqual(client.request.call_args.args,('GET','/api/version'))
        client.close.assert_called_once()
        reply.status=302
        with self.assertRaises(ValueError):
            m.rpc('chat',m.request(m.PREP))
        self.assertEqual(client.request.call_args.args,('POST','/api/chat'))
        self.assertEqual(client.request.call_count,2)
        self.assertEqual(client.close.call_count,2)

    def test_corpus_is_separate_with_bounded_traffic(self):
        corpus=m.inputs()
        self.assertEqual(len(corpus),40)
        self.assertEqual(len({r['body'] for r in corpus}),40)
        for row in corpus:
            self.assertEqual(set(row),{'id','body'})
            packet=m.request(row)
            self.assertEqual(set(packet),{'model','think','messages','format','options','stream','keep_alive'})
            self.assertEqual(packet['messages'][1],dict(role='user',content=row['body']))
            self.assertEqual(packet['options']['num_predict'],32)
            self.assertFalse(packet['stream'] or packet['think'])
        with self.assertRaises(ValueError):
            m.rpc('pull')

    def test_response_shape_and_duplicates(self):
        for invalid in ['{}','{"review":1}','{"review":"false"}','false',
                        '{"review":false,"review":true}','{"review":false,"extra":1}']:
            self.assertIsNone(m.decision(reply(invalid)))
        self.assertIsNone(m.decision(dict(reply(),done=False)))
        self.assertIsNone(m.decision(dict(reply(),done_reason='length')))
        self.assertIs(m.decision(reply()),False)

    def test_wrong_model_or_remote_is_never_eligible(self):
        for key,value in (('digest','other'),('name','other'),('remote_host','offsite'),
                          ('remote_model','untrusted'),('details',{})):
            with self.subTest(field=key), self.assertRaises(ValueError):
                m.check_model({**resident(), key:value})

    def test_opaque_failure_cannot_retry(self):
        with TemporaryDirectory() as tmp:
            meter=m.resources.Meter(Path(tmp),'trial',m.LIMIT,0,[m.TARIFF])
            with patch.object(m,'ready',return_value=4000), patch.object(m,'rpc',side_effect=OSError) as api:
                with self.assertRaises(OSError):
                    m.measure(meter,m.PREP)
                self.assertEqual(meter.audit()['unsettled'],1)
                with self.assertRaises(ValueError):
                    m.measure(meter,m.PREP)
                api.assert_called_once()

    def test_no_labels_until_scoring_and_no_incomplete_pass(self):
        def source_only(name,pin):
            if name!='triage_inputs.json':
                raise AssertionError('label leak')
            return corpus
        corpus=m.inputs()
        with patch.object(m,'ready',return_value=4300), patch.object(m,'rpc',side_effect=emulate), \
            patch.object(m,'sample',return_value=dict(client_rss=100,server_rss=None,worker_rss=None)), \
            patch.object(m,'fixed',side_effect=source_only):
            rows=list(m.run())
        result=m.review(rows)
        self.assertEqual(result['calls_including_prep'],41)
        self.assertEqual(len(result['results']['model']['missed']),20)
        self.assertIs(result['results']['model']['eligible'],False)
        with self.assertRaises(ValueError):
            m.review(rows[:-1])
        for k,v in [('prompt',10),('attempt',2),('request','X'),('id','XX'),('output',100),('model',0)]:
            with self.subTest(field=k),self.assertRaises(ValueError):
                m.review([rows[0],dict(rows[1],**{k:v}),*rows[2:]])

    def test_restart_never_replays_a_known_call_or_discards_charges(self):
        fake=dict(client_rss=100,server_rss=None,worker_rss=None)
        with patch.object(m,'rpc',side_effect=emulate) as api,patch.object(m,'sample',return_value=fake):
            with patch.object(m,'ready',side_effect=[4500,2000,m.LowMemory(1520,1536)]):
                partial=list(m.run())
            self.assertEqual(partial[-1]['next_id'],'K02')
            with self.assertRaises(ValueError):
                m.review(partial)
            with self.assertRaises(ValueError):
                m.check_prefix(partial[:-1])
            with patch.object(m,'ready',return_value=4510):
                rows=list(m.run(partial))
            self.assertEqual(m.review(rows)['segments'],['prep','K02'])
            self.assertEqual(sum(a.args[0]=='chat' for a in api.call_args_list),41)
            self.assertEqual(rows[1:3],partial[1:3])
            partial[-1]['balance']['remaining'][0]+=1
            with self.assertRaisesRegex(ValueError,'incorrect settlement'):
                list(m.run(partial))

    @patch('psutil.process_iter')
    def test_runner_is_included_and_unrelated_process_is_not(self, process_iter):
        from unittest.mock import Mock
        def process(pid,name,rss):
            mock=Mock(info={'name':name},pid=pid)
            mock.name.return_value=name
            mock.memory_info.return_value.rss=rss
            mock.cpu_times.return_value=Mock(user=2.2,system=0.3)
            return mock
        host=process(1,'ollama.exe',42)
        host.children.return_value=[process(2,'llama-server.exe',800),process(3,'other.exe',100)]
        process_iter.return_value=[host,process(4,'llama-server.exe',200)]
        r=m.sample()
        self.assertEqual((r['processes'],r['server_rss'],r['worker_rss']),(2,842,800))


if __name__=='__main__':
    unittest.main()
