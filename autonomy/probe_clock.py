"""Synthetic wall-clock corrections. Never alters the system clock."""
import argparse
from contextlib import closing
from datetime import timedelta
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

BEFORE='73c3c0eea9a2a5f83482ebef0ce9a3c568db6af0'
CASES=('manual_rewind','before_commit','after_renew','second_renew','after_expiry','same_instant')


def inspect_case(name):
    import local
    import policy
    import runtime
    from test_office import Fixture

    test=Fixture()
    test.setUp()
    try:
        a=test.a
        a.activate()
        if name in ('manual_rewind','same_instant'):
            test.now+=timedelta(minutes=15)
            initial=test.now
            a.run()
            a.call('follow',1,id=1,reason='EVIDENCE_CHECK')
            test.now-=timedelta(seconds=120 if name=='manual_rewind' else 0)
            health=a.refresh()['health']
            try:
                a.run('credit')
            except policy.Problem as exc:
                if exc.status!=409 or exc.code!='CLOCK_CHANGED':
                    raise
            incorrect=a.refresh()['counts']['outputs']-1
            test.now=initial+timedelta(minutes=3)
            for _ in range(2):
                a.run('credit')
            phase=test.sql('SELECT phase FROM cases')[0][0]
            count=a.refresh()['counts']['outputs']
            ok=(count==2 and phase=='CLOSED' and
                ((incorrect==0 and health=='CLOCK_CHANGED') if name=='manual_rewind'
                 else (incorrect==1 and health!='CLOCK_CHANGED')))
            result=dict(accepted=incorrect,prior_health=health,phase_after=phase,outputs=count)
        else:
            test.now+=timedelta(minutes=2)
            due=test.now+timedelta(minutes=1)
            a.call('schedule',due=due.strftime('%Y-%m-%dT%H:%M'),consent=True)
            test.now=due
            with closing(local.connect(test.folder)) as db, db:
                db.execute('BEGIN IMMEDIATE')
                ticket,_=runtime.claim_due(db,local,due)
            if ticket is None:
                raise AssertionError('Expected booking')
            renewed=None
            if name in ('after_renew','second_renew'):
                if not runtime.renew(local,test.folder,ticket,lambda:due+timedelta(seconds=20)):
                    raise AssertionError('Expected extension')
            if name in ('second_renew','after_expiry'):
                offset=5 if name=='second_renew' else 60
                renewed=runtime.renew(local,test.folder,ticket,lambda:due+timedelta(seconds=offset))
            if name=='before_commit':
                initial=runtime.prepare
                test.now=due+timedelta(seconds=22)
                def reverse(*args):
                    prepared=initial(*args)
                    test.now-=timedelta(seconds=5)
                    return prepared
                with patch.object(runtime,'prepare',reverse):
                    runtime.execute(local,test.folder,ticket,lambda:test.now,False)
            else:
                test.now=due+timedelta(seconds=8 if name=='after_renew' else 30)
                runtime.execute(local,test.folder,ticket,lambda:test.now,False)
            early=a.refresh()['counts']['outputs']
            prior=test.sql('SELECT state,reason_code FROM run_slot')[0]
            test.now=due+timedelta(seconds=125)
            for _ in range(2):
                test.portal.tick('north')
            confirmed=a.refresh()['counts']['outputs']
            attempts=test.sql('SELECT count(*) FROM run_attempt')[0][0]
            code='EXPIRED' if name=='after_expiry' else 'CLOCK_REVERSED'
            ok=(not renewed and not early and prior==('READY',code) and confirmed==1 and attempts==2)
            result=dict(accepted=early,reason=prior[1],extra_renewal=renewed,outputs=confirmed,attempts=attempts)
        if test.sql('PRAGMA integrity_check')!=[('ok',)] or test.sql('PRAGMA foreign_key_check'):
            raise AssertionError('Database check')
        return dict(case=name,observed='PASS' if ok else 'FAIL',**result)
    finally:
        test.doCleanups()


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--child',action='store_true',help=argparse.SUPPRESS)
    cli.add_argument('--include-original',action='store_true')
    args=cli.parse_args()
    if args.child:
        sys.path.insert(0,str(Path.cwd()))
        for name in CASES:
            print(json.dumps(inspect_case(name),sort_keys=True))
        return 0
    from probe_policy import materialize
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=Path(__file__).parent,text=True).strip()
    ok=True
    for sha in ([BEFORE] if args.include_original and head!=BEFORE else [])+[head]:
        with TemporaryDirectory() as tmp:
            folder=materialize(sha,Path(tmp).resolve())
            child=subprocess.check_output([sys.executable,'-I','-S','-B','-X','utf8',
                   str(Path(__file__).resolve()),'--child'],cwd=folder,timeout=60)
            rows=[json.loads(s) for s in child.splitlines()]
            if [r['case'] for r in rows]!=list(CASES):
                raise ValueError('Missing result')
            for row in rows:
                print(json.dumps(dict(row,sha=sha),sort_keys=True),flush=True)
                if sha==head and row['observed']!='PASS':
                    ok=False
    return 0 if ok else 1


if __name__=='__main__':
    sys.exit(main())
