from copy import deepcopy
from pathlib import Path
import json
import random
import sqlite3
import subprocess
import unittest
from unittest.mock import patch

from test_office import Fixture
import industry as ind


class Checks(unittest.TestCase):
    def run_case(self,name,**values):
        data=ind.fixture(name)
        data['source'].update(values)
        before=deepcopy(data)
        doc=ind.run(data)
        self.assertEqual(data,before)
        self.assertEqual(doc['external_actions'],0)
        return doc

    def test_stock_explicit_null_limits_and_price(self):
        data=self.run_case('short')
        self.assertEqual(data['state'],'DRAFT_REVIEW')
        self.assertEqual(data['result']['draft_krw'],96000)
        self.assertEqual(self.run_case('short',confirmed_inbound=0)['result']['shortage'],10)
        self.assertEqual(self.run_case('short',confirmed_inbound=None)['result'],{})
        self.assertEqual(self.run_case('short',demand=14)['state'],'NO_DRAFT')
        self.assertEqual(self.run_case('short',reserved=13)['state'],'HOLD')
        self.assertEqual(self.run_case('short',min_purchase=5)['result']['uncovered'],4)
        self.assertEqual(self.run_case('price')['reason'],'PRICE_CHANGED')
        for n in (True,1.0,'2',-1,1_000_000_000):
            self.assertEqual(self.run_case('short',reserved=n)['reason'],'INVALID_EVIDENCE')
        self.assertEqual(self.run_case('short',unit_price_krw=100_000_000,quoted_price_krw=100_000_000,
                                       demand=100_000_000)['reason'],'INVALID_EVIDENCE')

    def test_altered_numbers_match_separate_existing_node_engine(self):
        # The existing local module is tested as a second implementation.
        # No credentials, network or cloud service is used.
        rng=random.Random(3841)
        points=[(5,18,100000),(6,18,100000),(5,13,100000)]
        for _ in range(27):
            points.append((rng.randint(0,10),rng.randint(6,24),rng.randint(0,200000)))
        source="""import {parseBundle,assess,demos} from './cloud/stock.mjs'
import {readFileSync} from 'node:fs'
const rows=JSON.parse(readFileSync(0,'utf8')).map(([incoming,demand,budget])=>{
 const bundle=parseBundle(demos.ready)
 Object.assign([...bundle.stocks.values()][0],{incoming,demand,budget})
 const [r]=assess(bundle)
 if(r.issues.length)throw Error('invalid baseline')
 return [r.available,r.need,r.full,r.qty,r.cost]
})
console.log(JSON.stringify(rows))"""
        proc=subprocess.run(['node','--input-type=module','-e',source],
                    cwd=Path(__file__).resolve().parents[1],input=json.dumps(points),
                    capture_output=True,encoding='utf-8',timeout=12,check=True)
        expected=json.loads(proc.stdout)
        self.assertEqual(len(expected),30)
        for (incoming,demand,budget),baseline in zip(points,expected):
            doc=self.run_case('short',confirmed_inbound=incoming,demand=demand,budget_krw=budget)
            r=doc['result']
            self.assertEqual([r.get(k,0) for k in ('available','shortage','draft_krw',
                              'alternative','alternative_krw')],baseline)

    def test_claim_revoked_or_changed(self):
        self.assertEqual(self.run_case('item')['result']['draft'],'라벤더색 노트 3권 묶음')
        for key,patches in [('unproven',{}),('item',dict(sku='DEMO-B')),('item',dict(proof=None)),
                            ('item',dict(claim='승인받지 않은 문구'))]:
            doc=self.run_case(key,**patches)
            self.assertEqual(doc['state'],'HOLD')
            self.assertNotIn('draft',doc['result'])

    def test_branch_null_vs_empty_and_date(self):
        self.assertEqual(self.run_case('missing')['result']['missing'],['B'])
        self.assertIsNone(self.run_case('missing')['result']['total_krw'])
        self.assertEqual(self.run_case('zero')['result']['total_krw'],15500)
        self.assertEqual(self.run_case('late')['reason'],'PERIOD_OR_BRANCH')
        rows=ind.fixture('zero')['source']['entries']
        rows[1]['sales']=None
        self.assertIsNone(self.run_case('zero',entries=rows)['result']['total_krw'])
        rows.append(dict(rows[1],id='Z03',sales=[]))
        self.assertEqual(self.run_case('zero',entries=rows)['reason'],'PERIOD_OR_BRANCH')

    def test_overlap_half_open_timezone_and_reordering(self):
        bookings=ind.fixture('double')['source']['bookings'][::-1]
        self.assertEqual(self.run_case('double',bookings=bookings)['result']['conflicts'],[['R1','R2']])
        self.assertEqual(self.run_case('boundary')['state'],'CHECKED')
        self.assertEqual(self.run_case('no_zone')['state'],'HOLD')
        bookings.append(deepcopy(bookings[0]))
        self.assertEqual(self.run_case('double',bookings=bookings)['reason'],'INVALID_EVIDENCE')

    def test_office_original_locations_and_unknowns(self):
        self.assertEqual(self.run_case('quote')['result']['unanswered'],['Q2'])
        self.assertEqual(self.run_case('conflict')['result'],dict(row='T21',quote='Q1'))
        self.assertEqual(self.run_case('unknown')['result']['unknown'],['F2'])
        self.assertEqual(self.run_case('expires')['result']['upcoming'],[dict(id='F1',days=5)])
        self.assertEqual(self.run_case('field')['result']['defects'],[dict(row='I2',field='unit')])
        self.assertEqual(self.run_case('complete')['state'],'CHECKED')
        doc=self.run_case('complete',required=['sku'])
        self.assertEqual(doc['state'],'HOLD')


