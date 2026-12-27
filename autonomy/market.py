"""Versioned, offline AXMART³ fixture exchange. No downloads, scripts or paid items."""
from copy import deepcopy
from datetime import datetime, timedelta
import json

import moa
import policy
import runtime

ACTIONS={
    'market.list': set(), 'market.evidence':{'ref'},'market.adopt':{'ref'},
    'market.refresh':{'scenario'},'market.withdraw':{'ref'},
}
SCHEMA="""
CREATE TABLE IF NOT EXISTS market_state(
 singleton INTEGER PRIMARY KEY CHECK(singleton=1),revision INTEGER NOT NULL,
 snapshot_id TEXT,health TEXT NOT NULL,checked_at TEXT,reason TEXT);
CREATE TABLE IF NOT EXISTS market_release(
 ref TEXT PRIMARY KEY,digest TEXT NOT NULL,body TEXT NOT NULL,withdrawn_at TEXT);
CREATE TABLE IF NOT EXISTS market_snapshot(
 snapshot_id TEXT PRIMARY KEY,source_revision TEXT NOT NULL,received_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS market_entry(
 snapshot_id TEXT NOT NULL REFERENCES market_snapshot(snapshot_id),
 ref TEXT NOT NULL REFERENCES market_release(ref),PRIMARY KEY(snapshot_id,ref));
CREATE TABLE IF NOT EXISTS market_rejected(
 id INTEGER PRIMARY KEY,at_utc TEXT NOT NULL,reason TEXT NOT NULL,digest TEXT);
INSERT OR IGNORE INTO market_state VALUES(1,1,NULL,'BUILT_IN',NULL,NULL);
"""
CANDIDATE='il.matchdesk.reconcile'
WORKER='lab.settlement'
PART='lab.normalize'
BANNED=['payment','source_edit','external_send']
KEYS={'item_id','version','kind','artifact_digest','policy_version','release','environment',
      'channels','allow','deny','limits','dependencies','valid_until','revocation_due',
      'evidence_refs','price_krw','usage_right','engine'}


def install(db):
    db.executescript('BEGIN IMMEDIATE;'+SCHEMA+'COMMIT;')


def preview():
    item=json.loads(moa.INPUT.with_name('catalog.json').read_text(encoding='utf-8'))['items'][0]
    if (item['item_id']!=CANDIDATE or item['state']!='candidate' or item['release']!='hold'
            or item['version'] is not None or item['artifact_digest'] is not None or item['channels']
            or item['verified_level'] is not None or item['deny']!=BANNED):
        raise policy.Problem(409,'INVALID_PREVIEW')
    return item


def preview_run():
    preview()
    data=moa.load()
    return [dict(scenario=b['id'],net=b['lines'][0]['net'],difference=b['lines'][0]['difference'],
                 status=b['lines'][0]['status']) for b in moa.review(data)]


def state(db):
    return dict(db.execute('SELECT revision,snapshot_id,health,checked_at,reason FROM market_state').fetchone())


def fixture(at, rev=1):
    """A separate, non-installable issuer. The only executable is the built-in synthetic verifier."""
    def release(name,kind,permissions,deps):
        return dict(item_id=name,version=str(rev),kind=kind,artifact_digest=policy.digest([name,rev]),
            policy_version='fixture-1',release='synthetic',environment='synthetic',channels=['studio'],
            allow=permissions,deny=BANNED.copy(),limits=dict(cost_krw=0,retries=0,seconds=60),
            dependencies=deps,valid_until=runtime.iso(at+timedelta(days=14)),
            revocation_due=runtime.iso(at+timedelta(hours=48)),evidence_refs=['local-preflight-v1'],
            price_krw=0,usage_right='fixture_only',engine='builtin.reconcile')
    return dict(source_revision='fixture-'+str(rev),items=[
        release(PART,'part',['settlement.read'],[]),
        release(WORKER,'worker',list(policy.SCOPE),[PART+'@'+str(rev)])])


def reference(item):
    return item['item_id']+'@'+item['version']


