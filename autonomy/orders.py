"""SMAX order verification v1. One local OS user, KRW, no external side effects."""
import argparse
import importlib.util
import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import stat
import sys
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

_module = importlib.util.spec_from_file_location('order_feed',Path(__file__).with_name('order_feed.py'))
feed = importlib.util.module_from_spec(_module)
_module.loader.exec_module(feed)

HOME = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'IL-LABS' / 'SMAX-Square'
LIMIT = 1_000_000
MAX_ROWS = 500
TOKEN = re.compile(r'[A-Za-z0-9_-]{1,64}\Z')
FIELDS = {'version','tool','source','batch','revision','as_of','retry_key','orders','deposits'}
SCHEMA = dict(release='1.1',queries=['pending','changes','audit','sync'],version=1, tool='orders.check', required=sorted(FIELDS),
              currency='KRW', max_rows=MAX_ROWS, max_bytes=LIMIT,
              orders=['order_id','line_id','amount'],deposits=['order_id','amount'],
              status=['MATCH','HOLD','INVALID','CONFLICT','DENIED','ERROR'])
EXAMPLE = dict(version=1,tool='orders.check',source='demo',batch='day01',revision=1,
               as_of='2026-12-27T09:00:00+09:00',retry_key='demo-01',
               orders=[['0003','A',15000],['0003','B',9000]],deposits=[['0003',24000]])

def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

def encode(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)

def error(state,code):
    return dict(status=state,reason=code,retryable=state=='ERROR',external_writes=0,
                next={'DENIED':'USE_READ_ONLY_TOOL','CONFLICT':'CHECK_ORIGINAL_REVISION',
                      'INVALID':'FIX_INPUT','ERROR':'CHECK_STORAGE_AND_RETRY_SAME_KEY'}[state])

def unique(items):
    out={}
    for k,v in items:
        if k in out: raise ValueError('DUPLICATE_FIELD')
        out[k]=v
    return out

def decode(raw):
    if len(raw)>LIMIT: raise ValueError('TOO_LARGE')
    return json.loads(raw.decode('utf-8-sig'),object_pairs_hook=unique)

def check(ok,reason):
    if not ok: raise ValueError(reason)

def token(s):
    return isinstance(s,str) and TOKEN.fullmatch(s)

def rows(value,header):
    if isinstance(value,str):
        reader=csv.reader(io.StringIO(value,newline=''),strict=True)
        check(next(reader,None)==header,'CSV_HEADER')
        value=[]
        for line in reader:
            check(line and re.fullmatch(r'0|[1-9][0-9]{0,11}',line[-1]),'CSV_AMOUNT')
            value.append(line[:-1]+[int(line[-1])])
            check(len(value)<=MAX_ROWS,'ROW_LIMIT')
    check(isinstance(value,list) and 0<len(value)<=MAX_ROWS,'EMPTY_OR_ROW_LIMIT')
    for row in value:
        check(isinstance(row,list) and len(row)==len(header),'COLUMN_COUNT')
        check(all(token(k) for k in row[:-1]),'INVALID_ID')
        check(type(row[-1]) is int and 0<=row[-1]<10**12,'INVALID_AMOUNT')
    return sorted(value)

