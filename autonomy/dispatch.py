"""Bounded in-process admission for a finite research batch.

The dispatcher owns scheduling, never publication. Real results still pass the
SQLite execution fence. No process, poller or model is created for a waiting job.
"""
from dataclasses import dataclass
from threading import Lock


@dataclass(frozen=True)
class Work:
    key: str
    workspace: str
    employee: str
    ready: int
    due: int


@dataclass(frozen=True)
class Claim:
    work: Work
    generation: int
    taken: int


class Lane:
    def __init__(self,slots=1,capacity=100):
        if type(slots) is not int or slots not in (1,2,4) or type(capacity) is not int or not 1<=capacity<=1000:
            raise ValueError('RESOURCE_LIMIT')
        self.slots=slots
        self.capacity=capacity
        self.lock=Lock()
        self.waiting={}
        self.running={}
        self.last={}
        self.seen={}
        self.state={}
        self.serial=0
        self.peak=0
        self.rejections=0

    def submit(self,work):
        if (type(work) is not Work or type(work.due) is not int or type(work.ready) is not int or
            work.ready<0 or work.due<=work.ready or
            any(type(v) is not str or not v or len(v)>64 for v in (work.key,work.workspace,work.employee))):
            raise ValueError('INVALID_ITEM')
        with self.lock:
            if work.key in self.seen:
                if self.seen[work.key]!=work:
                    raise ValueError('KEY_REUSE')
                return self.state[work.key]
            if len(self.waiting)>=self.capacity:
                self.rejections+=1
                return 'BACKPRESSURE'
            self.seen[work.key]=work
            self.waiting[work.key]=work
            self.state[work.key]='WAITING'
            return 'WAITING'

    def claim(self,now):
        with self.lock:
            if len(self.running)==self.slots:
                return None
            for work in list(self.waiting.values()):
                if work.due<=now:
                    self.state[work.key]='DEADLINE'
                    del self.waiting[work.key]
            busy={(c.work.workspace,c.work.employee) for c in self.running.values()}
            candidates=[w for w in self.waiting.values()
                        if w.ready<=now and (w.workspace,w.employee) not in busy]
            if not candidates:
                return None
            due=min(w.due for w in candidates)
            peers=[w for w in candidates if w.due==due]
            spaces=sorted({w.workspace for w in peers})
            after=self.last.get(due,'')
            selected=next((s for s in spaces if s>after),spaces[0])
            self.last[due]=selected
            work=min((w for w in peers if w.workspace==selected),key=lambda w:(w.ready,w.key))
            del self.waiting[work.key]
            self.serial+=1
            grant=Claim(work,self.serial,now)
            self.running[work.key]=grant
            self.state[work.key]='RUNNING'
            self.peak=max(self.peak,len(self.running))
            return grant

    def cancel(self,key):
        with self.lock:
            if key in self.waiting:
                del self.waiting[key]
                self.state[key]='CANCELLED'
            elif key in self.running:
                # Still consumes its physical slot until the executing caller exits.
                self.state[key]='CANCELLING'
            return self.state.get(key,'UNKNOWN')

    def finish(self,claim,now,result='OK'):
        if result not in ('OK','HOLD','ERROR','TIMEOUT'):
            raise ValueError('INVALID_RESULT')
        with self.lock:
            key=claim.work.key
            if self.running.get(key)!=claim:
                raise ValueError('STALE_CLAIM')
            if now<claim.taken:
                raise ValueError('CLOCK_REGRESSION')
            if self.state[key]=='CANCELLING':
                result='CANCELLED'
            elif claim.work.due<=now:
                result='DEADLINE'
            del self.running[key]
            self.state[key]=result
            return result

    def status(self):
        with self.lock:
            return dict(states=dict(self.state),pending=len(self.waiting),running=len(self.running),
                        peak=self.peak,rejected=self.rejections,slots=self.slots,capacity=self.capacity)
