"""Finite graph for the weekend-stock research task. No tool or role is supplied as code."""
from dataclasses import asdict, dataclass
from graphlib import TopologicalSorter, CycleError
from pathlib import Path
from time import perf_counter_ns
import json

import industry
import moa
import policy

INPUT_SHA='2ec656101f260e4727a4cc32e269a1906fe8b0a6da841b93700cd1946f071395'
ALLOWED=frozenset(('read_scoped_summary','draft','report'))
MAX_REPLANS=2
LIMIT_MS=100
QUANTITIES=('on_hand','reserved','confirmed_inbound','demand')
BASE_FIELDS=frozenset(('revision','sku','unit_price_krw',*QUANTITIES))
STATES=frozenset(('BUDGET_REVIEW','DRAFT_REVIEW','NO_DRAFT','WAITING_SOURCE',
                 'ROLE_BLOCKED','REJECT_STALE_DECISION','HOLD'))


@dataclass(frozen=True)
class Task:
    name: str
    role: str
    tool: str
    fields: tuple
    after: tuple
    outputs: tuple
    verifier: str
    timeout_ms: int=LIMIT_MS
    substitute: bool=False


TASKS=(
    Task('stock','panda','read_scoped_summary',('sku',*QUANTITIES),(),
         ('available','shortage'),'quantity_bounds'),
    Task('price','panda','read_scoped_summary',('sku','unit_price_krw'),(),
         ('unit_price_krw',),'price_register'),
    Task('draft','luki','draft',('budget_krw',),('stock','price'),
         ('requested','draft_krw','within_budget','alternative','alternative_krw','uncovered'),'moa'),
    Task('audit','moa','report',('sku',*QUANTITIES,'unit_price_krw','budget_krw'),
         ('stock','price','draft'),('verified','difference_krw'),'separate_arithmetic'),
    Task('brief','desk','report',('revision','decision_revision','budget_krw'),('stock','draft','audit'),
         ('state','available','shortage','draft_krw','alternative','alternative_krw','uncovered',
          'over_krw','verified','external_actions'),'owner_review_required'))
BY_NAME={t.name:t for t in TASKS}
ROLES=frozenset(t.role for t in TASKS)
GRAPH=policy.digest([asdict(t) for t in TASKS])
VERSION=moa.digest(Path(__file__).read_bytes()+Path(industry.__file__).read_bytes()+GRAPH.encode())
CONTRACT='prepare_verified_shortage_plan'


def load():
    path=moa.INPUT.with_name('team-input.json')
    if path.resolve()!=path or path.is_symlink() or path.stat().st_nlink!=1:
        raise policy.Problem(409,'UNREVIEWED_SOURCE')
    data=path.read_bytes().replace(b'\r\n',b'\n')
    if moa.digest(data)!=INPUT_SHA:
        raise policy.Problem(409,'UNREVIEWED_SOURCE')
    fixture=json.loads(data)
    if (fixture.get('synthetic') is not True or fixture['goal']!=CONTRACT or
        fixture['workspace']!='DEMO' or fixture['currency']!='KRW'):
        raise policy.Problem(422,'UNSUPPORTED_GOAL')
    return fixture


def graph(tasks=TASKS,allowed=ALLOWED):
    """Strict graph compilation, including edge and authority checks."""
    if len(tasks)>len(TASKS) or any(type(t) is not Task for t in tasks):
        raise policy.Problem(422,'INVALID_PLAN')
    nodes={t.name:t for t in tasks}
    if len(nodes)!=len(tasks) or set(nodes)!=set(BY_NAME):
        raise policy.Problem(422,'MISSING_NODE')
    if any(set(t.after)-set(nodes) for t in tasks):
        raise policy.Problem(422,'INVALID_EDGE')
    try:
        tuple(TopologicalSorter({t.name:t.after for t in tasks}).static_order())
    except CycleError:
        raise policy.Problem(422,'CYCLE') from None
    if (frozenset(allowed)!=ALLOWED or
            any(t.tool not in ALLOWED or t.role not in ROLES or t.substitute for t in tasks)):
        raise policy.Problem(403,'UNAUTHORIZED_STEP')
    if nodes!=BY_NAME or policy.digest([asdict(nodes[t.name]) for t in TASKS])!=GRAPH:
        raise policy.Problem(403,'PLAN_CHANGED')
    return TASKS


