from unittest.mock import patch
import unittest

import intent_trial as t


class Triage(unittest.TestCase):
    def test_paired_order_disjoint_bodies_and_no_labels(self):
        real=t.trial.fixed
        def guarded(path,pin):
            self.assertNotIn('label',path)
            return real(path,pin)
        with patch.object(t.trial,'fixed',side_effect=guarded):
            old={r['body'] for _,r,w in t.plan('reference') if not w}
            rows=list(t.plan('transfer'))
        self.assertEqual(len(rows),130)
        current={r['body'] for _,r,w in rows if not w}
        self.assertEqual(len(current),64)
        self.assertFalse(old.intersection(current))
        for i in range(2,130,2):
            a,b=rows[i:i+2]
            self.assertEqual(a[1]['body'],b[1]['body'])
            self.assertEqual(a[0],'binary' if i%4 else 'intent')
            self.assertNotEqual(a[0],b[0])
            self.assertEqual(t.packet(a[1])['messages'][1]['content'],a[1]['body'])
            self.assertNotIn('tools',t.packet(b[1]))
        labels=real('transfer_labels.json',t.R_LABEL)
        self.assertEqual(sum(labels.values()),32)

    def test_only_info_can_skip_a_review(self):
        for choice in (*t.CHOICES,None):
            row=dict(rule=False,gate='UNSURE',model=choice,rule_ns=1,gate_ns=2,model_ns=300)
            methods={name:(value,n) for name,value,ns,n in t.candidates(row)}
            self.assertEqual(methods['intent'][0],choice!='INFO')
            self.assertEqual(methods['combined'][0],choice!='INFO')
            self.assertTrue(methods['conservative'][0])
            row['gate']='PRIORITY'
            self.assertEqual(list(t.candidates(row))[-1],('combined',True,2,0))

    def test_schema_does_not_turn_truncation_into_success(self):
        for body in ('{"route":"INFO","route":"CHANGE"}','{"route":false}','{"route":"OTHER"}',
                     '{"route":"INFO","answer":"ok"}'):
            self.assertIsNone(t.intention(dict(done=True,done_reason='stop',message=dict(content=body))))
        self.assertIsNone(t.intention(dict(done=True,done_reason='length',message=dict(content='{"route":"INFO"}'))))
        self.assertEqual(t.intention(dict(done=True,done_reason='stop',message=dict(content='{"route":"INFO"}'))),'INFO')

    def test_admission_fails_when_device_flags_change(self):
        meta=dict(device='Vulkan1',backend='llama-local-gpu',offloaded=26,
                  runtime_flags='wrong',blob=t.gpu.WEIGHTS)
        with self.assertRaises(ValueError):
            t.validate([meta,{}])


if __name__=='__main__':
    unittest.main()
