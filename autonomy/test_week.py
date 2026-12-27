"""Seven synthetic KST days. No HTTP client, DNS or model is required."""
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import socket
import unittest

import closings
import studio
from test_office import Client,Fixture


class OfflineWeek(Fixture):
    def test_offline_restart_seven_days(self):
        history=[]
        with patch.object(socket.socket,'connect',side_effect=AssertionError('outbound')) as network, \
             patch.object(socket,'getaddrinfo',side_effect=AssertionError('name lookup')) as dns:
            for offset in range(7):
                if offset:
                    self.now+=timedelta(days=1)
                    self.portal=studio.Studio(self.root,lambda:self.now)
                    self.a=Client(self.portal,self.portal.initial)
                a=self.a
                a.n=offset*1000
                if not offset:
                    a.activate()
                    b=self.client('south','owner')
                    state=b.call('market.refresh',1,scenario='valid')
                    b.call('market.adopt',state['revision'],ref='lab.settlement@1')
                    for verb in ('simulate','request','approve'):
                        b.transition(verb)
                    b.call('market.refresh',state['revision'],scenario='offline')
                    b.run()
                if offset==3:
                    a.transition('revoke')
                    a.activate(source='custom',goal='정산 차이 검토',title='주간 경리',confirmation=True)
                self.assertEqual(a.refresh()['state'],'ACTIVE')
                job=a.run('base' if not offset%2 else 'credit',period='2026-12')
                if offset==0:
                    a.call('follow',1,id=1,reason='EVIDENCE_CHECK')
                a.call('source.sample',0,scenario=('empty' if offset==1 else 'missing' if offset==2 else 'normal'))
                snap=a.call('briefing')
                self.assertEqual(snap['counts'],a.refresh()['counts'])
                self.assertEqual(snap['snapshot_id'],a.state['snapshot_id'])
                if offset==3:
                    self.assertEqual(snap['prior_gaps'],['branch'])
                receipt=a.call('close',0,day=snap['day'],snapshot_id=snap['snapshot_id'])
                doc=a.call('close.read',id=receipt['id'])
                self.assertEqual(doc['fee_krw'],0)
                self.assertEqual(doc['runs'][-1]['job_id'],job)
                history.append((doc['day'],doc['counts']['outputs']))
                trial=a.call('practice.list')
                a.call('practice.submit',trial['revision'],lesson=1,answer='resolve',reason='credit')
                if offset>=2:
                    b=self.client('south','owner',actor='south-read')
                    self.assertEqual(b.grant()['state'],'BLOCKED')
                    self.assertEqual(b.refresh()['counts']['incidents'],1)
                    self.fail_as(403,lambda:b.run())
            self.assertEqual(len(set(d for d,n in history)),7)
            self.assertEqual([n for d,n in history],list(range(1,8)))
            summary=a.call('weekly')
            self.assertEqual(summary['closed_days'],7)
            self.assertEqual(summary['timed_days'],0)
            self.assertEqual(summary['unique_cases'],1)
            self.assertEqual(summary['partial_days'],[history[2][0]])
            self.assertEqual(a.state['counts']['outputs'],7)
            self.assertEqual(self.sql('SELECT count(*) FROM market_snapshot'),[(0,)])
            self.assertEqual(self.sql('SELECT count(*) FROM proposal'),[(0,)])
            self.assertEqual(len(a.call('practice.list')['attempts']),7)
            self.assertFalse(any('upload' in p.name.lower() for p in self.root.rglob('*')))
            network.assert_not_called()
            dns.assert_not_called()
        # Reconnect by opening a new local session. It must not start an uploader.
        with patch.object(socket.socket,'connect',side_effect=AssertionError('unexpected transfer')) as network:
            other=studio.Studio(self.root,lambda:self.now)
            user=Client(other,other.initial)
            self.assertEqual(user.call('weekly'),summary)
            self.assertEqual(user.refresh()['counts']['outputs'],7)
            network.assert_not_called()


if __name__=='__main__':
    unittest.main()
