"""Synthetic workspace capabilities. Scope comes from the loopback session.

SQLite files are partitioned by workspace and space. Do not use this fixture
issuer for real identities or share an OS account with untrusted users.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import cache
from pathlib import Path
from threading import Event
import json
import re
import secrets

import moa
import runtime

SCHEMA = """
CREATE TABLE IF NOT EXISTS delegation(
 id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, space TEXT NOT NULL, employee_id TEXT NOT NULL,
 workflow TEXT NOT NULL, source TEXT NOT NULL, spec TEXT NOT NULL, allowed TEXT NOT NULL,
 resources TEXT NOT NULL, policy_version TEXT NOT NULL, scope_digest TEXT NOT NULL,
 simulation_ref TEXT, approval_revision INTEGER, approved_by TEXT, approved_at TEXT,
 expires_at TEXT, revoked_at TEXT, state TEXT NOT NULL, revision INTEGER NOT NULL,
 created_at TEXT NOT NULL, reason TEXT, submitted_by TEXT, supply_ref TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS one_scope ON delegation(workspace,space,employee_id,workflow,scope_digest)
 WHERE state IN ('DRAFT','TESTED','PENDING_APPROVAL','ACTIVE','PAUSED');
CREATE UNIQUE INDEX IF NOT EXISTS one_moa_consumer ON delegation(workspace,space,workflow)
 WHERE state IN ('ACTIVE','PAUSED');
CREATE TABLE IF NOT EXISTS simulation(
 id TEXT PRIMARY KEY, delegation_id INTEGER REFERENCES delegation(id), input_digest TEXT,
 scope_digest TEXT, policy_version TEXT, verified_at TEXT, outcome TEXT);
CREATE TABLE IF NOT EXISTS command_receipt(
 workspace TEXT,space TEXT,actor TEXT,action TEXT,request_id TEXT,body_digest TEXT NOT NULL,
 run_id INTEGER,receipt TEXT,completed_utc TEXT,
 PRIMARY KEY(workspace,space,actor,action,request_id));
CREATE TABLE IF NOT EXISTS audit(
 seq INTEGER PRIMARY KEY, at_utc TEXT NOT NULL, actor TEXT NOT NULL, verb TEXT NOT NULL,
 target TEXT NOT NULL, revision INTEGER NOT NULL, reason TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS incident(
 id INTEGER PRIMARY KEY, subject TEXT NOT NULL, code TEXT NOT NULL, opened_at TEXT NOT NULL,
 closed_at TEXT, UNIQUE(subject,code));
"""

READS = frozenset(('overview','case','run.detail','read','export','search','pending',
    'grant.list','run.list','booking.list','history','briefing','weekly','close.list','close.read','market.list',
    'market.evidence','practice.list','proposal.list','proposal.detail','team.list',
    'industry.list','industry.read','inquiry.summary','team.read'))
OWNER = frozenset(('draft','simulate','request','approve','revoke','pause','resume',
    'run','schedule','cancel','poll_due','follow','ack','close','source.sample','practice.submit','practice.copy',
    'practice.reset','proposal.create','proposal.evaluate','proposal.approve',
    'proposal.reject','proposal.rollback','proposal.monitor','market.refresh','market.adopt',
    'market.withdraw','industry.check','team.plan','team.resume','team.replay','team.review','team.pool'))
ROLES = {
    'owner': READS | OWNER,
    'reviewer': (READS - {'export'}) | {'follow','ack'},
    'observer': frozenset(('overview',)),
    'moa': frozenset(('overview','run','read','grant.list','case')),
    'bora': frozenset(('overview','proposal.list','proposal.create','proposal.evaluate',
                       'proposal.detail','inquiry.summary')),
}
DENY_KEYS = frozenset(('workspace','space','actor','role','principal','scope','token',
                       'path','file','folder','command','url','key','employee_id'))
SCOPE = ('settlement.read','review.prepare')
RESOURCES = ('synthetic.sample','synthetic.schedule')
GOALS = ('반품과 감액을 반영해 정산 차이를 검토해 주세요.', '정산 차이 검토')
AUDIT_REASONS = ('EVIDENCE_CHECK','REVIEWED','OWNER_CONTROL','SYNTHETIC_TEST','APPROVED',
                 'REJECTED','RESTORE','DRAFTED','REPLAY','SUBMITTED')


class Problem(ValueError):
    def __init__(self, status, code, current=None, *, change=None):
        super().__init__(code)
        self.status=status
        self.code=code
        self.current=current
        self.change=change

    def public(self):
        message={400:'요청 형식을 확인해 주세요.',403:'이 범위에서 사용할 수 없는 동작입니다.',
                 409:'기록이 바뀌었어요. 최신 근거를 확인하세요.',
                 422:'지원하는 업무와 입력 범위를 확인하세요.',
                 503:'실행기 연결을 확인하고 잠시 후 다시 시도하세요.'}[self.status]
        return dict(error=message,reason_code=self.code,current_revision=self.current,
                    next_action={400:'EDIT',403:'CHECK_ACCESS',409:'REFRESH',
                                 422:'CHECK_INPUT',503:'RETRY'}[self.status],
                    change=self.change,retry_after_s=5 if self.status==503 else None)


def digest(value):
    return moa.digest(moa.encode(value).encode('utf-8'))


@cache
def studio_revision():
    """The classic standalone worker has no Studio dependencies.

    A scoped approval also covers the code deciding which Studio requests
    and suppliers can reach that worker. Load once per process, never hot-swap.
    """
    root=Path(__file__).resolve().parent
    names=('studio.py','office.py','market.py','readmodel.py','settle_due.py')
    return digest([(name,moa.digest((root/name).read_bytes())) for name in names])


def strict_int(value, minimum=0):
    if type(value) is not int or value<minimum or value>moa.LIMIT:
        raise Problem(422,'INTEGER_REQUIRED')
    return value


def identifier(value):
    if not isinstance(value,str) or not re.fullmatch('[A-Za-z0-9._-]{1,96}',value):
        raise Problem(422,'IDENTIFIER_REQUIRED')
    return value


def match(expected, actual, change=None):
    if strict_int(expected)!=actual:
        raise Problem(409,'STALE_REVISION',actual,change=change)


@dataclass(frozen=True)
class Session:
    workspace: str
    space: str
    actor: str
    role: str
    expires_at: str
    epoch: str
    closed: Event = field(default_factory=Event,compare=False)
    page_key: bytes = field(default_factory=lambda:secrets.token_bytes(32),repr=False,compare=False)

    @property
    def scope_ref(self):
        # A correlation guard, not a credential. Authentication precedes this check.
        return digest([self.workspace,self.space,self.epoch])[:24]

    def allow(self, action, at):
        if (self.closed.is_set() or runtime.iso(at)>=self.expires_at or
                not isinstance(action,str) or action not in ROLES.get(self.role,())):
            raise Problem(403,'SCOPE_DENIED')


class Command:
    """Store the mutation receipt in the transaction that made it true."""
    def __init__(self, session, req, version, at):
        self.session=session
        self.req=req
        self.action=req.get('action')
        session.allow(self.action,at)
        # Only the bootstrap read may omit the scope. Refuse a stale one even
        # on a plain overview so a late request cannot switch identities.
        if DENY_KEYS.intersection(req) or ((self.action!='overview' or 'scope_ref' in req)
                                          and req.get('scope_ref')!=session.scope_ref):
            raise Problem(403,'SCOPE_DENIED')
        self.read=self.action in READS
        if self.read:
            return
        self.request_id=identifier(req.get('request_id'))
        self.expected=strict_int(req.get('expected_revision'))
        if req.get('version')!=version:
            raise Problem(409,'POLICY_CHANGED')
        self.key=(session.workspace,session.space,session.actor,self.action,self.request_id)
        self.body_digest=digest([studio_revision(),{k:v for k,v in req.items() if k!='scope_ref'}])

    def check_employee(self,rev):
        match(self.expected,rev)
        match(self.req.get('rev'),rev)

    def check(self,db,at):
        self.session.allow(self.action,at)
        row=db.execute('SELECT workspace,space FROM runtime_binding').fetchone()
        if not row or tuple(row)!=(self.session.workspace,self.session.space):
            raise Problem(403,'SCOPE_DENIED')

    def replay(self,db,at):
        self.check(db,at)
        row=db.execute("""SELECT * FROM command_receipt WHERE
            workspace=? AND space=? AND actor=? AND action=? AND request_id=?""",self.key).fetchone()
        if not row:
            return None
        if row['body_digest']!=self.body_digest:
            raise Problem(409,'REQUEST_REUSED')
        if row['receipt']:
            if self.action in ('simulate','request','approve','resume'):
                current=record(db,self.req.get('id'))
                # An old acknowledgment must not imply its delegation is usable.
                if current['state'] in ('BLOCKED','RETIRED'):
                    raise Problem(409,'REAPPROVAL_REQUIRED',current['revision'])
            return json.loads(row['receipt'])
        active=db.execute("""SELECT 1 FROM run_attempt WHERE run_id=? AND ended_at IS NULL
                              AND lease_until>?""",(row['run_id'],runtime.iso(at))).fetchone()
        if active:
            raise Problem(409,'IN_PROGRESS')
        if self.action=='run' and runtime.obsolete_manual(db,runtime.get(db,row['run_id'])):
            # No success was recorded. Resending an old request must not
            # mint a new input revision that overrides a newer choice.
            raise Problem(409,'SUPERSEDED')
        return None

    def reserve(self,db,run_id):
        db.execute("""INSERT INTO command_receipt VALUES(?,?,?,?,?,?,?,NULL,NULL)
            ON CONFLICT(workspace,space,actor,action,request_id) DO UPDATE SET run_id=excluded.run_id
            WHERE receipt IS NULL AND body_digest=excluded.body_digest""",
            (*self.key,self.body_digest,run_id))

    def complete(self,db,at,result,run_id=None):
        self.check(db,at)
        if run_id is None:
            self.reserve(db,None)
        done=db.execute("""UPDATE command_receipt SET receipt=?,completed_utc=? WHERE
            workspace=? AND space=? AND actor=? AND action=? AND request_id=? AND body_digest=?
            AND receipt IS NULL AND run_id IS ?""",
            (moa.encode(result),runtime.iso(at),*self.key,self.body_digest,run_id)).rowcount
        if done!=1:
            raise Problem(409,'STALE_REQUEST')
        return result


def log(db,session,verb,target,revision,reason,at):
    if reason not in AUDIT_REASONS:
        raise Problem(422,'UNKNOWN_REASON')
    db.execute('INSERT INTO audit(at_utc,actor,verb,target,revision,reason) VALUES (?,?,?,?,?,?)',
               (runtime.iso(at),session.actor,verb,str(target),revision,reason))


def record(db, key):
    row=db.execute('SELECT * FROM delegation WHERE id=?',(strict_int(key,1),)).fetchone()
    if not row:
        raise Problem(403,'SCOPE_DENIED')
    return row


def source_ok(db, row, at, *, adopting=False):
    if row['source'] in ('built_in','custom'):
        return row['supply_ref'] is None
    if row['source']=='market':
        import market
        return market.valid(db,row['supply_ref'],at,adopting=adopting)
    return False


def scope_digest(workspace,space,employee,spec,version,supply_ref,source):
    return digest([workspace,space,employee,'reconcile',SCOPE,RESOURCES,spec,version,
                   supply_ref,source,studio_revision()])


def checked_scope(row,version):
    try:
        return (row['policy_version']==version and row['workflow']=='reconcile' and
                json.loads(row['allowed'])==list(SCOPE) and json.loads(row['resources'])==list(RESOURCES)
                and row['scope_digest']==scope_digest(row['workspace'],row['space'],row['employee_id'],
                    json.loads(row['spec']),version,row['supply_ref'],row['source']))
    except (ValueError,TypeError,RecursionError):
        return False


def active(db, version, at):
    row=db.execute("""SELECT d.* FROM delegation d JOIN runtime_binding b ON
                   b.workspace=d.workspace AND b.space=d.space AND b.delegation=CAST(d.id AS TEXT)
                   WHERE d.state='ACTIVE' AND d.revoked_at IS NULL""").fetchone()
    if (not row or not checked_scope(row,version) or not verified(db,row)
            or not approved(db,row,at) or not source_ok(db,row,at)):
        return None
    return row


def verified(db, row):
    proof=db.execute("""SELECT input_digest,verified_at FROM simulation WHERE id=? AND delegation_id=?
                    AND policy_version=? AND scope_digest=? AND outcome='PASS'""",
                    (row['simulation_ref'],row['id'],row['policy_version'],row['scope_digest'])).fetchone()
    return (proof is not None and all(isinstance(v,str) for v in proof)
            and row['simulation_ref']==digest([row['id'],row['scope_digest'],row['policy_version'],
                                               proof[0],proof[1]]))


def approved(db,row,at):
    """Require the original approval event as well as the current policy."""
    if (not row['approved_by'] or row['approved_by']==row['employee_id']
            or row['revoked_at'] is not None):
        return False
    try:
        start=datetime.fromisoformat(row['approved_at'])
        if (not start<=at<start+timedelta(days=30)
                or row['expires_at']!=runtime.iso(start+timedelta(days=30))):
            return False
    except (TypeError,ValueError,OverflowError):
        return False
    event=db.execute("""SELECT 1 FROM events WHERE rev=? AND action='approve' AND stamp=?
                       AND version=?""",(row['approval_revision'],row['approved_at'],
                                         row['policy_version'])).fetchone()
    return event is not None and db.execute("""SELECT 1 FROM audit WHERE verb='approve' AND target=?
                AND actor=? AND at_utc=? AND reason='APPROVED'""",
                (str(row['id']),row['approved_by'],row['approved_at'])).fetchone() is not None


def execution_scope(db, version, at, grant):
    row=active(db,version,at)
    if not row:
        return None
    return digest([row['scope_digest'],row['id'],row['approval_revision'],row['revision'],
                   row['expires_at'],row['simulation_ref'],grant])


def booking_valid(db, row, version):
    """Reconstruct the approved Studio command, never trust the queue alone.

    Only the opt-in Studio has command receipts. A single local database does
    not authenticate its owner or protect against rewriting every table.
    """
    rev=row['approval']
    if (type(rev) is not int or not 1<=rev<moa.LIMIT or row['kind']!='demo'
            or row['version']!=version or row['status']!='pending'
            or row['source'] is not None or row['job'] is not None):
        return False
    try:
        when=datetime.fromisoformat(row['due'])
        if (when.utcoffset()!=timedelta(hours=9) or when.second or when.microsecond
                or row['due']!=when.isoformat(timespec='seconds')
                or row['period']!=when.strftime('%Y-%m')
                or datetime.fromisoformat(row['next_at'])<when
                or (row['attempts']==0 and row['next_at']!=row['due'])):
            return False
    except (ValueError,TypeError,OverflowError):
        return False
    receipt=moa.encode(dict(queue_id=row['id'],revision=rev+1))
    records=db.execute("""SELECT c.request_id,c.body_digest FROM runtime_binding b
        JOIN delegation d ON d.workspace=b.workspace AND d.space=b.space
              AND CAST(d.id AS TEXT)=b.delegation AND d.state='ACTIVE'
        JOIN events e ON e.rev=? AND e.action='schedule' AND e.version=?
        JOIN audit a ON a.revision=e.rev AND a.verb='schedule' AND a.target=?
              AND a.at_utc=e.stamp AND a.reason='OWNER_CONTROL'
        JOIN command_receipt c ON c.workspace=b.workspace AND c.space=b.space
              AND c.action='schedule' AND c.actor=a.actor AND c.receipt=?
              AND c.completed_utc=e.stamp
        WHERE d.approval_revision<=? AND e.stamp<? AND ?<d.expires_at LIMIT 2""",
        (rev+1,version,str(row['id']),receipt,rev,runtime.iso(when),runtime.iso(when))).fetchall()
    if len(records)!=1:
        return False
    original=dict(action='schedule',request_id=records[0]['request_id'],version=version,
                  expected_revision=rev,rev=rev,due=when.strftime('%Y-%m-%dT%H:%M'),consent=True)
    return records[0]['body_digest']==digest([studio_revision(),original])


def incident(db,subject,reason,at):
    db.execute("""INSERT INTO incident(subject,code,opened_at) VALUES(?,?,?)
                  ON CONFLICT(subject,code) DO UPDATE SET closed_at=NULL""",
               (subject,reason,runtime.iso(at)))


def set_employee(db,version,state,action,at,delegation):
    rev=db.execute('SELECT rev FROM employee').fetchone()[0]+1
    db.execute('UPDATE employee SET state=?,rev=?,version=?',(state,rev,version))
    db.execute('UPDATE runtime_binding SET delegation=?',(str(delegation),))
    db.execute('INSERT INTO events VALUES(?,?,?,?)',(rev,action,runtime.iso(at),version))
    return rev


def block(db, row, version, reason, at, retired=False):
    state='RETIRED' if retired else 'BLOCKED'
    db.execute('UPDATE delegation SET state=?,revision=revision+1,reason=?,revoked_at=? WHERE id=?',
               (state,reason,runtime.iso(at),row['id']))
    if row['state'] in ('ACTIVE','PAUSED'):
        runtime.interrupt(db,reason,at)
        db.execute('DELETE FROM recurrence')
        db.execute("UPDATE queue SET status='cancelled',source=NULL WHERE status='pending'")
        db.execute('DELETE FROM manual_head')
        set_employee(db,version,'DRAFT','revoke',at,'none')
    if not retired:
        incident(db,'delegation-'+str(row['id']),reason,at)


def invalid_grants(db, version, at):
    for row in db.execute("""SELECT * FROM delegation WHERE state IN
           ('ACTIVE','PAUSED','DRAFT','TESTED','PENDING_APPROVAL')""").fetchall():
        if not checked_scope(row,version):
            yield row,'POLICY_CHANGED'
        elif row['state']!='DRAFT' and not verified(db,row):
            yield row,'SIMULATION_CHANGED'
        elif row['state'] in ('ACTIVE','PAUSED'):
            if not isinstance(row['expires_at'],str) or row['expires_at']<=runtime.iso(at):
                yield row,'EXPIRED'
            elif not approved(db,row,at):
                yield row,'APPROVAL_CHANGED'
            elif not source_ok(db,row,at):
                yield row,'SOURCE_REVOKED'


def draft(db,session,req,version,at,source='built_in',supply_ref=None):
    if source not in ('built_in','custom','market','candidate'):
        raise Problem(422,'UNSUPPORTED_SOURCE')
    title=req.get('title','경리 모아')
    goal=req.get('goal',GOALS[0])
    if (not isinstance(title,str) or not re.fullmatch('[가-힣A-Za-z0-9 ]{1,48}',title)
            or not title.strip() or goal not in GOALS or req.get('resources',list(RESOURCES))!=list(RESOURCES)
            or req.get('allowed',list(SCOPE))!=list(SCOPE)):
        raise Problem(422,'UNSUPPORTED_SCOPE')
    if source=='custom' and (req.get('confirmation') is not True or not req.get('goal')):
        raise Problem(422,'CONFIRM_SCOPE')
    if source!='custom' and (title!='경리 모아' or goal!=GOALS[0]):
        raise Problem(422,'UNSUPPORTED_SCOPE')
    spec=dict(title=title,goal=goal,reviewer='owner',period='KST',deadline='11:00',
              schedule='explicit_once',permission='read_only',expiry_days=30)
    worker='moa' if source!='custom' else 'custom-'+digest(spec)[:16]
    key=scope_digest(session.workspace,session.space,worker,spec,version,supply_ref,source)
    found=db.execute("""SELECT * FROM delegation WHERE scope_digest=?
        AND state IN ('DRAFT','TESTED','PENDING_APPROVAL','ACTIVE','PAUSED')""",(key,)).fetchone()
    if found:
        return dict(id=found['id'],state=found['state'],revision=found['revision'])
    target=db.execute("""INSERT INTO delegation(workspace,space,employee_id,workflow,source,spec,
             allowed,resources,policy_version,scope_digest,state,revision,created_at,supply_ref)
             VALUES(?,?,?,'reconcile',?,?,?,?,?,?,'DRAFT',1,?,?)""",
             (session.workspace,session.space,worker,source,moa.encode(spec),moa.encode(SCOPE),
              moa.encode(RESOURCES),version,key,runtime.iso(at),supply_ref)).lastrowid
    log(db,session,'draft',target,1,'DRAFTED',at)
    return dict(id=target,state='DRAFT',revision=1)


def change(db,command,engine,at,simulation_digest=None):
    req,s,action=command.req,command.session,command.action
    version=engine.VERSION
    if action=='draft':
        match(command.expected,0)
        if req.get('source','built_in') not in ('built_in','custom'):
            raise Problem(403,'UNTRUSTED_ISSUER')
        return draft(db,s,req,version,at,req.get('source','built_in'))
    row=record(db,req.get('id'))
    match(command.expected,row['revision'])
    state,key=row['state'],row['id']
    if not checked_scope(row,version):
        raise Problem(409,'POLICY_CHANGED',row['revision'])
    if action=='revoke' and state not in ('BLOCKED','RETIRED'):
        block(db,row,version,'REVOKED',at,True)
        log(db,s,action,key,row['revision']+1,'OWNER_CONTROL',at)
        return dict(id=key,state='RETIRED',revision=row['revision']+1)
    if action=='simulate' and state=='DRAFT':
        if not simulation_digest:
            raise Problem(409,'TEST_REQUIRED')
        if row['source']=='candidate':
            return dict(id=key,state='DRAFT',revision=row['revision'],simulation_only=True,
                        cases=simulation_digest)
        if not source_ok(db,row,at,adopting=True):
            raise Problem(409,'CANNOT_ADOPT')
        ref=digest([key,row['scope_digest'],version,simulation_digest,runtime.iso(at)])
        db.execute('INSERT INTO simulation VALUES(?,?,?,?,?,?,?)',
                   (ref,key,simulation_digest,row['scope_digest'],version,runtime.iso(at),'PASS'))
        db.execute('UPDATE delegation SET simulation_ref=? WHERE id=?',(ref,key))
        next_state='TESTED'
    elif action=='request' and state=='TESTED' and verified(db,row):
        if not source_ok(db,row,at,adopting=True):
            raise Problem(409,'CANNOT_ADOPT')
        db.execute('UPDATE delegation SET submitted_by=? WHERE id=?',(s.actor,key))
        next_state='PENDING_APPROVAL'
    elif action=='approve' and state=='PENDING_APPROVAL' and verified(db,row):
        if s.actor==row['employee_id'] or s.role!='owner':
            raise Problem(403,'SELF_APPROVAL')
        if not source_ok(db,row,at,adopting=True):
            raise Problem(409,'CANNOT_ADOPT')
        if db.execute("SELECT 1 FROM delegation WHERE state IN ('ACTIVE','PAUSED')").fetchone():
            raise Problem(409,'EXISTING_CONSUMER')
        if req.get('simulation_ref')!=row['simulation_ref'] or req.get('scope_digest')!=row['scope_digest']:
            raise Problem(409,'APPROVAL_MISMATCH',row['revision'])
        approval=set_employee(db,version,'ACTIVE','approve',at,key)
        db.execute("""UPDATE delegation SET approval_revision=?,approved_by=?,approved_at=?,
                   expires_at=? WHERE id=?""",
                   (approval,s.actor,runtime.iso(at),runtime.iso(at+timedelta(days=30)),key))
        next_state='ACTIVE'
    elif action=='pause' and state=='ACTIVE':
        runtime.interrupt(db,'PAUSED',at)
        set_employee(db,version,'PAUSED',action,at,key)
        next_state='PAUSED'
    elif action=='resume' and state=='PAUSED':
        if not verified(db,row) or not source_ok(db,row,at) or not approved(db,row,at):
            raise Problem(409,'REAPPROVAL_REQUIRED')
        runtime.resume(db,at)
        set_employee(db,version,'ACTIVE',action,at,key)
        next_state='ACTIVE'
    else:
        raise Problem(409,'INVALID_TRANSITION',row['revision'])
    db.execute('UPDATE delegation SET state=?, revision=revision+1 WHERE id=?',(next_state,key))
    log(db,s,action,key,row['revision']+1,
        'SYNTHETIC_TEST' if action=='simulate' else 'APPROVED' if action=='approve' else 'OWNER_CONTROL',at)
    return dict(id=key,state=next_state,revision=row['revision']+1)


def grants(db,before=None):
    # Keep the one live grant visible even with hundreds of newer drafts.
    output=[]
    query="""SELECT id,employee_id,workflow,source,spec,allowed,resources,
             policy_version,scope_digest,simulation_ref,approval_revision,expires_at,
             revoked_at,state,revision,reason FROM delegation """
    if before is None:
        query+=" ORDER BY (state IN ('ACTIVE','PAUSED')) DESC,id DESC LIMIT 101"
        args=()
    else:
        query+=" WHERE state NOT IN ('ACTIVE','PAUSED') AND id<? ORDER BY id DESC LIMIT 101"
        args=(before,)
    for row in db.execute(query,args):
        item=dict(row)
        try:
            for k,kind in (('allowed',list),('resources',list),('spec',dict)):
                item[k]=json.loads(item[k])
                if not isinstance(item[k],kind):
                    raise ValueError('Invalid scope record')
        except (ValueError,TypeError,RecursionError):
            item.update(allowed=[],resources=[],spec=dict(title='위임 정보 확인 필요',goal='기록 손상'))
        output.append(item)
    return output
