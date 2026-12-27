"""Manual, finite rehearsal of a local graph under an execution quota.

The only registered tool is the local synthetic stock graph. No credentials or
provider framework is connected. Non-zero prices exist only in unit tests.
"""
from concurrent.futures import FIRST_COMPLETED,ThreadPoolExecutor,wait
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import argparse
import json

import dispatch
import policy
import resources
import team_graph

TARIFF=resources.Rate('weekend-stock','free-v1',0,0,0,0)
CEILING=resources.Usage(1,0,0,1000)


def run_task(meter,work,plan):
    identity=policy.digest(plan)
    maximum=meter.reserve(work.key,1,TARIFF.tool,TARIFF.revision,CEILING,identity)
    if not maximum['acquired']:
        return dict(state='REPLAY_BLOCKED',key=work.key,external_actions=0)
    started=perf_counter_ns()
    try:
        result,done=team_graph.execute(plan)
    except policy.Problem:
        spent=ceil((perf_counter_ns()-started)/1e6)
        meter.complete(work.key,1,resources.Usage(1,0,0,spent),state='FAILED')
        return dict(state='TOOL_REJECTED',key=work.key,external_actions=0)
    except Exception:
        meter.complete(work.key,1,state='UNCERTAIN')
        raise
    spent=ceil((perf_counter_ns()-started)/1e6)
    receipt=meter.complete(work.key,1,resources.Usage(1,0,0,spent))
    if receipt['reason']:
        return dict(key=work.key,state=receipt['reason'],external_actions=0)
    return dict(key=work.key,state=result['state'],steps=len(done),tool_ms=spent,
                price_revision=TARIFF.revision,fee_micro_krw=receipt['actual_micro'],
                external_actions=result['external_actions'])


def run(root,employees=5,slots=1,call_limit=None):
    if type(employees) is not int or employees not in (1,5,10,50):
        raise ValueError('employee count')
    calls=employees if call_limit is None else call_limit
    if type(calls) is not int or not 0<=calls<=employees:
        raise ValueError('call quota')
    lane=dispatch.Lane(slots,employees)
    meter=resources.Meter(root,'research',resources.Usage(calls,0,0,employees*CEILING.time_ms),0,[TARIFF])
    fixture=team_graph.load()
    plans={}
    for i in range(employees):
        name='d%02d'%i
        data={**fixture['base'],**fixture['variants'][i%len(fixture['variants'])]['patch']}
        source=team_graph.normalize(data,fixture['policy']['budget_krw'])
        plans[name]=team_graph.plan(source,'synthetic-v1',meter.workspace,name)
        lane.submit(dispatch.Work(name,meter.workspace,name,0,10**18))
    outputs=[]
    with ThreadPoolExecutor(slots) as pool:
        active={}
        while len(outputs)<len(plans):
            while (ticket:=lane.claim(perf_counter_ns())) is not None:
                work=ticket.work
                active[pool.submit(run_task,meter,work,plans[work.key])]=ticket
            if not active:
                raise RuntimeError('incomplete schedule')
            finished,_=wait(active,return_when=FIRST_COMPLETED)
            for future in finished:
                claim=active.pop(future)
                try:
                    row=future.result()
                except policy.Problem as exc:
                    if exc.code not in ('RESOURCE_EXHAUSTED','UNRESOLVED_USAGE','QUOTA_BLOCKED'):
                        raise
                    row=dict(key=claim.work.key,state=exc.code,external_actions=0)
                result='OK' if row.get('steps') is not None else 'HOLD'
                lane.finish(claim,perf_counter_ns(),result)
                outputs.append(row)
    return dict(ledger=meter.audit(),admission=lane.status(),cost=meter.status(),
                outputs=sorted(outputs,key=lambda r:r['key']),model_calls=0,
                external_actions=sum(r['external_actions'] for r in outputs))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--employees',type=int,choices=(1,5,10,50),default=5)
    cli.add_argument('--slots',type=int,choices=(1,2,4),default=1)
    cli.add_argument('--call-limit',type=int)
    args=cli.parse_args()
    with TemporaryDirectory() as scratch:
        print(json.dumps(run(Path(scratch),args.employees,args.slots,args.call_limit),sort_keys=True))
