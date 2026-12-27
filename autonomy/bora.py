"""Bora's synthetic observation → holdout → approval → monitoring lifecycle."""
from pathlib import Path
import json

import bora_fixtures
import inquiry
import inquiry_evaluation as scoring
import moa
import policy
import runtime


SCHEMA="""
CREATE TABLE IF NOT EXISTS inquiry_original(
 record_id TEXT NOT NULL, cohort TEXT NOT NULL, anchor_id TEXT NOT NULL,
 digest TEXT NOT NULL, body TEXT NOT NULL,PRIMARY KEY(cohort,record_id));
CREATE TRIGGER IF NOT EXISTS inquiry_no_edit BEFORE UPDATE ON inquiry_original
 BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS inquiry_no_drop BEFORE DELETE ON inquiry_original
 BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TABLE IF NOT EXISTS bora_version(
 version INTEGER PRIMARY KEY, seconds INTEGER NOT NULL, prior_version INTEGER,
 proposal INTEGER UNIQUE, valid INTEGER NOT NULL, installed_at TEXT, reviewer TEXT);
CREATE TABLE IF NOT EXISTS bora_head(
 singleton INTEGER PRIMARY KEY CHECK(singleton=1),version INTEGER,revision INTEGER);
CREATE TABLE IF NOT EXISTS proposal(
 id INTEGER PRIMARY KEY,state TEXT NOT NULL,revision INTEGER NOT NULL,created TEXT NOT NULL,
 base_version INTEGER NOT NULL,base_revision INTEGER NOT NULL,window INTEGER NOT NULL,
 source_digest TEXT NOT NULL,feature_digest TEXT NOT NULL,proposal_json TEXT NOT NULL,
 evaluation_json TEXT,evaluation_digest TEXT,reason TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bora_log(
 seq INTEGER PRIMARY KEY,proposal_id INTEGER NOT NULL,revision INTEGER NOT NULL,
 prior_state TEXT, resulting_state TEXT NOT NULL, reason TEXT NOT NULL,
 actor TEXT NOT NULL,at_utc TEXT NOT NULL, UNIQUE(proposal_id,revision));
CREATE TABLE IF NOT EXISTS bora_check(
 id INTEGER PRIMARY KEY,proposal_id INTEGER NOT NULL,cohort TEXT NOT NULL UNIQUE,
 version INTEGER NOT NULL,observed_utc TEXT NOT NULL,metrics TEXT NOT NULL,drill INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS bora_result(
 check_id INTEGER NOT NULL REFERENCES bora_check(id),record_id TEXT NOT NULL,
 decision TEXT NOT NULL,PRIMARY KEY(check_id,record_id));
CREATE TABLE IF NOT EXISTS bora_reopen(
 check_id INTEGER NOT NULL,record_id TEXT NOT NULL,reason TEXT NOT NULL,
 PRIMARY KEY(check_id,record_id),
 FOREIGN KEY(check_id,record_id) REFERENCES bora_result(check_id,record_id));
INSERT OR IGNORE INTO bora_version VALUES(1,0,NULL,NULL,1,NULL,'fixture');
INSERT OR IGNORE INTO bora_head VALUES(1,1,1);
"""
ACTIONS={
    'proposal.list':set(),'proposal.detail':{'id'},'inquiry.summary':set(),
    'proposal.create':set(),'proposal.evaluate':{'id','scenario'},
    'proposal.approve':{'id','evaluation_digest'},'proposal.reject':{'id'},
    'proposal.rollback':{'id'},'proposal.monitor':{'id','scenario'},
}
FEATURE_DIGEST=policy.digest([moa.digest(Path(m.__file__).read_bytes())
                   for m in (inquiry,scoring,bora_fixtures)]+[moa.digest(Path(__file__).read_bytes())])


