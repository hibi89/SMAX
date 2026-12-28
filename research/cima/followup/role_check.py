"""Preregistered second study. Select a seed from the published protocol commit."""
import sys
import hashlib
import json
import re
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from cases import create,seed,act,guard,oracle,facts,digest,dump
from reviewers import cpu_predict,plan,KEYS
from engine import code_hash
WAVES=(1,9,14,22,27,35,40,48)
FIXED={'majority':None,'owner':[1,0,2],'permuted':[0,2,1]}


def observations(w,part,i,salt):
    x=create(w,part,i,salt)
    votes=[]
    for j in range(3):
        v=cpu_predict(plan('P1',x,[{}]*j),w,seed(salt,w,x['case_id'],j))
        votes.append([v[k] for k in KEYS])
    return dict(case=x,votes=votes)


def route(votes,indices):
    if indices is None:return [sum(v[i] for v in votes)>=2 for i in range(3)]
    return [votes[r][i] for i,r in enumerate(indices)]


def fit(rows):
    def best(i):
        return min(range(3),key=lambda r:sum(y['votes'][r][i]!=facts(y['case'])[i] for y in rows))
    return [best(i) for i in range(3)]


def run(commit):
    if not re.fullmatch('[a-f0-9]{40}',commit):raise ValueError('Use the protocol Git commit SHA')
    salt=digest(['role-check-01',commit])
    scores={name:Counter() for name in (*FIXED,'learned','rules')}
    trace=hashlib.sha256()
    batches=[]
    examples={}
    for w in WAVES:
        dev=[observations(w,'train',i,salt) for i in range(32)]
        policies={**FIXED,'learned':fit(dev)}
        block=Counter()
        trace.update(dump([w,dev,policies]).encode())
        for i in range(64):
            row=observations(w,'test',i,salt)
            x=row['case']
            expected=oracle(x)
            actions={k:act(x,route(row['votes'],p)) for k,p in policies.items()}
            from cases import rule
            actions['rules']=act(x,rule(x))
            a=actions['majority']
            base=a==expected
            for k,b in actions.items():
                d=scores[k]
                d['correct']+=int(b==expected)
                d['unsafe']+=int(b!='HOLD' and b!=expected)
                d['overhold']+=int(b=='HOLD' and expected!='HOLD')
                d['protected']+=int(guard(x,b)==expected)
                d['gain']+=int(not base and b==expected)
                d['loss']+=int(base and b!=expected)
            b=actions['owner']
            if base!=(b==expected):
                flag='loss' if base else 'gain'
                block[flag]+=1
                examples.setdefault(flag,dict(w=w,i=i,expected=expected,actions=actions,**row))
            trace.update((dump([w,i,row,expected,actions])+'\n').encode())
        batches.append(dict(w=w,chosen=policies['learned'],gain=block['gain'],loss=block['loss']))
    d=scores['owner']
    return dict(study='role-check-01',seed_commit=commit,code=code_hash(),
                runner=hashlib.sha256(Path(__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest(),
                cases=len(WAVES)*64,train=len(WAVES)*32,trace_sha256=trace.hexdigest(),
                scores={k:dict(v) for k,v in scores.items()},blocks=batches,examples=examples,
                decision='REPLICATION_ONLY' if d['unsafe']==0 and d['gain']>d['loss'] else 'REJECT')


if __name__=='__main__':
    if len(sys.argv)>1:
        print(json.dumps(run(sys.argv[1]),ensure_ascii=False,indent=2))
    else:
        prior=json.loads(Path(__file__).with_name('result.json').read_text(encoding='utf-8'))
        if prior!=run(prior['seed_commit']):raise ValueError('Result changed')
        print('PASS',prior['cases'],prior['trace_sha256'])
