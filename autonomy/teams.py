"""Crash-resumable local research partition. All clocks for authorization are server clocks."""
from contextlib import closing, contextmanager
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
import json
import os
import sqlite3
import time

import moa
import policy
import runtime
import team_graph as graph

ACTIONS={
    'team.list':set(),'team.read':{'id','revision'},
    'team.plan':{'scenario'},'team.resume':{'id'},
    'team.replay':{'id','scenario'},'team.review':{'id','digest'},
    'team.pool':{'scenario'},
}
STARTS=('OVER','COVERED','UNKNOWN','PAUSED')
CHANGES=('NEW_RECEIPT','STALE','ONE_MORE','PAUSED','UNKNOWN','PRICE','AUDITOR_LEFT')
VERSION=moa.digest(Path(__file__).read_bytes()+graph.VERSION.encode())
SPACE='team-research'
SCHEMA="""
CREATE TABLE IF NOT EXISTS runtime_binding(workspace TEXT NOT NULL,space TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS command_receipt(
 workspace TEXT,space TEXT,actor TEXT,action TEXT,request_id TEXT,body_digest TEXT NOT NULL,
 run_id INTEGER,receipt TEXT,completed_utc TEXT,PRIMARY KEY(workspace,space,actor,action,request_id));
CREATE TABLE IF NOT EXISTS goal(
 id INTEGER PRIMARY KEY, label TEXT NOT NULL, revision INTEGER NOT NULL, status TEXT NOT NULL,
 started TEXT NOT NULL, deadline TEXT NOT NULL, last_good TEXT, last_clock TEXT NOT NULL,
 rules TEXT NOT NULL, cap INTEGER NOT NULL CHECK(cap BETWEEN 0 AND 2));
CREATE TABLE IF NOT EXISTS team_plan(
 goal INTEGER REFERENCES goal(id), revision INTEGER, scenario TEXT NOT NULL, digest TEXT NOT NULL,
 document TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(goal,revision));
CREATE TABLE IF NOT EXISTS team_request(
 scope TEXT PRIMARY KEY, body_digest TEXT NOT NULL, goal INTEGER NOT NULL REFERENCES goal(id),
 revision INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS checkpoint(
 goal INTEGER, revision INTEGER, position INTEGER, node TEXT NOT NULL, input_digest TEXT NOT NULL,
 digest TEXT NOT NULL, document TEXT NOT NULL, finished TEXT NOT NULL,
 PRIMARY KEY(goal,revision,node), UNIQUE(goal,revision,position),
 FOREIGN KEY(goal,revision) REFERENCES team_plan(goal,revision));
CREATE TABLE IF NOT EXISTS goal_result(
 goal INTEGER,revision INTEGER,digest TEXT NOT NULL,document TEXT NOT NULL,at_utc TEXT NOT NULL,
 PRIMARY KEY(goal,revision),FOREIGN KEY(goal,revision) REFERENCES team_plan(goal,revision));
CREATE TABLE IF NOT EXISTS owner_read(
 goal INTEGER, revision INTEGER,digest TEXT NOT NULL, actor TEXT NOT NULL, at_utc TEXT NOT NULL,
 invalidated TEXT, reason TEXT, PRIMARY KEY(goal,revision),
 FOREIGN KEY(goal,revision) REFERENCES goal_result(goal,revision));
CREATE TABLE IF NOT EXISTS handoff(
 goal INTEGER PRIMARY KEY REFERENCES goal(id), revision INTEGER NOT NULL,
 code TEXT NOT NULL, remaining TEXT NOT NULL, last_good TEXT, at_utc TEXT NOT NULL,
 observed_digest TEXT);
CREATE TABLE IF NOT EXISTS envelope(
 id INTEGER PRIMARY KEY, budget INTEGER NOT NULL CHECK(budget>=0), roster TEXT NOT NULL,
 status TEXT NOT NULL, total INTEGER, at_utc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS part(
 pool INTEGER NOT NULL REFERENCES envelope(id), label TEXT NOT NULL, amount INTEGER NOT NULL,
 result_digest TEXT NOT NULL, PRIMARY KEY(pool,label));
"""


