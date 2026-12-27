"""Synthetic observation fixtures only. Public Q00 is regression, never training."""
from copy import deepcopy
import json
import moa


def observation(workspace):
    items=[]
    for i in range(6):
        name=f'TR{i}'
        anchor=dict(id=name+'-0',workspace=workspace,customer='customer-'+name,order='order-'+name,
                    attachment=None,body=('배송 조회','영업 시간','주문 확인')[i%3],second=100)
        followups=[dict(anchor,id=f'{name}-{j}',second=100+offset) for j,offset in
                   enumerate((30,100,240,390,595,601),1)]
        followups.append(dict(anchor,id=name+'-7',second=122,body='주소 변경'))
        items.append(dict(anchor=anchor,followups=followups))
    return items


def regression(workspace):
    group=deepcopy(moa.load()['inquiries'])
    for r in [group['anchor'],*group['followups']]:
        r['workspace']=workspace
    return group
