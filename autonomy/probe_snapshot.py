"""Reproduce history/receipt defects in known local synthetic revisions."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import subprocess
import sys

import probe_policy

PRIOR='3f16d4039495eb07aa842642179226ab24693ed9'
PREPARE="""from pathlib import Path
import sys
sys.path.insert(0,str(Path.cwd()))
from tempfile import TemporaryDirectory
from datetime import datetime
from contextlib import closing
import json
import local,studio,snapshot,night
from test_office import Client

def drill(case):
    with TemporaryDirectory() as work:
        tmp=Path(work)
        now=datetime(2026,12,28,9,tzinfo=night.KST)
        portal=studio.Studio(tmp/'lab',lambda:now)
        a=Client(portal,portal.initial)
        a.activate()
        a.run()
        a.call('follow',1,id=1,reason='EVIDENCE_CHECK')
        for rev in (0,1):
            if rev:
                a.run('credit')
            brief=a.call('briefing')
            a.call('close',rev,day=brief['day'],snapshot_id=brief['snapshot_id'])
        folder=portal.folders['north']
        with closing(local.connect(folder)) as db,db:
            if case=='summary':
                db.execute("UPDATE cases SET amount=1 WHERE id=1")
            elif case=='closing':
                db.execute('''INSERT INTO day_close(day,revision,prior_close,snapshot_id,cutoff,basis,body,digest,at_utc)
                    SELECT day,3,id,snapshot_id,cutoff,'bad-doc','{}',digest,at_utc FROM day_close WHERE id=2''')
            elif case=='gap':
                db.execute('''INSERT INTO case_log (cid,revision,stamp,actor,phase,reason,amount,job,detail)
                    SELECT cid,5,stamp,actor,phase,reason,amount,job,detail FROM case_log WHERE revision=3''')
        reason=None
        try:
            snap=snapshot.backup(folder,tmp/'copy')
            preview=snapshot.restore(tmp/'copy',tmp/'restore')
        except ValueError as exc:
            reason=getattr(exc,'code',str(exc))
        launched=(tmp/'restore'/'.synthetic-smax').exists()
        original=a.refresh()['counts']['outputs']
        expected={'valid':None,'summary':'Case summary mismatch','gap':'Case history gap','closing':'CORRUPT_CLOSE'}
        return dict(case=case,launchable=launched,original=original,reason=reason,
                    passed=original==2 and launched==(case=='valid') and reason==expected[case])

print(json.dumps([drill(case) for case in ('valid','summary','closing','gap')]))
"""


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--include-original',action='store_true')
    args=cli.parse_args()
    current=subprocess.check_output(['git','rev-parse','HEAD'],cwd=probe_policy.HERE,text=True).strip()
    revisions=[current]
    if args.include_original and current!=PRIOR:
        revisions.insert(0,PRIOR)
    passed=True
    for revision in revisions:
        with TemporaryDirectory(prefix='smax-copies-') as tmp:
            folder=probe_policy.materialize(revision,Path(tmp).resolve())
            results=json.loads(subprocess.check_output([sys.executable,'-I','-S','-B','-X','utf8','-c',
                                                       PREPARE],cwd=folder,timeout=45))
        for row in results:
            print(json.dumps(dict(sha=revision,**row),sort_keys=True))
            if revision==current and not row['passed']:
                passed=False
    return 0 if passed else 1


if __name__=='__main__':
    sys.exit(main())