def connect(folder,workspace):
    path=folder.parent/'team-research.sqlite3'
    if (folder.resolve()!=folder.absolute() or path.resolve()!=path.absolute() or
            path.is_symlink() or (path.exists() and path.stat().st_nlink!=1)):
        raise policy.Problem(403,'SCOPE_DENIED')
    db=sqlite3.connect(path,timeout=5)
    db.row_factory=sqlite3.Row
    try:
        db.execute('PRAGMA foreign_keys=ON')
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='team_plan'").fetchone():
            db.executescript('BEGIN IMMEDIATE;'+SCHEMA)
            db.execute("""INSERT INTO runtime_binding SELECT ?,?
                   WHERE NOT EXISTS(SELECT 1 FROM runtime_binding)""",(workspace,SPACE))
            db.commit()
        if list(map(tuple,db.execute('SELECT workspace,space FROM runtime_binding')))!=[(workspace,SPACE)]:
            raise policy.Problem(403,'SCOPE_DENIED')
        return db
    except BaseException:
        db.close()
        raise


@contextmanager
def single_executor(folder,goal,rev):
    """Exclude duplicate tool calls, not readers, corrections or the SQLite writer.

    Locks are owned by an open file handle. Process death releases them, even
    when Python cleanup does not run. A different input revision has its own
    slot. Never unlink a file while another opener could be waiting on it.
    """
    path=folder.parent/('team-%d-%d.lock'%(goal,rev))
    if path.is_symlink() or path.absolute()!=path.resolve() or (path.exists() and path.stat().st_nlink!=1):
        raise policy.Problem(403,'SCOPE_DENIED')
    with path.open('a+b') as f:
        if os.name=='nt':
            import msvcrt
            def acquire():
                f.seek(0)
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            def acquire():
                fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        end=time.monotonic()+2
        while True:
            try:
                acquire()
                break
            except (BlockingIOError,PermissionError):
                if time.monotonic()>=end:
                    raise policy.Problem(409,'IN_PROGRESS') from None
                time.sleep(.005)
        yield


@contextmanager
def transaction(db,cmd,clock,write=False):
    with db:
        db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        now=clock()
        cmd.check(db,now)
        yield now


def row(db,goal):
    record=db.execute('SELECT * FROM goal WHERE id=?',(policy.strict_int(goal,1),)).fetchone()
    if not record:
        raise policy.Problem(403,'SCOPE_DENIED')
    return record


def unpack(record):
    if not record:
        raise policy.Problem(409,'CHECKPOINT_GAP')
    try:
        doc=json.loads(record['document'])
        if not isinstance(doc,dict) or policy.digest(doc)!=record['digest']:
            raise ValueError()
        return doc
    except (TypeError,ValueError,KeyError):
        raise policy.Problem(409,'CHECKPOINT_DAMAGED') from None


def authorized_plan(db,g,revision,workspace):
    record=db.execute('SELECT * FROM team_plan WHERE goal=? AND revision=?',
                      (g['id'],revision)).fetchone()
    doc=unpack(record)
    try:
        if (doc['source']['revision']!=revision or
                doc!=graph.plan(doc['source'],g['rules'],workspace,g['id'])):
            raise ValueError()
    except (TypeError,ValueError,KeyError):
        raise policy.Problem(409,'PLAN_DAMAGED') from None
    return doc


def checkpoints(db,goal,revision,p):
    result={}
    for r in db.execute('SELECT * FROM checkpoint WHERE goal=? AND revision=? ORDER BY position',
                        (goal,revision)):
        item=unpack(r)
        try:
            if (r['position']!=len(result) or r['node']!=item['node'] or
                    r['input_digest']!=item['input_digest']):
                raise ValueError()
            graph.verify_step(p,result,item)
        except (TypeError,ValueError,KeyError):
            raise policy.Problem(409,'CHECKPOINT_DAMAGED') from None
        result[item['node']]=item
    return result


def active_error(g,rules,at):
    if g['rules']!=rules:
        return 'POLICY_CHANGED'
    stamp=runtime.iso(at)
    if stamp<g['last_clock']:
        return 'CLOCK_REGRESSION'
    if stamp>=g['deadline']:
        return 'DEADLINE'
    return None


def invalidate(db,goal,stamp,reason):
    db.execute("""UPDATE owner_read SET invalidated=?,reason=?
            WHERE goal=? AND invalidated IS NULL""",(stamp,reason,goal))