def preserve(db,name,group):
    anchor=group['anchor']['id']
    for row in [group['anchor'],*group['followups']]:
        prior=db.execute('SELECT digest FROM inquiry_original WHERE cohort=? AND record_id=?',
                         (name,row['id'])).fetchone()
        checksum=policy.digest(row)
        if prior and prior[0]!=checksum:
            raise policy.Problem(409,'ORIGINAL_CHANGED')
        if not prior:
            db.execute('INSERT INTO inquiry_original VALUES(?,?,?,?,?)',
                       (row['id'],name,anchor,checksum,moa.encode(row)))


def install(db,workspace):
    db.executescript('BEGIN IMMEDIATE;'+SCHEMA+'COMMIT;')
    with db:
        if db.execute('SELECT 1 FROM inquiry_original LIMIT 1').fetchone():
            return
        for group in bora_fixtures.observation(workspace):
            preserve(db,'observed',group)
        preserve(db,'Q00',bora_fixtures.regression(workspace))


def originals(db,cohort):
    groups={}
    for row in db.execute("""SELECT * FROM inquiry_original WHERE cohort=?
                              ORDER BY rowid""",(cohort,)):
        item=json.loads(row['body'])
        if item.get('id')!=row['record_id'] or policy.digest(item)!=row['digest']:
            raise policy.Problem(409,'ORIGINAL_CHANGED')
        group=groups.setdefault(row['anchor_id'],dict(followups=[]))
        if row['record_id']==row['anchor_id']:
            group['anchor']=item
        else:
            group['followups'].append(item)
    if not groups or any('anchor' not in g for g in groups.values()):
        raise policy.Problem(409,'ORIGINAL_UNAVAILABLE')
    return list(groups.values())


def head(db):
    row=db.execute("""SELECT h.version,h.revision,v.seconds,v.valid FROM bora_head h
                   LEFT JOIN bora_version v ON v.version=h.version""").fetchone()
    return dict(row)


def item(db,key):
    row=db.execute('SELECT * FROM proposal WHERE id=?',(policy.strict_int(key,1),)).fetchone()
    if not row:
        raise policy.Problem(403,'SCOPE_DENIED')
    return row


def summary(row):
    return {k:row[k] for k in ('id','state','revision','created','base_version','window',
                                'evaluation_digest','reason')}


def query(db,cmd):
    if cmd.action=='inquiry.summary':
        fixture=originals(db,'Q00')
        decisions,_=scoring.replay(fixture,600)
        manual=[k for k,v in decisions.items() if v=='MANUAL']
        return dict(preserved=sum(1+len(g['followups']) for g in fixture),added=len(decisions),
                    manual=manual,linked=len(decisions)-len(manual),sent=0,window=600,
                    source='PUBLIC_REGRESSION')
    if cmd.action=='proposal.list':
        return dict(policy=head(db),items=[summary(r) for r in
                    db.execute('SELECT * FROM proposal ORDER BY id DESC LIMIT 40')],
                    reopened=db.execute('SELECT count(*) FROM bora_reopen').fetchone()[0])
    row=item(db,cmd.req.get('id'))
    return dict(summary(row),proposal=json.loads(row['proposal_json']),
                evaluation=json.loads(row['evaluation_json']) if row['evaluation_json'] else None,
                checks=[dict(id=r['id'],metrics=json.loads(r['metrics']),drill=bool(r['drill']))
                        for r in db.execute('SELECT * FROM bora_check WHERE proposal_id=? ORDER BY id DESC LIMIT 20',
                                            (row['id'],))],
                events=[dict(r) for r in db.execute('SELECT * FROM bora_log WHERE proposal_id=? ORDER BY seq',
                                                     (row['id'],))])


def require_current(row,current):
    if (row['base_version']!=current['version'] or row['base_revision']!=current['revision']
            or not current['valid'] or row['feature_digest']!=FEATURE_DIGEST):
        raise policy.Problem(409,'BASE_POLICY_CHANGED',current['revision'])


