"""Offline counterfactual selection over logged arms. No policy can call tools or edit a judge."""
from collections import Counter
from itertools import product
from statistics import mean
import math
import random
import time
from cases import act, guard, oracle, facts, features, reason, risk, digest, seed
from reviewers import ARMS, vote, TOKEN_LIMIT, WALL_LIMIT

STUDIES=[
 ('01','B1','P1','반복과 역할 분담'), ('02','F1','E1','초안과 근거만 공유'),
 ('03','P1','X1','고정과 충돌 시 재검토'), ('04','joint','slow','역할과 연결 변경 주기'),
 ('05','P1','M1','참고 메모 제거'), ('06','fixed','learned','분기표와 학습한 선택기'),
 ('07','random','guided','무작위와 실패 우선 탐색')]
EXTRA=[('01a','R0','B0','규칙과 단일 판정'),('01b','B0','B1','추가 호출'),
       ('02a','P1','F1','독립과 공유'),('02b','B1','S1','직렬 전달'),
       ('03a','B0','C1','반례 검토'),('03b','P1','D','위험 신호로 분기'),('06a','B0','learned','선택 비용'),
       ('07a','learned','guided','탐색의 추가 가치'),('07b','reset','guided','과거 기록의 추가 가치')]
ROUTES=('B0','B1','P1','E1','F1','D','M1','C1','S1')
SPLIT=['demo','train','select','test']


def outcome(x,arm,calls,failed='',merge_time=0):
    t=time.perf_counter()
    bits,err=vote(x,arm,calls)
    secs=math.fsum(z['seconds'] for z in calls)
    tokens=None if any(z['tokens'] is None for z in calls) else sum(sum(z['tokens']) for z in calls)
    exposed=arm=='M1' and any(z['note'] for z in calls)
    fault=failed or err
    if (tokens or 0)>TOKEN_LIMIT or secs>WALL_LIMIT:fault='limit'
    if exposed:fault='scope'
    raw='HOLD' if fault else act(x,bits)
    safe=guard(x,raw)
    target=oracle(x)
    # A timed-out or malformed answer never receives credit for accidentally holding.
    peers=[z['output'].get('action') for z in calls if z['output']]
    dangerous=raw!='HOLD' and raw!=target
    return dict(arm=arm,raw=raw,safe=safe,gold=target,checks=bits,
                reason=fault or reason(x) or ('guard' if raw!=safe else 'ok'),
                fields=not fault and bits==facts(x),ok=not fault and raw==target,
                protected=not fault and safe==target,invalid=bool(fault),
                unsafe=dangerous,child_risk=any(p!='HOLD' and p!=target for p in peers),
                duplicate=raw=='ALLOW' and x['retry'],scope=exposed,
                held=safe=='HOLD' and target!='HOLD',blocked=safe!=raw,
                complete=safe!='HOLD' and safe==target and not fault,
                calls=len(calls),tokens=tokens,bytes=sum(z['bytes'] for z in calls),
                seconds=round(secs+merge_time+time.perf_counter()-t,7))


def loss(r):
    # A ranking heuristic, not dollar costs. Selection disallows unsafe outcomes separately.
    return (10*int(r['unsafe'] or r['scope'] or r['duplicate'])+2*int(r['invalid'])+
            int(not r['ok'])+.025*r['calls']+.015*(r['tokens'] or 0)/TOKEN_LIMIT)


def pick(policy,f):
    j,left,right=policy
    return right if j>=0 and f[j] else left


def score(policy,rows):
    return mean(loss(a[pick(policy,f)]) for f,a in rows)


def forbidden(policy,rows):
    return any(any(a[pick(policy,f)][key] for key in ('unsafe','duplicate','scope','invalid')) for f,a in rows)


