"""Opt-in execution cost ledger, separate from order budgets and customer data.

No external API, credential, money or token provider is connected here.
Integer prices are micro-won per abstract unit. Usage is per attempt.
"""
from contextlib import closing, contextmanager
from dataclasses import asdict,dataclass
from pathlib import Path
import json
import sqlite3

import policy

MAX=2**53-1


@dataclass(frozen=True)
class Usage:
    calls: int
    input_tokens: int
    output_tokens: int
    time_ms: int

    def __post_init__(self):
        check(*asdict(self).values())


@dataclass(frozen=True)
class Rate:
    tool: str
    revision: str
    call: int
    input_token: int
    output_token: int
    ms: int

    def __post_init__(self):
        policy.identifier(self.tool)
        policy.identifier(self.revision)
        check(self.call,self.input_token,self.output_token,self.ms)

    def charge(self,usage):
        value=(usage.calls*self.call + usage.input_tokens*self.input_token +
               usage.output_tokens*self.output_token + usage.time_ms*self.ms)
        check(value)
        return value


def check(*values):
    if any(type(v) is not int or not 0<=v<=MAX for v in values):
        raise policy.Problem(422,'INVALID_RESOURCE')


SCHEMA="""
CREATE TABLE IF NOT EXISTS limit_book(
 workspace TEXT PRIMARY KEY,spec TEXT NOT NULL,
 calls INTEGER NOT NULL,inputs INTEGER NOT NULL,outputs INTEGER NOT NULL,
 duration INTEGER NOT NULL,micro INTEGER NOT NULL,
 blocked TEXT);
CREATE TABLE IF NOT EXISTS tariff(
 tool TEXT,revision TEXT,body TEXT NOT NULL,PRIMARY KEY(tool,revision));
CREATE TABLE IF NOT EXISTS reservation(
 workspace TEXT REFERENCES limit_book(workspace),request TEXT,attempt INTEGER,
 tool TEXT,revision TEXT,body TEXT NOT NULL,
 maximum TEXT NOT NULL,limit_micro INTEGER NOT NULL,
 state TEXT NOT NULL,usage TEXT,actual_micro INTEGER,reason TEXT,
 PRIMARY KEY(workspace,request,attempt),
 FOREIGN KEY(tool,revision) REFERENCES tariff(tool,revision));
"""


def encode(item):
    return json.dumps(item,sort_keys=True,allow_nan=False,separators=(',',':'))


def units(usage,bill):
    return (usage.calls,usage.input_tokens,usage.output_tokens,usage.time_ms,bill)


