import unittest, copy, tempfile, json
from pathlib import Path
from moa import review, save, load, verify

class Review(unittest.TestCase):
    def setUp(self):
        self.data = load()
        self.base, self.credit, self.lost, self.rewrite, *rest = self.data['snapshots']

    def run_case(self, *batch):
        return review({**self.data,'snapshots':list(batch)})[-1]['lines']

    def test_examples(self):
        expected = json.loads((Path(__file__).resolve().parents[1]/'docs/autonomy/examples/expected.json').read_text())['cases']
        for case in review(self.data):
            a, = case['lines']
            self.assertEqual([a['net'],a['difference'],a['status']],expected[case['id']])
        a, = self.run_case(self.base)
        self.assertEqual((a['due'],a['bill']),(2280000,2400000))
        self.assertEqual([r['id'] for r in a['proof']],['R11','R12','RT1','I11'])

    def test_duplicate(self):
        s=self.base
        s['receipts'].append(s['receipts'][0].copy())
        self.assertEqual(self.run_case(s,s)[0]['net'],95)
        s['receipts'][-1]['qty']=7
        a=self.run_case(s)[0]
        self.assertEqual(a['status'],'HOLD_CONFLICT')
        self.assertIsNone(a['difference'])
        self.assertEqual(len(a['proof']),5)

    def test_validation(self):
        for k,v in [('qty',True),('qty',-4),('qty','2'),('qty',2.5),('sku','X'),('line','003'),('unit_price',4),('returns','R11'),('currency','USD')]:
            s=copy.deepcopy(self.base)
            s['receipts'][0][k]=v
            before=copy.deepcopy(s)
            self.assertIsNone(self.run_case(s)[0]['difference'], k)
            self.assertEqual(s,before)
        self.credit['invoices'] += [dict(self.credit['invoices'][1],id='X',qty=96)]
        self.assertIsNone(self.run_case(self.base,self.credit)[0]['difference'])

    def test_move(self):
        s=self.base
        s['orders'].append(dict(s['orders'][0],id='PO2'))
        t=copy.deepcopy(s)
        t.update(id='MOVE',previous=s['id'],revision=2)
        t['receipts'][0]['order']='PO2'
        lines=self.run_case(s,t)
        self.assertEqual([x['difference'] for x in lines],[1560000,-1440000])
        self.assertTrue(all(x['status']=='HOLD_REVISION' for x in lines))

    def test_cancel(self):
        t=dict(self.base,id='CANCEL',previous='CREDIT',revision=3)
        a,=self.run_case(self.base,self.credit,t,t)
        self.assertEqual(a['history'],['WAIT_CREDIT','RECONCILED','REOPENED'])
        self.assertIn('C1',a['changed'])
        self.assertEqual(a['difference'],120000)

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            result=review(self.data)
            for _ in range(2):
                save(p,self.data)
                self.assertEqual(verify(p),result)
            (p/'review.json').write_text('[]')
            with self.assertRaises(ValueError): verify(p)

if __name__=='__main__': unittest.main()