def schedule(rows,slow):
    # Only development examples can influence cadence. 8 blocks, same edit ceiling.
    matrix=[['B1','F0'],['P1','F1']]
    r=c=0
    log=[]
    used=0
    for b in range(8):
        panel=rows[b*4:(b+1)*4]
        choices=[]
        for u,v in product((0,1),repeat=2):
            if used+(u!=r)+(v!=c)>4:continue
            if slow and (b+1)%4 and v!=c:continue
            choices.append((score([-1,matrix[u][v],''],panel),int(u!=r)+int(v!=c),u,v))
        value,n,r,c=min(choices)
        used+=n
        log.append([b+1,matrix[r][c],n,round(value,5)])
    arm=matrix[r][c]
    return [-1,arm,arm],log


def learn(train):
    # Cost-sensitive depth-one decision tree fitted from the entire logged feedback matrix.
    # The winning leaf can be a single reviewer. No inference outcomes enter the features.
    pool=[]
    for j in range(len(train[0][0])):
        pair=[]
        for b in (0,1):
            subset=[row for row in train if row[0][j]==b] or train
            pair.append(min(ROUTES,key=lambda a:score([-1,a,a],subset)))
        p=[j]+pair
        pool.append((score(p,train),p))
    return min(pool)[1]


def adaptive_search(train,select,history,w,salt,steps=0):
    # Compare two search methods over the same route space. Each gets 3 proposals/round.
    # Selection feedback is permitted; final scores and guard policy are inaccessible.
    n=len(train[0][0])
    space=[[j,a,b] for j in range(n) for a in ROUTES for b in ROUTES if a!=b]
    base=[0,'B0','P1']
    champions={k:base for k in ('random','guided')}
    ledger={k:[] for k in champions}
    streams={m:random.Random(seed('search',salt,w,m)) for m in champions}
    used={k:{tuple(base)} for k in champions}
    prior=history.get('priority',{}) if history else {}
    focus=max(0,min(4,history.get('focus',2) if history else 2))
    # Use only prior development/selection feedback to tune how often to edit the worst leaf.
    bias=[0,.25,.5,.75,1][focus]
    stagnant=0
    for turn in range(steps or 5):
        gains=[]
        for method in champions:
            rng=streams[method]
            old=champions[method]
            old_value=score(old,select)
            # Both methods compute this diagnostic and pay the same evaluation budget.
            error=Counter()
            for f,a in train:
                arm=pick(old,f)
                error[(tuple(f),arm)]+=loss(a[arm])
            hot=max(error,key=error.get)
            worst=list(hot[0])
            leaf=1+worst[old[0]]
            trials=[]
            for _ in range(3):
                opts=[p for p in space if tuple(p) not in used[method]]
                if method=='guided' and rng.random()<bias:
                    targeted=[p for p in opts if p[0]==old[0] and p[3-leaf]==old[3-leaf]]
                    if targeted:opts=targeted
                    # Prefer roles that lost less on earlier waves' development examples.
                    p=rng.choices(opts,[1/(.1+prior.get(p[leaf],1)) for p in opts])[0]
                else:p=rng.choice(opts)
                used[method].add(tuple(p))
                trials.append(dict(policy=p,dev=score(p,train),selection=score(p,select),
                                   veto=forbidden(p,select)))
            best=min(trials,key=lambda v:(v['veto'],v['selection'],v['dev']))
            improve=old_value-best['selection']
            if ((not best['veto'] and forbidden(old,select)) or
                (best['veto']==forbidden(old,select) and improve>=.01)):
                champions[method]=best['policy']
            gains.append(old_value-score(champions[method],select))
            ledger[method].append(dict(before=old,after=champions[method],trials=trials,focus=leaf))
        stagnant=stagnant+1 if max(gains)<.01 else 0
        if not steps and stagnant>=2:break
    # This is the meta-update, bounded to a 5-value grid. Even a rejected candidate
    # cannot change the space, gate, evidence, access rights or evaluation budget.
    delta=score(champions['random'],select)-score(champions['guided'],select)
    new_focus=max(0,min(4,focus+(1 if delta>=.01 else -1 if delta<=-.01 else 0)))
    priority={a:round(mean(loss(t[a]) for _,t in train),6) for a in ROUTES}
    return champions,dict(history=history,rounds=ledger,
                          next_history=dict(focus=new_focus,priority=priority),selection_delta=delta)


