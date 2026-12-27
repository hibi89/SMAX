"""Optional AXI L1 and AXNODE replay for the pinned public *synthetic* revision.

Pass a local Git object store or checkout. Never fetch, run a workflow or publish.
Source is exported only to a temporary directory, with no changes to the input.
"""
from copy import deepcopy
from contextlib import chdir
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns as counter
from types import SimpleNamespace
import argparse
import hashlib
import json
import os
import platform
import re
import sqlite3
import subprocess
import sys

SOURCE='2db2e91c1efa49322db804f47489ea89fb44343c'
FIXTURES='9111170022ed1b960fcf8376c9d39b981452e802d14a9e832eac14e6ae23075d'
# Pinned after checking the public expectations and independent sums in a pilot.
PAIRS='4774ea6d83603483fd3d34e34540299788751261f55443f65cf41fe8ffab73e4'
PLAN='docs/settlement_cases.v1.json'
BASE='fixtures/settlement.json'
ROOT=Path(__file__).resolve()
METHODS=('L1','AXNODE')


def dump(data):
    return json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False)


def require(condition,message):
    if not condition:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def export(repository,root):
    def git(*args):
        return subprocess.check_output(['git','--no-replace-objects','-C',str(repository),*args],
                    env=dict(os.environ,GIT_NO_LAZY_FETCH='1',GIT_ALLOW_PROTOCOL='file',
                             GIT_TERMINAL_PROMPT='0',GIT_NO_REPLACE_OBJECTS='1'))
    require(git('cat-file','-t',SOURCE).strip()==b'commit','unverified AXI version')
    files=git('ls-tree','-r','--name-only',SOURCE,'--','src/axi').decode().splitlines()
    for path in [PLAN,BASE,*files]:
        if path not in (PLAN,BASE) and not re.fullmatch(r'src/axi/[a-z_0-9]+\.py',path):
            raise ValueError('unexpected source path')
        dest=root/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        content=git('show',SOURCE+':'+path)
        require(len(content)<512*1024,'source size')
        with dest.open('xb') as f:
            f.write(content)


def answer(rows,identity):
    grouped={}
    for vendor,receipt,amount in rows:
        key=receipt if identity=='receipt' else (vendor,receipt)
        if key in grouped and grouped[key]!=amount:
            return dict(status='HOLD',total_cents=None,count=None)
        grouped[key]=amount
    return dict(status='OK',total_cents=sum(grouped.values()),count=len(grouped))


def cases(plan,base):
    for c in plan['cases']:
        rows=plan['inputs'][c['input']]
        for i,variant in enumerate((rows,rows[::-1],rows+rows[:1])):
            desired=answer(variant,c['identity'])
            require(desired==c['expected'],'public expectation changed')
            t=deepcopy(base)
            t['task_id']=c['id']+'v'+str(i)
            t['case'].update(identity=c['identity'],
                       rows=[dict(zip(plan['columns'],row,strict=True)) for row in variant])
            yield t,desired


