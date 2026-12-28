"""Recalculate decisions and matched comparisons without requesting another inference."""
import json
from cases import SIZES, create, digest, dump, seed, oracle
from reviewers import ARMS, plan, validate
from engine import (SPLIT, code_hash, prior_history, runkeys, calculate_freeze, calculate_finish,
                    outcome, order_for)


def require(condition,msg):
    if not condition:raise ValueError(msg)


def records(log,lane,w,check=False):
    start=log.one(lane,w,'start')
    manifest,salt=start['manifest'],start['salt']
    real=lane=='ollama'
    raw=log.scan(lane,w,'row')
    calls=log.scan(lane,w,'call')
    if check:
        require(digest(salt)==manifest['salt_commit'],'seed')
        require(manifest['code']==code_hash(),'source changed')
        require(prior_history(log,lane,w)==manifest['history'],'prior')
        require(set(log.scan(lane,w,'reserve'))==set(calls),'lost requests')
        require(len(raw)==sum(SIZES.values())*len(ARMS),'incomplete rows')
        ids=log.db.execute("SELECT tag,key,id FROM events WHERE lane=? AND wave=? AND tag in ('row','freeze','reserve') ORDER BY id",(lane,w)).fetchall()
        cut=next(i for t,k,i in ids if t=='freeze')
        require(all((i>cut)==k.startswith('test/') for t,k,i in ids if t!='freeze'),'late freeze')
    n=0
    for split in SPLIT:
        for i in range(SIZES[split]):
            x=create(w,split,i,salt)
            for arm in order_for(w,x['case_id'],salt):
                k=runkeys(split,i,arm)
                if k not in raw:continue
                v=raw[k]
                r=v['result']
                actions=[calls[k+'/'+str(j)] for j in range(r['calls'])] if real else v['cpu_calls']
                n+=len(actions)
                if check:
                    prior=[]
                    for j,z in enumerate(actions):
                        packet=plan(arm,x,prior)
                        require(packet and digest(packet)==z['input_hash'],k+' request')
                        require(z['draw']==seed(salt,w,x['case_id'],j),k+' draw')
                        require(z['role']==packet['priority'] and z['note']==('note' in packet['record']) and
                                z['peers']==len(packet['peers']),k+' metadata')
                        if not z['error']:require(not validate(x,z['output']),k+' output')
                        prior.append(z['output'] if not z['error'] else {})
                    require((not plan(arm,x,prior) or r['invalid']),k+' missing call')
                    computed=outcome(x,arm,actions,'limit' if r['reason']=='limit' else '')
                    require(all(r[t]==computed[t] for t in computed if t!='seconds'),k+' score')
                yield dict(key=k,case=x,observations=actions,result=r)
    if check and real:require(n==len(calls),'unattributed calls')


def replay(log,lane,w):
    require(log.one(lane,w,'finish'),'not finished')
    data={a['key']:a['result'] for a in records(log,lane,w,check=True)}
    rec=log.one(lane,w,'start')
    plan=calculate_freeze(rec['manifest'],rec['salt'],data)
    frozen=log.one(lane,w,'freeze')
    plan['fit_seconds']=frozen['fit_seconds']
    require(plan==frozen,'different frozen selector')
    finish=calculate_finish(rec['manifest'],rec['salt'],data,frozen)
    saved=log.one(lane,w,'finish')
    for k in ('end','measured_seconds','replay_seconds'):finish[k]=saved[k]
    require(finish==saved,'metrics differ')
    return len(data)


def verify_all(log):
    tip=log.verify()
    total=0
    for lane,w in log.db.execute("SELECT lane,wave FROM events WHERE tag='finish' ORDER BY id"):
        total+=replay(log,lane,w)
    return dict(tip=tip,rows=total)


def export_rows(log,lane,w):
    import gzip
    folder=log.root/f'{lane}-{w:02d}'
    folder.mkdir(exist_ok=True)
    path=folder/'trace.jsonl.gz'
    temp=folder/'trace.tmp'
    with gzip.open(temp,'wt',encoding='utf-8',compresslevel=5) as out:
        for record in records(log,lane,w):out.write(dump(record)+'\n')
    temp.replace(path)
    return folder
