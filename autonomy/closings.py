"""Append-only day closes and bounded weekly reporting on one scoped snapshot."""
from datetime import date,timedelta
import json

import moa
import night
import policy
import readmodel
import runtime

ACTIONS={'briefing':set(),'close.list':set(),'close.read':{'id'},'weekly':{'end'},
         'close':{'day','snapshot_id','minutes'},'source.sample':{'scenario'}}
SCHEMA="""
CREATE TABLE IF NOT EXISTS day_close(
 id INTEGER PRIMARY KEY,day TEXT NOT NULL,revision INTEGER NOT NULL,prior_close INTEGER REFERENCES day_close(id),
 snapshot_id TEXT NOT NULL,cutoff INTEGER NOT NULL,basis TEXT NOT NULL,body TEXT NOT NULL,
 digest TEXT NOT NULL,at_utc TEXT NOT NULL,UNIQUE(day,revision));
CREATE TRIGGER IF NOT EXISTS close_no_edit BEFORE UPDATE ON day_close
 BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS close_no_drop BEFORE DELETE ON day_close
 BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TABLE IF NOT EXISTS carry(
 day TEXT NOT NULL,case_id INTEGER NOT NULL REFERENCES cases(id),close_id INTEGER REFERENCES day_close(id),
 active INTEGER NOT NULL,PRIMARY KEY(day,case_id));
CREATE TABLE IF NOT EXISTS source_sample(
 id INTEGER PRIMARY KEY,day TEXT NOT NULL,channel TEXT NOT NULL,revision INTEGER NOT NULL,
 status TEXT NOT NULL,record_count INTEGER,total_krw INTEGER,digest TEXT NOT NULL,at_utc TEXT NOT NULL,
 UNIQUE(day,channel,revision));
CREATE TABLE IF NOT EXISTS carry_gap(
 day TEXT NOT NULL,subject TEXT NOT NULL,close_id INTEGER NOT NULL REFERENCES day_close(id),
 active INTEGER NOT NULL,PRIMARY KEY(day,subject));
"""
MINUTES=('manual','prepare','review','repair')


def install(db):
    db.executescript('BEGIN IMMEDIATE;'+SCHEMA+'COMMIT;')


def day_at(at):
    return at.astimezone(night.KST).date().isoformat()


def valid_day(value,at):
    try:
        day=date.fromisoformat(value)
        if value!=day.isoformat() or value>day_at(at):
            raise ValueError()
        return day
    except (TypeError,ValueError):
        raise policy.Problem(422,'DAY_REQUIRED') from None


def timing(values):
    if values is None:
        return None
    if (not isinstance(values,dict) or set(values)!=set(MINUTES) or
            any(type(n) is not int or n<0 or n>1440 for n in values.values())):
        raise policy.Problem(422,'INVALID_MINUTES')
    used=values['prepare']+values['review']+values['repair']
    return dict(**values,used=used,net=values['manual']-used)


def sample(db,cmd,at):
    # The studio provides only these internally generated branch totals.
    examples={'missing':None,'empty':[],'normal':[13000,18000]}
    scenario=cmd.req.get('scenario')
    if not isinstance(scenario,str) or scenario not in examples:
        raise policy.Problem(422,'SYNTHETIC_ONLY')
    rows=examples[scenario]
    day=day_at(at)
    prior=db.execute('SELECT * FROM source_sample WHERE day=? ORDER BY id DESC LIMIT 1',(day,)).fetchone()
    rev=prior['revision'] if prior else 0
    policy.match(cmd.expected,rev)
    digest=policy.digest(rows)
    if prior and prior['digest']==digest:
        return dict(revision=rev,state=prior['status'])
    status='MISSING' if rows is None else 'EMPTY' if not rows else 'RECEIVED'
    db.execute("""INSERT INTO source_sample(day,channel,revision,status,record_count,total_krw,digest,at_utc)
               VALUES(?,?,?,?,?,?,?,?)""",(day,'branch',rev+1,status,None if rows is None else len(rows),
               None if rows is None else sum(rows),digest,runtime.iso(at)))
    policy.log(db,cmd.session,cmd.action,day,rev+1,'SYNTHETIC_TEST',at)
    return dict(revision=rev+1,state=status)


