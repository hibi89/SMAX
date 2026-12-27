"""A24. Local capacity rehearsal for optional status refreshes.

Pure admission decisions, no worker, poller, file queue, endpoint or sender.
A Window represents one hypothetical shared daily allowance. Its state lives
only for the duration of the rehearsal and cannot serve as a billing ledger.
"""
from datetime import date
from threading import Lock
import json

import moa

FIELDS=('pending','tracking','closed','outputs')
LIMIT=10
BYTES=1024
MAX_COUNT=2**53-1


def amount(number):
    if type(number) is not int or not 0<=number<=MAX_COUNT:
        raise ValueError('Invalid counter')
    return number


def sample(snapshot):
    """No identifiers, actor, branch, timing, token, amounts or original text."""
    values={key:amount(snapshot['counts'][key]) for key in FIELDS}
    if sum(values[key] for key in FIELDS[:3])!=amount(snapshot['counts']['total']):
        raise ValueError('Conflicting counts')
    return json.dumps(values,sort_keys=True,separators=(',',':')).encode('ascii')


class Window:
    def __init__(self,day,calls,volume,*,used_calls=0,used_bytes=0):
        if type(day) is not date:
            raise ValueError('Explicit day required')
        self.day=day
        self.calls,self.volume=amount(calls),amount(volume)
        self.used_calls,self.used_bytes=amount(used_calls),amount(used_bytes)
        self.last={}
        self.lock=Lock()

    def check(self,day,snapshot,*,optional=False):
        scope=snapshot['workspace']
        if scope not in ('north','south') or snapshot['space']!='office-demo':
            raise ValueError('Synthetic partition required')
        if type(day) is not date or type(optional) is not bool:
            raise ValueError('Missing decision context')
        material=sample(snapshot)
        key=moa.digest(material)
        volume=len(material)
        # The window is shared. Only the scope's own deduplication key is read.
        with self.lock:
            if day<self.day:
                return 'CLOCK_REVERSED'
            if day>self.day:
                self.used_calls=self.used_bytes=0
                self.day=day
                self.last.clear()
            if self.last.get(scope)==key:
                return 'UNCHANGED'
            if self.used_calls>=self.calls:
                return 'CALL_LIMIT'
            if self.used_bytes+volume>self.volume:
                return 'BYTE_LIMIT'
            if optional and self.high(90):
                return 'DEFER_OPTIONAL'
            self.used_calls+=1
            self.used_bytes+=volume
            self.last[scope]=key
            return 'CHECK_BUDGET' if self.high(70) else 'ALLOW'

    def high(self,percent):
        return (100*self.used_calls>=self.calls*percent
                or 100*self.used_bytes>=self.volume*percent)


def rehearsal(snapshot,day):
    """Five independent what-ifs. A rejection never queues a later upload."""
    n=len(sample(snapshot))
    trials=[]
    for calls,volume,optional in ((0,0,False),(6,0,False),(9,0,True),(10,0,False),
                                  (0,BYTES-n+1,False)):
        window=Window(day,LIMIT,BYTES,used_calls=calls,used_bytes=volume)
        result=window.check(day,snapshot,optional=optional)
        trials.append(dict(used=calls,bytes_left=BYTES-volume,optional=optional,result=result))
    return dict(example_limit=LIMIT,example_volume=BYTES,status_bytes=n,scenarios=trials,
                outbound=0,waiting=0,mode='LOCAL_REHEARSAL')
