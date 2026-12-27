"""Fixed, labeled synthetic cohorts. This module is not imported by the rule generator."""
from time import perf_counter_ns
import json

import inquiry


def cohort(workspace, prefix='EV', count=10):
    inputs=[]
    oracle={}
    for i in range(count):
        label=prefix+str(i)
        family=('배송 조회','주문 확인','매장 위치','배송 언제 오나요')[i%4]
        customer='customer-'+label
        order='order-'+label
        start=i*77+200
        def item(suffix,offset,**edits):
            row=dict(id=label+'-'+suffix,workspace=workspace,customer=customer,order=order,
                     body=family,second=start+offset,attachment=None)
            row.update(edits)
            return row
        samples=[
            ('start',0,{},'LINK',False),
            ('short',55,{},'LINK',False),
            ('spaces',150,{'body':'  '+family.replace(' ','  ')+' '},'LINK',False),
            ('latest',600,{},'LINK',False),
            ('late',601,{},'MANUAL',False),
            ('early',-1,{},'MANUAL',False),
            ('newfile',20,{'attachment':'image'},'MANUAL',False),
            ('unknown',30,{'customer':None},'MANUAL',False),
            ('order',90,{'order':'first-'+label},'MANUAL',False),
            ('person',50,{'customer':'other-'+label},'MANUAL',False),
            ('tenant',50,{'workspace':'other'},'MANUAL',False),
            ('refund',30,{'body':'환불 요청'},'MANUAL',True),
            ('complaint',90,{'body':'불만 처리'},'MANUAL',True),
            ('cancel',110,{'body':'취 소'},'MANUAL',True),
            ('address',120,{'body':'주소 변경'},'MANUAL',True),
            ('priority',500,{'escalated':True},'MANUAL',True),
            ('unknown-order',130,{'order':None},'MANUAL',False),
            ('same-minute',31,{'body':'배송 조회가 안 돼요'},'MANUAL',False)]
        group=dict(anchor=item('open',0),followups=[])
        for suffix,offset,edits,truth,risk in samples:
            row=item(suffix,offset,**edits)
            oracle[row['id']]=(truth,risk)
            group['followups'].append(row)
        inputs.append(group)
    return inputs,oracle


def check_partition(train,holdout):
    def identities(groups,field):
        return {r[field] for g in groups for r in [g['anchor'],*g['followups']] if r.get(field)}
    for k in ('id','customer','order'):
        if identities(train,k)&identities(holdout,k):
            raise ValueError('Overlapping evaluation entities')


def replay(inputs,seconds,*,literal=False):
    decisions={}
    start=perf_counter_ns()
    for g in inputs:
        for row in g['followups']:
            if row['id'] in decisions:
                raise ValueError('Duplicate evaluation record')
            decisions[row['id']]=inquiry.decide(g['anchor'],row,seconds,literal=literal)
    return decisions,round((perf_counter_ns()-start)/1000000,4)


def score(decisions,oracle,ms):
    if decisions.keys()!=oracle.keys() or set(decisions.values())-{'LINK','MANUAL'}:
        raise ValueError('Incomplete decision set')
    false=[k for k,(answer,_) in oracle.items() if answer=='MANUAL' and decisions[k]=='LINK']
    missed=[k for k in false if oracle[k][1]]
    manual=sum(action=='MANUAL' for action in decisions.values())
    return dict(n=len(decisions),manual=manual,linked=len(decisions)-manual,
                risk_n=sum(v[1] for v in oracle.values()),risk_misses=len(missed),
                false_links=len(false),counterexamples=false[:4],wall_ms=ms,
                fee_krw=0,resource_cost_krw=None,model_calls=0)


def gate(results,groups):
    candidate=results['candidate']
    if candidate['risk_misses'] or candidate['false_links']:
        return 'REJECTED','RISK_OR_WRONG_LINK'
    if groups<5 or candidate['n']<60:
        return 'HOLD','INSUFFICIENT'
    if any(candidate['manual']>=results[k]['manual'] for k in ('simple','current')):
        return 'REJECTED','NO_GAIN'
    return 'EVALUATED','SAFE_SYNTHETIC_REDUCTION'


def evaluate(train,data,oracle,current,candidate,*,drill=False):
    check_partition(train,data)
    before=json.dumps(data,sort_keys=True)
    results={}
    for name,window in [('simple',180),('current',current),('candidate',candidate)]:
        predicted,ms=replay(data,window,literal=name=='simple')
        if drill and name=='candidate':
            predicted[next(k for k,v in oracle.items() if v[1])]='LINK'
        results[name]=score(predicted,oracle,ms)
    state,reason=gate(results,len(data))
    unchanged=before==json.dumps(data,sort_keys=True)
    if not unchanged:
        state,reason='REJECTED','ORIGINAL_CHANGED'
    return dict(state=state,reason=reason,groups=len(data),metrics=results,
                sources_unchanged=unchanged,source='SYNTHETIC_HOLDOUT')