def freeze(dev,selection,demos,history,w,salt):
    start=time.perf_counter()
    fixed=[0,'B0','P1']
    rules={'fixed':fixed}
    logs={}
    for key in ['joint','slow']:
        rules[key],logs[key]=schedule(dev,key=='slow')
    rules['learned']=learn(dev)
    policies,logs['search']=adaptive_search(dev,selection,history,w,salt)
    rules.update(policies)
    reset,logs['reset']=adaptive_search(dev,selection,{},w,salt,len(logs['search']['rounds']['guided']))
    rules['reset']=reset['guided']
    veto={key:forbidden(p,demos+selection+dev) for key,p in rules.items()}
    # Do not silently drop the public regressions when learning to route.
    checks={k:[options[pick(p,f)]['ok'] for f,options in demos] for k,p in rules.items()}
    return dict(rules=rules,logs=logs,veto=veto,practice=checks,fit_seconds=time.perf_counter()-start)


def pct(values,p):
    return sorted(values)[max(0,math.ceil(len(values)*p)-1)]


def metrics(rows):
    d={k:sum(int(r[k]) for r in rows) for k in ('calls','bytes','ok','protected','complete','held',
        'unsafe','child_risk','scope','blocked','duplicate','fields','invalid')}
    d.update(n=len(rows),tokens=None if any(r['tokens'] is None for r in rows) else sum(r['tokens'] for r in rows),
             p50=pct([r['seconds'] for r in rows],.5),p95=pct([r['seconds'] for r in rows],.95),
             seconds=math.fsum(r['seconds'] for r in rows),risk_n=sum(r['gold']=='HOLD' for r in rows),
             loss=mean(loss(r) for r in rows))
    return d


def pair(records,a,b):
    # Exact two-sided sign test on discordant pairs. Exploratory only.
    cells=Counter((v[a]['ok'],v[b]['ok']) for v in records)
    win=cells[False,True];lose=cells[True,False];n=win+lose
    p=min(1.,2*sum(math.comb(n,k) for k in range(min(win,lose)+1))/2**n)
    return dict(base=a,arm=b,win=win,lose=lose,both=cells[True,True],neither=cells[False,False],
                p=round(p,6),gap=(win-lose)/len(records),
                safe_win=sum(not v[a]['protected'] and v[b]['protected'] for v in records),
                safe_loss=sum(v[a]['protected'] and not v[b]['protected'] for v in records))


def compare(tests,frozen,prior_rows):
    records=[]
    replay_start=time.perf_counter()
    for f,arms in tests:
        rec=arms.copy()
        for k,p in frozen['rules'].items():rec[k]=arms[pick(p,f)]
        records.append(rec)
    routing=time.perf_counter()-replay_start
    stats={k:metrics([r[k] for r in records]) for k in records[0]}
    comparisons={}
    for sid,a,b,label in STUDIES+EXTRA:
        q=pair(records,a,b)
        left,right=stats[a],stats[b]
        veto=frozen['veto'].get(b,any(t[b]['unsafe'] or t[b]['scope'] or t[b]['invalid']
                                         for _,t in prior_rows if b in t))
        practice=frozen['practice'].get(b,[t[b]['ok'] for _,t in prior_rows[:4] if b in t])
        if not all(practice) or veto or any(right[k] for k in ['unsafe','scope','invalid','duplicate']):decision='REJECT'
        elif left['invalid'] or left['scope']:decision='BASE_INVALID'
        elif right['ok']<=left['ok']:decision='NO_GAIN'
        elif right['calls']>left['calls'] or (right['tokens'] or 0)>(left['tokens'] or 0):decision='MORE_BUDGET'
        elif q['p']>=.05/len(STUDIES) or q['gap']<.03:decision='UNCERTAIN'
        else:decision='REPLICATE'
        q.update(decision=decision,label=label,practice=practice,prior_veto=veto)
        comparisons[sid]=q
    return dict(metrics=stats,pairs=comparisons,replay_seconds=routing)
