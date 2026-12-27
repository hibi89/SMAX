"""Recreate the five A24 rehearsals, local restart and 32 shared-slot trials."""
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json

import restore_drill as fixture
import status_limit as quota
import studio
from test_status_limit import status


def measure():
    day=fixture.clock().date()
    with TemporaryDirectory() as scratch, patch('socket.socket',side_effect=RuntimeError('network')) as sock, \
            patch('socket.getaddrinfo',side_effect=RuntimeError('dns')) as dns:
        lab=studio.Studio(scratch,fixture.clock)
        a=fixture.Owner(lab)
        a.approve_new()
        j1=a.run('base')
        a.call('follow',1,id=1,reason='EVIDENCE_CHECK')
        s=a.view()
        p=a.call('overview',view='work')
        yield dict(example=p['panels']['capacity'],same_snapshot=p['snapshot_id']==s['snapshot_id'])
        win=quota.Window(day,1,1024)
        first=win.check(day,s)
        j2=a.run('credit')
        second=win.check(day,a.view())
        before=a.view()
        b=fixture.Owner(studio.Studio(scratch,fixture.clock))
        after=b.view()
        yield dict(first=first,second=second,same_snapshot=before['snapshot_id']==after['snapshot_id'],
                   closed=after['counts']['closed'],outputs=after['counts']['outputs'],
                   amounts=[b.call('read',id=j)['lines'][0]['difference'] for j in (j1,j2)],
                   used=win.used_calls,sockets=sock.call_count,dns=dns.call_count)
        trial=quota.Window(day,60,4096)
        results=[trial.check(day,status(i//10)) for i in range(60)]
        yield dict(sampled=len(results),unchanged=results.count('UNCHANGED'),used=trial.used_calls)
        with ThreadPoolExecutor(2) as pool:
            for i in range(32):
                w=quota.Window(day,10,1200,used_calls=9)
                results=list(pool.map(lambda work:w.check(day,status(1,work)), ('north','south')))
                yield dict(shared=i,results=sorted(results),used=w.used_calls)


if __name__=='__main__':
    for row in measure():
        print(json.dumps(row,sort_keys=True))
