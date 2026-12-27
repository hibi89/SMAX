"""Read one SQLite snapshot. Cursors point into the append-only case log."""
from datetime import datetime
import base64
import hmac
import json

import night
import policy
import runtime


def scalar(db, sql, args=()):
    return db.execute(sql,args).fetchone()[0]


def high_water(db):
    return scalar(db, 'SELECT coalesce(max(id),0) FROM case_log')


def encode_cursor(session, high, after):
    raw=(str(high)+'.'+str(after)).encode('ascii')
    sig=hmac.digest(session.page_key,raw,'sha256')
    return base64.urlsafe_b64encode(raw+sig).decode('ascii')


def parse_cursor(session, cursor):
    try:
        if not isinstance(cursor,str) or not 1<=len(cursor)<=128:
            raise ValueError()
        whole=base64.b64decode(cursor.encode('ascii'),altchars=b'-_',validate=True)
        data,tag=whole[:-32],whole[-32:]
        if not hmac.compare_digest(hmac.digest(session.page_key,data,'sha256'),tag):
            raise ValueError()
        high,after=map(int,data.split(b'.'))
        if not 0<=after<=high:
            raise ValueError()
        return high,after
    except (ValueError,TypeError):
        raise policy.Problem(403,'INVALID_CURSOR') from None


def pending(db,session,cursor=None,limit=10):
    if policy.strict_int(limit,1)>50:
        raise policy.Problem(422,'PAGE_LIMIT')
    high,after=parse_cursor(session,cursor) if cursor is not None else (high_water(db),0)
    rows=db.execute("""WITH last AS (
                SELECT cid,max(id) AS id FROM case_log WHERE id<=? GROUP BY cid)
              SELECT l.id AS log_id,l.cid AS id,l.revision,l.reason,l.amount,
                     l.job,l.phase,c.po,c.ref,l.stamp FROM last
              JOIN case_log l ON last.id=l.id JOIN cases c ON c.id=l.cid
              WHERE l.phase='OPEN' AND l.id>? ORDER BY l.id LIMIT ?""",
                    (high,after,limit+1)).fetchall()
    next_cursor=encode_cursor(session,high,rows[limit-1]['log_id']) if len(rows)>limit else None
    return dict(high=high,items=[dict(r) for r in rows[:limit]],pending_cursor=next_cursor)


def original_summary(engine,db,job,po,ref):
    report=engine.read_job(db,job)
    line=next((r for r in report['lines'] if (r['order'],r['line'])==(po,ref)),None)
    if not line:
        raise ValueError('line unavailable')
    return {k:line[k] for k in ('net','due','bill','difference','price','ordered','sku','proof')}


def case(engine,db,key,before=None):
    row=db.execute('SELECT * FROM cases WHERE id=?',(policy.strict_int(key,1),)).fetchone()
    if not row:
        raise policy.Problem(403,'SCOPE_DENIED')
    before=policy.strict_int(before,1) if before is not None else row['revision']+1
    events=[dict(e) for e in db.execute("""SELECT revision,stamp,actor,phase,reason,amount,job,detail
          FROM case_log WHERE cid=? AND revision<? ORDER BY revision DESC LIMIT 31""",(key,before))]
    data={k:row[k] for k in ('id','period','po','ref','phase','reason','amount','revision','latest')}
    data.update(events=events[:30],before=events[29]['revision'] if len(events)>30 else None)
    try:
        data.update(base=original_summary(engine,db,row['base'],row['po'],row['ref']),
                    latest_line=original_summary(engine,db,row['latest'],row['po'],row['ref']))
        data['decision_allowed']=row['phase'] in ('OPEN','ACK')
    except (KeyError,TypeError,ValueError):
        data.update(damaged=True,decision_allowed=False)
    return data


def timeline(db,key,before=None):
    row=db.execute("""SELECT s.id,s.business_day,s.due_utc,s.input_revision,s.generation,
                 s.prior_run,s.kind,s.state,s.reason_code,s.next_at,s.trace_id,s.input_digest,
                 o.job_id,o.checked_at FROM run_slot s LEFT JOIN run_output o ON s.id=o.run_id
                 WHERE s.id=?""",(policy.strict_int(key,1),)).fetchone()
    if not row:
        raise policy.Problem(403,'SCOPE_DENIED')
    until=policy.strict_int(before,1) if before is not None else 2**53-1
    events=[dict(e) for e in db.execute("""SELECT seq,at_utc,attempt,prior_state,result,reason_code,
            queue_ms,compute_ms,commit_ms FROM run_event WHERE run_id=? AND seq<?
            ORDER BY seq DESC LIMIT 51""",(key,until))]
    return dict(row,events=events[:50],before=events[49]['seq'] if len(events)>50 else None)


