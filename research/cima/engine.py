"""Append-only scientific events, resumable calls and a single local writer."""
from __future__ import annotations
import contextlib
import datetime as dt
import hashlib
import json
import os
import pathlib
import platform
import random
import secrets
import shutil
import sqlite3
import sys
import time

from analysis import SPLIT, compare, freeze, outcome
from cases import SIZES, create, digest, dump, features, meta, seed
from reviewers import ARMS, MAX_CALLS, TOKEN_LIMIT, WALL_LIMIT, invoke, plan, SETTINGS

HERE=pathlib.Path(__file__).resolve().parent
VERSION='1.0.0'
CPU={'lane':'cpu','name':'synthetic-random-subspace-5NN','model_id':'proxy-v1'}
LIMITS={'max_calls':MAX_CALLS,'max_tokens':TOKEN_LIMIT,'max_seconds':WALL_LIMIT,
        'day_requests':360,'day_seconds':7200,'min_free_mb':1024,'max_db_mb':2400,'waves':52}
JOURNAL="""
CREATE TABLE IF NOT EXISTS events(
 id INTEGER PRIMARY KEY, lane TEXT NOT NULL, wave INTEGER NOT NULL,
 tag TEXT NOT NULL, key TEXT NOT NULL, stamp TEXT NOT NULL, data TEXT NOT NULL,
 prev TEXT NOT NULL, hash TEXT NOT NULL UNIQUE, UNIQUE(lane,wave,tag,key));
CREATE INDEX IF NOT EXISTS events_recent ON events(tag,stamp);
CREATE TABLE IF NOT EXISTS status(k TEXT PRIMARY KEY,v TEXT NOT NULL);
"""


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='microseconds')


def elapsed(then):
    return (dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(then)).total_seconds()


def atomic(path,data):
    tmp=path.with_name('.'+path.name+'.tmp')
    with open(tmp,'w',encoding='utf-8',newline='\n') as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp,path)


def code_hash():
    return digest({p.name:hashlib.sha256(p.read_bytes().replace(b'\r\n',b'\n')).hexdigest()
                   for p in sorted([*HERE.glob('*.py'),HERE/'data'/'digits.b64']) if not p.name.startswith('test')})


@contextlib.contextmanager
def writer(root):
    root.mkdir(parents=True,exist_ok=True)
    with open(root/'writer.lock','a+b') as f:
        if f.tell()==0:f.write(b'0');f.flush()
        f.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as e:
            raise RuntimeError('Another lab is running or the data folder is locked.') from e
        yield


class Log:
    def __init__(self,root):
        self.root=root
        self.path=root/'runs.sqlite'
        self.db=sqlite3.connect(self.path,timeout=10)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.executescript(JOURNAL)

    def close(self):self.db.close()

    def status(self,k,value=None):
        if value is not None:
            with self.db:
                self.db.execute('INSERT OR REPLACE INTO status VALUES (?,?)',(k,str(value)))
        row=self.db.execute('SELECT v FROM status WHERE k=?',(k,)).fetchone()
        return row[0] if row else ''

    def append(self,lane,w,tag,key,obj):
        stamp=utc()
        data=dump(obj)
        with self.db:
            tip=self.db.execute('SELECT hash FROM events ORDER BY id DESC LIMIT 1').fetchone()
            prev=tip[0] if tip else 'ROOT'
            h=digest([prev,lane,w,tag,key,stamp,data])
            self.db.execute('INSERT INTO events VALUES (NULL,?,?,?,?,?,?,?,?)',
                            (lane,w,tag,key,stamp,data,prev,h))
        return h

    def scan(self,lane,w,tag):
        return {k:json.loads(v) for k,v in self.db.execute(
            'SELECT key,data FROM events WHERE lane=? AND wave=? AND tag=? ORDER BY id',(lane,w,tag))}

    def one(self,lane,w,tag):
        r=self.db.execute('SELECT data FROM events WHERE lane=? AND wave=? AND tag=? AND key=?',
                          (lane,w,tag,'-')).fetchone()
        return json.loads(r[0]) if r else None

    def last(self,lane):
        return self.db.execute("SELECT COALESCE(max(wave),0) FROM events WHERE lane=? AND tag='start'",
                               (lane,)).fetchone()[0]

    def verify(self):
        if self.db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('SQLite damaged')
        tip='ROOT'
        for lane,w,tag,k,stamp,data,prev,h in self.db.execute(
            'SELECT lane,wave,tag,key,stamp,data,prev,hash FROM events ORDER BY id'):
            if prev!=tip or digest([prev,lane,w,tag,k,stamp,data])!=h:raise ValueError('Broken event chain')
            tip=h
        return tip

    def backup(self):
        folder=self.root/'backup'
        folder.mkdir(exist_ok=True)
        tmp=folder/'partial.sqlite'
        target=folder/('snapshot-'+utc()[:10]+'.sqlite')
        if shutil.disk_usage(folder).free<self.path.stat().st_size+1024**3:return False
        con=sqlite3.connect(tmp)
        try:
            self.db.backup(con)
            if con.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('backup')
            con.execute('PRAGMA journal_mode=DELETE')
        finally:con.close()
        os.replace(tmp,target)
        for old in sorted(folder.glob('snapshot-????-??-??.sqlite'))[:-2]:old.unlink()
        return True

    def spent(self):
        # Rolling 24-hour accounting by dispatch. A lost response costs a full reservation.
        since=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=1)).isoformat()
        rows=self.db.execute("""SELECT b.data FROM events a LEFT JOIN events b
         ON a.lane=b.lane AND a.wave=b.wave AND a.key=b.key AND b.tag='call'
         WHERE a.tag='reserve' AND a.stamp>=?""",(since,)).fetchall()
        return len(rows),sum(json.loads(v)['seconds'] if v else 140 for v, in rows)

    def check_disk(self):
        size=sum(f.stat().st_size for f in self.root.glob('runs.sqlite*') if f.is_file())
        if size>LIMITS['max_db_mb']*2**20 or shutil.disk_usage(self.root).free<LIMITS['min_free_mb']*2**20:
            raise Paused('DISK')


