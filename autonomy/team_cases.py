"""Synthetic workload for A44. No result keys or runtime imports."""
from random import Random

SEED=441207
COUNT=120
CHANGES=('receipt','price','budget','missing','buyer_absent','auditor_absent',
         'stale','cover','demand','operator_absent')


def build(seed=SEED,count=COUNT):
    rng=Random(seed)
    tests=[]
    for i in range(count):
        held=rng.randint(1,9)
        free=rng.randint(3,33)
        incoming=rng.randint(0,6)
        need=rng.randint(2,8)
        price=rng.randrange(3200,23500,100)
        cap=rng.randrange(30000,100001,1000)
        state=dict(revision=1,sku='UNIT-%05d'%rng.randint(10000,99999),on_hand=free+held,
                   reserved=held,confirmed_inbound=incoming,demand=free+incoming+need,
                   unit_price_krw=price)
        event=CHANGES[i%len(CHANGES)]
        delta={
            'receipt':dict(confirmed_inbound=incoming+rng.randint(1,need-1)),
            'price':dict(unit_price_krw=price+rng.randint(1,35)*100),
            'budget':{},'missing':dict(confirmed_inbound=None),
            'buyer_absent':dict(unavailable=['luki']),
            'auditor_absent':dict(unavailable=['moa']),
            'stale':dict(decision_revision=1,confirmed_inbound=incoming+1),
            'cover':dict(confirmed_inbound=incoming+need+rng.randint(0,5)),
            'demand':dict(demand=state['demand']+rng.randint(1,4)),
            'operator_absent':dict(unavailable=['panda']),
        }[event]
        updated={**state,**delta,'revision':2}
        # Vary the field order. Identifiers do not encode outcome or chronology.
        keys=list(updated)
        rng.shuffle(keys)
        budget=cap-rng.randint(1,28000) if event=='budget' else cap
        tests.append(dict(id='T-%03d'%i,change=event,observations=[
            dict(record=state,cap=cap),dict(record={k:updated[k] for k in keys},cap=budget)]))
    rng.shuffle(tests)
    return tests