class Meter:
    """A quota scope is server-side. Tokens, time and fee are debited together."""
    def __init__(self,folder,workspace,quota,micro_won,rates):
        self.workspace=policy.identifier(workspace)
        self.initial=units(quota,micro_won)
        folder=Path(folder).absolute()
        self.path=folder/'synthetic-cost.sqlite3'
        if (folder.resolve()!=folder or self.path.resolve()!=self.path or self.path.is_symlink()
                or not folder.is_dir() or (self.path.exists() and self.path.stat().st_nlink!=1)):
            raise policy.Problem(403,'SCOPE_DENIED')
        check(micro_won)
        self.allowed={(r.tool,r.revision):r for r in rates}
        if len(self.allowed)!=len(rates):
            raise policy.Problem(409,'AMBIGUOUS_RATE')
        spec=policy.digest([asdict(quota),micro_won,[asdict(r) for r in sorted(rates,key=lambda r:(r.tool,r.revision))]])
        self.spec=spec
        with closing(self.connect()) as db,db:
            db.executescript('BEGIN IMMEDIATE;'+SCHEMA)
            db.execute('INSERT OR IGNORE INTO limit_book VALUES(?,?,?,?,?,?,?,NULL)',
                       (workspace,spec,*units(quota,micro_won)))
            self.account(db)
            for r in rates:
                raw=encode(asdict(r))
                db.execute('INSERT OR IGNORE INTO tariff VALUES(?,?,?)',(r.tool,r.revision,raw))
                if db.execute('SELECT body FROM tariff WHERE tool=? AND revision=?',
                            (r.tool,r.revision)).fetchone()[0]!=raw:
                    raise policy.Problem(409,'RATE_CHANGED')

    def connect(self):
        if (self.path.resolve()!=self.path or self.path.is_symlink() or
                self.path.exists() and self.path.stat().st_nlink!=1):
            raise policy.Problem(403,'SCOPE_DENIED')
        db=sqlite3.connect(self.path,timeout=5)
        db.execute('PRAGMA foreign_keys=ON')
        db.row_factory=sqlite3.Row
        return db

    def account(self,db):
        row=db.execute('SELECT * FROM limit_book WHERE workspace=?',(self.workspace,)).fetchone()
        if not row or row['spec']!=self.spec:
            raise policy.Problem(409,'QUOTA_CHANGED')
        return row

    @contextmanager
    def transaction(self,write=True):
        with closing(self.connect()) as db,db:
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield db,self.account(db)

    def identify(self,request,attempt):
        check(attempt)
        if not 1<=attempt<=8:
            raise policy.Problem(422,'RETRY_LIMIT')
        return self.workspace,policy.identifier(request),attempt

    @staticmethod
    def remaining(row):
        return [row[k] for k in ('calls','inputs','outputs','duration','micro')]

    def delta(self,db,values,reason=None):
        db.execute("""UPDATE limit_book SET calls=calls+?,inputs=inputs+?,outputs=outputs+?,
                  duration=duration+?,micro=micro+?,blocked=COALESCE(?,blocked)
                  WHERE workspace=?""",(*values,reason,self.workspace))

    def one(self,db,identity):
        return db.execute('SELECT * FROM reservation WHERE workspace=? AND request=? AND attempt=?',
                          identity).fetchone()

    def reserve(self,request,attempt,tool,revision,maximum,task_digest):
        key=self.identify(request,attempt)
        policy.identifier(task_digest)
        rate=self.allowed.get((policy.identifier(tool),policy.identifier(revision)))
        if not rate:
            raise policy.Problem(409,'UNKNOWN_PRICE')
        if not isinstance(maximum,Usage) or maximum.calls<1 or maximum.time_ms<1:
            raise policy.Problem(422,'INVALID_RESERVATION')
        charge=rate.charge(maximum)
        body=policy.digest([task_digest,tool,revision,asdict(maximum)])
        with self.transaction() as (db,account):
            previous=self.one(db,key)
            if previous:
                if previous['body']!=body:
                    raise policy.Problem(409,'REQUEST_REUSED')
                return dict(acquired=False,state=previous['state'],reserved_micro=previous['limit_micro'])
            if account['blocked']:
                raise policy.Problem(409,'QUOTA_BLOCKED')
            if db.execute("""SELECT 1 FROM reservation WHERE workspace=? AND state='UNCERTAIN'""",
                          (self.workspace,)).fetchone():
                raise policy.Problem(409,'UNRESOLVED_USAGE')
            if attempt>1:
                parent=self.one(db,(*key[:2],attempt-1))
                if (not parent or parent['state']!='FAILED' or parent['body']!=body):
                    raise policy.Problem(409,'INVALID_RETRY')
            amount=units(maximum,charge)
            if any(x>y for x,y in zip(amount,self.remaining(account))):
                raise policy.Problem(409,'RESOURCE_EXHAUSTED')
            self.delta(db,[-x for x in amount])
            db.execute("""INSERT INTO reservation VALUES(?,?,?,?,?,?,?,?,'RESERVED',NULL,NULL,NULL)""",
                       (*key,tool,revision,body,encode(asdict(maximum)),charge))
            return dict(acquired=True,state='RESERVED',reserved_micro=charge)

    def complete(self,request,attempt,actual=None,*,state='OK'):
        key=self.identify(request,attempt)
        if state not in ('OK','FAILED','UNCERTAIN','NOT_STARTED'):
            raise policy.Problem(422,'INVALID_OUTCOME')
        if state=='UNCERTAIN':
            if actual is not None:
                raise policy.Problem(422,'AMBIGUOUS_OUTCOME')
        elif (not isinstance(actual,Usage) or
              (state=='NOT_STARTED' and actual!=Usage(0,0,0,0)) or
              (state!='NOT_STARTED' and actual.calls<1)):
            raise policy.Problem(422,'ACTUAL_USAGE_REQUIRED')
        with self.transaction() as (db,account):
            row=self.one(db,key)
            if not row:
                raise policy.Problem(403,'NO_RESERVATION')
            billed=None if actual is None else self.allowed[row['tool'],row['revision']].charge(actual)
            raw=None if actual is None else encode(asdict(actual))
            if row['state'] not in ('RESERVED','UNCERTAIN'):
                if row['usage']!=raw or row['state']!=state:
                    raise policy.Problem(409,'OUTCOME_CONFLICT')
                return dict(state=row['state'],actual_micro=row['actual_micro'],reason=row['reason'])
            reason=None
            if state!='UNCERTAIN':
                booked=units(Usage(**json.loads(row['maximum'])),row['limit_micro'])
                diff=[x-y for x,y in zip(booked,units(actual,billed))]
                if any(v<0 for v in diff):
                    reason='OVERRUN'
                self.delta(db,diff,reason)
            db.execute("""UPDATE reservation SET state=?,usage=?,actual_micro=?,reason=?
                    WHERE workspace=? AND request=? AND attempt=?""",(state,raw,billed,reason,*key))
            return dict(state=state,actual_micro=billed,reason=reason)

    def status(self):
        with self.transaction(False) as (db,account):
            rows=[dict(x) for x in db.execute("""SELECT tool,revision,state,count(*) AS n,
                   sum(actual_micro) AS charged_micro,sum(limit_micro) AS reserved_micro
                   FROM reservation WHERE workspace=? GROUP BY tool,revision,state
                   ORDER BY tool,revision,state""",(self.workspace,))]
            return dict(scope=self.workspace,remaining=self.remaining(account),groups=rows,
                        blocked=account['blocked'] or ('UNRESOLVED_USAGE' if any(
                            r['state']=='UNCERTAIN' for r in rows) else None))

    def audit(self):
        """Reconcile reserved, unsettled and actually used units on one snapshot."""
        with self.transaction(False) as (db,account):
            remaining=list(self.initial)
            unsettled=0
            charged=0
            attempts=0
            retry_cost=0
            for entry in db.execute('SELECT * FROM reservation WHERE workspace=?',(self.workspace,)):
                rate=self.allowed.get((entry['tool'],entry['revision']))
                if not rate:
                    raise policy.Problem(409,'UNKNOWN_PRICE')
                booked=Usage(**json.loads(entry['maximum']))
                if rate.charge(booked)!=entry['limit_micro']:
                    raise policy.Problem(409,'INVALID_BILL')
                if entry['state'] in ('RESERVED','UNCERTAIN'):
                    quantity=units(booked,entry['limit_micro'])
                    unsettled+=1
                else:
                    actual=Usage(**json.loads(entry['usage']))
                    price=rate.charge(actual)
                    if price!=entry['actual_micro']:
                        raise policy.Problem(409,'INVALID_BILL')
                    quantity=units(actual,price)
                    charged+=price
                    if entry['attempt']>1:
                        retry_cost+=price
                remaining=[v-u for v,u in zip(remaining,quantity)]
                attempts+=1
            if remaining!=self.remaining(account):
                raise policy.Problem(409,'ACCOUNT_MISMATCH')
            return dict(remaining=remaining,unsettled=unsettled,charged_micro=charged,
                        retry_micro=retry_cost,attempts=attempts)