def validate(data,at):
    if (not isinstance(data,dict) or set(data)!={'source_revision','items'} or
            not isinstance(data['items'],list) or not 1<=len(data['items'])<=16):
        raise ValueError('SCHEMA')
    if not isinstance(data['source_revision'],str) or data['source_revision'] not in ('fixture-1','fixture-2'):
        raise ValueError('SOURCE')
    index={}
    seen=set()
    for item in data['items']:
        if not isinstance(item,dict) or set(item)!=KEYS:
            raise ValueError('SCHEMA')
        name=item['item_id']
        if name not in (WORKER,PART) or item['version'] not in ('1','2'):
            raise ValueError('UNSUPPORTED_PRODUCT')
        if name in seen:
            raise ValueError('DUPLICATE')
        seen.add(name)
        ref=reference(item)
        expected_roles=list(policy.SCOPE) if name==WORKER else ['settlement.read']
        if item['allow']!=expected_roles or item['deny']!=BANNED:
            raise ValueError('PERMISSIONS')
        if (type(item['price_krw']) is not int or item['price_krw']!=0
                or item['usage_right']!='fixture_only'
                or moa.encode(item['limits'])!=moa.encode(dict(cost_krw=0,retries=0,seconds=60))):
            raise ValueError('COST_OR_LIMIT')
        if (item['kind']!=('part' if name==PART else 'worker')
                or item['release']!='synthetic' or item['environment']!='synthetic'
                or item['channels']!=['studio'] or item['policy_version']!='fixture-1'
                or item['engine']!='builtin.reconcile' or item['evidence_refs']!=['local-preflight-v1']
                or item['artifact_digest']!=policy.digest([name,int(item['version'])])):
            raise ValueError('EVIDENCE')
        for k in ('valid_until','revocation_due'):
            try:
                limit=datetime.fromisoformat(item[k])
                if runtime.iso(limit)!=item[k] or not at<limit<=at+timedelta(days=30):
                    raise ValueError()
            except (TypeError,ValueError,OverflowError):
                raise ValueError('EXPIRY') from None
        if not isinstance(item['dependencies'],list) or not all(isinstance(v,str) for v in item['dependencies']):
            raise ValueError('DEPENDENCY')
        index[ref]=item
    def visit(key,parents):
        if key in parents:
            raise ValueError('CYCLE')
        if key not in index:
            raise ValueError('DEPENDENCY')
        for child in index[key]['dependencies']:
            visit(child,parents|{key})
    for key in index:
        visit(key,set())
    if seen!={WORKER,PART}:
        raise ValueError('INCOMPLETE')
    for entry in index.values():
        expected=[PART+'@'+entry['version']] if entry['item_id']==WORKER else []
        if entry['dependencies']!=expected or data['source_revision']!='fixture-'+entry['version']:
            raise ValueError('DEPENDENCY')
    return index


def receive(db,data,at):
    """Call inside one transaction. Validate the entire graph before changing the pointer."""
    previous=state(db)
    failure=None
    if data is None:
        failure='OFFLINE'
    else:
        try:
            graph=validate(data,at)
            for ref,item in graph.items():
                stored=db.execute('SELECT digest,withdrawn_at FROM market_release WHERE ref=?',(ref,)).fetchone()
                if stored and (stored[0]!=policy.digest(item) or stored[1]):
                    raise ValueError('PIN_CONFLICT')
            latest=db.execute('SELECT source_revision FROM market_snapshot WHERE snapshot_id=?',
                              (previous['snapshot_id'],)).fetchone()
            if latest and data['source_revision']<latest[0]:
                raise ValueError('OLDER_SUPPLIER')
        except (TypeError,ValueError,KeyError) as exc:
            failure=str(exc) if str(exc) in {'SCHEMA','SOURCE','DUPLICATE','UNSUPPORTED_PRODUCT',
                'PERMISSIONS','COST_OR_LIMIT','EVIDENCE','EXPIRY','DEPENDENCY','CYCLE','INCOMPLETE',
                'PIN_CONFLICT','OLDER_SUPPLIER'} else 'SCHEMA'
    if failure:
        if failure!='OFFLINE':
            db.execute('INSERT INTO market_rejected(at_utc,reason,digest) VALUES(?,?,?)',
                       (runtime.iso(at),failure,policy.digest(data)))
        db.execute('UPDATE market_state SET revision=revision+1,health=?,reason=?',
                   ('OFFLINE' if failure=='OFFLINE' else 'QUARANTINED',failure))
        return state(db)
    key=policy.digest(data)
    db.execute('INSERT OR IGNORE INTO market_snapshot VALUES(?,?,?)',
               (key,data['source_revision'],runtime.iso(at)))
    for ref,item in graph.items():
        db.execute('INSERT OR IGNORE INTO market_release VALUES(?,?,?,NULL)',
                   (ref,policy.digest(item),moa.encode(item)))
        db.execute('INSERT OR IGNORE INTO market_entry VALUES(?,?)',(key,ref))
    db.execute("""UPDATE market_state SET revision=revision+1,snapshot_id=?,health='READY',
                  reason=NULL,checked_at=?""",(key,runtime.iso(at)))
    return state(db)


def pointer(db,ref):
    return moa.encode(dict(ref=ref,snapshot=state(db)['snapshot_id'],
            local_revision=db.execute('SELECT revision FROM bora_head').fetchone()[0]))


def valid(db,pin,at,*,adopting=False):
    try:
        data=json.loads(pin)
        ref=data['ref']
        if not ref.startswith(WORKER+'@'):
            return False
        if adopting and (state(db)['health']!='READY' or pointer(db,ref)!=pin):
            return False
        snap=db.execute('SELECT source_revision FROM market_snapshot WHERE snapshot_id=?',
                        (data['snapshot'],)).fetchone()
        if not snap:
            return False
        entries=db.execute("""SELECT r.* FROM market_entry e JOIN market_release r ON r.ref=e.ref
                           WHERE e.snapshot_id=? ORDER BY e.ref""",(data['snapshot'],)).fetchall()
        if any(r['withdrawn_at'] for r in entries):
            return False
        items=[json.loads(r['body']) for r in entries]
        if any(r['digest']!=policy.digest(obj) or r['ref']!=reference(obj)
               for r,obj in zip(entries,items)):
            return False
        # The fixture issuer always lists the part before the worker.
        material=dict(source_revision=snap[0],items=items)
        return policy.digest(material)==data['snapshot'] and ref in validate(material,at)
    except (KeyError,ValueError,TypeError,AttributeError):
        return False