def prepare(db,cmd):
    """Pure comparisons outside the write transaction. Commit rechecks both revisions."""
    req=cmd.req
    if cmd.action not in ('proposal.create','proposal.evaluate','proposal.monitor'):
        return None
    current=head(db)
    if cmd.action=='proposal.create':
        policy.match(cmd.expected,current['revision'])
        if not current['valid']:
            raise policy.Problem(409,'NO_VALID_POLICY')
        train=originals(db,'observed')
        candidate=inquiry.propose(train,current['seconds'])
        if not candidate:
            raise policy.Problem(409,'INSUFFICIENT_GAIN')
        return dict(candidate=candidate,digest=policy.digest(train))
    row=item(db,req.get('id'))
    policy.match(cmd.expected,row['revision'])
    if cmd.action=='proposal.evaluate':
        require_current(row,current)
        if row['state']!='PROPOSED':
            raise policy.Problem(409,'INVALID_TRANSITION')
        train=originals(db,'observed')
        fixture,oracle=scoring.cohort(cmd.session.workspace)
        if req.get('scenario','normal') not in ('normal','risk_drill'):
            raise policy.Problem(422,'INVALID_SCENARIO')
        drill=req.get('scenario')=='risk_drill'
        result=scoring.evaluate(train,fixture,oracle,current['seconds'],row['window'],drill=drill)
        result.update(train_digest=policy.digest(train),holdout_digest=policy.digest(fixture),
                      answer_digest=policy.digest(oracle),drill=drill,window=row['window'],
                      base_version=row['base_version'],feature_digest=FEATURE_DIGEST)
        return result
    if row['state']!='ACTIVE' or not current['valid']:
        raise policy.Problem(409,'NO_VALID_POLICY')
    scenario=req.get('scenario','healthy')
    if scenario not in ('risk_drill','healthy'):
        raise policy.Problem(422,'INVALID_SCENARIO')
    name=f"POST{row['id']}R{row['revision']}-"
    data,oracle=scoring.cohort(cmd.session.workspace,name,3)
    decisions,ms=scoring.replay(data,current['seconds'])
    if scenario=='risk_drill':
        decisions[next(k for k,v in oracle.items() if v[1])]='LINK'
    return dict(decisions=decisions,stats=scoring.score(decisions,oracle,ms),data=data,
                cohort=name,drill=scenario=='risk_drill',head=current)


def rollback(db,row,at):
    current=head(db)
    active=db.execute('SELECT * FROM bora_version WHERE version=?',(current['version'],)).fetchone()
    if not active or active['proposal']!=row['id']:
        raise policy.Problem(409,'ROLLBACK_CONFLICT')
    prior=db.execute('SELECT * FROM bora_version WHERE version=? AND valid=1',
                     (active['prior_version'],)).fetchone()
    db.execute('UPDATE bora_version SET valid=0 WHERE version=?',(active['version'],))
    db.execute('UPDATE bora_head SET version=?,revision=revision+1',
               (prior['version'] if prior else None,))
    db.execute("""INSERT OR IGNORE INTO bora_reopen
                SELECT b.check_id,b.record_id,'POLICY_REMOVED' FROM bora_result b
                JOIN bora_check c ON c.id=b.check_id
                WHERE c.version=? AND b.decision='LINK'""",(active['version'],))
    if not prior:
        policy.incident(db,'bora','NO_FALLBACK',at)
        return 'HOLD','NO_FALLBACK'
    return 'ROLLED_BACK','RESTORED'


