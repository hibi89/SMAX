"""Desk scope, a repeatable reader, and independence from other partitions."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch
import json
import unittest

import local
import readmodel
from test_office import Fixture


class Desk(Fixture):
    def test_original_overview_and_each_exact_projection(self):
        a=self.a
        a.activate()
        a.run()
        original=a.refresh()
        self.assertNotIn('panels',original)
        for page,specific in [('desk',{}),('market',{'market':'market.list'}),
                              ('reports',{'week':'weekly','closes':'close.list'}),
                              ('industry',{'industry':'industry.list'}),
                              ('improve',{'fixture':'inquiry.summary'})]:
            with self.subTest(page=page):
                with patch.object(local,'connect',wraps=local.connect) as opened, \
                     patch.object(readmodel,'overview',wraps=readmodel.overview) as summary:
                    material=a.call('overview',view=page)
                    self.assertEqual(opened.call_count,1)
                    self.assertEqual(summary.call_count,1)
                panels=material.pop('panels')
                self.assertEqual(material,original)
                parts=dict(grants='grant.list',bora='proposal.list',brief='briefing',**specific)
                self.assertEqual(set(panels),set(parts))
                for k,action in parts.items():
                    expected=a.call(action)
                    self.assertEqual(panels[k],expected['items'] if k in ('grants','closes') else expected)
        self.assertFalse((self.folder.parent/'practice-demo.sqlite3').exists())
        self.assertFalse((self.folder.parent/'team-research.sqlite3').exists())

    def test_per_panel_permissions_no_cross_workspace_and_no_mutation(self):
        self.a.activate()
        self.a.run()
        for role in ('moa','bora','observer'):
            client=self.client(role=role)
            self.fail_as(403,lambda:client.call('overview',view='desk'))
            self.assertNotIn('panels',client.refresh())
        south=self.client(workspace='south')
        self.fail_as(403,lambda:south.send(dict(action='overview',view='reports',
                                               scope_ref=self.a.state['scope_ref'])))
        other=south.call('overview',view='reports')
        self.assertEqual(other['counts']['pending'],0)
        self.assertNotIn('P100',json.dumps(other))
        before=self.sql('SELECT count(*) FROM command_receipt')
        for v in ('approve','history',None,['read'],{'action':'run'}):
            self.fail_as(422,lambda:self.a.call('overview',view=v))
        self.fail_as(422,lambda:self.a.call('overview',view='reports',actions=['run']))
        self.assertEqual(before,self.sql('SELECT count(*) FROM command_receipt'))

    def test_other_writer_can_commit_but_cannot_split_briefing_and_home(self):
        a=self.a
        a.activate()
        a.run()
        reader=self.client()
        opened=Event()
        release=Event()
        real=readmodel.overview
        def suspend(db,session,version,at):
            obj=real(db,session,version,at)
            if session.actor=='reviewer-north':
                opened.set()
                if not release.wait(8):
                    raise AssertionError('missing writer')
            return obj
        with ThreadPoolExecutor(1) as pool,patch.object(readmodel,'overview',suspend):
            future=pool.submit(reader.call,'overview',view='reports')
            try:
                self.assertTrue(opened.wait(8))
                a.call('follow',1,id=1,reason='EVIDENCE_CHECK')
                self.assertEqual(a.state['counts']['tracking'],1)
            finally:
                release.set()
            report=future.result(timeout=10)
        self.assertEqual(report['counts']['pending'],1)
        panels=report['panels']
        self.assertEqual(panels['brief']['counts'],report['counts'])
        self.assertEqual(panels['brief']['changes'][0]['phase'],'OPEN')
        for key in ('brief','week'):
            self.assertEqual(panels[key]['snapshot_id'],report['snapshot_id'])
            self.assertEqual(panels[key]['as_of_utc'],report['as_of_utc'])
        new=reader.call('overview',view='reports')
        self.assertNotEqual(new['snapshot_id'],report['snapshot_id'])
        self.assertEqual(new['panels']['brief']['changes'][0]['phase'],'TRACKING')
        self.assertEqual(new['counts']['pending'],0)


if __name__=='__main__':
    unittest.main()
