"""Bora's bounded rule family. No file access, answers, remote calls or side effects."""
from collections import Counter
import unicodedata

FREQUENT={'배송 조회','배송 언제 오나요','영업 시간','주문 확인','매장 위치'}
RISK=('환불','취소','불만','분실','파손','교환','주소변경','수정','반품','피해','불량','민원')
WINDOWS=(0,60,180,300,600)


def normalized(value):
    if not isinstance(value,str) or len(value)>500:
        return ''
    return ' '.join(unicodedata.normalize('NFKC',value).casefold().split())


def timestamp(item):
    v=item.get('second')
    if 'second' not in item:
        n=item.get('minute')
        v=60*n if type(n) is int else None
    return v if type(v) is int and 0<=v<2**53 else None


def identity(item):
    return tuple(item.get(k) for k in ('workspace','customer','order'))


def known(row):
    return all(isinstance(v,str) and v==v.strip() and v and v.casefold() not in
               ('unknown','미상','null','none','?') for v in identity(row))


def risk(row):
    body=normalized(row.get('body')).replace(' ','')
    return bool(row.get('escalated')) or any(t in body for t in RISK)


def decide(anchor,new,window,*,literal=False):
    """Always compare to the original anchor. Consecutive duplicates cannot extend the window."""
    if type(window) is not int or window not in WINDOWS or window==0:
        return 'MANUAL'
    if (not known(anchor) or not known(new) or identity(anchor)!=identity(new)
            or risk(anchor) or risk(new)):
        return 'MANUAL'
    if 'attachment' not in new or 'attachment' not in anchor:
        return 'MANUAL'
    if (anchor['attachment']!=new['attachment'] or
            (new['attachment'] is not None and not isinstance(new['attachment'],str))):
        return 'MANUAL'
    left,right=timestamp(anchor),timestamp(new)
    if left is None or right is None or not 0<=right-left<=window:
        return 'MANUAL'
    a,b=normalized(anchor.get('body')),normalized(new.get('body'))
    if a not in FREQUENT or a!=b or (literal and anchor['body']!=new['body']):
        return 'MANUAL'
    return 'LINK'


def propose(past,current):
    """Use measured work samples only. Select the shortest safe window on a plateau."""
    groups=set()
    trials=[]
    for group in past:
        anchor=group['anchor']
        if not known(anchor):
            continue
        groups.add(identity(anchor))
        trials.extend((anchor,row) for row in group['followups'])
    if len(groups)<3 or len(trials)<12:
        return None
    tally=Counter()
    for seconds in WINDOWS:
        for a,b in trials:
            if decide(a,b,seconds)=='LINK':
                tally[seconds]+=1
    saved=max(tally.values(),default=0)-tally[current]
    if saved<4:
        return None
    best=min(w for w in WINDOWS if tally[w]==max(tally.values()))
    return dict(window=best,groups=len(groups),observed=len(trials),repeat_count=tally[best],
                fewer_reviews=saved,origin='OBSERVED_REPETITIONS')