class Paused(Exception):pass


def order_for(w,case_id,salt):
    arms=list(ARMS)
    random.Random(seed(w,case_id,salt,'arm order')).shuffle(arms)
    return arms


def runkeys(split,i,arm):
    return f'{split}/{i:03d}/{arm}'


def matrix(manifest,salt,split,rows):
    out=[]
    for i in range(SIZES[split]):
        x=create(manifest['wave'],split,i,salt)
        out.append((features(x),{a:rows[runkeys(split,i,a)] for a in ARMS}))
    return out


def prior_history(log,lane,w):
    if w<=1:return {}
    old=log.one(lane,w-1,'freeze')
    return old['logs']['search']['next_history'] if old else {}


def identical_model(a,b):
    # An Ollama server update does not change the pinned local weight digest.
    return {k:v for k,v in a.items() if k!='version'}=={k:v for k,v in b.items() if k!='version'}


def start(log,model,w,salt):
    lane=model['lane']
    manifest=dict(meta(w),engine=VERSION,code=code_hash(),model=model,limits=LIMITS,sizes=SIZES,
        salt_commit=digest(salt),arms=list(ARMS),python=platform.python_version(),os=platform.system(),
        arch=platform.machine(),started=utc(),history=prior_history(log,lane,w),
        conditions='synthetic; common cap; serial; no retries; no actions')
    manifest['machine']={'cores':os.cpu_count(),'os_release':platform.release(),'device_memory':'UNMEASURED',
        'accelerator':'UNMEASURED','electricity':'UNMEASURED'}
    # A private local seed makes exact repeats possible after the plan is frozen.
    log.append(lane,w,'start','-',dict(manifest=manifest,salt=salt))
    return manifest


def calculate_freeze(manifest,salt,rows):
    demos,dev,selection=[matrix(manifest,salt,s,rows) for s in SPLIT[:3]]
    return freeze(dev,selection,demos,manifest['history'],manifest['wave'],salt)


def calculate_finish(manifest,salt,rows,frozen):
    prior=[r for sp in SPLIT[:3] for r in matrix(manifest,salt,sp,rows)]
    result=compare(matrix(manifest,salt,'test',rows),frozen,prior)
    result['case_arm_count']=len(rows)
    result['calls']=sum(r['calls'] for r in rows.values())
    result['measured_seconds']=sum(r['seconds'] for r in rows.values())+frozen['fit_seconds']+result['replay_seconds']
    result['unmetered']=sum(r['tokens'] is None and r['calls']>0 for r in rows.values())
    result['known_tokens']=sum(r['tokens'] or 0 for r in rows.values())
    result['decisions']={k:v['decision'] for k,v in result['pairs'].items()}
    result['end']=utc()
    return result


def pulse(log,lane,w,k):
    log.status('progress_'+lane,f'{w} / '+k)
    log.status('heartbeat',utc())


