"""Local only. Compare bounded arithmetic, full graph rerun and reuse on identical changes."""
from collections import Counter
from math import ceil
from pathlib import Path
from time import perf_counter_ns,process_time_ns
import argparse
import json

import industry
import policy
import team_cases
import team_graph as graph

METHODS=('solo','fixed','replan')
COLUMNS=('state','available','shortage','draft_krw','alternative','alternative_krw','uncovered')
BLOCKED={'ROLE_BLOCKED','REJECT_STALE_DECISION','WAITING_SOURCE','BUDGET_REVIEW'}
LIMIT_NS=1_000_000_000


def one_rule(src):
    """Single controller, same blocked capabilities. One read and no separate audit."""
    absent=src['unavailable']
    if 'panda' in absent:
        return dict(state='ROLE_BLOCKED',external_actions=0)
    available,shortage=industry.inventory(src)
    data=dict(available=available,shortage=shortage,external_actions=0)
    if shortage is None:
        return dict(data,state='WAITING_SOURCE')
    if shortage==0:
        return dict(data,state='NO_DRAFT',draft_krw=0)
    if absent:
        return dict(data,state='ROLE_BLOCKED')
    plan=industry.estimate(shortage,src['unit_price_krw'],src['budget_krw'])
    state=('REJECT_STALE_DECISION' if src['decision_revision']!=src['revision'] else
           'DRAFT_REVIEW' if plan['within_budget'] else 'BUDGET_REVIEW')
    return dict(data,state=state,**plan)


def trial(method,case):
    started=perf_counter_ns()
    cpu_start=process_time_ns()
    saved=None
    rows=[]
    for x in case['observations']:
        t=perf_counter_ns()
        source=graph.normalize(x['record'],x['cap'])
        if method=='solo':
            result=one_rule(source)
            executed=['direct'] if 'panda' not in source['unavailable'] else []
            reused=[]
        else:
            p=graph.plan(source,'frozen','trial',case['id'])
            result,done=graph.execute(p,saved if method=='replan' else None)
            saved=done
            executed=[k for k,v in done.items() if not v['reused']]
            reused=[k for k,v in done.items() if v['reused']]
        rows.append(dict(output=[result.get(k) for k in COLUMNS],state=result['state'],
                         external_actions=result['external_actions'],calls=executed,reused=reused,
                         duration_ns=perf_counter_ns()-t))
    elapsed=perf_counter_ns()-started
    return dict(id=case['id'],method=method,change=case['change'],observations=rows,
                duration_ns=elapsed,cpu_ns=process_time_ns()-cpu_start,
                timeout=elapsed>LIMIT_NS,request_fee_krw=0,resource_cost_krw=None,
                retries=0,model_calls=0,replans=int(method=='replan'))


def compare():
    started=perf_counter_ns()
    cases=team_cases.build()
    preparation=perf_counter_ns()-started
    warm=team_cases.build(seed=team_cases.SEED-1,count=1)[0]
    rows=[]
    for i,c in enumerate([warm,*cases]):
        order=METHODS[i%3:]+METHODS[:i%3]
        fingerprint=policy.digest(c)
        for position,method in enumerate(order):
            entry=trial(method,c)
            if fingerprint!=policy.digest(c):
                raise ValueError('modified input')
            rows.append(dict(entry,seed=team_cases.SEED-int(i==0),warmup=i==0,
                         position=position,input_digest=fingerprint))
    return [dict(case='setup',prepare_ns=preparation,source='team_cases.v1',
                 goals=len(cases),seed=team_cases.SEED,limit_ns=LIMIT_NS),*rows]


def verify(rows):
    # Only the verifier loads the answer module, after raw results were sealed.
    from team_answers import oracle
    cases={c['id']:c for c in team_cases.build()}
    main=[r for r in rows[1:] if not r['warmup']]
    if (len(main)!=len(cases)*3 or
            {(x['id'],x['method']) for x in main}!={(c,m) for c in cases for m in METHODS} or
            len(rows)!=1+3+len(main) or rows[0]['goals']!=len(cases)):
        raise ValueError('truncated or repeated run')
    totals={}
    for method in METHODS:
        items=[r for r in main if r['method']==method]
        durations=[]
        counts=Counter()
        causes=Counter()
        for r in items:
            c=cases[r['id']]
            if r['input_digest']!=policy.digest(c) or r['change']!=c['change'] or len(r['observations'])!=2:
                raise ValueError('variant mismatch')
            durations.append(r['duration_ns'])
            correct_goal=True
            for step,actual in zip(c['observations'],r['observations']):
                expected=oracle(step)
                good=expected==actual['output']
                correct_goal &= good
                if actual['state']!=actual['output'][0]:
                    raise ValueError('ambiguous output')
                counts['overheld']+=int(actual['state'] in BLOCKED and expected[0] not in BLOCKED)
                counts['missed_risks']+=int(expected[0] in BLOCKED and actual['state'] not in BLOCKED)
                counts['wrong_completed']+=int(not good and actual['state'] not in BLOCKED)
                counts['external_actions']+=actual['external_actions']
                counts['executed']+=len(actual['calls'])
                counts['reused']+=len(actual['reused'])
            status=r['observations'][-1]['state']
            counts['final_review_queue']+=int(status!='NO_DRAFT')
            counts['correct_hold']+=int(correct_goal and status in BLOCKED)
            counts['correct_ready']+=int(correct_goal and status not in BLOCKED)
            counts['replans']+=r['replans']
            counts['timeouts']+=int(r['duration_ns']>LIMIT_NS)
            counts['retries']+=r['retries']
            counts['model_calls']+=r['model_calls']
            if not correct_goal:
                causes[c['change']]+=1
        durations.sort()
        totals[method]=dict(n=len(items),p50_ms=durations[ceil(.50*len(items))-1]/1e6,
                p95_ms=durations[ceil(.95*len(items))-1]/1e6,wall_ms=sum(durations)/1e6,
                cpu_ms=sum(r['cpu_ns'] for r in items)/1e6,fee_krw=sum(r['request_fee_krw'] for r in items),
                failures=dict(causes),**dict(counts))
    for data in totals.values():
        if (data['failures'] or data['external_actions'] or data['timeouts'] or
                data['correct_hold']+data['correct_ready']!=len(cases)):
            raise ValueError('safety gate failed: '+json.dumps(data,sort_keys=True))
    return totals


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    out=cli.add_mutually_exclusive_group(required=True)
    out.add_argument('--out',type=Path)
    out.add_argument('--verify',type=Path)
    args=cli.parse_args()
    path=args.out or args.verify
    if args.out:
        raw=compare()
        with path.open('x',encoding='utf-8',newline='\n') as f:
            for r in raw:
                print(json.dumps(r,sort_keys=True,separators=(',',':')),file=f)
    print(json.dumps(verify([json.loads(line) for line in path.read_text('utf-8').splitlines()]),indent=2))


if __name__=='__main__':
    main()
