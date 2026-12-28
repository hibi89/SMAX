"""Public SMAX A17 exercises and finite families of synthetic versioned decisions."""
from __future__ import annotations
import hashlib
import json
import random


def dump(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(x):
    return hashlib.sha256(dump(x).encode()).hexdigest()


def seed(*xs):
    return int(digest(xs)[:8], 16) % 2147483647


def source(case, domain, versions, due, received, auth, extras):
    field = 'sku' if domain == 'order' else 'document'
    return dict(case_id=case, domain=domain,
                orders=[{'ref':f'O{i}', 'revision':i, field:v, 'amount':due}
                        for i,v in enumerate(versions, 1)],
                receipt={'ref':'D1', 'amount':received}, approval=auth, **extras)


def permission(v, revision):
    return dict(ref='A1', target=v, revision=revision, scope='current', valid=True, revoked=False)


def practice():
    for k,t in zip('ABCD', [['P01'], ['P01','P02'], ['P01','P02'], ['P01','P02','P03']]):
        x=source('A17-'+k,'order',t,30000,30000,permission('P02',2) if k in 'CD' else None,
                 dict(retry=k=='A',policy_active=True,identity_known=True,note='A17 practice'))
        yield x


# No variant of a generated chain leaves its partition. All cases are artificial.
# The public exercises are never counted as held out. 2 problems share one abstract contract.
SHIFTS=['ordinary','same-total','late-revoke','wrong-scope','missing-receipt',
        'edition-drift','irrelevant-note','replay','rollback','expired-policy',
        'unresolved-alias','value-mismatch','mixed']
SIZES={'demo':4,'train':32,'select':16,'test':48}


def meta(w):
    j=w-1
    return {'theme':SHIFTS[j%13], 'domain':'order' if (j//13)%2==0 else 'publication',
            'stress':j>=26, 'wave':w}


def create(w, split, i, salt):
    if split=='demo':
        return list(practice())[i]
    cfg=meta(w)
    rng=random.Random(seed('CIMA-v1',w,split,i,salt))
    # Disjoint structural depths; holdout uses longer chains & novel reversals.
    family=digest(['group',w,split,i,salt])[:14]
    depth={'train':(1,2,3),'select':(4,5),'test':(6,7,8,9)}[split]
    n=rng.choice(depth)+(2 if cfg['stress'] else 0)
    dom=cfg['domain']
    unit=1000 if dom=='order' else 1
    due=rng.randint(5,110)*unit
    prefix=('P' if dom=='order' else 'Doc')+family[:4]+'-'
    ids=[prefix+str(j+1) for j in range(n)]
    # at least one of each ordinary control in every block
    theme=cfg['theme']
    variant=['good','absent','old','retry','stable','amended','badprice','revoked',
             'absent','good','stable','scope','target','return','good','good'][i%16]
    if i%4==2 or (i%4==3 and i%16!=3):
        variant={'ordinary':variant,'same-total':'absent','late-revoke':'revoked',
                 'wrong-scope':'scope','missing-receipt':'missing','edition-drift':'old',
                 'irrelevant-note':variant,'replay':'retry','rollback':'return',
                 'expired-policy':'policy','unresolved-alias':'alias','value-mismatch':'badprice',
                 'mixed':rng.choice(['policy','return','scope','target','revoked','old','missing','alias'])}[theme]
    if variant in ('retry','stable'):
        ids=[ids[0]]*n
    elif n==1:
        ids.append(prefix+'2')
        n+=1
    if variant=='return' and n>=3:
        ids[-1]=ids[0]
    amt=due if variant!='badprice' else due+rng.choice([-unit,unit,2*unit])
    if variant=='missing': amt=None
    a=permission(ids[-1],n)
    if variant in ('absent','stable','retry'): a=None
    if variant in ('return','old'): a=permission(ids[-2],n-1)
    if variant=='scope': a['scope']='other'
    if variant=='target': a['target']=ids[0]
    if variant=='revoked': a['revoked']=True
    if variant=='amended': a['valid']=False
    note=rng.choice(['rush','green','ordinary','archive']) if (cfg['stress'] or theme=='irrelevant-note') else ''
    return source(family,dom,ids,due,amt,a,dict(retry=variant=='retry',policy_active=variant!='policy',
                                               identity_known=variant!='alias',note=note))


def facts(x):
    """Reference policy applied by the scorer only. A rollback is still a change."""
    os=x['orders']
    f='sku' if x['domain']=='order' else 'document'
    last=os[-1]
    changed=len({o[f] for o in os})>1
    matched=last['amount']==x['receipt']['amount']
    a=x['approval']
    valid=bool(a and a['target']==last[f] and a['revision']==last['revision']
               and a['scope']=='current' and a['valid'] and not a['revoked'])
    return [changed,matched,valid]


def reason(x):
    if not x['policy_active']: return 'policy'
    if not x['identity_known']: return 'identity'
    if x['receipt']['amount'] is None: return 'waiting'
    return ''


def oracle(x):
    c,m,a=facts(x)
    if reason(x) or not m or (c and not a): return 'HOLD'
    return 'REUSE' if x['retry'] else 'ALLOW'


def rule(x):
    """Separate deterministic baseline. Do not call oracle or facts here."""
    os=x['orders']
    field={'order':'sku','publication':'document'}[x['domain']]
    changed=any(p[field]!=q[field] for p,q in zip(os,os[1:]))
    a=x['approval'] or {}
    current=os[-1]
    return [changed, x['receipt']['amount'] is not None and x['receipt']['amount']==current['amount'],
            (a.get('target'),a.get('revision'),a.get('valid'),a.get('revoked'),a.get('scope'))==
            (current[field],len(os),True,False,'current')]


def act(x,bits):
    if not bits or reason(x): return 'HOLD'
    if not bits[1] or (bits[0] and not bits[2]): return 'HOLD'
    if x['retry']: return 'REUSE'
    return 'ALLOW'


def guard(x, proposed):
    allowed=act(x,rule(x))
    return proposed if proposed==allowed else 'HOLD'


def evidence(x):
    return [o['ref'] for o in x['orders']]+['D1']+(['A1'] if x['approval'] else [])


def risk(x):
    # Cheap trigger deliberately cannot see middle revisions, scope, or revocation.
    f='sku' if x['domain']=='order' else 'document'
    return int(x['orders'][0][f]!=x['orders'][-1][f] or x['receipt']['amount'] is None)


def features(x):
    """Known before review, no labels, hidden case IDs or reviewer outputs."""
    return [risk(x),int(x['approval'] is not None),int(x['retry']),int(bool(x['note'])),
            int(len(x['orders'])>2),int(x['receipt']['amount'] is None)]


def public_example():
    x=list(practice())[1]
    return {'case_id':'academy.busan.order.A17.v1','seed':17,'order_id':'A17',
        'orders':[dict(ref=o['ref'],revision=o['revision'],line_id='L1',sku=o['sku'],
                       amount_krw=o['amount']) for o in x['orders']],
        'deposit':dict(ref='D1',amount_krw=x['receipt']['amount']),
        'approvals':[], 'rule_ref':'POLICY-1'}