def child():
    # Parent creates the root. Only the isolated child changes working directories.
    root=Path.cwd()
    def offline(event,args):
        if event.startswith('socket.') or event in ('subprocess.Popen','os.system','os.spawn','os.exec'):
            raise PermissionError('external operation denied')
        if event=='open' and isinstance(args[0],(str,bytes)):
            flags=args[2] or 0
            if flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):
                if not Path(os.fsdecode(args[0])).resolve().is_relative_to(root):
                    raise PermissionError('write outside scratch refused')
    sys.addaudithook(offline)
    plan=json.loads((root/PLAN).read_bytes())
    base=json.loads((root/BASE).read_bytes())
    inputs=list(cases(plan,base))
    require(len(inputs)==24,'sample count')
    scripts=root/'src'
    sys.path.insert(0,str(scripts))
    begin=counter()
    from axi import model,node,registry,storage
    from axi.__main__ import automatic
    import_ns=counter()-begin
    def disabled(*args,**kwargs):
        raise PermissionError('model disabled')
    model.Ollama.generate=disabled
    folders={k:root/k for k in METHODS}
    for path in folders.values():
        path.mkdir()
    packages={}
    def run(task,want,route,package=False):
        timer=counter()
        before=dump(task)
        rid=storage.submit(task)
        start=counter()
        if route=='L1':
            events=automatic(rid)['events']
        else:
            path=packages[task['case']['identity']]
            events=node.operate(SimpleNamespace(op='run',file=path,run_id=rid))['events']
        end=counter()
        require(storage.report(rid)['events']==events,'receipt mismatch')
        metrics=events[-2]['detail']
        require(metrics['route']==route and metrics['model_calls']==0,'unexpected route')
        raw=(Path('.axi/workspaces')/rid/'out/result.json').read_bytes()
        require(events[-1]['detail']['artifact']==digest(raw),'artifact mismatch')
        result=json.loads(raw)
        require(dump(task)==before and result==want,'oracle mismatch')
        require(events[-1]['state']==('HOLD' if result['status']=='HOLD' else 'COMPLETED'),'status')
        cost=0
        if package:
            prep=counter()
            name=registry.extract(rid)['node']
            registry.verify(name,1)
            registry.change(name,1,'promote','synthetic')
            p=Path(node.write_package(name,1)['file']).resolve()
            require(p.is_relative_to(folders['AXNODE']),'package escaped')
            packages[task['case']['identity']]=p
            cost=counter()-prep
        return dict(id=task['task_id'],identity=task['case']['identity'],route=route,
              input=digest(before.encode()),output=digest(raw),status=want['status'],
              total_cents=want['total_cents'],count=want['count'],model_calls=0,
              submit_ns=start-timer,execution_ns=end-start,package_ns=cost,all_ns=counter()-timer)

    data=[dict(kind='setup',source=SOURCE,fixtures=digest((root/PLAN).read_bytes()),import_ns=import_ns,
               os=platform.system()+' '+platform.version(),python=platform.python_version(),sqlite=sqlite3.sqlite_version)]
    for route in METHODS:
        with chdir(folders[route]):
            for index in (0,6):  # D01 and D03. Build both supported file procedures.
                task,desired=inputs[index]
                item=run(task,desired,'L1',package=route=='AXNODE')
                data.append(dict(kind='prepare',target=route,**item))
    # Every input has a forward and reverse pair. Equal amounts, identical bytes.
    for i,(task,desired) in enumerate(inputs):
        previous=None
        for rep in (0,1):
            order=METHODS if (rep+i)%2==0 else METHODS[::-1]
            for position,route in enumerate(order):
                with chdir(folders[route]):
                    entry=run(task,desired,route)
                if previous and previous!=entry['output']:
                    raise ValueError('paired output changed')
                previous=entry['output']
                data.append(dict(kind='trial',rep=rep,position=position,**entry))
    with chdir(folders['AXNODE']):
        for index in (0,6):
            task,_=inputs[index]
            other=next(k for k in packages if k!=task['case']['identity'])
            rid=storage.submit(task)
            try:
                node.operate(SimpleNamespace(op='run',file=packages[other],run_id=rid))
            except ValueError:
                pass
            events=storage.report(rid)['events']
            path=Path('.axi/workspaces')/rid/'out/result.json'
            require(not path.exists() and events[-1]['state'] in ('FAILED','HOLD'),'wrong scope produced output')
            data.append(dict(kind='wrong_scope',identity=task['case']['identity'],
                             state=events[-1]['state'],outputs=0))
    for row in data:
        print(dump(row),flush=True)


