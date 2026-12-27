"""Run the same lock/pause experiment on two revisions in ABBA order.

The old program is copied from pinned Git objects only. Output contains no paths.
A synthetic 200 ms blocked compute gate is not a model of production latency.
"""
from collections import defaultdict
from datetime import datetime, timezone
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import platform
import sqlite3
import subprocess
import sys

from probe_upgrade import BASE, FILES

HERE=Path(__file__).resolve().parent


def percentile(values, q):
    ordered=sorted(values)
    return ordered[ceil(len(ordered)*q)-1]


def summary(rows):
    buckets=defaultdict(list)
    for row in rows:
        if not row['warmup']:
            buckets[row['variant'],row['path'],row['case']].append(row)
    for (variant,path,case),records in sorted(buckets.items()):
        field={'writer':'begin_ms','pause':'pause_ms','single':'worker_ms'}[case]
        numbers=[r[field] for r in records]
        yield dict(variant=variant,path=path,case=case,n=len(numbers),
                   pass_n=sum(r['ok'] for r in records),field=field,
                   p50=percentile(numbers,.5),p95=percentile(numbers,.95),
                   busy=sum(r['begin']=='SQLITE_BUSY' for r in records),
                   paused_before_release=sum(r['pause_first'] is True for r in records),
                   published=sum(r['jobs'] for r in records))


def compare(baseline,repeat):
    def git(root,*args):
        return subprocess.check_output(['git','-C',str(root),*args])
    if git(baseline,'rev-parse','HEAD').decode().strip()!=BASE:
        raise ValueError('Wrong baseline')
    current=git(HERE,'rev-parse','HEAD').decode().strip()
    if git(HERE,'status','--porcelain','--','.'):
        raise ValueError('Measure a clean source tree')
    probe=(HERE/'probe_runtime.py').read_bytes()
    with TemporaryDirectory() as tmp:
        before=Path(tmp)
        for name in FILES:
            (before/name).write_bytes(git(baseline,'show',BASE+':autonomy/'+name))
        for block,which in enumerate(('old','new','new','old')):
            started=datetime.now(timezone.utc).isoformat()
            process=subprocess.run([sys.executable,'-B','-X','utf8','-','--expect',which,
                                    '--repeat',str(repeat)],cwd=before if which=='old' else HERE,
                                   input=probe,capture_output=True,timeout=max(60,repeat*15))
            if process.stderr:
                print(process.stderr.decode('utf-8','replace'),file=sys.stderr)
            for line in process.stdout.splitlines():
                yield dict(json.loads(line),block=block,started_utc=started,
                           sha=BASE if which=='old' else current,os=platform.platform(),
                           python=platform.python_version(),sqlite=sqlite3.sqlite_version)
            if process.returncode:
                raise RuntimeError('Failed probe block '+str(block))
    if (git(HERE,'rev-parse','HEAD').decode().strip()!=current or
            git(HERE,'status','--porcelain','--','.')):
        raise ValueError('Source changed during measurement')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--repeat',type=int,default=10)
    args=p.parse_args()
    results=[]
    with args.out.open('x',encoding='utf8') as log:
        for item in compare(args.baseline,args.repeat):
            log.write(json.dumps(item,sort_keys=True)+'\n')
            log.flush()
            results.append(item)
    if len(results)!=24*(args.repeat+1):
        raise ValueError('Incomplete experiment')
    for row in summary(results):
        print(json.dumps(row))