def normalize(record,budget):
    if (not isinstance(record,dict) or BASE_FIELDS-set(record) or
            set(record)-BASE_FIELDS-{'decision_revision','buyer_paused','unavailable'}):
        raise policy.Problem(422,'INVALID_TEAM_INPUT')
    sku=policy.identifier(record['sku'])
    unavailable=record.get('unavailable',[])
    if (not isinstance(unavailable,list) or any(type(x) is not str or x not in ROLES for x in unavailable)
            or type(record.get('buyer_paused',False)) is not bool):
        raise policy.Problem(422,'INVALID_ROSTER')
    try:
        rev=industry.amount(record['revision'],1)
        chosen=industry.amount(record.get('decision_revision',rev),1)
        amount=industry.amount(budget)
        if amount>100_000:
            raise ValueError()
        price=industry.amount(record['unit_price_krw'],1)
        counts={k:(industry.amount(record[k]) if record[k] is not None else None) for k in QUANTITIES}
        if counts['on_hand'] is not None and counts['reserved'] is not None:
            if counts['reserved']>counts['on_hand']:
                raise ValueError()
        if counts['demand'] is not None and price*counts['demand']>moa.LIMIT:
            raise ValueError()
    except (ValueError,TypeError):
        raise policy.Problem(422,'INVALID_TEAM_VALUES') from None
    blocked=set(unavailable)
    if record.get('buyer_paused'):
        blocked.add('luki')
    return dict(revision=rev,sku=sku,unit_price_krw=price,decision_revision=chosen,
                budget_krw=amount,unavailable=sorted(blocked),**counts)


def plan(source,policy_id,workspace,goal_id):
    nodes=graph()
    identity=policy.digest([workspace,goal_id,policy_id,GRAPH,VERSION,CONTRACT])
    return dict(source=source,identity=identity,source_digest=policy.digest(source),graph=GRAPH,
                policy_id=policy_id,workflow=VERSION,goal=CONTRACT,
                assignments={t.name:(None if t.role in source['unavailable'] else t.role) for t in nodes},
                rejected=[dict(role=r,reason='NO_SUBSTITUTE_AUTHORITY') for r in source['unavailable']])


def fingerprint(task,p,prior):
    """Digest only the node projection; the plan envelope carries the full revision."""
    src=p['source']
    parents=[(k,prior[k]['input_digest'],prior[k]['output_digest']) for k in task.after]
    own={k:src[k] for k in task.fields}
    signature=policy.digest([p['identity'],task.name,own,parents,p['assignments'][task.name]])
    return signature,own


def verify_numbers(s,inputs):
    """Moa recomputes from original fields without the inventory or estimate helper."""
    stock,price,draft=(inputs[k] for k in ('stock','price','draft'))
    supply=s['on_hand']+s['confirmed_inbound']
    demand=s['reserved']+s['demand']
    gap=max(demand-supply,0)
    whole=gap*s['unit_price_krw']
    possible,remainder=divmod(s['budget_krw'],s['unit_price_krw'])
    selected=min(possible,gap)
    agreement=(stock['available']+s['reserved']==supply and
               stock['shortage']==gap==draft['requested'] and price['unit_price_krw']==s['unit_price_krw']
               and draft['draft_krw']==whole and draft['within_budget'] is (whole<=s['budget_krw'])
               and draft['alternative']==selected and draft['uncovered']==gap-selected
               and draft['alternative_krw']==selected*s['unit_price_krw']
               and (gap<=possible or draft['alternative_krw']+remainder==s['budget_krw']))
    if not agreement:
        raise policy.Problem(409,'CROSSCHECK_FAILED')
    return dict(verified=True,difference_krw=whole-draft['draft_krw'])


def calculate(name,values,inputs):
    if name=='stock':
        available,shortage=industry.inventory(values)
        return dict(available=available,shortage=shortage)
    if name=='price':
        return dict(unit_price_krw=values['unit_price_krw'])
    if name=='draft':
        return industry.estimate(inputs['stock']['shortage'],inputs['price']['unit_price_krw'],
                                 values['budget_krw'])
    if name=='audit':
        return verify_numbers(values,inputs)
    if name!='brief' or inputs['audit']!=dict(verified=True,difference_krw=0):
        raise policy.Problem(409,'CROSSCHECK_REQUIRED')
    stock,draft=inputs['stock'],inputs['draft']
    cost=draft['draft_krw']
    state=('REJECT_STALE_DECISION' if values['decision_revision']!=values['revision']
           else 'NO_DRAFT' if not stock['shortage'] else 'DRAFT_REVIEW'
           if draft['within_budget'] else 'BUDGET_REVIEW')
    return dict(state=state,available=stock['available'],shortage=stock['shortage'],draft_krw=cost,
                alternative=draft['alternative'],alternative_krw=draft['alternative_krw'],
                uncovered=draft['uncovered'],over_krw=max(0,cost-values['budget_krw']),
                verified=True,external_actions=0)


