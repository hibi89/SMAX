"""A02/A04/A07/A09/A11. Reproduce a late credit on separate trusted SMAX checkouts.

    python -B -X utf8 probe_supersession.py --include-original

Each case gets its own disposable company. Pausing local.compute is a barrier,
not a timeout benchmark. No live data, scheduler or HTTP server is used.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

BEFORE='08549645749bc9d7296af676378f4dc01482ceff'
CASES={
    # phase, outputs after competing work, outputs after retry, delayed caller, retry
    'new_base':('TRACKING',1,1,'fenced','blocked'),
    'new_lost':('OPEN',2,2,'fenced','blocked'),
    'same_credit':('CLOSED',2,2,'ok','same'),
    'receipt_only':('CLOSED',2,2,'ok','same'),
    'different_period':('CLOSED',3,3,'ok','same'),
    'newer_booking':('TRACKING',2,2,'fenced','blocked'),
    'older_booking':('CLOSED',3,3,'ok','same'),
    'old_catchup':('CLOSED',3,3,'ok','same'),
}


def sample(case):
    import local
    import policy
    import runtime
    from test_office import Fixture

    test=Fixture()
    test.setUp()
    try:
        a=test.a
        a.activate()
        initial=a.form('run',mode='sample',period='2026-12',scenario='base')
        first=a.send(initial)
        a.call('follow',1,id=1,reason='EVIDENCE_CHECK')
        if case in ('newer_booking','older_booking','old_catchup'):
            when=(test.now+timedelta(minutes=3)).strftime('%Y-%m-%dT%H:%M')
            a.call('schedule',due=when,consent=True)
            test.now+=timedelta(seconds=169 if case=='newer_booking' else 185)
        entered,finish=Event(),Event()
        original=local.compute

        def wait_for_revision(text):
            entered.set()
            if not finish.wait(15):
                raise TimeoutError('Missing competing input')
            return original(text)

        credit=a.form('run',mode='sample',period='2026-12',scenario='credit')
        if case=='old_catchup':
            saved=a.send(credit)
            test.now+=timedelta(seconds=4)
            test.portal.tick('north')
            late='ok'
        else:
            with ThreadPoolExecutor(1) as pool:
                try:
                    with patch.object(local,'compute',wait_for_revision):
                        delayed=pool.submit(a.send,credit)
                        if not entered.wait(8):
                            raise TimeoutError('Missing calculation')
                    test.now+=timedelta(seconds=15)
                    if case=='receipt_only':
                        if a.send(initial)!=first:
                            raise ValueError('Receipt changed')
                    elif case=='different_period':
                        a.run(period='2027-01')
                    elif case in ('newer_booking','older_booking'):
                        test.portal.tick('north')
                    else:
                        a.run({'new_base':'base','new_lost':'lost','same_credit':'credit'}[case])
                finally:
                    finish.set()
                try:
                    saved=delayed.result(8)
                    late='ok'
                except runtime.Fenced:
                    saved=None
                    late='fenced'
        phase=test.sql("SELECT phase FROM cases WHERE period='2026-12'")[0][0]
        before=a.refresh()['counts']['outputs']
        try:
            if case=='old_catchup':
                replay={'job':a.run('credit')}
            else:
                replay=a.send(credit)
            retry='same' if replay==saved else 'new'
        except policy.Problem as exc:
            if exc.status!=409:
                raise
            retry='blocked'
        end=a.refresh()['counts']['outputs']
        final=test.sql("SELECT phase FROM cases WHERE period='2026-12'")[0][0]
        live=test.sql('SELECT count(*) FROM run_attempt WHERE ended_at IS NULL')[0][0]
        corrupt=test.sql('PRAGMA integrity_check')!=[('ok',)] or bool(test.sql('PRAGMA foreign_key_check'))
        ok=((phase,before,end,late,retry)==CASES[case] and final==phase and not live and not corrupt)
        return dict(case=case,phase=phase,final=final,outputs=before,after_retry=end,late=late,
                    retry=retry,live=live,corrupt=corrupt,observed='PASS' if ok else 'FAIL')
    finally:
        test.doCleanups()


def probe(sha):
    from probe_policy import materialize
    with TemporaryDirectory(prefix='smax-revision-') as name:
        folder=materialize(sha,Path(name).resolve())
        raw=subprocess.check_output([sys.executable,'-I','-S','-B','-X','utf8',
            str(Path(__file__).resolve()),'--child'],cwd=folder,timeout=90)
        rows=[json.loads(line) for line in raw.splitlines()]
        if [v['case'] for v in rows]!=list(CASES):
            raise ValueError('Incomplete trial')
        return [dict(sha=sha,**v) for v in rows]


def main():
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('--include-original',action='store_true')
    args.add_argument('--child',action='store_true',help=argparse.SUPPRESS)
    opt=args.parse_args()
    if opt.child:
        sys.path.insert(0,str(Path.cwd()))
        for case in CASES:
            print(json.dumps(sample(case),sort_keys=True),flush=True)
        return 0
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=Path(__file__).parent,text=True).strip()
    refs=[BEFORE,head] if opt.include_original and head!=BEFORE else [head]
    ok=True
    for sha in refs:
        for row in probe(sha):
            print(json.dumps(row,sort_keys=True),flush=True)
            if sha==head and row['observed']!='PASS':
                ok=False
    return 0 if ok else 1


if __name__=='__main__':
    sys.exit(main())
