"""Bounded SQLite claims for one local Moa business partition.

A writer exists only while claiming, fencing, pinning or publishing. Never
hold it across file I/O, CSV calculation, UI rendering, or lease waits.
"""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import Event, Thread
from time import perf_counter
import csv
import hashlib
import secrets
import sqlite3

import follow

LEASE = 60
RENEW = 20
UTC = timezone.utc
SCHEMA = """
CREATE TABLE IF NOT EXISTS runtime_binding(
 singleton INTEGER PRIMARY KEY CHECK(singleton=1), workspace TEXT NOT NULL,
 space TEXT NOT NULL, delegation TEXT NOT NULL);
INSERT OR IGNORE INTO runtime_binding VALUES(1,'LOCAL','local','moa');
CREATE TABLE IF NOT EXISTS run_slot(
 id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, space TEXT NOT NULL,
 delegation TEXT NOT NULL, business_day TEXT NOT NULL, due_utc TEXT NOT NULL,
 workflow TEXT NOT NULL, policy_version TEXT NOT NULL, input_revision INTEGER NOT NULL,
 prior_run INTEGER REFERENCES run_slot(id), queue_id INTEGER REFERENCES queue(id),
 period TEXT NOT NULL, kind TEXT NOT NULL, approval INTEGER NOT NULL,
 input_digest TEXT, authority TEXT NOT NULL, state TEXT NOT NULL,
 generation INTEGER NOT NULL DEFAULT 0, next_at TEXT, reason_code TEXT,
 trace_id TEXT NOT NULL UNIQUE,
 UNIQUE(workspace,space,delegation,business_day,due_utc,workflow,policy_version,input_revision),
 UNIQUE(queue_id,input_revision));
CREATE INDEX IF NOT EXISTS run_due ON run_slot(state,due_utc,id);
CREATE INDEX IF NOT EXISTS run_period ON run_slot(period,kind,id);
CREATE INDEX IF NOT EXISTS queue_due ON queue(status,due,id);
CREATE TABLE IF NOT EXISTS run_attempt(
 run_id INTEGER NOT NULL REFERENCES run_slot(id), generation INTEGER NOT NULL,
 owner TEXT NOT NULL, lease_until TEXT NOT NULL, started_at TEXT NOT NULL,
 ended_at TEXT, fail_code TEXT, PRIMARY KEY(run_id,generation));
CREATE UNIQUE INDEX IF NOT EXISTS one_live ON run_attempt(run_id) WHERE ended_at IS NULL;
CREATE TABLE IF NOT EXISTS run_output(
 run_id INTEGER PRIMARY KEY REFERENCES run_slot(id), job_id TEXT NOT NULL UNIQUE REFERENCES jobs(id),
 digest TEXT NOT NULL, checked_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS legacy_job(
 job_id TEXT PRIMARY KEY REFERENCES jobs(id), queue_id INTEGER UNIQUE REFERENCES queue(id),
 digest TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS run_event(
 id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES run_slot(id),
 seq INTEGER NOT NULL, trace_id TEXT NOT NULL, attempt INTEGER NOT NULL,
 at_utc TEXT NOT NULL, prior_state TEXT, result TEXT NOT NULL, reason_code TEXT NOT NULL,
 policy_version TEXT NOT NULL, evidence_digest TEXT, queue_ms REAL, compute_ms REAL, commit_ms REAL,
 UNIQUE(run_id,seq));
CREATE TABLE IF NOT EXISTS run_clock(
 singleton INTEGER PRIMARY KEY CHECK(singleton=1), high_water TEXT NOT NULL);
"""


class Fenced(ValueError):
    """An obsolete worker may not publish even if it completed computation."""


@dataclass(frozen=True)
class Ticket:
    run_id: int
    generation: int
    owner: str
    version: str
    authority: str
    kind: str
    period: str
    approval: int
    due: str | None
    queue_id: int | None
    job_id: str
    text: str | None
    employee_id: str = 'moa'


def utc():
    return datetime.now(UTC)