def source(db,day):
    row=db.execute("""SELECT revision,status,record_count,total_krw,at_utc FROM source_sample
                WHERE day=? ORDER BY id DESC LIMIT 1""",(day,)).fetchone()
    return dict(row) if row else dict(revision=0,status='UNCONFIGURED',record_count=None,total_krw=None)


def last(db,day):
    return db.execute('SELECT * FROM day_close WHERE day=? ORDER BY revision DESC LIMIT 1',(day,)).fetchone()


def decode(row):
    if not row:
        raise policy.Problem(403,'SCOPE_DENIED')
    try:
        doc=json.loads(row['body'])
        if (policy.digest(doc)!=row['digest'] or
                any(doc[k]!=row[k] for k in ('day','revision','prior_close','snapshot_id','at_utc','cutoff'))):
            raise ValueError()
    except (ValueError,KeyError,TypeError):
        raise policy.Problem(409,'CORRUPT_CLOSE') from None
    return dict(doc,id=row['id'],digest=row['digest'])


def closing(db,cmd,engine,at):
    req=cmd.req
    day=valid_day(req.get('day'),at)
    label=day.isoformat()
    previous=last(db,label)
    if previous:
        decode(previous)
    if label!=day_at(at) and not previous:
        raise policy.Problem(409,'NO_ORIGINAL_CLOSE')
    policy.match(cmd.expected,previous['revision'] if previous else 0)
    snap=readmodel.overview(db,cmd.session,engine.VERSION,at)
    if req.get('snapshot_id')!=snap['snapshot_id']:
        raise policy.Problem(409,'SNAPSHOT_CHANGED',previous['revision'] if previous else 0)
    rows=[dict(row) for row in db.execute('SELECT id,revision,latest,phase,reason,amount FROM cases ORDER BY id')]
    carry=[row['id'] for row in rows if row['phase']!='CLOSED']
    runs=[dict(row) for row in db.execute("""SELECT s.id,s.state,s.reason_code,o.job_id,o.digest
        FROM run_slot s LEFT JOIN run_output o ON o.run_id=s.id
        WHERE s.business_day=? ORDER BY s.id""",(label,))]
    pending=db.execute("""SELECT s.id FROM run_slot s WHERE s.business_day=?
        AND s.state IN ('MISSING','WAITING_SOURCE','FAILED','INVALID','CHANGED')
        AND NOT EXISTS(SELECT 1 FROM run_slot t WHERE t.prior_run=s.id
              AND t.queue_id=s.queue_id AND t.id>s.id) ORDER BY s.id""",(label,))
    gaps=['settlement-'+str(r[0]) for r in pending]
    branch=source(db,label)
    if branch['status']=='MISSING':
        gaps.append('branch')
    # Carry-forward includes reviews from earlier days. Verify metadata and
    # bindings as well as the bytes of each referenced report before sealing.
    refs={r['job_id'] for r in runs if r['job_id'] is not None}
    refs.update(r['latest'] for r in rows)
    refs.update(r[0] for r in db.execute('SELECT DISTINCT base FROM cases'))
    try:
        for job in refs:
            engine.read_job(db,job)
    except (ValueError,KeyError,TypeError):
        raise policy.Problem(409,'CORRUPT_REVIEW') from None
    minutes=timing(req.get('minutes'))
    metrics={k:snap['counts'][k] for k in ('total','pending','tracking','closed','outputs')}
    basis=policy.digest([rows,runs,gaps,branch,minutes,metrics])
    if previous and previous['basis']==basis:
        return dict(id=previous['id'],revision=previous['revision'],day=label)
    rev=cmd.expected+1
    prior=previous['id'] if previous else None
    stamp=runtime.iso(at)
    doc=dict(day=label,revision=rev,prior_close=prior,snapshot_id=snap['snapshot_id'],
             at_utc=stamp,cutoff=snap['high'],cases=rows,runs=runs,carry_ids=carry,
             gaps=gaps,partial=bool(gaps),branch=branch,counts=metrics,minutes=minutes,
             fee_krw=0,resource_cost_krw=None,confirmed_profit_krw=None,
             kind='AMENDMENT' if prior else 'ORIGINAL')
    key=db.execute("""INSERT INTO day_close(day,revision,prior_close,snapshot_id,cutoff,basis,
                    body,digest,at_utc) VALUES(?,?,?,?,?,?,?,?,?)""",
                 (label,rev,prior,snap['snapshot_id'],snap['high'],basis,
                  moa.encode(doc),policy.digest(doc),stamp)).lastrowid
    next_day=(day+timedelta(days=1)).isoformat()
    db.execute('UPDATE carry SET active=0 WHERE day=?',(next_day,))
    db.execute('UPDATE carry_gap SET active=0 WHERE day=?',(next_day,))
    db.executemany("""INSERT INTO carry VALUES(?,?,?,1) ON CONFLICT(day,case_id)
             DO UPDATE SET active=1,close_id=excluded.close_id""",[(next_day,c,key) for c in carry])
    db.executemany("""INSERT INTO carry_gap VALUES(?,?,?,1) ON CONFLICT(day,subject)
             DO UPDATE SET active=1,close_id=excluded.close_id""",[(next_day,c,key) for c in gaps])
    policy.log(db,cmd.session,'close',key,rev,'OWNER_CONTROL',at)
    return dict(id=key,revision=rev,day=label)


