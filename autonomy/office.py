"""Scoped /local request handlers for the opt-in synthetic studio."""
from contextlib import closing
from datetime import datetime, timedelta
import json
import sqlite3

import bora
import industry
import practice
import teams
import closings
import market
import follow
import night
import policy
import readmodel
import runtime
import status_limit

GRANT_ACTIONS={'draft','simulate','request','approve','pause','resume','revoke'}
EXTRA={
    **bora.ACTIONS,
    **industry.ACTIONS,
    **practice.ACTIONS,
    **teams.ACTIONS,
    **closings.ACTIONS,
    **market.ACTIONS,
    'draft': {'source','title','goal','confirmation','resources','allowed'},
    'simulate': {'id'}, 'request': {'id'},'approve': {'id','scope_digest','simulation_ref'},
    'pause': {'id'},'resume': {'id'},'revoke': {'id'},
    'schedule': {'due','consent'},'cancel': {'id'},'poll_due': set(),
    'follow': {'id','reason'},'ack': {'id','reason'},
    'run': {'mode','period','scenario'},
    'case': {'id','before'},'run.detail': {'id','before'},
    'read': {'id'},'export': {'id'},'search': {'query','cursor'},
    'pending': {'cursor','limit'},'grant.list': {'cursor'},'overview': {'view'},
    'run.list': {'cursor'},'booking.list': {'cursor'},'history': {'before'},
}

# Fixed read projections. Never accept an action list or user-supplied query here.
PANELS={
    'desk': (),
    'work': (),
    'reports': (('week','weekly'),('closes','close.list')),
    'market': (('market','market.list'),),
    'industry': (('industry','industry.list'),),
    'improve': (('fixture','inquiry.summary'),),
}
COMMON=(('grants','grant.list'),('bora','proposal.list'),('brief','briefing'))


def validate(command):
    action=command.action
    common={'action','scope_ref','version','rev','expected_revision','request_id'}
    if action not in EXTRA or set(command.req)-EXTRA[action]-common:
        raise policy.Problem(422,'UNSUPPORTED_FIELD')


def refresh(db,version,clock):
    # The normal read path does not need a write lock. A changed grant is
    # rechecked under the write lock before any queued work can be claimed.
    with db:
        db.execute('BEGIN')
        stale=any(policy.invalid_grants(db,version,clock()))
    if stale:
        with db:
            db.execute('BEGIN IMMEDIATE')
            at=clock()
            for row,reason in policy.invalid_grants(db,version,at):
                policy.block(db,row,version,reason,at)


def dashboard(engine,db,cmd,at):
    """All company panels are read against one authorized SQLite snapshot."""
    view=cmd.req['view']
    session=cmd.session
    if not isinstance(view,str) or view not in PANELS:
        raise policy.Problem(422,'UNKNOWN_VIEW')
    if cmd.req.get('scope_ref',session.scope_ref)!=session.scope_ref:
        raise policy.Problem(403,'SCOPE_DENIED')
    commands=[]
    for label,action in COMMON+PANELS[view]:
        request=dict(action=action,scope_ref=session.scope_ref)
        part=policy.Command(session,request,engine.VERSION,at)
        validate(part)
        part.check(db,at)
        if not part.read:
            raise policy.Problem(403,'SCOPE_DENIED')
        commands.append((label,part))
    snapshot=readmodel.overview(db,session,engine.VERSION,at)
    panels={}
    for label,part in commands:
        if part.action in closings.ACTIONS:
            item=closings.query(db,part,at,snapshot=snapshot)
        else:
            item=read(engine,db,part,at)
        panels[label]=item['items'] if label in ('grants','closes') else item
        if label=='grants' and item['cursor']:
            panels['grant_cursor']=item['cursor']
    if view=='work':
        panels['capacity']=status_limit.rehearsal(snapshot,at.astimezone(night.KST).date())
    return dict(snapshot,panels=panels)


