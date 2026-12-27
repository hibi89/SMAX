"""Device adapter boundaries. No hardware or local server required."""
import os
from pathlib import Path
from unittest.mock import patch
import unittest
import device_trial as gpu


class Device(unittest.TestCase):
    def test_compute_failure_beats_healthy_listener(self):
        for record in ('failed to compute graph, compute status: -1',
                       'graph_compute: operation failed with error -1',
                       'llama_process() failed: -3'):
            with self.subTest(record=record),self.assertRaisesRegex(ValueError,'startup graph'):
                gpu.validate_warmup(record+'\nserver is listening')
        gpu.validate_warmup('model loaded\nserver is listening')

    def test_fixed_layer_profiles(self):
        self.assertEqual(gpu.flags(26),gpu.CHILD_BASE)
        changed=[(x,y) for x,y in zip(gpu.flags(26),gpu.flags(37)) if x!=y]
        self.assertEqual(changed,[('26','37')])
        with self.assertRaises(ValueError):
            gpu.flags(52)

    def test_only_the_pinned_corpus_and_schema_are_sent(self):
        for row in [gpu.trial.PREP,*gpu.trial.inputs()]:
            packet=gpu.packet(row)
            expected=gpu.trial.request(row)
            self.assertEqual(packet['messages'],expected['messages'])
            self.assertEqual(packet['response_format']['json_schema']['schema'],expected['format'])
            self.assertEqual(packet['max_tokens'],gpu.trial.OPTIONS['num_predict'])
            self.assertNotIn('tools',packet)
            self.assertNotIn('id',packet)
            self.assertEqual(packet['model'],gpu.ALIAS)

    def test_resource_cutoffs(self):
        guard=dict(gpu_name='NVIDIA GeForce GTX 1050 Ti',gpu_total_mib=4096,gpu_free_mib=3200,
                   free_mib_before=3200,gpu_c=45)
        gpu.check_limits(guard,True)
        gpu.check_limits(dict(guard,free_mib_before=1536,gpu_free_mib=384))
        for field,value in (('gpu_c',83),('free_mib_before',1535),('gpu_free_mib',383),
                            ('gpu_name','unknown')):
            with self.subTest(field=field), self.assertRaises(ValueError):
                gpu.check_limits(dict(guard,**{field:value}))
        with self.assertRaises(ValueError):
            gpu.check_limits(dict(guard,free_mib_before=3060),True)

    def test_unexpected_tool_or_mismatched_usage(self):
        item={'message':{'content':'{"review":true}'},'finish_reason':'stop'}
        good=dict(model=gpu.ALIAS,choices=[item],
                  usage=dict(total_tokens=100,prompt_tokens=93,completion_tokens=7))
        self.assertEqual(gpu.parse(good),(True,93,7))
        self.assertIsNone(gpu.parse(dict(good,choices=[dict(item,finish_reason='length')]))[0])
        with self.assertRaises(ValueError):
            gpu.parse(dict(good,usage=dict(good['usage'],completion_tokens=9)))
        with self.assertRaises(ValueError):
            gpu.parse(dict(good,choices=[{'message':{'tool_calls':[{}]}}]))

    @patch.dict(os.environ,{'SystemRoot':'windows','LLAMA_ARG_PORT':'invalid','HTTP_PROXY':'offsite'})
    def test_minimal_child_environment(self):
        root=Path('temporary')
        child=gpu.environment(root/'runtime',root/'backend'/'library',root)
        for key in ('LLAMA_ARG_PORT','HTTP_PROXY','OLLAMA_HOST'):
            self.assertNotIn(key,child)
        self.assertEqual(gpu.CHILD_BASE[gpu.CHILD_BASE.index('--host')+1],'127.0.0.1')
        for option in ('--no-slots','--offline','--no-webui'):
            self.assertIn(option,gpu.CHILD_BASE)


if __name__=='__main__':
    unittest.main()