def escalate(db,g,code,at,digest=None):
    key=g['id']
    stamp=runtime.iso(at)
    completed={x[0] for x in db.execute('SELECT node FROM checkpoint WHERE goal=? AND revision=?',
                                      (key,g['revision']))}
    remaining=[n.name for n in graph.TASKS if n.name not in completed]
    if digest:
        remaining.append('unapplied_change')
    if not remaining or code in ('CROSSCHECK_FAILED','CHECKPOINT_DAMAGED','PLAN_DAMAGED'):
        remaining.append('owner_review')
    db.execute("""INSERT OR IGNORE INTO handoff VALUES(?,?,?,?,?,?,?)""",
               (key,g['revision'],code,moa.encode(remaining),g['last_good'],stamp,digest))
    invalidate(db,key,stamp,code)
    db.execute("UPDATE goal SET status='ESCALATED' WHERE id=?",(key,))
    return dict(id=key,revision=g['revision'],state='ESCALATED',reason=code)


def public_source(doc,name):
    patch=next((x['patch'] for x in doc['variants'] if x['id']==name),None)
    if patch is None:
        raise policy.Problem(422,'SYNTHETIC_ONLY')
    return graph.normalize({**doc['base'],**patch},doc['policy']['budget_krw'])


def new_source(previous,scenario):
    if scenario not in CHANGES:
        raise policy.Problem(422,'SYNTHETIC_ONLY')
    rev=previous['revision']+1
    data={k:previous[k] for k in graph.BASE_FIELDS}
    data.update(revision=rev,unavailable=previous['unavailable'])
    if scenario=='NEW_RECEIPT' or scenario=='STALE':
        data['confirmed_inbound']=6
        if scenario=='STALE':
            data['decision_revision']=rev-1
    elif scenario=='ONE_MORE':
        if data['confirmed_inbound'] is None:
            raise policy.Problem(409,'MISSING_STOCK_INPUT')
        data['confirmed_inbound']+=1
    elif scenario=='PAUSED':
        data['buyer_paused']=True
    elif scenario=='UNKNOWN':
        data['confirmed_inbound']=None
    elif scenario=='PRICE':
        data['unit_price_krw']+=1000
    elif scenario=='AUDITOR_LEFT':
        data['unavailable']=[*data['unavailable'],'moa']
    source=graph.normalize(data,previous['budget_krw'])
    if all(source[k]==previous[k] for k in source if k not in ('revision','decision_revision')):
        raise policy.Problem(409,'UNCHANGED_SOURCE')
    return source


def store_plan(db,goal,scenario,source,rules,workspace,at):
    p=graph.plan(source,rules,workspace,goal)
    stamp=runtime.iso(at)
    rev=source['revision']
    db.execute('INSERT INTO team_plan VALUES(?,?,?,?,?,?)',
               (goal,rev,scenario,policy.digest(p),moa.encode(p),stamp))
    db.execute("UPDATE goal SET revision=?,status='RUNNING',last_clock=? WHERE id=?",
               (rev,stamp,goal))