def read(engine,db,cmd,at):
    action,s,req=cmd.action,cmd.session,cmd.req
    if action in market.ACTIONS:
        return market.query(db,cmd,at)
    if action in closings.ACTIONS:
        return closings.query(db,cmd,at)
    if action in industry.ACTIONS:
        return industry.query(db,cmd,at)
    if action in bora.ACTIONS:
        return bora.query(db,cmd)
    if action=='overview':
        if 'view' in req:
            return dashboard(engine,db,cmd,at)
        return readmodel.overview(db,s,engine.VERSION,at)
    if action=='grant.list':
        return readmodel.delegations(db,s,req.get('cursor'))
    if action=='run.list':
        return readmodel.activity(db,s,cursor=req.get('cursor'))
    if action=='booking.list':
        return readmodel.bookings(db,s,req.get('cursor'))
    if action=='pending':
        return readmodel.pending(db,s,req.get('cursor'),req.get('limit',10))
    if action=='case':
        return readmodel.case(engine,db,req.get('id'),req.get('before'))
    if action=='run.detail':
        return readmodel.timeline(db,req.get('id'),req.get('before'))
    if action=='search':
        return readmodel.search(db,s,req.get('query'),req.get('cursor'))
    if action in ('read','export'):
        key=policy.identifier(req.get('id'))
        if not db.execute('SELECT 1 FROM run_output WHERE job_id=?',(key,)).fetchone():
            raise policy.Problem(403,'SCOPE_DENIED')
        try:
            return engine.read_job(db,key)
        except (ValueError,KeyError,TypeError):
            raise policy.Problem(409,'CORRUPT_REVIEW') from None
    if action=='history':
        before=policy.strict_int(req.get('before',2**53-1),1)
        rows=[dict(r) for r in db.execute("""SELECT * FROM audit WHERE seq<? ORDER BY seq DESC
                                            LIMIT 51""",(before,))]
        return dict(items=rows[:50],before=rows[49]['seq'] if len(rows)>50 else None)
    raise policy.Problem(403,'SCOPE_DENIED')


def decision(engine,db,cmd,at):
    req=cmd.req
    key=policy.strict_int(req.get('id'),1)
    row=db.execute("""SELECT c.*,l.id AS log_id FROM cases c JOIN case_log l
        ON c.id=l.cid AND c.revision=l.revision WHERE c.id=?""",(key,)).fetchone()
    if not row:
        raise policy.Problem(403,'SCOPE_DENIED')
    policy.match(cmd.expected,row['revision'],dict(phase=row['phase'],reason=row['reason']))
    reason='EVIDENCE_CHECK' if cmd.action=='follow' else 'REVIEWED'
    if req.get('reason')!=reason:
        raise policy.Problem(422,'REASON_REQUIRED')
    detail=readmodel.case(engine,db,key)
    if not detail['decision_allowed']:
        raise policy.Problem(409,'EVIDENCE_CHANGED',row['revision'])
    follow.decide(db,engine,dict(id=-row['log_id'],action=cmd.action,actor=cmd.session.actor),
                  runtime.iso(at))
    new=db.execute('SELECT revision,phase FROM cases WHERE id=?',(key,)).fetchone()
    policy.log(db,cmd.session,cmd.action,key,new['revision'],reason,at)
    return dict(id=key,revision=new['revision'],phase=new['phase'])


def booking(db,engine,cmd,folder,at):
    rev=db.execute('SELECT rev FROM employee').fetchone()[0]
    cmd.check_employee(rev)
    if cmd.action=='schedule':
        if cmd.req.get('consent') is not True:
            raise policy.Problem(422,'CONSENT_REQUIRED')
        try:
            when=datetime.strptime(cmd.req.get('due'),'%Y-%m-%dT%H:%M').replace(tzinfo=night.KST)
        except (TypeError,ValueError):
            raise policy.Problem(422,'DUE_FORMAT') from None
        if cmd.req['due']!=when.strftime('%Y-%m-%dT%H:%M'):
            raise policy.Problem(422,'DUE_FORMAT')
        active=policy.active(db,engine.VERSION,at)
        if not active or runtime.iso(when)>=active['expires_at']:
            raise policy.Problem(409,'OUTSIDE_APPROVAL')
        req=dict(action='schedule',kind='demo',consent=True,due=cmd.req['due'],
                 period=when.strftime('%Y-%m'))
    else:
        req=dict(action='cancel',id=policy.strict_int(cmd.req.get('id'),1))
    night.change(db,folder,req,rev,engine.VERSION,at.astimezone(night.KST))
    if cmd.action=='cancel':
        runtime.interrupt(db,'CANCELLED',at,cancelled_only=True)
        key=req['id']
    else:
        key=db.execute('SELECT id FROM queue WHERE due=?',(night.stamp(when),)).fetchone()[0]
    db.execute('UPDATE employee SET rev=rev+1')
    db.execute('INSERT INTO events VALUES(?,?,?,?)',(rev+1,cmd.action,runtime.iso(at),engine.VERSION))
    policy.log(db,cmd.session,cmd.action,key,rev+1,'OWNER_CONTROL',at)
    return dict(queue_id=key,revision=rev+1)