def action(db,cmd,at,prepared):
    request,verb=cmd.req,cmd.action
    current=head(db)
    if verb=='proposal.create':
        policy.match(cmd.expected,current['revision'])
        if not current['valid']:
            raise policy.Problem(409,'NO_VALID_POLICY')
        if db.execute("""SELECT 1 FROM proposal WHERE base_revision=?
               AND state IN ('PROPOSED','EVALUATED')""",(current['revision'],)).fetchone():
            raise policy.Problem(409,'CANDIDATE_EXISTS')
        candidate=prepared['candidate']
        if prepared['digest']!=policy.digest(originals(db,'observed')):
            raise policy.Problem(409,'OBSERVATIONS_CHANGED')
        key=db.execute("""INSERT INTO proposal(state,revision,created,base_version,base_revision,
             window,source_digest,feature_digest,proposal_json,reason)
             VALUES('PROPOSED',1,?,?,?,?,?,?,?,'OBSERVED_REPETITIONS')""",
             (runtime.iso(at),current['version'],current['revision'],candidate['window'],
              prepared['digest'],FEATURE_DIGEST,moa.encode(candidate))).lastrowid
        old=None
    else:
        row=item(db,request.get('id'))
        policy.match(cmd.expected,row['revision'])
        old,key=row['state'],row['id']
        if verb in ('proposal.approve','proposal.evaluate'):
            require_current(row,current)
        if verb=='proposal.evaluate' and old=='PROPOSED':
            if row['source_digest']!=prepared['train_digest']:
                raise policy.Problem(409,'OBSERVATIONS_CHANGED')
            state,reason=prepared['state'],prepared['reason']
            db.execute('UPDATE proposal SET evaluation_json=?,evaluation_digest=? WHERE id=?',
                       (moa.encode(prepared),policy.digest(prepared),key))
        elif verb=='proposal.approve' and old=='EVALUATED':
            evaluation=json.loads(row['evaluation_json'])
            if (request.get('evaluation_digest')!=row['evaluation_digest'] or
                    policy.digest(evaluation)!=row['evaluation_digest'] or
                    scoring.gate(evaluation['metrics'],evaluation['groups'])[0]!='EVALUATED'
                    or evaluation['drill'] or not evaluation['sources_unchanged']
                    or row['window']!=evaluation['window'] or evaluation['feature_digest']!=FEATURE_DIGEST
                    or evaluation['base_version']!=current['version'] or row['window'] not in inquiry.WINDOWS
                    or row['window']!=json.loads(row['proposal_json'])['window']):
                raise policy.Problem(409,'EVALUATION_MISMATCH')
            version=db.execute("""INSERT INTO bora_version(seconds,prior_version,proposal,valid,
                  installed_at,reviewer) VALUES(?,?,?,1,?,?)""",
                  (row['window'],current['version'],key,runtime.iso(at),cmd.session.actor)).lastrowid
            db.execute('UPDATE bora_head SET version=?,revision=revision+1',(version,))
            state,reason='ACTIVE','APPROVED'
        elif verb=='proposal.reject' and old in ('PROPOSED','EVALUATED'):
            state,reason='REJECTED','OWNER_REJECTED'
        elif verb=='proposal.monitor' and old=='ACTIVE':
            if prepared['head']!=current or row['feature_digest']!=FEATURE_DIGEST:
                raise policy.Problem(409,'BASE_POLICY_CHANGED')
            stats=prepared['stats']
            for group in prepared['data']:
                preserve(db,prepared['cohort'],group)
            check=db.execute("""INSERT INTO bora_check(proposal_id,cohort,version,observed_utc,metrics,drill)
                        VALUES(?,?,?,?,?,?)""",(key,prepared['cohort'],current['version'],runtime.iso(at),
                                              moa.encode(stats),int(prepared['drill']))).lastrowid
            db.executemany('INSERT INTO bora_result VALUES(?,?,?)',[
                (check,identity,result) for identity,result in prepared['decisions'].items()])
            if stats['risk_misses'] or stats['false_links']:
                state,reason=rollback(db,row,at)
                if state=='ROLLED_BACK':
                    reason='RISK_TRIGGERED_RESTORE'
            else:
                state,reason='ACTIVE','HEALTHY_CHECK'
        elif verb=='proposal.rollback' and old=='ACTIVE':
            state,reason=rollback(db,row,at)
        else:
            raise policy.Problem(409,'INVALID_TRANSITION')
        db.execute('UPDATE proposal SET state=?,reason=?,revision=revision+1 WHERE id=?',(state,reason,key))
    final=item(db,key)
    db.execute("""INSERT INTO bora_log(proposal_id,revision,prior_state,resulting_state,reason,actor,at_utc)
        VALUES(?,?,?,?,?,?,?)""",(key,final['revision'],old,final['state'],final['reason'],
                                cmd.session.actor,runtime.iso(at)))
    policy.log(db,cmd.session,verb,key,final['revision'],'OWNER_CONTROL',at)
    return summary(final)
