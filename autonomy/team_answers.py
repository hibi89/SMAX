"""Answer-only module. Does not import workload, application or its arithmetic."""
from decimal import Decimal


def oracle(observation):
    s=observation['record']
    cap=Decimal(observation['cap'])
    absent=set(s.get('unavailable',()))
    if 'panda' in absent:
        return ['ROLE_BLOCKED',None,None,None,None,None,None]
    if s['confirmed_inbound'] is None:
        return ['WAITING_SOURCE',None,None,None,None,None,None]
    qty=Decimal(s['on_hand'])+Decimal(s['confirmed_inbound'])-Decimal(s['reserved'])
    required=Decimal(s['demand'])
    if qty>=required:
        return ['NO_DRAFT',int(qty),0,0,None,None,None]
    gap=int(required-qty)
    partial=[int(qty),gap]
    if {'luki','moa','desk'}&absent:
        return ['ROLE_BLOCKED',*partial,None,None,None,None]
    # Count one unit at a time, independently of the product's floor division.
    costs=[Decimal(0)]
    for _ in range(gap):
        costs.append(costs[-1]+Decimal(s['unit_price_krw']))
    most=max(j for j,n in enumerate(costs) if n<=cap)
    state='DRAFT_REVIEW' if most==gap else 'BUDGET_REVIEW'
    if s.get('decision_revision',s['revision'])!=s['revision']:
        state='REJECT_STALE_DECISION'
    return [state,*partial,int(costs[-1]),most,int(costs[most]),gap-most]