def summary(data):
    require(len(data)==103 and data[0]['kind']=='setup' and data[0]['source']==SOURCE
            and data[0]['fixtures']==FIXTURES,'sample coverage')
    warm=[r for r in data if r['kind']=='prepare']
    samples=[r for r in data if r['kind']=='trial']
    controls=[r for r in data if r['kind']=='wrong_scope']
    require(len(controls)==2 and all(r['outputs']==0 and r['state'] in ('FAILED','HOLD')
            for r in controls),'negative controls')
    require(len(warm)==4 and len(samples)==96,'incomplete rows')
    require({r['identity'] for r in controls}=={'receipt','vendor_receipt'},'control identities')
    require({(r['target'],r['id']) for r in warm}==
            {(x,y) for x in METHODS for y in ('D01v0','D03v0')},'preparation coverage')
    for row in warm+samples:
        for clock in ('submit_ns','execution_ns','package_ns','all_ns'):
            require(type(row[clock]) is int and row[clock]>=0,'clock')
        require(row['all_ns']>=row['submit_ns']+row['execution_ns']+row['package_ns']
                and (row['package_ns']>0)==(row.get('target')=='AXNODE'),'component timing')
    semantic=sorted((x['id'],x['identity'],x['input'],x['output'],x['status'],
                     x['total_cents'],x['count']) for x in samples)
    require(digest(dump(semantic).encode())==PAIRS,'unexpected case, answer or result bytes')
    require(all(r['route']=='L1' and any(all(r[k]==trial[k] for k in
            ('id','identity','input','output','status','total_cents','count')) for trial in samples)
            for r in warm),'preparation answer')
    ids={r['id'] for r in samples}
    require(len(ids)==24 and {r['model_calls'] for r in warm+samples}=={0},'missing inputs')
    for k in ids:
        group=[r for r in samples if r['id']==k]
        require(len(group)==4 and len({(x['input'],x['output'],x['status'],x['count'],
             x['total_cents']) for x in group})==1,'result mismatch')
        require({(s['route'],s['rep']) for s in group}=={(x,y) for x in METHODS for y in range(2)}
                and {(s['route'],s['position']) for s in group}=={(x,y) for x in METHODS for y in range(2)}
                and len({(s['rep'],s['position']) for s in group})==4,'order bias')
    result={}
    for method in METHODS:
        ours=[s for s in samples if s['route']==method]
        ordered=sorted(s['execution_ns'] for s in ours)
        setup=sum(r['all_ns'] for r in warm if r['target']==method)
        result[method]=dict(n=len(ours),hold=sum(r['status']=='HOLD' for r in ours),setup_ns=setup,
              total_ns=sum(ordered),p50_ns=ordered[ceil(.50*len(ours))-1],p95_ns=ordered[ceil(.95*len(ours))-1],
              full_ns=sum(s['all_ns'] for s in ours))
    # Only acquisition of the reusable procedure is charged to the candidate.
    # Both methods require the same two L1 examples. Cold-start noise is shown above.
    extra=sum(x['package_ns'] for x in warm)
    for field in ('total_ns','full_ns'):
        base=result['L1'][field]
        delta=base-result['AXNODE'][field]
        result[field]=dict(extra_setup_ns=extra,saved_ns=delta,
                 savings_pct=100*delta/base if base else None,
                 break_even_runs=ceil(extra*48/delta) if delta>0 else None)
    return result


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    mode=cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--out',type=Path)
    mode.add_argument('--verify',type=Path)
    cli.add_argument('--source',type=Path,help='Local Git repository containing the pinned public revision')
    args=cli.parse_args()
    path=args.out or args.verify
    if args.out:
        if not args.source:
            cli.error('provide --source')
        with TemporaryDirectory(prefix='smax-crossover-') as tmp:
            export(args.source,Path(tmp))
            proc=subprocess.run([sys.executable,'-I','-B','-X','utf8','-c',
                "import runpy,sys;runpy.run_path(sys.argv[1])['child']()",str(ROOT)],
                check=True,stdout=subprocess.PIPE,cwd=tmp,timeout=180)
            rows=[json.loads(line) for line in proc.stdout.splitlines()]
            summary(rows)
            with path.open('x',encoding='utf-8',newline='\n') as f:
                for r in rows:
                    print(dump(r),file=f)
    print(json.dumps(summary([json.loads(line) for line in path.read_text('utf-8').splitlines()]),indent=2))


if __name__=='__main__':
    main()