def prepare(db,cmd,rules,fixture,at):
    """Persist request identity and the lineage before any node executes."""
    req=cmd.req
    workspace=cmd.session.workspace
    scope=policy.digest(cmd.key)
    saved=db.execute('SELECT * FROM team_request WHERE scope=?',(scope,)).fetchone()
    if saved:
        if saved['body_digest']!=cmd.body_digest:
            raise policy.Problem(409,'REQUEST_REUSED')
        return saved['goal'],saved['revision'],None
    scenario=req.get('scenario')
    when=runtime.iso(at)
    if cmd.action=='team.plan':
        policy.match(cmd.expected,0)
        if scenario not in STARTS:
            raise policy.Problem(422,'SYNTHETIC_ONLY')
        source=public_source(fixture,scenario)
        contract=fixture['policy']
        graph.graph(allowed=contract['permitted'])
        # Replay the hour immediately before the original simulated deadline.
        virtual_end=datetime.fromisoformat(contract['deadline_kst'])
        virtual_start=virtual_end.replace(hour=16,minute=0,second=0,microsecond=0)
        window=virtual_end-virtual_start
        if window!=timedelta(hours=1) or contract['max_replans']!=graph.MAX_REPLANS:
            raise policy.Problem(422,'UNSUPPORTED_GOAL')
        goal=db.execute("""INSERT INTO goal(label,revision,status,started,deadline,last_clock,rules,cap)
                 VALUES(?,1,'RUNNING',?,?,?,?,?)""",
               (scenario,when,runtime.iso(at+window),when,rules,contract['max_replans'])).lastrowid
        store_plan(db,goal,scenario,source,rules,workspace,at)
        rev=1
    else:
        g=row(db,req.get('id'))
        goal,rev=g['id'],g['revision']
        policy.match(cmd.expected,rev,dict(state=g['status']))
        if g['status']=='ESCALATED':
            raise policy.Problem(409,'ALREADY_HANDED_OFF',rev)
        error=active_error(g,rules,at)
        if error:
            return goal,rev,escalate(db,g,error,at)
        if cmd.action=='team.replay':
            old=authorized_plan(db,g,rev,workspace)
            source=new_source(old['source'],scenario)
            if rev-1>=g['cap']:
                return goal,rev,escalate(db,g,'REPLAN_LIMIT',at,policy.digest(source))
            invalidate(db,goal,when,'NEW_SOURCE')
            store_plan(db,goal,scenario,source,rules,workspace,at)
            rev+=1
        elif cmd.action=='team.review':
            r=db.execute('SELECT * FROM goal_result WHERE goal=? AND revision=?',(goal,rev)).fetchone()
            report=unpack(r)
            if r['digest']!=cmd.req.get('digest') or report['state'] not in ('DRAFT_REVIEW','BUDGET_REVIEW'):
                raise policy.Problem(409,'DECISION_NOT_CURRENT',rev)
            p=authorized_plan(db,g,rev,workspace)
            done=checkpoints(db,goal,rev,p)
            if report!=final_report(p,done):
                raise policy.Problem(409,'CHECKPOINT_DAMAGED')
            db.execute('INSERT OR IGNORE INTO owner_read VALUES(?,?,?,?,?,NULL,NULL)',
                       (goal,rev,r['digest'],cmd.session.actor,when))
            db.execute('UPDATE goal SET last_clock=? WHERE id=?',(when,goal))
            # Acknowledgement of the report is never approval to spend.
            return goal,rev,dict(id=goal,revision=rev,state='REVIEWED',external_actions=0)
        elif cmd.action!='team.resume':
            raise policy.Problem(403,'UNSUPPORTED_ACTION')
    db.execute('INSERT INTO team_request VALUES(?,?,?,?)',(scope,cmd.body_digest,goal,rev))
    return goal,rev,None


def final_report(p,done):
    outcome=graph.stop(p,done)
    if not outcome:
        raise policy.Problem(409,'CHECKPOINT_GAP')
    return dict(outcome,plan_digest=policy.digest(p),source_digest=p['source_digest'],
                steps_digest=policy.digest(list(done.values())),
                revision=p['source']['revision'],selected_for_purchase=False,
                reused=[k for k,v in done.items() if v['reused']],
                executed=[k for k,v in done.items() if not v['reused']])


def require_current(g,rev):
    policy.match(rev,g['revision'])
    if g['status']=='ESCALATED':
        raise policy.Problem(409,'ALREADY_HANDED_OFF',rev)


def continue_plan(db,cmd,clock,rules,goal,rev):
    workspace=cmd.session.workspace
    # One turn per node plus one finalization. Racing writers can only move forward.
    for _ in range(len(graph.TASKS)+1):
        with transaction(db,cmd,clock) as at:
            prior=cmd.replay(db,at)
            if prior:
                return prior
            g=row(db,goal)
            require_current(g,rev)
            error=active_error(g,rules,at)
            if not error:
                p=authorized_plan(db,g,rev,workspace)
                done=checkpoints(db,goal,rev,p)
                reuse={}
                if rev>1:
                    old=authorized_plan(db,g,rev-1,workspace)
                    reuse=checkpoints(db,goal,rev-1,old)
                task=graph.next_task(p,done)
        # All actual tool calls run outside write transactions.
        calculated=None if error or not task else graph.step(task,p,done,reuse)
        with transaction(db,cmd,clock,True) as at:
            prior=cmd.replay(db,at)
            if prior:
                return prior
            g=row(db,goal)
            require_current(g,rev)
            error=error or active_error(g,rules,at)
            if error:
                return cmd.complete(db,at,escalate(db,g,error,at))
            current=authorized_plan(db,g,rev,workspace)
            if current!=p:
                raise policy.Problem(409,'PLAN_DAMAGED')
            saved=checkpoints(db,goal,rev,p)
            if len(saved)>len(done):
                continue
            if saved!=done:
                raise policy.Problem(409,'CHECKPOINT_DAMAGED')
            stamp=runtime.iso(at)
            if calculated:
                graph.verify_step(p,saved,calculated)
                db.execute('INSERT INTO checkpoint VALUES(?,?,?,?,?,?,?,?)',
                   (goal,rev,len(done),task.name,calculated['input_digest'],
                    policy.digest(calculated),moa.encode(calculated),stamp))
                db.execute('UPDATE goal SET last_good=?,last_clock=? WHERE id=?',(stamp,stamp,goal))
                continue
            report=final_report(p,saved)
            existing=db.execute('SELECT * FROM goal_result WHERE goal=? AND revision=?',(goal,rev)).fetchone()
            if existing:
                if unpack(existing)!=report:
                    raise policy.Problem(409,'CHECKPOINT_DAMAGED')
            else:
                db.execute('INSERT INTO goal_result VALUES(?,?,?,?,?)',
                           (goal,rev,policy.digest(report),moa.encode(report),stamp))
                db.execute('UPDATE goal SET status=?,last_good=?,last_clock=? WHERE id=?',
                           (report['state'],stamp,stamp,goal))
            return cmd.complete(db,at,dict(id=goal,revision=rev,state=report['state'],
                                digest=policy.digest(report)))
    raise policy.Problem(409,'ITERATION_CAP')


