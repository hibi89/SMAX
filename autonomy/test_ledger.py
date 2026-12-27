"""A01–07. Public synthetic acceptance plus a separate integer oracle.

The oracle receives rows, not calculated totals or expected.json. These are
author tests; running a distinct implementation is not a second-person audit.
"""
from contextlib import closing
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
import csv
import io
import json
import random
import tempfile
import unittest

import local
import moa
from probe_runtime import approve


def invoice_oracle(text):
    cells = {}
    for row in list(csv.reader(io.StringIO(text)))[1:]:
        if not row:
            continue
        kind, key, po, line, sku, unit, qty, rate, parent = row
        by_doc = cells.setdefault((po, line), {})
        if key in by_doc and by_doc[key] != row:
            raise ValueError('two values for one document')
        by_doc[key] = row
    out = {}
    for key, records in cells.items():
        goods = charge = Decimal(0)
        for row in records.values():
            kind, doc, po, line, sku, unit, qty, rate, parent = row
            if kind == '발주':
                price = Decimal(rate)
            elif kind in ('반품', '입고'):
                goods += Decimal(qty) * (-1 if parent else 1)
            else:
                charge += Decimal(qty) * Decimal(rate) * (-1 if parent else 1)
        out[key] = tuple(map(int, (goods, goods * price, charge, charge - goods * price)))
    return out