def weekly(db,end):
    days=[(end-timedelta(days=d)).isoformat() for d in range(6,-1,-1)]
    docs=[decode(row) for d in days if (row:=last(db,d))]
    times=[r['minutes'] for r in docs if r['minutes'] is not None]
    return dict(start=days[0],end=days[-1],days=7,closed_days=len(docs),
                missing_days=[d for d in days if d not in {r['day'] for r in docs}],
                partial_days=[r['day'] for r in docs if r['partial']],
                timed_days=len(times),net_minutes=sum(t['net'] for t in times) if times else None,
                fee_krw=0,resource_cost_krw=None,confirmed_profit_krw=None,
                unique_cases=len({c['id'] for doc in docs for c in doc['cases']}),
                reports=[dict(id=x['id'],day=x['day'],revision=x['revision'],partial=x['partial'])
                         for x in docs])


def query(db,cmd,at,*,snapshot=None):
    import local
    if cmd.action=='close.read':
        return decode(db.execute('SELECT * FROM day_close WHERE id=?',
                      (policy.strict_int(cmd.req.get('id'),1),)).fetchone())
    if cmd.action=='close.list':
        return dict(items=[dict(r) for r in db.execute("""SELECT id,day,revision,prior_close,at_utc
                         FROM day_close ORDER BY day DESC,revision DESC LIMIT 40""")])
    today=day_at(at)
    snap=snapshot if snapshot is not None else readmodel.overview(db,cmd.session,local.VERSION,at)
    if cmd.action=='weekly':
        end=valid_day(cmd.req.get('end',today),at)
        return dict(weekly(db,end),snapshot_id=snap['snapshot_id'],as_of_utc=snap['as_of_utc'])
    last_day=db.execute('SELECT id,day,cutoff FROM day_close WHERE day<? ORDER BY day DESC,revision DESC LIMIT 1',
                       (today,)).fetchone()
    cutoff=last_day['cutoff'] if last_day else 0
    changes=[dict(r) for r in db.execute("""SELECT cid,phase,reason,revision,amount,stamp FROM case_log WHERE id>?
                          ORDER BY id DESC LIMIT 30""",(cutoff,))]
    carried=[r[0] for r in db.execute("""SELECT c.id FROM carry k JOIN cases c ON c.id=k.case_id
               WHERE k.day=? AND k.active=1 AND c.phase!='CLOSED' ORDER BY c.id""",(today,))]
    prior_gaps=[r[0] for r in db.execute("SELECT subject FROM carry_gap WHERE day=? AND active=1",(today,))]
    current=last(db,today)
    return dict(day=today,revision=current['revision'] if current else 0,
                previous_day=last_day['day'] if last_day else None,branch=source(db,today),
                changes=changes,carried=carried,prior_gaps=prior_gaps,counts=snap['counts'],
                snapshot_id=snap['snapshot_id'],as_of_utc=snap['as_of_utc'])


def action(db,cmd,engine,at):
    if cmd.action=='source.sample':
        return sample(db,cmd,at)
    return closing(db,cmd,engine,at)
