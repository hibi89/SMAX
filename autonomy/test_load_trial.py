"""Check the measurement boundary and reject incomplete rows."""
from copy import deepcopy
import unittest

import load_trial
import load_worker


class Evidence(unittest.TestCase):
    def test_rank_order_and_design(self):
        self.assertEqual(load_trial.percentile([10**6*i for i in range(1,21)],.95),19)
        self.assertEqual(load_trial.percentile([3_000_000,1_000_000],.5),1)
        groups=list(load_trial.configs())
        self.assertEqual(len(groups),72)
        self.assertEqual(sum(g['count'] for g in groups),7200)
        for i in range(0,72,2):
            a,b=groups[i:i+2]
            self.assertEqual(set((a.pop('variant'),b.pop('variant'))),{'new','old'})
            self.assertEqual(a,b)

    def test_disjoint_inputs_and_repeatability(self):
        rows=load_worker.inputs(50,0,100)
        self.assertEqual(rows,load_worker.inputs(50,0,100))
        self.assertNotEqual(rows,load_worker.inputs(50,1,100))
        self.assertEqual(len({r['period'] for r in rows}),100)
        self.assertEqual(len({r['po'] for r in rows}),100)
        self.assertEqual(len({r['workspace'] for r in rows}),50)

    def test_invalid_probe_must_fail(self):
        items=[dict(type='experiment',baseline=load_trial.BASE,candidate='e'*40,seed=71007,
                    smoke=True,version=1)]
        for number,config in enumerate(load_trial.configs(True)):
            items.append(dict(type='batch',batch=number,counts=10,rejected=0,peak_slots=1,
                 min_free_ram=2**32,min_free_disk=2**33,sample_n=10,sample_target_ms=25,
                 wall_ns=100,cpu_ns=60,parent_cpu_ns=80,combined_peak=100,worker_peak=90,
                 read_bytes=1,write_bytes=2,**config))
            for j in range(-1,10):
                k=max(j,0)
                items.append(dict(type='job',batch=number,warmup=j<0,key='j%03d'%k,
                    order=k+1,workspace='w%02d'%(k%config['employees']),code='OK',verified=True,calls=1,
                    model_calls=0,priority=1,input_id=str(k),queue_ns=1,startup_ns=1,claim_ns=1,
                    compute_ns=1,save_ns=1,commit_ns=1,confirmed_ns=6,elapsed_ns=7,worker_ns=5))
        self.assertEqual(load_trial.verify(items)['jobs'],80)
        for idx,props in [(2,dict(calls=2)),(3,dict(verified=False)),(1,dict(min_free_ram=1)),
                          (4,dict(confirmed_ns=1)),(4,dict(workspace='w88')),(3,dict(input_id='swapped'))]:
            corrupted=deepcopy(items)
            corrupted[idx].update(props)
            with self.assertRaises(ValueError):
                load_trial.verify(corrupted)
        with self.assertRaises(ValueError):
            load_trial.verify(items[:-1])


if __name__=='__main__':
    unittest.main()