class Ledger(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.rev, _ = approve(self.root, False)

    def call(self, action, **fields):
        return local.transact(self.root, dict(action=action, rev=self.rev,
                                              version=local.VERSION, **fields))

    def submit(self, text, period='2026-12'):
        reply = self.call('run', mode='file', period=period, text=text)
        job = self.call('read', id=reply['selected'])
        self.assertEqual(job['payments'], 0)
        self.assertEqual({(l['order'], l['line']): tuple(l[k] for k in
                          ('net', 'due', 'bill', 'difference')) for l in job['lines']},
                         invoice_oracle(text))
        return reply, job

    def watch(self):
        state, _ = self.submit(local.SAMPLE)
        item, = state['night']['items']
        self.call('follow', id=item['id'])

    def test_a01_totals_and_reopen(self):
        receipt, job = self.submit(local.SAMPLE)
        line, = job['lines']
        self.assertEqual((line['net'], line['due'], line['bill'], line['difference']),
                         (95, 2280000, 2400000, 120000))
        self.assertEqual({r['id'] for r in line['proof']}, {'RT1', 'I11', 'R11', 'R12'})
        self.assertEqual(self.call('read', id=receipt['selected']), job)

    def test_a01_perturbed_ids_rates_order_and_period(self):
        rng = random.Random(317)
        for i in range(12):
            text = local.SAMPLE.replace('24000', str(rng.randrange(3, 900000)))
            text = text.replace('EA,5,', 'EA,' + str(rng.randrange(1, 40)) + ',')
            text = text.replace('P100', f'Order{i}').replace('R12', f'ref{i}')
            header, *rows = text.splitlines()
            rng.shuffle(rows)
            self.submit('\n'.join([header] + rows), f'2027-{i+1:02}')

    def test_a02_duplicate_and_conflict(self):
        state, first = self.submit(local.SAMPLE)
        self.assertEqual(first, self.submit(local.SAMPLE)[1])
        duplicate = local.SAMPLE + local.SAMPLE.splitlines()[2]
        self.assertEqual(first, self.submit(duplicate)[1])
        with self.assertRaises(ValueError):
            self.submit(duplicate.replace('60,24000,\n', '61,24000,\n'))
        self.assertEqual(len(self.call('state')['jobs']), 1)
        self.assertEqual(self.call('read', id=state['selected']), first)

    def test_a03_unusable_is_not_zero(self):
        for old, new in [('EA', 'KG'), ('EA,100,', 'EA,1.5,'), ('A,EA,60,', 'B,EA,60,'),
                         ('EA,5,24000,R12', 'EA,41,24000,R12')]:
            s = local.SAMPLE.replace(old, new)
            before = s.encode()
            with self.assertRaises(ValueError):
                self.submit(s)
            self.assertEqual(before, s.encode())
        self.assertEqual(self.call('state')['jobs'], [])

    def test_a04_a07_cancel_reapply(self):
        self.watch()
        credit = local.SAMPLE + '감액,C1,P100,1,부품A,EA,5,24000,I11'
        closed, job = self.submit(credit)
        self.assertEqual(closed['night']['cases'][0]['phase'], 'CLOSED')
        self.assertEqual(job['lines'][0]['difference'], 0)
        self.assertEqual(self.submit(credit)[1], job)
        for text, phase in [(local.SAMPLE, 'OPEN'), (credit, 'CLOSED')]:
            fresh, _ = self.submit(text)
            row, = fresh['night']['cases']
            self.assertEqual(row['phase'], phase)
        self.assertEqual([h['phase'] for h in row['history']],
                         ['OPEN', 'TRACKING', 'CLOSED', 'OPEN', 'CLOSED'])
        self.assertEqual(row['history'][3]['reason'], 'REOPENED')
        self.assertEqual(len(fresh['jobs']), 4)

    def test_a05_two_false_zeros(self):
        self.watch()
        removed = '\n'.join(r for r in local.SAMPLE.splitlines() if not r.startswith('반품,'))
        rewritten = local.SAMPLE.replace('청구,I11,P100,1,부품A,EA,100,', '청구,I11,P100,1,부품A,EA,95,')
        for text, code in [(removed, 'HOLD_EVIDENCE'), (rewritten, 'HOLD_REVISION')]:
            state, _ = self.submit(text)
            item, = state['night']['items']
            self.assertEqual((item['amount'], item['reason']), (0, code))

    def test_a06_no_netting(self):
        both = local.SAMPLE + '\n'.join(['발주,P200,P200,1,부품A,EA,100,24000,',
                                        '입고,R21,P200,1,부품A,EA,20,24000,',
                                        '청구,I21,P200,1,부품A,EA,20,24000,'])
        initial = self.submit(both)[1]
        moved = self.submit(both.replace('R11,P100', 'R11,P200'))[1]
        self.assertEqual(sum(l['difference'] for l in initial['lines']),
                         sum(l['difference'] for l in moved['lines']))
        self.assertEqual(sorted(l['difference'] for l in moved['lines']), [-1440000, 1560000])

    def test_receipt_metadata_is_bound_to_reopened_ledger(self):
        data = deepcopy(moa.load())
        expected = moa.save(self.root, data)
        path = self.root / 'receipt.json'
        raw = json.loads(path.read_bytes())
        for key, value in [('payments', 1), ('period', '1999-12'), ('workspace', 'OTHER'),
                           ('created', ''), ('run', '0'*64)]:
            with self.subTest(key=key):
                path.write_text(json.dumps(dict(raw, **{key: value})), encoding='utf8')
                with self.assertRaises(ValueError):
                    moa.verify(self.root)
        path.write_text(json.dumps(raw), encoding='utf8')
        self.assertEqual(moa.verify(self.root), expected)

    def test_formula_like_ledger_cells_never_become_review_artifacts(self):
        # A15. The Studio exports JSON. The original standalone CSV ingestion
        # must also refuse formula-shaped values before producing a review.
        _,original=self.submit(local.SAMPLE)
        for value in ('=1+1',' +2','\t-9','@SUM(A1)'):
            for cell in ('P100','RT1','부품A','24000',',R12\n'):
                with self.subTest(value=value,cell=cell):
                    ledger=local.SAMPLE.replace(cell,value if cell!=',R12\n' else ','+value+'\n')
                    self.assertNotEqual(ledger,local.SAMPLE)
                    with self.assertRaises(ValueError):
                        self.call('run',mode='file',period='2026-12',text=ledger)
        with closing(local.connect(self.root)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM jobs').fetchone()[0],1)
            self.assertEqual(db.execute('SELECT count(*) FROM case_log').fetchone()[0],1)
            self.assertEqual(local.read_job(db,original['id']),original)
            raw=' '.join(str(tuple(r)) for r in db.execute('SELECT * FROM run_event'))
            self.assertNotIn('SUM(A1)',raw)
            self.assertNotIn('=1+1',raw)

    def test_db_reopen_integrity(self):
        self.submit(local.SAMPLE)
        with closing(local.connect(self.root)) as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')


if __name__ == '__main__':
    unittest.main()