def open_pool(db,budget,roster,at):
    if (type(budget) is not int or not 0<=budget<=100000 or not 2<=len(roster)<=50 or
            len({policy.identifier(k) for k in roster})!=len(roster)):
        raise policy.Problem(422,'POOL_CONTRACT')
    return db.execute("""INSERT INTO envelope(budget,roster,status,at_utc)
                  VALUES(?,?,'COLLECTING',?)""",(budget,moa.encode(sorted(roster)),runtime.iso(at))).lastrowid


def join_pool(db,pool,label,amount,digest):
    """Called under BEGIN IMMEDIATE. No approval is exposed for a partial batch."""
    if not db.in_transaction:
        raise RuntimeError('write transaction required')
    envelope=db.execute('SELECT * FROM envelope WHERE id=?',(pool,)).fetchone()
    if not envelope or label not in (roster:=json.loads(envelope['roster'])):
        raise policy.Problem(403,'SCOPE_DENIED')
    if type(amount) is not int or not 0<=amount<=moa.LIMIT:
        raise policy.Problem(422,'INVALID_AMOUNT')
    prior=db.execute('SELECT amount,result_digest FROM part WHERE pool=? AND label=?',(pool,label)).fetchone()
    if prior and tuple(prior)!=(amount,digest):
        raise policy.Problem(409,'PLAN_CHANGED')
    db.execute('INSERT OR IGNORE INTO part VALUES(?,?,?,?)',(pool,label,amount,digest))
    count,total=db.execute('SELECT count(*),sum(amount) FROM part WHERE pool=?',(pool,)).fetchone()
    if total>moa.LIMIT:
        raise policy.Problem(422,'AMOUNT_LIMIT')
    status='COLLECTING' if count<len(roster) else (
            'BUDGET_CONFLICT' if total>envelope['budget'] else 'REVIEWABLE')
    db.execute('UPDATE envelope SET total=?,status=? WHERE id=?',(total,status,pool))
    return dict(pool=pool,state=status,budget=envelope['budget'],total=total,count=count,
                reviewable=roster if status=='REVIEWABLE' else [],confirmed=0,external_actions=0)


def pair(fixture,scenario,rules,workspace):
    if scenario not in ('CONFLICT','FIT'):
        raise policy.Problem(422,'SYNTHETIC_ONLY')
    plans=[]
    for index,need in enumerate((3,4) if scenario=='CONFLICT' else (1,3)):
        rec=dict(fixture['base'],demand=13+need,sku='PAIR-'+str(index))
        source=graph.normalize(rec,fixture['policy']['budget_krw'])
        p=graph.plan(source,rules,workspace,rec['sku'])
        report,done=graph.execute(p)
        if report['state']!='DRAFT_REVIEW' or report['verified'] is not True:
            raise policy.Problem(409,'CROSSCHECK_FAILED')
        plans.append((rec['sku'],report['draft_krw'],policy.digest(final_report(p,done))))
    return plans


def overview(db,rules):
    goals=[dict(r) for r in db.execute("""SELECT id,label,revision,status,deadline,last_good,rules
                     FROM goal ORDER BY id DESC LIMIT 20""")]
    for g in goals:
        g['compatible']=g.pop('rules')==rules
    pools=[dict(r) for r in db.execute("""SELECT id,budget,status,total FROM envelope
                      ORDER BY id DESC LIMIT 10""")]
    return dict(space=SPACE,items=goals,pools=pools,starts=STARTS,changes=CHANGES,
                scope='SYNTHETIC',external_actions=0,policy_id=rules)