def search(db,query):
    if not isinstance(query,str) or not 0<len(query.strip())<=64:
        raise policy.Problem(422,'SEARCH_TEXT')
    text=query.strip()
    records=db.execute("""SELECT id,po,ref,phase,reason,revision FROM cases
                 WHERE instr(po,?) OR instr(ref,?) OR instr(reason,?) OR instr(period,?)
                 ORDER BY id DESC LIMIT 30""",(text,)*4)
    return dict(items=[dict(r) for r in records])


def overview(db,session,version,at):
    state,revision=db.execute('SELECT state,rev FROM employee').fetchone()
    last=scalar(db,'SELECT max(checked_at) FROM run_output')
    beat=db.execute('SELECT beat FROM clock').fetchone()
    heartbeat=runtime.iso(datetime.fromisoformat(beat[0])) if beat else None
    lag=(at-datetime.fromisoformat(heartbeat)).total_seconds() if heartbeat else None
    health=('NEVER' if lag is None else 'CLOCK_CHANGED' if lag < -1 else
            'STALE' if lag>25 else 'RECENT')
    grouping=dict(db.execute('SELECT phase,count(*) FROM cases GROUP BY phase'))
    counts=dict(total=sum(grouping.values()),pending=grouping.get('OPEN',0),
                tracking=grouping.get('TRACKING',0)+grouping.get('ACK',0),
                closed=grouping.get('CLOSED',0),in_progress=scalar(db,
                "SELECT count(*) FROM run_slot WHERE state='RUNNING'"),
                queued=scalar(db,"""SELECT count(*) FROM queue q WHERE status='pending'
                  AND NOT EXISTS(SELECT 1 FROM run_slot s WHERE s.queue_id=q.id AND s.state='RUNNING')"""),
                outputs=scalar(db,'SELECT count(*) FROM run_output'),
                policy_pending=scalar(db,"SELECT count(*) FROM delegation WHERE state='PENDING_APPROVAL'"),
                improvements=scalar(db,"SELECT count(*) FROM proposal WHERE state='EVALUATED'"),
                incidents=scalar(db,'SELECT count(*) FROM incident WHERE closed_at IS NULL'))
    source=dict(db.execute("""SELECT state,count(*) FROM run_slot
        WHERE id IN(SELECT max(id) FROM run_slot GROUP BY COALESCE(queue_id,-id))
        AND state IN ('MISSING','EMPTY','WAITING_SOURCE','INVALID','CHANGED','FAILED')
        GROUP BY state"""))
    counts['overdue']=scalar(db,"SELECT count(*) FROM run_slot WHERE state='MISSING' AND reason_code='DEADLINE'")
    high=high_water(db)
    marks=db.execute("""SELECT (SELECT coalesce(max(id),0) FROM run_event),
           (SELECT coalesce(max(seq),0) FROM audit),(SELECT count(*) FROM command_receipt),
           (SELECT coalesce(max(id),0) FROM incident)""").fetchone()
    day=at.astimezone(night.KST).date().isoformat()
    snapshot=policy.digest([session.workspace,session.space,version,day,revision,high,counts,source,*marks])
    response=dict(scope_ref=session.scope_ref,workspace=session.workspace,space=session.space,
                  role=session.role,version=version,state=state,rev=revision,snapshot_id=snapshot,
                  as_of_utc=runtime.iso(at),last_success=last,heartbeat=heartbeat,health=health,
                  counts=counts,source_health=source,service_fee_krw=0,resource_cost_krw=None,
                  pending_cursor=None,items=[],recent=[],tasks=[])
    if session.role in ('observer','bora'):
        return response
    response.update(pending(db,session))
    response['recent']=[dict(r) for r in db.execute("""SELECT s.id,s.business_day,s.kind,s.period,
        s.state,s.generation,s.reason_code,s.next_at,o.checked_at,o.job_id
        FROM run_slot s LEFT JOIN run_output o ON o.run_id=s.id ORDER BY s.id DESC LIMIT 15""")]
    response['tasks']=[dict(r) for r in db.execute("""SELECT id,due,status,next_at,attempts,kind
        FROM queue WHERE status='pending' ORDER BY due,id LIMIT 15""")]
    response['incidents']=[dict(r) for r in db.execute("""SELECT id,code,opened_at FROM incident
        WHERE closed_at IS NULL ORDER BY id DESC LIMIT 10""")]
    return response
