"""Compare the approved Studio booking with its receipt on two source trees."""
import argparse
from datetime import timedelta
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

BEFORE='09303602271358715e5de23d03a506259042458a'
CHANGES={
    'intact':None,
    'time':"""UPDATE queue SET due='2026-12-28T09:01:00+09:00',
                                next_at='2026-12-28T09:01:00+09:00'""",
    'audit':"DELETE FROM audit WHERE verb='schedule'",
    'revision':"UPDATE queue SET approval=0",
    'receipt':"UPDATE command_receipt SET body_digest='invalid' WHERE action='schedule'",
    'source':"UPDATE queue SET source='not-in-demo'",
    'period':"UPDATE queue SET period='2027-01'",
}


def trial(case,sql):
    from test_office import Fixture
    test=Fixture()
    test.setUp()
    try:
        a=test.a
        a.activate()
        a.call('schedule',due=(test.now+timedelta(minutes=3)).strftime('%Y-%m-%dT%H:%M'),consent=True)
        if sql:
            test.sql(sql)
        test.now+=timedelta(minutes=4)
        for _ in range(2):
            test.portal.tick('north')
        snap=a.refresh()['counts']
        status=test.sql('SELECT status FROM queue')[0][0]
        intact=sql is None
        ok=(snap['outputs']==int(intact) and snap['incidents']==int(not intact)
            and status==('done' if intact else 'issue') and not snap['in_progress'])
        return dict(case=case,outputs=snap['outputs'],incidents=snap['incidents'],
                    status=status,observed='PASS' if ok else 'FAIL')
    finally:
        test.doCleanups()


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--child',action='store_true',help=argparse.SUPPRESS)
    cli.add_argument('--include-original',action='store_true')
    args=cli.parse_args()
    if args.child:
        sys.path.insert(0,str(Path.cwd()))
        for case,sql in CHANGES.items():
            print(json.dumps(trial(case,sql),sort_keys=True))
        return 0
    from probe_policy import materialize
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=Path(__file__).parent,text=True).strip()
    ok=True
    for sha in ([BEFORE] if args.include_original and head!=BEFORE else [])+[head]:
        with TemporaryDirectory() as tmp:
            folder=materialize(sha,Path(tmp).resolve())
            child=subprocess.check_output([sys.executable,'-I','-S','-B','-X','utf8',
                   str(Path(__file__).resolve()),'--child'],cwd=folder,timeout=65)
            rows=[json.loads(s) for s in child.splitlines()]
            if [r['case'] for r in rows]!=list(CHANGES):
                raise ValueError('Missing result')
            for row in rows:
                print(json.dumps(dict(row,sha=sha),sort_keys=True),flush=True)
                if sha==head and row['observed']!='PASS':
                    ok=False
    return 0 if ok else 1


if __name__=='__main__':
    sys.exit(main())
