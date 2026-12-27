"""Finite local load experiment. psutil is needed only for collecting new data."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter,process_time_ns
import argparse
import gzip
import json
import os
import platform
import re
import shutil
import sqlite3
import subprocess
import sys

from probe_upgrade import BASE,FILES

HERE=Path(__file__).resolve().parent
NEW=(*FILES,'runtime.py','publication.py','policy.py')
PROBES=('dispatch.py','load_worker.py')
GROUPS=(1,5,10,50)
SLOTS=(1,2,4)
SEED=71007
CHILD="""from pathlib import Path
import sys,json
sys.path.insert(0,str(Path.cwd()))
import load_worker
config=json.loads(sys.stdin.read())
print(json.dumps(load_worker.run(config),separators=(',',':')))
"""


def now():
    return datetime.now(timezone.utc).isoformat()


def encode(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)


def git(root,*args):
    return subprocess.check_output(['git','-C',str(root),*args])


def pin(baseline):
    if git(baseline,'rev-parse','HEAD').decode().strip()!=BASE:
        raise ValueError('Unexpected baseline')
    if git(HERE,'status','--porcelain','--','.').strip():
        raise ValueError('Measurement requires a clean autonomy tree')
    return git(HERE,'rev-parse','HEAD').decode().strip()


def machine():
    gpu=None
    tool=shutil.which('nvidia-smi')
    if tool:
        try:
            data=subprocess.check_output([tool,'--query-gpu=name,memory.total,memory.free',
                    '--format=csv,noheader,nounits'],timeout=8,stderr=subprocess.DEVNULL)
            name,total,free=data.decode('ascii').splitlines()[0].split(',')
            if re.fullmatch('[A-Za-z0-9 ._-]{2,70}',name):
                gpu=dict(device=name.strip(),total_mib=int(total),free_mib=int(free))
        except (IndexError,ValueError,subprocess.SubprocessError,OSError):
            pass
    return dict(os=platform.platform(),python=platform.python_version(),sqlite=sqlite3.sqlite_version,
                hardware_threads=os.cpu_count(),gpu=gpu,gpu_reason=None if gpu else 'NOT_VISIBLE',
                model_calls=0,model_quality=None,gpu_inference=None,inference_reason='RULES_ONLY')


def configs(smoke=False):
    sizes=(1,5) if smoke else GROUPS
    slots=(1,2) if smoke else SLOTS
    for k,n in enumerate(sizes):
        for j,s in enumerate(slots):
            for rep in range(1 if smoke else 3):
                order=('old','new') if (k+j+rep)%2==0 else ('new','old')
                for variant in order:
                    yield dict(variant=variant,employees=n,slots=s,repeat=rep,count=10 if smoke else 100)


def batch(baseline,smoke=False):
    candidate=pin(baseline)
    header=dict(type='experiment',started=now(),baseline=BASE,candidate=candidate,
                seed=SEED,smoke=smoke,machine=machine(),version=1)
    yield header
    with TemporaryDirectory(prefix='smax-pinned-') as tmp:
        folders={k:Path(tmp)/k for k in ('old','new')}
        for k,path in folders.items():
            path.mkdir()
            for name in (FILES if k=='old' else NEW):
                tree,sha=(baseline,BASE) if k=='old' else (HERE,candidate)
                (path/name).write_bytes(git(tree,'show',sha+':autonomy/'+name))
            for name in PROBES:
                (path/name).write_bytes(git(HERE,'show',candidate+':autonomy/'+name))
        for number,config in enumerate(configs(smoke)):
            start=perf_counter()
            cpu=process_time_ns()
            result=subprocess.run([sys.executable,'-I','-B','-X','utf8','-c',CHILD],
                  cwd=folders[config['variant']],input=encode(config).encode(),
                  capture_output=True,timeout=240)
            if result.returncode:
                # Emitted only to the local console. Never include a traceback in public metrics.
                print(result.stderr.decode('utf-8','replace')[-1200:],file=sys.stderr)
                raise RuntimeError('Stopped before group '+str(number))
            bundle=json.loads(result.stdout)
            group=bundle['group']
            yield dict(type='batch',batch=number,**config,**group,finished=now(),
                       parent_cpu_ns=process_time_ns()-cpu,process_s=round(perf_counter()-start,6))
            yield dict(type='job',batch=number,warmup=True,**bundle['warmup'])
            for item in bundle['rows']:
                yield dict(type='job',batch=number,warmup=False,**item)
            print(number+1,config['variant'],config['employees'],config['slots'],config['repeat']+1,
                  'jobs',group['counts'],'wall_ms',round(group['wall_ns']/1e6,2),flush=True)
    if pin(baseline)!=candidate:
        raise RuntimeError('Source changed during experiment')


def percentile(values,q):
    return round(sorted(values)[ceil(q*len(values))-1]/1e6,5)


def summarize(jobs,groups):
    values=[j for j in jobs if j['code']=='OK' and j['verified']]
    n=len(values)
    stats={}
    for col in ('queue','compute','claim','save','commit','confirmed','elapsed','worker'):
        field=[j[col+'_ns'] for j in values]
        stats[col+'_ms']=[percentile(field,q) for q in (.50,.95)] if n else [None,None]
    counters=Counter(x['code'] for x in jobs)
    return dict(n=len(jobs),unique_ok=n,excluded=len(jobs)-n,
       timeout=counters['TIMEOUT'],errors=counters['ERROR'],held=counters['HOLD'],
       by_status=dict(counters),stats=stats,peak_slots=max(g['peak_slots'] for g in groups),
       jobs_per_s=round(n*1e9/sum(g['wall_ns'] for g in groups),5),
       worker_cpu_s=round(sum(g['cpu_ns'] for g in groups)/1e9,6),
       parent_cpu_s=round(sum(g['parent_cpu_ns'] for g in groups)/1e9,6),
       coordinator_worker_peak_bytes=max(g['combined_peak'] for g in groups),
       worker_peak_bytes=max(g['worker_peak'] for g in groups),
       read_bytes=sum(g['read_bytes'] for g in groups),write_bytes=sum(g['write_bytes'] for g in groups),
       model_calls=sum(j['model_calls'] for j in jobs),tool_calls=sum(j['calls'] for j in jobs),
       excluded_reasons={k:n for k,n in counters.items() if k!='OK'})


def require(yes,message):
    if not yes:
        raise ValueError(message)


def verify(data):
    h=data[0]
    require(h['type']=='experiment' and h['baseline']==BASE and h['seed']==SEED
            and h['version']==1 and bool(re.fullmatch('[0-9a-f]{40}',h['candidate'])),'experiment header')
    configs_list=list(configs(h['smoke']))
    groups={}
    jobs=defaultdict(list)
    warm=defaultdict(list)
    for row in data[1:]:
        number=row['batch']
        require(type(number) is int and 0<=number<len(configs_list),'batch id')
        if row['type']=='batch':
            require(number not in groups and all(row[k]==v for k,v in configs_list[number].items()),'batch mismatch')
            groups[number]=row
        else:
            require(row['type']=='job' and type(row['warmup']) is bool,'row type')
            (warm if row['warmup'] else jobs)[number].append(row)
    by_condition=defaultdict(list)
    hashes={}
    require(len(groups)==len(configs_list),'incomplete batch set')
    for number,g in groups.items():
        keys={j['key'] for j in jobs[number]}
        n=g['count']
        require(n==g['counts']==len(jobs[number]) and keys=={'j%03d'%i for i in range(n)},'jobs missing')
        require(len(warm[number])==1,'warmup coverage')
        require(sorted(j['order'] for j in jobs[number])==list(range(1,n+1)),'dispatch sequence')
        require(g['rejected']==0 and 0<g['peak_slots']<=min(g['slots'],g['employees']),'concurrency')
        require(g['min_free_ram']>=1536*1024**2 and g['min_free_disk']>=2*1024**3
                and g['sample_n']>=2 and g['sample_target_ms']==25,'insufficient headroom')
        for j in jobs[number]+warm[number]:
            require(j['code']=='OK' and j['verified'] is True and j['calls']==1 and j['model_calls']==0,
                    'unsafe or incomplete output')
            idx=int(j['key'][1:])
            require(j['workspace']=='w%02d'%(idx%g['employees']),'wrong workspace')
            require(all(type(v) is int and v>=0 for k,v in j.items() if k.endswith('_ns')),'negative clock')
            parts=sum(j[k+'_ns'] for k in ('queue','startup','claim','compute','save','commit'))
            require(parts==j['confirmed_ns']<=j['elapsed_ns'] and
                    j['queue_ns']+j['startup_ns']+j['worker_ns']==j['elapsed_ns'],'clock partition')
            if not j['warmup']:
                require(j['elapsed_ns']<=g['wall_ns'],'clock window')
            key=(g['employees'],g['repeat'],j['key'],j['warmup'])
            current=(j['input_id'],j['workspace'],j['priority'])
            require(hashes.setdefault(key,current)==current,'different input across variants or slots')
        by_condition[g['employees'],g['slots'],g['variant']].append(number)
    combined=[]
    for (n,s,which),numbers in sorted(by_condition.items()):
        batch_rows=[groups[i] for i in numbers]
        trials=[dict(repeat=groups[i]['repeat'],**summarize(jobs[i],[groups[i]])) for i in numbers]
        scores=summarize([j for i in numbers for j in jobs[i]],batch_rows)
        combined.append(dict(employees=n,slots=s,variant=which,trials=trials,**scores))
    return dict(header=h,batches=len(groups),warmup=len(warm),jobs=sum(map(len,jobs.values())),
                combined=combined)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    mode=cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--out',type=Path)
    mode.add_argument('--verify',type=Path)
    cli.add_argument('--summary',type=Path)
    cli.add_argument('--baseline',type=Path)
    cli.add_argument('--smoke',action='store_true')
    args=cli.parse_args()
    if args.out and args.baseline is None:
        cli.error('--baseline must point to a pinned source checkout')
    path=args.out or args.verify
    if args.out:
        with path.open('x',encoding='ascii',newline='\n') as stream:
            for item in batch(args.baseline,args.smoke):
                stream.write(encode(item)+'\n')
                if item['type']=='batch':
                    stream.flush()
    opener=gzip.open if path.suffix=='.gz' else open
    with opener(path,'rt',encoding='ascii') as stream:
        report=verify([json.loads(line) for line in stream])
    if args.summary:
        with args.summary.open('x',encoding='utf8',newline='\n') as out:
            print(encode(report),file=out)
    print('PASS',report['jobs'],'jobs',report['warmup'],'warmups',report['batches'],'batches')
    for group in report['combined']:
        print(group['variant'],group['employees'],group['slots'],group['jobs_per_s'],
              group['stats']['worker_ms'],group['stats']['confirmed_ms'])


if __name__=='__main__':
    main()
