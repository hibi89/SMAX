"""Time a fresh Python process to settle the last scheduled task after a hard exit.

Lease time is advanced synthetically and reported independently of wall time.
This never kills a user process. Each disposable child exits itself.
"""
from datetime import datetime,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import argparse
import json
import sqlite3
import subprocess
import sys

from load_trial import BASE,HERE,FILES,NEW,git,pin

CRASH="""from pathlib import Path
import sys,os,datetime
sys.path.insert(0,str(Path.cwd()))
import local,night,follow
from probe_runtime import approve

folder=Path(sys.argv[1])
phase=sys.argv[2]
rev,due=approve(folder,True)
if phase=='compute':
    local.compute=lambda text:os._exit(31)
if phase=='write':
    original=follow.observe
    def stop(*a,**k):
        original(*a,**k)
        os._exit(32)
    follow.observe=stop
night.tick(local,folder,due)
if phase=='committed':
    os._exit(33)
raise AssertionError('exit point not reached')
"""
RECOVER="""from pathlib import Path
import datetime,json,sys,time,sqlite3
sys.path.insert(0,str(Path.cwd()))
import local,night
root=Path(sys.argv[1])
due=datetime.datetime(2026,12,26,22,tzinfo=night.KST)
at=due+datetime.timedelta(seconds=int(sys.argv[2]))
t=time.perf_counter_ns()
night.tick(local,root,at)
elapsed=time.perf_counter_ns()-t
with sqlite3.connect(root/'company.sqlite3') as db:
    jobs=db.execute('SELECT count(*) FROM jobs').fetchone()[0]
    assert jobs==db.execute('SELECT count(*) FROM case_log').fetchone()[0]==1
    assert db.execute("SELECT count(*) FROM queue WHERE status='pending'").fetchone()[0]==0
    assert db.execute('SELECT count(*) FROM queue WHERE job IS NOT NULL').fetchone()[0]==1
    raw=db.execute('SELECT result FROM jobs').fetchone()[0]
    doc=json.loads(raw)
    assert doc['payments']==0 and doc['lines'][0]['difference']==120000
    assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
print(json.dumps(dict(tick_ns=elapsed,jobs=jobs)))
"""


def run(baseline,repeat):
    candidate=pin(baseline)
    with TemporaryDirectory(prefix='smax-restart-') as tmp:
        root=Path(tmp)
        for variant in ('old','new'):
            src=root/variant
            src.mkdir()
            ref=BASE if variant=='old' else candidate
            for name in (FILES if variant=='old' else NEW):
                (src/name).write_bytes(git(baseline if variant=='old' else HERE,'show',
                                            ref+':autonomy/'+name))
            (src/'probe_runtime.py').write_bytes(git(HERE,'show',candidate+':autonomy/probe_runtime.py'))
        count=0
        for i in range(repeat+1):
            for seq,phase in enumerate(('compute','write','committed')):
                for variant in (('old','new') if (seq+i)%2==0 else ('new','old')):
                    src=root/variant
                    count+=1
                    folder=root/('trial-%d'%count)
                    cmd=[sys.executable,'-I','-B','-X','utf8','-c']
                    out=subprocess.run([*cmd,CRASH,str(folder),phase],cwd=src,timeout=25)
                    if out.returncode!=31+seq:
                        raise AssertionError('wrong child exit')
                    expected=int(phase=='committed')
                    db=sqlite3.connect(folder/'company.sqlite3')
                    try:
                        before=db.execute('SELECT count(*) FROM jobs').fetchone()[0]
                        if before!=expected or db.execute('SELECT count(*) FROM case_log').fetchone()[0]!=before:
                            raise AssertionError('partial commit')
                    finally:
                        db.close()
                    # Both runners see the same virtual time after the interruption.
                    advance=60 if not expected else 1
                    t=perf_counter_ns()
                    resumed=subprocess.check_output([*cmd,RECOVER,str(folder),str(advance)],cwd=src,timeout=25)
                    duration=perf_counter_ns()-t
                    yield dict(variant=variant,phase=phase,sha=BASE if variant=='old' else candidate,
                      repeat=i,warmup=i==0,exit=out.returncode,before=before,simulated_advance_s=advance,
                      lease_to_wait_s=60 if variant=='new' and not expected else 0,
                      ended_utc=datetime.now(timezone.utc).isoformat(),restart_ns=duration,
                      **json.loads(resumed))
    if pin(baseline)!=candidate:
        raise RuntimeError('Source changed during experiment')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--baseline',type=Path,required=True)
    cli.add_argument('--out',type=Path,required=True)
    cli.add_argument('--repeat',type=int,choices=range(1,21),default=5)
    args=cli.parse_args()
    with args.out.open('x',encoding='utf-8',newline='\n') as dest:
        for row in run(args.baseline,args.repeat):
            print(json.dumps(row,sort_keys=True),file=dest,flush=True)
    print('verified',6*(args.repeat+1),'process restarts')