def normalize(x):
    check(set(x)==FIELDS and type(x['version']) is int and x['version']==1,'SCHEMA')
    check(all(token(x[k]) for k in ('source','batch','retry_key')),'INVALID_ID')
    check(type(x['revision']) is int and 1<=x['revision']<=10**7,'REVISION')
    check(isinstance(x['as_of'],str) and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(Z|[+-]\d\d:\d\d)',x['as_of']),'AS_OF')
    stamp=datetime.fromisoformat(x['as_of'])
    check(stamp.tzinfo is not None and stamp<=datetime.now(timezone.utc),'AS_OF')
    return dict(x,as_of=stamp.astimezone(timezone.utc).isoformat(),
                orders=rows(x['orders'],SCHEMA['orders']),deposits=rows(x['deposits'],SCHEMA['deposits']))

def reconcile(x):
    amounts={};paid={};seen=set();issues=[]
    for order,line,amount in x['orders']:
        if (order,line) in seen:
            issues.append(dict(order=order,line=line,code='DUPLICATE_LINE'))
        seen.add((order,line))
        amounts[order]=amounts.get(order,0)+amount
    for order,amount in x['deposits']:
        if order in paid:issues.append(dict(order=order,code='DUPLICATE_DEPOSIT'))
        paid[order]=paid.get(order,0)+amount
    for k in sorted(amounts.keys()|paid.keys()):
        delta=amounts.get(k,0)-paid.get(k,0)
        code=('MISSING_ORDER' if k not in amounts else 'MISSING_DEPOSIT' if k not in paid
              else 'TOTAL_MISMATCH' if delta else None)
        if code:issues.append(dict(order=k,code=code,delta_krw=delta))
    return dict(status='HOLD' if issues else 'MATCH',issues=issues,
                order_count=len(amounts),line_count=len(x['orders']),orders_krw=sum(amounts.values()),
                deposits_krw=sum(paid.values()),delta_krw=sum(amounts.values())-sum(paid.values()),
                next='CHECK_SOURCE_NEW_REVISION' if issues else 'DONE_READ_ONLY',
                retryable=False,external_writes=0)

def safe(path):
    if path.is_symlink() or (path.exists() and getattr(path.lstat(),'st_file_attributes',0)&1024):
        raise OSError('link')
    return path

def folders(root):
    store=safe(safe(root)/'orders-v1')
    inbox=safe(store/'inbox')
    inbox.mkdir(parents=True,exist_ok=True)
    return store,inbox

def connect(root):
    base,_=folders(root)
    db=sqlite3.connect(safe(base/'orders.sqlite'),timeout=8)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS runs(
      id TEXT PRIMARY KEY,source TEXT,batch TEXT,revision INTEGER,fp TEXT,
      stamp TEXT,receipt TEXT,UNIQUE(source,batch,revision));
    CREATE TABLE IF NOT EXISTS requests(k TEXT PRIMARY KEY,id TEXT);
    CREATE TABLE IF NOT EXISTS intake(name TEXT PRIMARY KEY,fp TEXT,status TEXT,reason TEXT,stamp TEXT);
    CREATE TABLE IF NOT EXISTS retries(name TEXT PRIMARY KEY,fp TEXT,attempts INTEGER);
    """)
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='order_stream'").fetchone() is None:
        db.executescript(feed.MIGRATION)
    return db

def execute(root,x):
    if not isinstance(x,dict):return error('INVALID','SCHEMA')
    if x.get('tool')!='orders.check':return error('DENIED','TOOL')
    try:x=normalize(x)
    except (TypeError,ValueError,csv.Error,OverflowError) as e:
        return error('INVALID',str(e) if re.fullmatch('[A-Z_]+',str(e)) else 'FORMAT')
    key=x.pop('retry_key')
    fp=hashlib.sha256(encode(x).encode()).hexdigest()
    src,batch,rev=x['source'],x['batch'],x['revision']
    with closing(connect(root)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        prior=db.execute('SELECT fp FROM requests JOIN runs USING(id) WHERE k=?',(key,)).fetchone()
        if prior and prior[0]!=fp:return error('CONFLICT','KEY_REUSED')
        current=db.execute('SELECT revision,fp,receipt FROM runs WHERE source=? AND batch=? ORDER BY revision DESC LIMIT 1',(src,batch)).fetchone()
        latest=current[0] if current else 0
        if rev<latest:return error('CONFLICT','STALE_REVISION')
        if rev==latest:
            if fp!=current[1]:return error('CONFLICT','REVISION_CHANGED')
            result=json.loads(current[2])
            result['reused']=True
        else:
            if rev!=latest+1:return error('CONFLICT','REVISION_GAP')
            if current and x['as_of']<json.loads(current[2])['as_of']:
                return error('CONFLICT','STALE_INPUT')
            result=dict(reconcile(x),run_id=uuid.uuid4().hex,version=1,source=src,batch=batch,
                        revision=rev,as_of=x['as_of'],checked=now(),input_sha256=fp,reused=False,
                        prior_run=json.loads(current[2])['run_id'] if current else None)
            db.execute('INSERT INTO runs VALUES(?,?,?,?,?,?,?)',(result['run_id'],src,batch,rev,fp,result['checked'],encode(result)))
        db.execute('INSERT OR IGNORE INTO requests VALUES(?,?)',(key,result['run_id']))
        return result

def submit(root,raw):
    try:return execute(root,decode(raw))
    except (ValueError,UnicodeError,RecursionError):return error('INVALID','JSON_OR_SIZE')

def scan(root):
    # Immutable completed files, bounded automatic retries, original files untouched.
    _,inbox=folders(root)
    results=[]
    with closing(connect(root)) as db:
        for p in sorted(inbox.glob('*.ready.json')):

            retry=db.execute('SELECT fp,attempts FROM retries WHERE name=?',(p.name,)).fetchone()
            fp='blocked'
            try:
                if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}\.ready\.json',p.name,re.I):
                    raise OSError()
                meta=safe(p).stat()
                if not stat.S_ISREG(meta.st_mode) or meta.st_nlink!=1:raise OSError()
                with p.open('rb') as f:raw=f.read(LIMIT+1)
                fp=hashlib.sha256(raw).hexdigest()
                prior=db.execute('SELECT fp,status,reason FROM intake WHERE name=?',(p.name,)).fetchone()
                if prior and prior[0]==fp and prior[1]!='ERROR' and prior[2]!='REVISION_GAP':continue
                if retry and retry[0]==fp and retry[1]>=3:
                    if prior and prior[2]=='REVISION_GAP':
                        obj=decode(raw)
                        last=db.execute('SELECT MAX(revision) FROM runs WHERE source=? AND batch=?',(obj['source'],obj['batch'])).fetchone()[0] or 0
                        if last+1<obj['revision']:continue
                    else:continue
                r=submit(root,raw)
            except OSError:
                if retry and retry[0]==fp and retry[1]>=3:continue
                r=error('ERROR','UNREADABLE')
            with db:
                db.execute('INSERT OR REPLACE INTO intake VALUES(?,?,?,?,?)',
                           (p.name,fp,r['status'],r.get('reason',''),now()))
                if r['status']=='ERROR' or r.get('reason')=='REVISION_GAP':
                    db.execute('INSERT INTO retries VALUES(?,?,1) ON CONFLICT(name) DO UPDATE SET attempts=CASE WHEN retries.fp=excluded.fp THEN retries.attempts+1 ELSE 1 END,fp=excluded.fp',(p.name,fp))
                else:
                    db.execute('DELETE FROM retries WHERE name=?',(p.name,))
            results.append(dict(file=p.name,**r))
    return dict(status='SCANNED' if results else 'NO_NEW_INPUT',processed=results)

def summary(root):
    with closing(connect(root)) as db:
        db.execute('BEGIN')
        latest=[json.loads(r[0]) for r in db.execute("""SELECT receipt FROM runs r WHERE NOT EXISTS
        (SELECT 1 FROM runs s WHERE r.source=s.source AND r.batch=s.batch AND s.revision>r.revision)
        ORDER BY r.rowid DESC""")]
        trouble=db.execute("""SELECT name,reason FROM intake WHERE status IN ('INVALID','CONFLICT','ERROR','DENIED')
        ORDER BY stamp DESC""").fetchall()
    holds=[r for r in latest if r['status']=='HOLD']
    ok=[r for r in latest if r['status']=='MATCH']
    return dict(status='REVIEW' if holds or trouble else 'MATCH' if ok else 'WAITING',
                match=len(ok),hold=len(holds),errors=len(trouble),last_match=ok[0]['checked'] if ok else None,
                problems=trouble[:10],items=(holds+ok)[:12],pending_count=len(holds)+len(trouble),
                pending_query='pending',truncated=len(holds)+len(ok)>12 or len(trouble)>10)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('command',choices=['schema','example','check','scan','status','read','pending','changes','audit','sync'])
    parser.add_argument('run_id',nargs='?')
    parser.add_argument('--limit',type=int,default=25)
    parser.add_argument('--cursor')
    parser.add_argument('--consumer',default='default')
    args=parser.parse_args()
    try:
        if not 1<=args.limit<=100 or (args.cursor is not None and args.command not in ('pending','changes')):
            raise feed.FeedError('PAGE_ARGUMENT')
        if args.command in ('pending','changes','audit','sync'):
            with closing(connect(HOME)) as db:
                if args.command=='sync':
                    r=feed.consume(db,args.consumer,args.limit)
                else:
                    db.execute('BEGIN')
                    if args.command=='audit':r=feed.audit(db)
                    else:r=feed.page(db,args.command,args.limit,args.cursor)
        elif args.command=='schema':r=SCHEMA
        elif args.command=='example':r=EXAMPLE
        elif args.command=='check':r=submit(HOME,sys.stdin.buffer.read(LIMIT+1))
        elif args.command=='scan':r=scan(HOME)
        elif args.command=='status':r=summary(HOME)
        else:
            with closing(connect(HOME)) as db:
                row=db.execute('SELECT receipt FROM runs WHERE id=?',(args.run_id,)).fetchone()
                r=json.loads(row[0]) if row else error('INVALID','RUN_NOT_FOUND')
    except feed.FeedError as exc:
        r=dict(status='ERROR',reason=str(exc),retryable=False,next='VERIFY_LEDGER_OR_CURSOR',external_writes=0)
    except (OSError,sqlite3.Error,ValueError):r=error('ERROR','STORAGE')
    print(encode(r))
    return 1 if r.get('status') in ('ERROR','DENIED','CONFLICT','INVALID') else 0

if __name__=='__main__':sys.exit(main())