def run(log,model,w,*,salt=None,call=invoke,checkpoint=None,paused=None):
    """A restart reuses finished calls, never repeats a possibly dispatched request."""
    lane=model['lane']
    if not 1<=w<=LIMITS['waves']:raise ValueError('wave')
    log.check_disk()
    rec=log.one(lane,w,'start')
    if not rec:
        if w!=log.last(lane)+1 or (w>1 and not log.one(lane,w-1,'finish')):raise ValueError('wave order')
        if w>1 and log.one(lane,w-1,'start')['manifest']['code']!=code_hash():
            raise Paused('CODE_CHANGED')
        if w>1 and not identical_model(log.one(lane,w-1,'start')['manifest']['model'],model):
            raise Paused('MODEL_CHANGED')
        salt=salt or secrets.token_hex(16)
        manifest=start(log,model,w,salt)
    else:
        manifest=rec['manifest']
        salt=rec['salt']
        if manifest['code']!=code_hash():raise Paused('CODE_CHANGED')
        if not identical_model(manifest['model'],model):raise Paused('MODEL_CHANGED')
    if log.one(lane,w,'finish'):return log.one(lane,w,'finish')
    rows={k:v['result'] for k,v in log.scan(lane,w,'row').items()}
    frozen=log.one(lane,w,'freeze')
    real=lane=='ollama'
    reserve=log.scan(lane,w,'reserve') if real else {}
    done=log.scan(lane,w,'call') if real else {}
    if real:
        for key in reserve.keys()-done.keys():
            abandoned=dict(output=None,error='interrupted',seconds=140,bytes=0,tokens=None,
                           role=reserve[key]['role'],draw=reserve[key]['draw'],input_hash=reserve[key]['input_hash'],
                           peers=reserve[key]['peers'],note=reserve[key]['note'],estimated=True)
            log.append(lane,w,'call',key,abandoned)
            done[key]=abandoned
    count,spent=log.spent() if real else (0,0)
    streak=0
    for split in SPLIT:
        if split=='test' and not frozen:
            frozen=calculate_freeze(manifest,salt,rows)
            log.append(lane,w,'freeze','-',frozen)
            if checkpoint:checkpoint('frozen')
        if split=='test' and real and checkpoint:checkpoint('test_start')
        for i in range(SIZES[split]):
            x=create(w,split,i,salt)
            for arm in order_for(w,x['case_id'],salt):
                k=runkeys(split,i,arm)
                if k in rows:continue
                if paused:paused()
                if real or not len(rows)%64:
                    log.check_disk()
                    pulse(log,lane,w,k)
                calls=[]
                failed=''
                prior=[]
                while (pkt:=plan(arm,x,prior)) is not None:
                    pos=len(calls)
                    key=k+'/'+str(pos)
                    draw=seed(salt,w,x['case_id'],pos)
                    if key in done:
                        event=done[key]
                        if event['input_hash']!=digest(pkt):raise ValueError('replay input')
                    else:
                        if real:
                            if count>=LIMITS['day_requests'] or spent+140>LIMITS['day_seconds']:raise Paused('DAILY_LIMIT')
                            if paused:paused()
                            if checkpoint:checkpoint('before_call')
                            if key not in done and len(calls)>=MAX_CALLS:raise ValueError('call budget')
                            if sum(sum(z['tokens'] or []) for z in calls)+len(dump(pkt).encode())+1150>TOKEN_LIMIT:
                                failed='limit'
                                break
                            log.append(lane,w,'reserve',key,dict(input_hash=digest(pkt),draw=draw,
                                role=pkt['priority'],note='note' in pkt['record'],peers=len(pkt['peers'])))
                            if checkpoint:checkpoint('reserved')
                        event=call(pkt,w,draw,model)
                        if real:
                            event['runtime']=model.get('version','unknown')
                            event['warm_status']='first_dispatch' if not done else 'later_dispatch'
                        if real:
                            log.append(lane,w,'call',key,event)
                            done[key]=event
                            count+=1
                            spent+=event['seconds']
                            if checkpoint:checkpoint('after_call')
                    calls.append(event)
                    prior.append(event['output'] if not event['error'] else {})
                    if event['error']:break
                result=outcome(x,arm,calls,failed)
                if real:
                    # Reservations include unsuccessful attempts. Never represent estimates as work time.
                    result['seconds']-=sum(z['seconds'] for z in calls if z.get('estimated'))
                log.append(lane,w,'row',k,dict(result=result,cpu_calls=[] if real else calls))
                rows[k]=result
                if checkpoint:checkpoint('row')
                if real and calls:
                    streak=streak+1 if result['invalid'] else 0
                    if streak>=3 or any(z['error'] in ('identity','transport','usage','context') for z in calls):
                        raise Paused('CHECK_MODEL')
    if real and checkpoint:checkpoint('test_end')
    result=calculate_finish(manifest,salt,rows,frozen)
    log.append(lane,w,'finish','-',result)
    pulse(log,lane,w,'done')
    return result