class Integration(Fixture):
    def test_scope_replay_immutable_and_no_orders(self):
        a=self.a
        keys=a.call('industry.list')['items']
        self.assertEqual(len(keys),18)
        self.assertEqual(len({k['role'] for k in keys}),7)
        for k in keys:
            form=a.form('industry.check',scenario=k['key'])
            first=a.send(form)
            self.assertEqual(a.send(form),first)
            second=a.call('industry.check',scenario=k['key'])
            self.assertEqual((second['id'],second['reused']),(first['id'],True))
            report=a.call('industry.read',id=first['id'])
            self.assertEqual(report['source'],ind.fixture(k['key'])['source'])
            self.assertEqual(report['external_actions'],0)
        self.assertEqual(len(a.call('industry.list')['history']),18)
        self.assertEqual(a.refresh()['counts']['outputs'],0)
        self.assertEqual(self.sql('SELECT count(*) FROM queue'),[(0,)])
        self.assertEqual(self.sql('SELECT count(*) FROM delegation'),[(0,)])
        self.fail_as(403,lambda:self.client('south').call('industry.read',id=1))
        self.fail_as(403,lambda:self.client().call('industry.check',scenario='short'))
        self.fail_as(422,lambda:a.call('industry.check',scenario='place_order'))
        self.fail_as(422,lambda:a.call('industry.check',scenario='short',role_name='other'))
        with self.assertRaises(sqlite3.IntegrityError):
            self.sql("UPDATE industry_report SET body='{}'")

    def test_source_changes_before_write(self):
        valid=ind.fixture('short')
        changed=deepcopy(valid)
        changed['source']['reserved']=1
        with patch.object(ind,'fixture',side_effect=[valid,changed]):
            self.fail_as(409,lambda:self.a.call('industry.check',scenario='short'),'SOURCE_CHANGED')
        self.assertEqual(self.sql('SELECT count(*) FROM industry_report'),[(0,)])
        self.assertEqual(self.sql('SELECT count(*) FROM command_receipt'),[(0,)])


if __name__=='__main__':
    unittest.main()