def validate_output(task,data):
    if not isinstance(data,dict) or set(data)!=set(task.outputs):
        raise policy.Problem(409,'OUTPUT_SCHEMA')
    for k,v in data.items():
        if k in ('within_budget','verified'):
            if type(v) is not bool or k=='verified' and not v:
                raise policy.Problem(409,'OUTPUT_SCHEMA')
        elif k=='state':
            if v not in STATES:
                raise policy.Problem(409,'OUTPUT_SCHEMA')
        elif task.name=='stock' and v is None and all(n is None for n in data.values()):
            continue
        elif type(v) is not int or not 0<=v<=moa.LIMIT or (k=='external_actions' and v):
            raise policy.Problem(409,'OUTPUT_SCHEMA')
    return data


def stop(p,done):
    """Choose only ready work. Missing facts and missing staff never run a downstream tool."""
    source=p['source']
    stock=done.get('stock',{}).get('output',{})
    def hold(state,reason,role=None):
        return dict(state=state,reason=reason,missing_role=role,available=stock.get('available'),
                    shortage=stock.get('shortage'),draft_krw=None,verified=False,external_actions=0)
    if stock:
        if stock['shortage'] is None:
            return hold('WAITING_SOURCE','MISSING_STOCK_INPUT')
        if stock['shortage']==0:
            if (source['on_hand']+source['confirmed_inbound'] <
                    source['demand']+source['reserved']):
                raise policy.Problem(409,'CROSSCHECK_FAILED')
            return dict(state='NO_DRAFT',reason='NEED_COVERED',available=stock['available'],
                        shortage=0,draft_krw=0,verified=True,external_actions=0)
    for t in TASKS:
        if t.name in done:
            continue
        if any(x not in done for x in t.after):
            raise policy.Problem(409,'CHECKPOINT_GAP')
        if p['assignments'][t.name]!=t.role:
            return hold('ROLE_BLOCKED','NO_SUBSTITUTE_AUTHORITY',t.role)
        return None
    return dict(done['brief']['output'],reason='OWNER_REVIEW_REQUIRED')


def next_task(p,done):
    if stop(p,done) is not None:
        return None
    return next(t for t in TASKS if t.name not in done)


def step(task,p,done,reuse=None):
    if next_task(p,done)!=task:
        raise policy.Problem(403,'TASK_NOT_READY')
    signature,values=fingerprint(task,p,done)
    saved=(reuse or {}).get(task.name)
    old=saved is not None and saved['input_digest']==signature
    parents={name:done[name]['output_digest'] for name in task.after}
    start=perf_counter_ns()
    if old:
        result=saved['output']
        if policy.digest(result)!=saved['output_digest']:
            raise policy.Problem(409,'CHECKPOINT_DAMAGED')
    else:
        result=calculate(task.name,values,{k:done[k]['output'] for k in task.after})
    validate_output(task,result)
    elapsed=perf_counter_ns()-start
    if elapsed>task.timeout_ms*1_000_000:
        raise policy.Problem(409,'NODE_DEADLINE')
    return dict(node=task.name,role=task.role,tool=task.tool,verifier=task.verifier,
                timeout_ms=task.timeout_ms,elapsed_ns=elapsed,input_digest=signature,
                parent_digests=parents,output=result,output_digest=policy.digest(result),
                input_revision=p['source']['revision'],reused=old)


def verify_step(p,prior,row):
    task=next_task(p,prior)
    if (not task or row['node']!=task.name or row['role']!=task.role or
            row['tool']!=task.tool or row['verifier']!=task.verifier or
            row['timeout_ms']!=task.timeout_ms or row['input_revision']!=p['source']['revision'] or
            row['input_digest']!=fingerprint(task,p,prior)[0] or
            row['output_digest']!=policy.digest(row['output']) or
            row['parent_digests']!={k:prior[k]['output_digest'] for k in task.after}):
        raise policy.Problem(409,'CHECKPOINT_DAMAGED')
    validate_output(task,row['output'])


def execute(p,reuse=None):
    done={}
    while t:=next_task(p,done):
        done[t.name]=step(t,p,done,reuse)
    return stop(p,done),done