def listing(db,at):
    current=state(db)
    ad=preview()
    cards=[dict(ref=CANDIDATE,kind='worker',candidate=True,version=None,level=None,
                measured=None,available=False,release=ad['release'],forbidden=ad['deny'],
                limits=ad['limits'],expires_at=None,price_krw=None)]
    for row in db.execute("""SELECT r.* FROM market_entry e JOIN market_release r ON e.ref=r.ref
                          WHERE e.snapshot_id=? ORDER BY r.ref""",(current['snapshot_id'],)):
        data=json.loads(row['body'])
        cards.append(dict(ref=row['ref'],kind=data['kind'],candidate=False,version=data['version'],
             level=None,measured=None,release=data['release'],forbidden=data['deny'],
             withdrawn=bool(row['withdrawn_at']),price_krw=data['price_krw'],
             available=valid(db,pointer(db,row['ref']),at,adopting=True),
             limits=data['limits'],expires_at=min(data['revocation_due'],data['valid_until'])))
    return dict(**current,items=cards,service_fee_krw=0,remote_installations=0)


def query(db,cmd,at):
    items=listing(db,at)
    if cmd.action=='market.list':
        return items
    ref=cmd.req.get('ref')
    if not any(r['ref']==ref for r in items['items']):
        raise policy.Problem(403,'SCOPE_DENIED')
    if ref==CANDIDATE:
        return preview()
    row=db.execute('SELECT * FROM market_release WHERE ref=?',(ref,)).fetchone()
    body=json.loads(row['body'])
    if policy.digest(body)!=row['digest']:
        raise policy.Problem(409,'SOURCE_CHANGED')
    return body


def scenario(db,at,name):
    if name=='offline':
        return None
    if name not in ('valid','update','paid','cycle','expanded','duplicate','malformed'):
        raise policy.Problem(422,'UNKNOWN_FIXTURE')
    rev=2 if name=='update' else 1
    graph=fixture(at,rev)
    # Rechecking an existing immutable fixture cannot extend its lifetime.
    existing=db.execute('SELECT body FROM market_release WHERE ref IN (?,?) ORDER BY ref',
                        (PART+'@'+str(rev),WORKER+'@'+str(rev))).fetchall()
    if len(existing)==2:
        graph['items']=[json.loads(r[0]) for r in existing]
    part,worker=graph['items']
    if name=='paid':
        part['price_krw']=1
    elif name=='cycle':
        part['dependencies']=[reference(worker)]
    elif name=='expanded':
        worker['allow'].append('external_send')
    elif name=='duplicate':
        graph['items'].append(dict(part,kind='worker'))
    elif name=='malformed':
        del worker['policy_version']
    return graph


def action(db,cmd,engine,at):
    req,s=cmd.req,cmd.session
    policy.match(cmd.expected,state(db)['revision'])
    if cmd.action=='market.refresh':
        result=receive(db,scenario(db,at,req.get('scenario')),at)
    elif cmd.action=='market.withdraw':
        ref=req.get('ref')
        if not isinstance(ref,str) or ref==CANDIDATE or not db.execute(
                'UPDATE market_release SET withdrawn_at=? WHERE ref=? AND withdrawn_at IS NULL',
                (runtime.iso(at),ref)).rowcount:
            raise policy.Problem(409,'INVALID_REFERENCE')
        db.execute('UPDATE market_state SET revision=revision+1')
        for row,reason in policy.invalid_grants(db,engine.VERSION,at):
            policy.block(db,row,engine.VERSION,reason,at)
        result=state(db)
    else:
        ref=req.get('ref')
        if ref==CANDIDATE:
            preview()
            return policy.draft(db,s,req,engine.VERSION,at,'candidate',CANDIDATE)
        if not isinstance(ref,str) or len(ref)>96:
            raise policy.Problem(422,'INVALID_REFERENCE')
        pin=pointer(db,ref)
        if not valid(db,pin,at,adopting=True):
            raise policy.Problem(409,'CANNOT_ADOPT')
        for row in db.execute("""SELECT * FROM delegation WHERE source='market' AND
                                  state IN ('ACTIVE','PAUSED')"""):
            if json.loads(row['supply_ref'])['ref']==ref:
                return dict(id=row['id'],state=row['state'],revision=row['revision'])
        return policy.draft(db,s,req,engine.VERSION,at,'market',pin)
    policy.log(db,s,cmd.action,'market',result['revision'],'OWNER_CONTROL',at)
    return result