def authorized(db,engine,cmd,at):
    cmd.check(db,at)
    if cmd.action in ('follow','ack','run','schedule','poll_due') and not policy.active(db,engine.VERSION,at):
        raise policy.Problem(403,'NO_ACTIVE_GRANT')


def handle(engine,folder,session,req,clock):
    cmd=policy.Command(session,req,engine.VERSION,clock())
    validate(cmd)
    if cmd.action in practice.ACTIONS:
        return practice.handle(folder,cmd,engine.VERSION,clock)
    if cmd.action in teams.ACTIONS:
        return teams.handle(folder,cmd,engine.VERSION,clock)
    with closing(engine.connect(folder)) as db:
        cmd.check(db,clock())
        refresh(db,engine.VERSION,clock)
        if cmd.read:
            with db:
                db.execute('BEGIN')
                now=clock()
                cmd.check(db,now)
                return read(engine,db,cmd,now)
        if cmd.action=='run':
            authorized(db,engine,cmd,clock())
            if (req.get('mode')!='sample' or
                    req.get('scenario','base') not in ('base','credit','lost','rewrite')):
                raise policy.Problem(422,'SYNTHETIC_ONLY')
            return runtime.manual(engine,folder,req,command=cmd,clock=clock,connection=db)
        if cmd.action=='poll_due':
            # This command acknowledges dispatch only. Completion lives on the run timeline.
            with db:
                db.execute('BEGIN IMMEDIATE')
                at=clock()
                authorized(db,engine,cmd,at)
                replay=cmd.replay(db,at)
                if replay:
                    return replay
                cmd.check_employee(db.execute('SELECT rev FROM employee').fetchone()[0])
                if runtime.behind_checkpoint(db,at):
                    raise policy.Problem(409,'CLOCK_CHANGED')
                ticket,_=runtime.claim_due(db,engine,at)
                receipt=cmd.complete(db,at,dict(dispatched=ticket.run_id if ticket else None))
            if ticket:
                runtime.execute(engine,folder,ticket,clock,connection=db)
            return receipt
        preparation=None
        if cmd.action in industry.ACTIONS:
            with db:
                db.execute('BEGIN')
                previous=cmd.replay(db,clock())
                if previous:
                    return previous
                preparation=industry.prepare(db,cmd,clock())
        if cmd.action in bora.ACTIONS:
            with db:
                db.execute('BEGIN')
                previous=cmd.replay(db,clock())
                if previous:
                    return previous
                preparation=bora.prepare(db,cmd)
        if cmd.action=='simulate':
            with db:
                db.execute('BEGIN')
                previous=cmd.replay(db,clock())
                if previous:
                    return previous
                row=policy.record(db,req.get('id'))
                policy.match(cmd.expected,row['revision'])
            engine.preflight()
            preparation=(market.preview_run() if row['source']=='candidate' else
                         policy.digest([engine.SAMPLE,'C1',120000,0,engine.VERSION]))
        with db:
            db.execute('BEGIN IMMEDIATE')
            at=clock()
            authorized(db,engine,cmd,at)
            previous=cmd.replay(db,at)
            if previous:
                return previous
            timed=cmd.action in ('follow','ack','schedule','close','source.sample')
            if timed and runtime.behind_checkpoint(db,at):
                raise policy.Problem(409,'CLOCK_CHANGED')
            if cmd.action in market.ACTIONS:
                result=market.action(db,cmd,engine,at)
            elif cmd.action in closings.ACTIONS:
                result=closings.action(db,cmd,engine,at)
            elif cmd.action in industry.ACTIONS:
                result=industry.action(db,cmd,engine,at,preparation)
            elif cmd.action in bora.ACTIONS:
                result=bora.action(db,cmd,at,preparation)
            elif cmd.action in GRANT_ACTIONS:
                result=policy.change(db,cmd,engine,at,preparation)
            elif cmd.action in ('follow','ack'):
                policy.match(req.get('rev'),
                              db.execute('SELECT rev FROM employee').fetchone()[0])
                result=decision(engine,db,cmd,at)
            elif cmd.action in ('schedule','cancel'):
                result=booking(db,engine,cmd,folder,at)
            else:
                raise policy.Problem(403,'SCOPE_DENIED')
            if timed:
                runtime.remember_confirmation(db,at)
            return cmd.complete(db,at,result)
