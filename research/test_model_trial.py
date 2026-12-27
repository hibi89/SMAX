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
        with patch.object(m,'ready',return_value=4000), patch.object(m,'rpc',side_effect=emulate), \
            patch.object(m,'sample',return_value=dict(client_rss=100,server_rss=None)), \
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


if __name__=='__main__':
    unittest.main()