def detail(db,cmd,rules,at):
    g=row(db,cmd.req.get('id'))
    key=g['id']
    rev=policy.strict_int(cmd.req.get('revision',g['revision']),1)
    if rev>g['revision']:
        raise policy.Problem(409,'STALE_REVISION')
    note=db.execute('SELECT * FROM handoff WHERE goal=?',(key,)).fetchone()
    if note:
        note=dict(note)
        note['remaining']=json.loads(note['remaining'])
    response=dict(id=key,label=g['label'],revision=rev,current_revision=g['revision'],
              status=g['status'],last_good=g['last_good'],deadline=g['deadline'],handoff=note,
              external_actions=0,read_only=True,changes=CHANGES,remaining_replans=g['cap']-g['revision']+1)
    if g['rules']!=rules:
        return dict(response,reason='POLICY_CHANGED')
    if note and note['code'] in DAMAGED:
        return dict(response,reason=note['code'])
    p=authorized_plan(db,g,rev,cmd.session.workspace)
    done=checkpoints(db,key,rev,p)
    data=db.execute('SELECT * FROM goal_result WHERE goal=? AND revision=?',(key,rev)).fetchone()
    result=unpack(data) if data else None
    if result and result!=final_report(p,done):
        raise policy.Problem(409,'CHECKPOINT_DAMAGED')
    acknowledged=db.execute('SELECT * FROM owner_read WHERE goal=? AND revision=?',(key,rev)).fetchone()
    timeline=[dict(r) for r in db.execute("""SELECT p.revision,p.scenario,p.created,c.at_utc AS acknowledged,
                   c.invalidated,c.reason FROM team_plan p LEFT JOIN owner_read c
                   ON c.goal=p.goal AND c.revision=p.revision WHERE p.goal=? ORDER BY p.revision""",(key,))]
    issue=active_error(g,rules,at)
    return dict(response,plan=p,steps=list(done.values()),result=result,digest=data['digest'] if data else None,
                timeline=timeline,acknowledged=bool(acknowledged and not acknowledged['invalidated']),
                reason=issue,read_only=bool(rev!=g['revision'] or note or issue or cmd.session.role!='owner'))


DAMAGED=frozenset(('CHECKPOINT_GAP','CHECKPOINT_DAMAGED','PLAN_DAMAGED','OUTPUT_SCHEMA',
                   'CROSSCHECK_FAILED','CROSSCHECK_REQUIRED','PLAN_CHANGED'))


def handle(folder,command,version,clock):
    req=command.req
    identity=replace(command.session,space=SPACE)
    cmd=policy.Command(identity,dict(req,scope_ref=identity.scope_ref),version,clock())
    rules=policy.digest([version,VERSION,graph.GRAPH,graph.INPUT_SHA])
    with closing(connect(folder,identity.workspace)) as db:
        if cmd.read:
            with transaction(db,cmd,clock) as at:
                return overview(db,rules) if cmd.action=='team.list' else detail(db,cmd,rules,at)
        fixture=graph.load()
        if cmd.action=='team.pool':
            with transaction(db,cmd,clock) as at:
                prior=cmd.replay(db,at)
                if prior:
                    return prior
            alternatives=pair(fixture,req.get('scenario'),rules,identity.workspace)
            with transaction(db,cmd,clock,True) as at:
                prior=cmd.replay(db,at)
                if prior:
                    return prior
                policy.match(cmd.expected,0)
                pool=open_pool(db,fixture['policy']['budget_krw'],[x[0] for x in alternatives],at)
                for values in alternatives:
                    draft=join_pool(db,pool,*values)
                return cmd.complete(db,at,draft)
        goal=None
        try:
            with transaction(db,cmd,clock,True) as at:
                prior=cmd.replay(db,at)
                if prior:
                    return prior
                goal,rev,result=prepare(db,cmd,rules,fixture,at)
                if result:
                    return cmd.complete(db,at,result)
            with single_executor(folder,goal,rev):
                return continue_plan(db,cmd,clock,rules,goal,rev)
        except policy.Problem as exc:
            if exc.code not in DAMAGED|{'NODE_DEADLINE','ITERATION_CAP'}:
                raise
            with transaction(db,cmd,clock,True) as at:
                prior=cmd.replay(db,at)
                if prior:
                    return prior
                g=row(db,goal if goal is not None else req.get('id'))
                require_current(g,rev if goal is not None else cmd.expected)
                return cmd.complete(db,at,escalate(db,g,exc.code,at))
