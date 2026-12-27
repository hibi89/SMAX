"""Append-only exception history and snapshot pagination for local SMAX orders."""
import hashlib
import json
import re

BAD = ('INVALID','CONFLICT','ERROR','DENIED')
MIGRATION = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS order_stream(id INTEGER PRIMARY KEY CHECK(id=1), label TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS order_events(
 seq INTEGER PRIMARY KEY AUTOINCREMENT, entity TEXT NOT NULL, run_id TEXT,
 state TEXT NOT NULL, reason TEXT NOT NULL, stamp TEXT NOT NULL, fp TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS by_entity ON order_events(entity,seq);
CREATE TABLE IF NOT EXISTS order_offsets(
 consumer TEXT PRIMARY KEY, seq INTEGER NOT NULL, mark TEXT NOT NULL);
INSERT INTO order_events(entity,run_id,state,reason,stamp,fp)
 SELECT 'job/'||source||'/'||batch,id,json_extract(receipt,'$.status'),'',stamp,fp
 FROM runs WHERE NOT EXISTS(SELECT 1 FROM order_stream) ORDER BY rowid;
INSERT INTO order_events(entity,run_id,state,reason,stamp,fp)
 SELECT 'file/'||name,NULL,status,reason,stamp,fp FROM intake
 WHERE status IN ('INVALID','CONFLICT','ERROR','DENIED') AND NOT EXISTS(SELECT 1 FROM order_stream)
 ORDER BY rowid;
INSERT OR IGNORE INTO order_stream VALUES(1,lower(hex(randomblob(16))));
CREATE TRIGGER IF NOT EXISTS order_new_run AFTER INSERT ON runs BEGIN
 INSERT INTO order_events(entity,run_id,state,reason,stamp,fp) VALUES(
 'job/'||NEW.source||'/'||NEW.batch,NEW.id,json_extract(NEW.receipt,'$.status'),'',NEW.stamp,NEW.fp);
END;
CREATE TRIGGER IF NOT EXISTS order_file_change AFTER INSERT ON intake
WHEN (NEW.status IN ('INVALID','CONFLICT','ERROR','DENIED') OR
 (SELECT state FROM order_events WHERE entity='file/'||NEW.name ORDER BY seq DESC LIMIT 1)
 IN ('INVALID','CONFLICT','ERROR','DENIED'))
AND NOT EXISTS (SELECT 1 FROM order_events WHERE seq=(
 SELECT max(seq) FROM order_events WHERE entity='file/'||NEW.name)
 AND state=NEW.status AND reason=NEW.reason AND fp=NEW.fp)
BEGIN
 INSERT INTO order_events(entity,run_id,state,reason,stamp,fp) VALUES(
 'file/'||NEW.name,NULL,
 CASE WHEN NEW.status IN ('INVALID','CONFLICT','ERROR','DENIED') THEN NEW.status ELSE 'RESOLVED' END,
 NEW.reason,NEW.stamp,NEW.fp);
END;
COMMIT;
"""

class FeedError(ValueError):
    pass

def bounds(db):
    label=db.execute('SELECT label FROM order_stream WHERE id=1').fetchone()[0]
    size,end=db.execute('SELECT count(*),coalesce(max(seq),0) FROM order_events').fetchone()
    high=db.execute("SELECT seq FROM sqlite_sequence WHERE name='order_events'").fetchone()
    if size!=end or (high and high[0]!=end):
        raise FeedError('EVENT_GAP')
    return label,end

def mark(db,seq):
    if seq==0:return '0'
    r=db.execute('SELECT * FROM order_events WHERE seq=?',(seq,)).fetchone()
    if not r:raise FeedError('EVENT_GAP')
    return hashlib.sha256(json.dumps(r).encode()).hexdigest()[:24]

def pack(db,label,kind,pos,end):
    raw=f'{label}.{kind}.{pos}.{end}.{mark(db,end)}'
    return raw+'.'+hashlib.sha256(raw.encode()).hexdigest()[:16]

def unpack(db,text,label,kind,current):
    parts=text.split('.')
    if len(text)>160 or len(parts)!=6 or parts[0]!=label or parts[1]!=kind or not all(
            re.fullmatch('[0-9]+',n) for n in parts[2:4]):
        raise FeedError('INVALID_CURSOR')
    pos,end=map(int,parts[2:4])
    if not 0<=pos<=end<=current or pack(db,label,kind,pos,end)!=text:
        raise FeedError('CURSOR_MISMATCH')
    return pos,end

LAST="""SELECT max(seq) FROM order_events WHERE seq<=? GROUP BY entity"""
OPEN="state IN ('HOLD','INVALID','CONFLICT','ERROR','DENIED')"
def pending_ids(db,end):
    return [r[0] for r in db.execute(
        f'SELECT seq FROM order_events WHERE seq IN ({LAST}) AND {OPEN} ORDER BY seq',(end,))]

def data(db,idx):
    row=db.execute('SELECT entity,run_id,state,reason,stamp FROM order_events WHERE seq=?',(idx,)).fetchone()
    if not row:raise FeedError('EVENT_GAP')
    entity,rid,state,reason,stamp=row
    item=dict(seq=idx,entity=entity,status=state,at=stamp,open=state in BAD+('HOLD',))
    if rid:
        result=db.execute('SELECT receipt FROM runs WHERE id=?',(rid,)).fetchone()
        if not result:raise FeedError('MISSING_RECEIPT')
        item['receipt']=json.loads(result[0])
    else:
        item.update(file=entity[5:],reason=reason)
    return item

def page(db,kind,limit,cursor=None):
    if kind not in ('pending','changes') or not 1<=limit<=100:raise FeedError('PAGE_ARGUMENT')
    label,current=bounds(db)
    pos,end=unpack(db,cursor,label,kind,current) if cursor is not None else (0,current)
    if kind=='pending':
        ids=pending_ids(db,end)
        total=len(ids)
        if pos>total:raise FeedError('INVALID_CURSOR')
        segment=ids[pos:pos+limit]
    else:
        if pos==end:end=current
        total=end
        segment=range(pos+1,min(pos+limit,end)+1)
    items=[data(db,n) for n in segment]
    after=pos+len(items)
    more=after<total
    return dict(status='OK',stream=label,view=kind,through=end,total=total,count=len(items),
                offset=pos,items=items,has_more=more,
                first_cursor=pack(db,label,kind,0,end) if kind=="pending" else None,
                next_cursor=pack(db,label,kind,after,end) if more or kind=='changes' else None,
                changes_cursor=pack(db,label,'changes',end,end) if not more else None)

def audit(db):
    _,end=bounds(db)
    active={r[0] for r in db.execute("""SELECT id FROM runs AS r
      WHERE json_extract(receipt,'$.status')='HOLD' AND NOT EXISTS
      (SELECT 1 FROM runs s WHERE r.source=s.source AND r.batch=s.batch AND s.revision>r.revision)""")}
    problems={tuple(r) for r in db.execute(
        "SELECT name,status,reason FROM intake WHERE status IN ('INVALID','CONFLICT','ERROR','DENIED')")}
    ids=pending_ids(db,end)
    opened=[data(db,i) for i in ids]
    actual={x['receipt']['run_id'] for x in opened if 'receipt' in x}
    files={(x['file'],x['status'],x['reason']) for x in opened if 'file' in x}
    if actual!=active or problems!=files or len(ids)!=len(active)+len(problems):
        raise FeedError('PENDING_MISMATCH')
    missing=db.execute("""SELECT count(*) FROM runs r LEFT JOIN order_events e ON e.run_id=r.id
      WHERE e.seq IS NULL OR e.fp<>r.fp OR e.state<>json_extract(r.receipt,'$.status')""").fetchone()[0]
    count=db.execute('SELECT count(*) FROM runs').fetchone()[0]
    events=db.execute('SELECT count(*) FROM order_events WHERE run_id IS NOT NULL').fetchone()[0]
    if missing or count!=events:raise FeedError('RUN_MISMATCH')
    return dict(status='OK',through=end,pending=len(ids),holds=len(active),file_errors=len(files),runs=count)

def consume(db,consumer,limit):
    """Durable local projection. Commit the offsets and rows together for each page."""
    if not re.fullmatch('[A-Za-z0-9_-]{1,48}',consumer):raise FeedError('INVALID_CONSUMER')
    db.execute("""CREATE TABLE IF NOT EXISTS order_projection(
        consumer TEXT, entity TEXT, seq INTEGER, PRIMARY KEY(consumer,entity))""")
    if not 1<=limit<=100:raise FeedError('PAGE_ARGUMENT')
    db.execute('BEGIN IMMEDIATE')
    label,end=bounds(db)
    old=db.execute('SELECT seq,mark FROM order_offsets WHERE consumer=?',(consumer,)).fetchone()
    start=old[0] if old else 0
    if old and (start>end or old[1]!=mark(db,start)):raise FeedError('CHECKPOINT_MISMATCH')
    db.commit()
    pos=start
    while pos<end:
        db.execute('BEGIN IMMEDIATE')
        offset=db.execute('SELECT seq FROM order_offsets WHERE consumer=?',(consumer,)).fetchone()
        if (offset[0] if offset else 0)!=pos:raise FeedError('CONSUMER_BUSY')
        for seq in range(pos+1,min(pos+limit,end)+1):
            item=data(db,seq)
            db.execute('DELETE FROM order_projection WHERE consumer=? AND entity=?',(consumer,item['entity']))
            if item['open']:
                db.execute('INSERT INTO order_projection VALUES(?,?,?)',(consumer,item['entity'],seq))
            pos=seq
        db.execute('INSERT OR REPLACE INTO order_offsets VALUES(?,?,?)',(consumer,pos,mark(db,pos)))
        db.commit()
    db.execute('BEGIN')
    got=[r[0] for r in db.execute('SELECT seq FROM order_projection WHERE consumer=? ORDER BY seq',(consumer,))]
    if got!=pending_ids(db,end):raise FeedError('PROJECTION_MISMATCH')
    result=dict(status='OK',consumer=consumer,stream=label,processed=end-start,through=end,
                pending=len(got),verified=True,changes_cursor=pack(db,label,'changes',end,end),
                items=[data(db,i) for i in got])
    db.commit()
    return result