def iso(dt):
    if dt.tzinfo is None:
        raise ValueError('시간대가 필요합니다.')
    return dt.astimezone(UTC).isoformat(timespec='microseconds')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def elapsed(start):
    return round((perf_counter() - start) * 1000, 4)


def get(db, run_id):
    return db.execute('SELECT * FROM run_slot WHERE id=?', (run_id,)).fetchone()


def transition(db, slot, after, reason, at, *, queue_ms=None, compute_ms=None,
               commit_ms=None, generation=None):
    run_id = slot['id']
    seq = db.execute('SELECT COALESCE(MAX(seq),0)+1 FROM run_event WHERE run_id=?',
                     (run_id,)).fetchone()[0]
    db.execute("""INSERT INTO run_event
        (run_id,seq,trace_id,attempt,at_utc,prior_state,result,reason_code,policy_version,
         evidence_digest,queue_ms,compute_ms,commit_ms) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (run_id, seq, slot['trace_id'], generation or slot['generation'], iso(at),
         slot['state'], after, reason, slot['policy_version'], slot['input_digest'],
         queue_ms, compute_ms, commit_ms))
    db.execute('UPDATE run_slot SET state=?,reason_code=? WHERE id=?', (after, reason, run_id))


def authority(db, engine, at):
    employee = db.execute('SELECT state,version FROM employee').fetchone()
    if tuple(employee) != ('ACTIVE', engine.VERSION):
        return None
    # Changes to a different booking must not interrupt the running booking.
    grant = db.execute("""SELECT max(rev) FROM events WHERE action IN
                          ('approve','pause','resume','revoke','reset')""").fetchone()[0]
    if grant is None:
        return None
    return engine.execution_scope(db, at, grant)


def end_attempt(db, slot, at, failure=None):
    return db.execute("""UPDATE run_attempt SET ended_at=?,fail_code=?
                         WHERE run_id=? AND generation=? AND ended_at IS NULL""",
                      (iso(at), failure, slot['id'], slot['generation'])).rowcount


def interrupt(db, reason, at, *, cancelled_only=False):
    # Called in the very transaction that pauses, cancels or revokes.
    sql = """SELECT * FROM run_slot WHERE state IN
             ('RUNNING','WAITING_SOURCE','READY','PAUSED','RETRY_OUTPUT')"""
    if cancelled_only:
        sql += " AND queue_id IN (SELECT id FROM queue WHERE status='cancelled')"
    for slot in db.execute(sql).fetchall():
        end_attempt(db, slot, at, reason)
        after = 'PAUSED' if reason == 'PAUSED' and slot['queue_id'] else 'CANCELLED'
        transition(db, slot, after, reason, at)


def resume(db, at):
    for slot in db.execute("SELECT * FROM run_slot WHERE state='PAUSED'").fetchall():
        transition(db, slot, 'READY', 'RESUMED', at)


def _claim(db, engine, at, auth, *, row=None, text=None, kind=None, period=None,
           approval=None, raw_digest=None):
    """Caller owns BEGIN IMMEDIATE. A queue row is an adapter, not a second consumer."""
    workspace, space, delegation = db.execute(
        'SELECT workspace,space,delegation FROM runtime_binding').fetchone()
    existing = prior = due = qid = None
    version = engine.VERSION
    if row:
        qid, due = row['id'], row['due']
        kind, period, approval = row['kind'], row['period'], row['approval']
        text = engine.SAMPLE if kind == 'demo' else row['source']
        # Small immutable values are in the queue itself. The daily *file* is
        # always read and pinned outside this transaction.
        if text is not None:
            raw_digest = sha(text.encode('utf8'))
        when = datetime.fromisoformat(due)
        existing = db.execute('SELECT * FROM run_slot WHERE queue_id=? ORDER BY id DESC LIMIT 1',
                              (qid,)).fetchone()
        if existing and existing['state'] in ('MISSING','INVALID','FAILED','CHANGED'):
            # Only explicit retry put the queue back into pending.
            prior, existing = existing, None
    else:
        when = at.astimezone(engine.night.KST)
    subject='moa'
    if space!='local':
        if kind not in ('demo','sample'):
            return None
        subject=db.execute('SELECT employee_id FROM delegation WHERE id=?',(delegation,)).fetchone()[0]
    workflow = 'settle.' + ('scheduled.' if row else 'manual.') + kind
    if not existing:
        if not prior:
            prior = db.execute("""SELECT * FROM run_slot WHERE period=? AND
                    kind IN (?,?) AND state IN ('PUBLISHED','EMPTY','MISSING','CHANGED')
                    ORDER BY id DESC LIMIT 1""",
                    (period, 'sample', 'demo') if follow.scope(kind) == 'demo' else
                    (period, 'file', 'once')).fetchone()
            if follow.scope(kind) == 'file':
                daily = db.execute("""SELECT * FROM run_slot WHERE kind='daily' AND period=?
                         AND state IN ('PUBLISHED','EMPTY','MISSING','CHANGED') ORDER BY id DESC LIMIT 1""",
                         (period,)).fetchone()
                if daily and (not prior or daily['id'] > prior['id']):
                    prior = daily
        # An ID allocated under this transaction also orders concurrent manual revisions.
        revision = db.execute('SELECT coalesce(max(id),0)+1 FROM run_slot').fetchone()[0]
        run_id = db.execute("""INSERT INTO run_slot
                (workspace,space,delegation,business_day,due_utc,workflow,policy_version,
                 input_revision,prior_run,queue_id,period,kind,approval,input_digest,authority,
                 state,trace_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'READY',?)""",
                (workspace, space, delegation, when.date().isoformat(), iso(when), workflow,
                 version, revision, prior['id'] if prior else None, qid, period, kind,
                 approval, raw_digest, auth, secrets.token_hex(12))).lastrowid
        existing = get(db, run_id)
    run_id = existing['id']
    gen = existing['generation']
    if existing['state'] == 'RUNNING':
        prior_attempt = db.execute("""SELECT lease_until FROM run_attempt WHERE run_id=?
                        AND generation=? AND ended_at IS NULL""", (run_id, gen)).fetchone()
        if prior_attempt is None or prior_attempt[0] > iso(at):
            return None
        end_attempt(db, existing, at, 'EXPIRED')
        transition(db, existing, 'READY', 'EXPIRED', at)
        existing = get(db, run_id)
    if existing['state'] not in ('READY','WAITING_SOURCE','RETRY_OUTPUT'):
        return None
    if db.execute("""UPDATE run_slot SET generation=generation+1,authority=?,next_at=NULL
                     WHERE id=? AND generation=? AND state=? AND policy_version=?""",
                  (auth, run_id, gen, existing['state'], version)).rowcount != 1:
        return None
    owner = secrets.token_hex(16)
    db.execute('INSERT INTO run_attempt VALUES(?,?,?,?,?,NULL,NULL)',
               (run_id, gen+1, owner, iso(at+timedelta(seconds=LEASE)), iso(at)))
    slot = get(db, run_id)
    wait_ms = max(0, round((at-when).total_seconds()*1000, 4))
    transition(db, slot, 'RUNNING', 'CLAIMED', at, queue_ms=wait_ms)
    # Two independent local DBs may share the same default scope, timestamp
    # and sequence number. The trace is unique to the durable slot and is
    # preserved across lease renewal, worker death and reclamation.
    key = [slot[k] for k in ('workspace','space','delegation','business_day','due_utc',
                             'workflow','policy_version','input_revision','period','trace_id')]
    return Ticket(run_id, gen+1, owner, version, auth, kind, period, approval, due,
                  qid, sha(engine.moa.encode(key).encode()), text, subject)


def behind_checkpoint(db, at):
    """Never date new work before a confirmed review or internal decision."""
    floor = db.execute('SELECT high_water FROM run_clock WHERE singleton=1').fetchone()
    if floor is None:
        # Previously produced synthetic workspaces already store checked_at.
        floor = db.execute('SELECT max(checked_at) FROM run_output').fetchone()
    return floor[0] is not None and iso(at)<floor[0]


def remember_confirmation(db, at):
    # Called in the same guarded transaction as the change. Never advance on
    # a mere read, a machine-clock sample, or an unsuccessful attempt.
    db.execute('INSERT OR REPLACE INTO run_clock VALUES(1,?)', (iso(at),))


def verified_booking(db, engine, row, at):
    if db.execute('SELECT space FROM runtime_binding').fetchone()[0]=='local':
        return True
    if engine.policy.booking_valid(db,row,engine.VERSION):
        return True
    # Leave one incident. No retry or automatic amendment of the reservation.
    for slot in db.execute("""SELECT * FROM run_slot WHERE queue_id=?
            AND state IN ('READY','RETRY_OUTPUT','PAUSED','RUNNING')""", (row['id'],)).fetchall():
        if slot['state']=='RUNNING':
            end_attempt(db,slot,at,'BOOKING_CHANGED')
        transition(db,slot,'CANCELLED','BOOKING_CHANGED',at)
    engine.night.issue(db,row,'원래 승인한 예약을 다시 확인하세요.',at.astimezone(engine.night.KST))
    engine.policy.incident(db,'booking-'+str(row['id']),'BOOKING_CHANGED',at)
    return False


def claim_due(db, engine, at):
    """First eligible scheduled slot. Never let a later worker steal a live lease."""
    auth = authority(db, engine, at)
    if not auth:
        return None, False
    if behind_checkpoint(db, at):
        # Still allow cancellation, suspension, and reads while time is suspect.
        pending = db.execute("""SELECT 1 WHERE EXISTS(SELECT 1 FROM recurrence)
                     OR EXISTS(SELECT 1 FROM queue WHERE status='pending')""").fetchone()
        return None,bool(pending)
    ts = engine.night.stamp(at.astimezone(engine.night.KST))
    db.execute('INSERT OR REPLACE INTO clock VALUES(1,?)', (ts,))
    daily = db.execute('SELECT * FROM recurrence WHERE version=?', (engine.VERSION,)).fetchone()
    if daily and daily['due'] <= ts:
        due = daily['due']
        engine.night.enqueue(db, due, 'daily', due[:7], None, daily['approval'], engine.VERSION)
        following = datetime.fromisoformat(due) + timedelta(days=1)
        db.execute('UPDATE recurrence SET due=?', (engine.night.stamp(following),))
    row = db.execute("""SELECT * FROM queue WHERE status='pending' AND version=? AND next_at<=?
                        ORDER BY due,id LIMIT 1""", (engine.VERSION, ts)).fetchone()
    if not row:
        pending = db.execute("SELECT 1 FROM queue WHERE status='pending' AND version=?",
                             (engine.VERSION,)).fetchone()
        return None, bool(daily or pending)
    if not verified_booking(db,engine,row,at):
        return None, True
    return _claim(db, engine, at, auth, row=row), True


def current(db, engine, ticket, at):
    row = db.execute("""SELECT s.*,a.lease_until,a.started_at FROM run_slot s JOIN run_attempt a
                        ON a.run_id=s.id AND a.generation=s.generation
                        WHERE s.id=? AND a.generation=? AND a.owner=? AND a.ended_at IS NULL
                        AND s.state='RUNNING'""",
                     (ticket.run_id, ticket.generation, ticket.owner)).fetchone()
    if not row:
        return None, 'LOST_LEASE'
    if row['lease_until'] <= iso(at):
        return row, 'EXPIRED'
    # Every successful renewal sets the deadline to its UTC instant + LEASE.
    # Never shorten that interval or publish before an observed renewal.
    confirmed = datetime.fromisoformat(row['lease_until'])-timedelta(seconds=LEASE)
    if iso(at)<row['started_at'] or at<confirmed or behind_checkpoint(db,at):
        return row, 'CLOCK_REVERSED'
    if (row['policy_version'] != engine.VERSION or row['authority'] != ticket.authority
            or authority(db, engine, at) != ticket.authority):
        return row, 'NOT_AUTHORIZED'
    if ticket.queue_id:
        q = db.execute('SELECT * FROM queue WHERE id=?', (ticket.queue_id,)).fetchone()
        if q and q['status']=='pending' and not verified_booking(db,engine,q,at):
            return None,'BOOKING_CHANGED'
        if (not q or q['status'] != 'pending' or q['version'] != ticket.version
                or q['approval'] != ticket.approval or q['due'] != ticket.due
                or q['kind'] != ticket.kind or q['period'] != ticket.period
                or (q['kind'] == 'once' and q['source'] != ticket.text)):
            return row, 'BOOKING_CHANGED'
    return row, None


def reject(db, slot, code, at):
    if slot is not None and end_attempt(db, slot, at, code):
        transition(db, slot, 'READY' if slot['queue_id'] else 'CANCELLED', code, at)


def renew(engine, folder, ticket, clock=utc):
    with closing(engine.connect(folder)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        at = clock()
        slot, code = current(db, engine, ticket, at)
        if code:
            if code in ('CLOCK_REVERSED','EXPIRED'):
                # An owner observed without a lease cannot revive on clock rollback.
                reject(db,slot,code,at)
            return False
        return db.execute("""UPDATE run_attempt SET lease_until=? WHERE run_id=? AND
                   generation=? AND owner=? AND ended_at IS NULL AND lease_until>?""",
                   (iso(at+timedelta(seconds=LEASE)), ticket.run_id, ticket.generation,
                    ticket.owner, iso(at))).rowcount == 1


@contextmanager
def renewing(engine, folder, ticket, clock, enabled):
    """Only while executing this call. No daemon or scheduled task survives it."""
    stop = Event()

    def beat():
        while not stop.wait(RENEW):
            try:
                if not renew(engine, folder, ticket, clock):
                    break
            except (OSError, sqlite3.Error):
                break  # a missed renewal confers no rights

    if enabled:
        t = Thread(target=beat, daemon=True)
        t.start()
    try:
        yield
    finally:
        stop.set()
        if enabled:
            t.join()


def pin(engine, folder, ticket, digest, clock):
    with closing(engine.connect(folder)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        at = clock()
        slot, reason = current(db, engine, ticket, at)
        if reason:
            reject(db, slot, reason, at)
            return False
        if slot['input_digest'] and slot['input_digest'] != digest:
            _failure(db, engine, ticket, slot, 'CHANGED', 'INPUT_CHANGED', at)
            return False
        if not slot['input_digest']:
            db.execute('UPDATE run_slot SET input_digest=? WHERE id=?', (digest, ticket.run_id))
            transition(db, get(db, ticket.run_id), 'RUNNING', 'INPUT_PINNED', at)
        return True


def _failure(db, engine, ticket, slot, status, reason, at):
    end_attempt(db, slot, at, reason)
    if ticket.queue_id:
        kst = at.astimezone(engine.night.KST)
        row = db.execute('SELECT * FROM queue WHERE id=?', (ticket.queue_id,)).fetchone()
        db.execute('UPDATE queue SET attempts=attempts+1 WHERE id=?', (row['id'],))
        if status == 'WAITING_SOURCE':
            deadline = datetime.fromisoformat(row['due']).replace(hour=11, minute=0, second=0)
            if deadline <= datetime.fromisoformat(row['due']):
                deadline += timedelta(days=1)
            if row['attempts'] < 3 and kst < deadline:
                next_at = min(deadline, kst+timedelta(minutes=30))
                db.execute('UPDATE run_slot SET next_at=? WHERE id=?', (iso(next_at), slot['id']))
                db.execute('UPDATE queue SET next_at=? WHERE id=?',
                           (engine.night.stamp(next_at), row['id']))
                transition(db, slot, status, reason, at)
                return
            status = 'MISSING'
            reason = 'DEADLINE' if kst >= deadline else 'RETRY_LIMIT'
        # One bounded retry for a failed atomic storage verification only.
        if reason == 'OUTPUT_VERIFY' and not db.execute("""SELECT 1 FROM run_event
            WHERE run_id=? AND result='RETRY_OUTPUT'""", (slot['id'],)).fetchone():
            again = kst + timedelta(seconds=10)
            db.execute('UPDATE queue SET next_at=? WHERE id=?',
                       (engine.night.stamp(again), row['id']))
            db.execute('UPDATE run_slot SET next_at=? WHERE id=?', (iso(again), slot['id']))
            transition(db, slot, 'RETRY_OUTPUT', reason, at)
            return
        messages = {
            'MISSING': '자료 미수신 · ' + engine.night.dayfile(row['due']),
            'INVALID': '입력 오류 · CSV 형식, 전표 연결과 단위를 확인하세요.',
            'CHANGED': '계산 중 자료 변경 · 새 판본으로 다시 확인하세요.',
            'FAILED': '실행 실패 · 저장 상태와 실행 기록을 확인하세요.',
        }
        engine.night.issue(db, row, messages[status], kst)
    transition(db, slot, status, reason, at)


def fail(engine, folder, ticket, status, reason, clock):
    with closing(engine.connect(folder)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        at = clock()
        slot, fence = current(db, engine, ticket, at)
        if fence:
            reject(db, slot, fence, at)
        else:
            _failure(db, engine, ticket, slot, status, reason, at)


def prepare(engine, ticket, lines, at):
    fields = dict(id=ticket.job_id, mode=ticket.kind, period=ticket.period, created=iso(at),
                  lines=lines, employee=ticket.employee_id, version=ticket.version, approval=ticket.approval,
                  payments=0, policy=engine.POLICY)
    if ticket.due:
        fields.update(policy='local.scheduled.v2', due=ticket.due)
    raw = engine.moa.encode(fields)
    checksum = sha(raw.encode())
    reopened = engine.report(dict(id=ticket.job_id, result=raw, checksum=checksum))
    if reopened != fields:
        raise ValueError('저장 전 재검산에 실패했습니다.')
    return fields, raw, checksum


def obsolete_manual(db, slot):
    """Compare a manual submission with later accepted revisions of that snapshot.

    A fresh manual command is ordered by slot id. A booking has a business time
    even if a stopped laptop processes it much later. Never let its completion
    order stand in for the time of that snapshot.
    """
    if slot is None or slot['queue_id'] is not None or slot['reason_code']=='SUPERSEDED':
        return True
    newer = db.execute("""SELECT 1 FROM run_slot WHERE kind=? AND period=? AND id>?
            AND input_digest<>? AND state IN ('RUNNING','PUBLISHED','EMPTY','REUSED')
            LIMIT 1""",(slot['kind'],slot['period'],slot['id'],slot['input_digest'])).fetchone()
    if newer:
        return True
    scheduled = ('demo','demo') if slot['kind']=='sample' else ('once','daily')
    return db.execute("""SELECT 1 FROM run_slot WHERE period=? AND kind IN (?,?)
            AND state IN ('PUBLISHED','EMPTY') AND queue_id IS NOT NULL
            AND (due_utc,id)>(?,?) LIMIT 1""",
            (slot['period'],*scheduled,slot['due_utc'],slot['id'])).fetchone() is not None


def reconfirm(db, mode, period, digest, at):
    """A fresh choice of the existing head can supersede work without a new output.

    This runs under the command's own BEGIN IMMEDIATE *after* verifying the
    saved review. Replaying an already acknowledged request never reaches it.
    """
    prior = db.execute("""SELECT * FROM run_slot WHERE state='RUNNING'
           AND queue_id IS NULL AND kind=? AND period=? AND input_digest<>?""",
           (mode,period,digest)).fetchall()
    for slot in prior:
        reject(db, slot, 'SUPERSEDED', at)


def _commit(db, engine, folder, t, at, digest, signature, source_id, product, compute_ms):
    start = perf_counter()
    slot, code = current(db, engine, t, at)
    if code:
        reject(db, slot, code, at)
        return None
    if not slot['started_at']<=product[0]['created']<=iso(at):
        reject(db,slot,'CLOCK_REVERSED',at)
        return None
    if slot['input_digest'] != digest:
        _failure(db, engine, t, slot, 'CHANGED', 'INPUT_CHANGED', at)
        return None
    if t.kind == 'daily' and not engine.night.same_source(folder, t.due, source_id):
        _failure(db, engine, t, slot, 'CHANGED', 'INPUT_CHANGED', at)
        return None
    if not t.queue_id:
        if obsolete_manual(db, slot):
            reject(db, slot, 'SUPERSEDED', at)
            return None
        head = db.execute('SELECT * FROM manual_head WHERE scope=? AND period=?',
                          (t.kind, t.period)).fetchone()
        if head and head['fingerprint'] == signature:
            checked = engine.read_job(db, head['job'])
            end_attempt(db, slot, at)
            transition(db, slot, 'REUSED', 'SAME_LEDGER', at, compute_ms=compute_ms,
                       commit_ms=elapsed(start))
            return checked['id']
    fields, raw, checksum = product
    db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?)',
               (t.job_id, fields['created'], t.period, t.kind, t.version, t.approval, raw, checksum))
    # Compare the bytes SQLite stored. The expensive decode and verify ran before BEGIN.
    if tuple(db.execute('SELECT result,checksum FROM jobs WHERE id=?', (t.job_id,)).fetchone()) != (
            raw, checksum):
        raise ValueError('저장 검산 실패')
    follow.observe(db, engine, fields)
    db.execute('INSERT INTO run_output VALUES(?,?,?,?)', (t.run_id, t.job_id, checksum, iso(at)))
    remember_confirmation(db, at)
    if t.queue_id:
        if db.execute("""UPDATE queue SET status='done',finished=?,job=?,source=NULL,
                 attempts=attempts+1 WHERE id=? AND status='pending'""",
                 (engine.night.stamp(at.astimezone(engine.night.KST)), t.job_id, t.queue_id)).rowcount != 1:
            raise ValueError('예약 변경')
    else:
        db.execute('INSERT OR REPLACE INTO manual_head VALUES(?,?,?,?)',
                   (t.kind, t.period, signature, t.job_id))
    if end_attempt(db, slot, at) != 1:
        raise ValueError('점유 변경')
    transition(db, slot, 'PUBLISHED' if fields['lines'] else 'EMPTY', 'VERIFIED', at,
               compute_ms=compute_ms, commit_ms=elapsed(start))
    return t.job_id


@contextmanager
def local_connection(engine,folder,existing):
    """Borrow the current request's idle handle. Never reuse an open transaction."""
    if existing is None:
        with closing(engine.connect(folder)) as db:
            yield db
        return
    if existing.in_transaction:
        raise ValueError('Existing transaction not allowed')
    # Folder validity was checked when the request opened this connection.
    # Do not bind a caller-supplied handle from a different physical scope.
    from pathlib import Path
    main=next(x[2] for x in existing.execute('PRAGMA database_list') if x[1]=='main')
    if not main or Path(main)!=(Path(folder)/'company.sqlite3').absolute():
        raise ValueError('Connection scope mismatch')
    yield existing


def execute(engine, folder, ticket, clock=utc, heartbeat=True, command=None, *, connection=None):
    """Inputs and calculations deliberately live outside every write transaction."""
    t = ticket
    with renewing(engine, folder, t, clock, heartbeat):
        source_id = None
        try:
            if t.kind == 'daily':
                source = engine.night.load_source(folder, t.due)
                if source is None:
                    fail(engine, folder, t, 'WAITING_SOURCE', 'NOT_RECEIVED', clock)
                    return None
                raw, source_id = source
                text = raw.decode('utf-8-sig')
            else:
                text = t.text
                raw = text.encode('utf8')
            digest = sha(raw)
            if t.kind == 'daily' and not pin(engine, folder, ticket, digest, clock):
                return None
            start = perf_counter()
            batch, lines = engine.compute(text)
            signature = engine.fingerprint(t.kind, t.period, batch)
            compute_ms = elapsed(start)
        except (ValueError, csv.Error, UnicodeError):
            fail(engine, folder, t, 'INVALID', 'INVALID_LEDGER', clock)
            if t.queue_id:
                return None
            raise ValueError('입력 오류 · 양식, 전표 번호와 연결을 확인하세요.') from None
        except Exception:
            fail(engine, folder, t, 'FAILED', 'WORKER_ERROR', clock)
            if t.queue_id:
                return None
            raise
        try:
            product = prepare(engine, t, lines, clock())
            if t.kind == 'daily':
                try:
                    reread = engine.night.load_source(folder, t.due)
                except (ValueError, OSError):
                    reread = None
                if not reread or reread[1] != source_id or sha(reread[0]) != digest:
                    fail(engine, folder, t, 'CHANGED', 'INPUT_CHANGED', clock)
                    return None
            with local_connection(engine,folder,connection) as db, db:
                db.execute('BEGIN IMMEDIATE')
                at = clock()
                if command:
                    command.check(db,at)
                result = _commit(db, engine, folder, t, at, digest, signature, source_id,
                                 product, compute_ms)
                if command and result:
                    return command.complete(db,at,dict(job=result),t.run_id)
                return result
        except Exception:
            # A real disk outage may also prevent this entry. The lease is still recoverable.
            fail(engine, folder, t, 'FAILED', 'OUTPUT_VERIFY', clock)
            raise


def tick(engine, folder, at=None, *, clock=None):
    real = at is None and clock is None
    if clock is None:
        clock = utc if real else lambda: at
    # Keep a connection (not a transaction) open to avoid a WAL checkpoint
    # between claim and publish. The second writer probe guards this property.
    with closing(engine.connect(folder)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            ticket, pending = claim_due(db, engine, clock())
        if not ticket:
            return pending
        execute(engine, folder, ticket, clock, real, connection=db)
        return bool(db.execute("""SELECT 1 WHERE EXISTS(SELECT 1 FROM recurrence)
                          OR EXISTS(SELECT 1 FROM queue WHERE status='pending')""").fetchone())


def expire_manual(db, at):
    """Mark only expired, incomplete manual work. Caller owns BEGIN IMMEDIATE."""
    rows=db.execute("""SELECT s.* FROM run_slot s JOIN run_attempt a ON s.id=a.run_id
          AND s.generation=a.generation WHERE s.queue_id IS NULL AND s.state='RUNNING'
          AND a.ended_at IS NULL AND a.lease_until<=?""", (iso(at),)).fetchall()
    for old in rows:
        reject(db, old, 'EXPIRED', at)
    return len(rows)


def manual(engine, folder, req, *, command=None, clock=utc, connection=None):
    mode, period = req.get('mode'), req.get('period')
    text = engine.selection(req)
    digest = sha(text.encode('utf8'))
    with local_connection(engine,folder,connection) as db, db:
        db.execute('BEGIN IMMEDIATE')
        at = clock()
        grant = authority(db, engine, at)
        rev = db.execute('SELECT rev FROM employee').fetchone()[0]
        if command:
            if not grant:
                raise Fenced('위임 확인이 필요합니다.')
            previous = command.replay(db,at)
            if previous:
                return previous
            command.check_employee(rev)
        if not grant or req.get('version') != engine.VERSION or req.get('rev') != rev:
            raise Fenced('권한 또는 버전이 바뀌었어요. 새로고침하세요.')
        if behind_checkpoint(db,at):
            if command:
                raise engine.policy.Problem(409,'CLOCK_CHANGED')
            raise Fenced('PC 시각이 최근 검산보다 이릅니다. 시간을 확인하고 다시 시도하세요.')
        existing = db.execute("""SELECT h.job FROM manual_head h JOIN run_output o ON o.job_id=h.job
                    JOIN run_slot s ON s.id=o.run_id WHERE h.scope=? AND h.period=?
                    AND s.policy_version=? AND s.input_digest=?""",
                    (mode, period, engine.VERSION, digest)).fetchone()
        if existing:
            saved = engine.read_job(db, existing[0])['id']
            reconfirm(db, mode, period, digest, at)
            return command.complete(db,at,dict(job=saved)) if command else saved
        expire_manual(db, at)
        ticket = _claim(db, engine, at, grant, kind=mode, period=period,
                        text=text, approval=rev, raw_digest=digest)
        if command:
            command.reserve(db,ticket.run_id)
    if ticket is None:
        raise Fenced('승인 범위를 확인하세요.')
    selected = execute(engine, folder, ticket, clock, True, command, connection=connection)
    if not selected:
        raise Fenced('작업 권한 또는 자료가 바뀌어 새 결과를 저장하지 않았어요.')
    return selected
