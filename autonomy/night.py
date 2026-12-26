"""Local KST settlement queue. One transaction per tick, no network."""
from datetime import datetime, timezone, timedelta
from contextlib import closing
import hashlib, follow
import os
import stat

KST=timezone(timedelta(hours=9))
SCHEMA="""
CREATE TABLE IF NOT EXISTS queue(
 id INTEGER PRIMARY KEY, due TEXT UNIQUE, kind TEXT, period TEXT, source TEXT,
 approval INTEGER, version TEXT, status TEXT, next_at TEXT, attempts INTEGER DEFAULT 0,
 job TEXT, reason TEXT, finished TEXT);
CREATE TABLE IF NOT EXISTS recurrence(id INTEGER PRIMARY KEY CHECK(id=1),due TEXT,approval INTEGER,version TEXT);
CREATE TABLE IF NOT EXISTS inbox(
 id INTEGER PRIMARY KEY, slot INTEGER, line INTEGER, reason TEXT, closed TEXT,
 UNIQUE(slot,line));
CREATE TABLE IF NOT EXISTS clock(id INTEGER PRIMARY KEY CHECK(id=1),beat TEXT);
"""
COMMANDS={'schedule','cancel','stopdaily','ack','retry'}

def instant():
    return datetime.now(KST).replace(microsecond=0)

def stamp(dt):
    return dt.isoformat(timespec='seconds')

def dayfile(due):
    return due[:10]+'.ready.csv'

def directory(folder):
    root=folder/'inbox'
    root.mkdir(exist_ok=True)
    if root.resolve()!=root.absolute() or root.is_symlink():
        raise ValueError('입력 폴더 연결 경로 차단')
    return root

def read_daily(folder,due):
    path=directory(folder)/dayfile(due)
    try:
        info=path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or path.resolve()!=path or getattr(info,'st_file_attributes',0)&1024:
        raise ValueError('일반 파일만 허용합니다.')
    with path.open('rb') as f:
        opened=os.fstat(f.fileno())
        if not os.path.samestat(info,opened):
            raise ValueError('입력 파일 교체 감지')
        raw=f.read(250001)
        if len(raw)>250000 or f.tell()!=info.st_size or os.fstat(f.fileno()).st_mtime_ns!=info.st_mtime_ns:
            raise ValueError('크기 또는 기록 상태를 확인하세요.')
    return raw.decode('utf-8-sig')

def enqueue(db,due,kind,period,source,rev,version):
    db.execute("""INSERT INTO queue(due,kind,period,source,approval,version,status,next_at)
    VALUES(?,?,?,?,?,?,'pending',?)""",(due,kind,period,source,rev,version,due))

def change(db,folder,req,rev,version,at):
    action=req['action']
    if action=='schedule':
        due=datetime.strptime(req['due'],'%Y-%m-%dT%H:%M').replace(tzinfo=KST)
        if not at<due<=at+timedelta(days=366):
            raise ValueError('1년 이내의 미래 시각을 선택하세요.')
        kind=req['kind']
        if kind not in ('daily','once','demo') or req.get('consent') is not True:
            raise ValueError('예약 범위를 확인하세요.')
        if db.execute("SELECT 1 FROM queue WHERE due=?",(stamp(due),)).fetchone():
            raise ValueError('이미 사용한 시각입니다. 다른 분을 선택하세요.')
        if kind=='daily':
            if db.execute('SELECT 1 FROM recurrence').fetchone():
                raise ValueError('매일 예약이 이미 있어요.')
            if db.execute("SELECT 1 FROM queue WHERE due>=? AND substr(due,12,5)=?",(stamp(due),due.strftime('%H:%M'))).fetchone():
                raise ValueError('기존 단건 예약과 시간이 겹쳐요.')
            directory(folder)
            db.execute('INSERT INTO recurrence VALUES(1,?,?,?)',(stamp(due),rev,version))
        else:
            period=req['period']
            if datetime.strptime(period,'%Y-%m').strftime('%Y-%m')!=period:
                raise ValueError('정산 월을 확인하세요.')
            text=req.get('text') if kind=='once' else None
            if kind=='once' and (not isinstance(text,str) or not 0<len(text.encode())<=250000):
                raise ValueError('250 KB 이하 CSV가 필요해요.')
            if db.execute('SELECT 1 FROM recurrence WHERE substr(due,12,5)=? AND due<=?',
                          (due.strftime('%H:%M'),stamp(due))).fetchone():
                raise ValueError('매일 예약과 겹쳐요.')
            enqueue(db,stamp(due),kind,period,text,rev,version)
    elif action=='cancel':
        if not db.execute("UPDATE queue SET status='cancelled',source=NULL WHERE id=? AND status='pending' AND kind!='daily'",(req['id'],)).rowcount:
            raise ValueError('이미 처리된 예약입니다.')
    elif action=='stopdaily':
        db.execute('DELETE FROM recurrence')
        db.execute("UPDATE queue SET status='cancelled' WHERE kind='daily' AND status='pending'")
    elif action=='ack':
        if not db.execute('UPDATE inbox SET closed=? WHERE id=? AND closed IS NULL',(stamp(at),req['id'])).rowcount:
            raise ValueError('이미 처리된 항목입니다.')
    elif action=='retry':
        if not db.execute("""UPDATE queue SET status='pending',next_at=?,attempts=0,reason=NULL
          WHERE id=? AND kind='daily' AND status='issue' AND version=?""",(stamp(at),req['id'],version)).rowcount:
            raise ValueError('다시 확인할 자료가 없어요.')
        db.execute("UPDATE inbox SET closed=? WHERE slot=? AND line=-1",(stamp(at),req['id']))

def issue(db,row,reason,at):
    db.execute("UPDATE queue SET status='issue',reason=?,finished=?,source=NULL WHERE id=?",(reason,stamp(at),row['id']))
    db.execute("""INSERT INTO inbox(slot,line,reason) VALUES(?,-1,?)
       ON CONFLICT(slot,line) DO UPDATE SET reason=excluded.reason,closed=NULL""",(row['id'],reason))

def tick(engine,folder,at=None):
    at=at or instant()
    ts=stamp(at)
    with closing(engine.connect(folder)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        state,rev,version=db.execute('SELECT state,rev,version FROM employee').fetchone()
        if state!='ACTIVE' or version!=engine.VERSION:
            return False
        db.execute('INSERT OR REPLACE INTO clock VALUES(1,?)',(ts,))
        daily=db.execute('SELECT * FROM recurrence WHERE version=?',(version,)).fetchone()
        if daily and daily['due']<=ts:
            due=daily['due']
            enqueue(db,due,'daily',due[:7],None,daily['approval'],version)
            following=datetime.fromisoformat(due)+timedelta(days=1)
            db.execute('UPDATE recurrence SET due=?',(stamp(following),))
        row=db.execute("""SELECT * FROM queue WHERE status='pending' AND version=? AND next_at<=?
                       ORDER BY due LIMIT 1""",(version,ts)).fetchone()
        if row:
            db.execute('UPDATE queue SET attempts=attempts+1 WHERE id=?',(row['id'],))
            try:
                text={'once':row['source'],'demo':engine.SAMPLE}.get(row['kind'])
                if row['kind']=='daily':
                    text=read_daily(folder,row['due'])
                if text is None:
                    deadline=datetime.fromisoformat(row['due']).replace(hour=11,minute=0)
                    if stamp(deadline)<=row['due']:
                        deadline+=timedelta(days=1)
                    if row['attempts']>=3 or at>=deadline:
                        issue(db,row,'자료 미수신 · '+dayfile(row['due']),at)
                    else:
                        next_at=min(deadline,at+timedelta(minutes=30))
                        db.execute('UPDATE queue SET next_at=? WHERE id=?',(stamp(next_at),row['id']))
                    return True
                batch,lines=engine.compute(text)
            except (ValueError,OSError,engine.csv.Error):
                issue(db,row,'입력 오류 · CSV 형식, 전표 연결과 단위를 확인하세요.',at)
                return True
            job=hashlib.sha256(('scheduled/'+row['due']+'/'+version).encode()).hexdigest()
            raw=engine.moa.encode(dict(id=job,mode=row['kind'],period=row['period'],created=ts,
                lines=lines,employee='moa',policy='local.scheduled.v1',version=version,
                approval=row['approval'],payments=0,due=row['due']))
            db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?)',(job,ts,row['period'],row['kind'],
                       version,row['approval'],raw,engine.moa.digest(raw.encode())))
            checked=engine.report(db.execute('SELECT * FROM jobs WHERE id=?',(job,)).fetchone())
            if checked['lines']!=lines or db.execute('SELECT state,rev,version FROM employee').fetchone()[:]!=('ACTIVE',rev,version):
                raise ValueError('검증 실패')
            follow.observe(db,engine,checked)
            db.execute("UPDATE queue SET status='done',finished=?,job=?,source=NULL WHERE id=?",(ts,job,row['id']))
        return bool(daily or db.execute("SELECT 1 FROM queue WHERE status='pending'").fetchone())

def summary(db,engine):
    tasks=[dict(r) for r in db.execute("""SELECT id,due,kind,status,attempts,next_at,reason,job,finished
             FROM queue ORDER BY (status='pending') DESC, CASE WHEN status='pending' THEN due END, due DESC""")]
    items=[]
    for r in db.execute("""SELECT i.id,i.line,i.slot,i.reason,q.due,q.kind,q.job FROM inbox i
            JOIN queue q ON q.id=i.slot WHERE i.closed IS NULL ORDER BY q.due DESC,i.id"""):
        item=dict(r)
        if r['job']:
            try:
                line=engine.report(db.execute('SELECT * FROM jobs WHERE id=?',(r['job'],)).fetchone())['lines'][r['line']]
                item.update(order=line['order'],ref=line['line'],amount=line['difference'])
            except (ValueError,TypeError,IndexError,KeyError):
                item.update(reason='저장본 손상 · 검토 필요',job=None)
        items.append(item)
    cases=follow.summary(db)
    for c in cases:
        if c['phase']=='OPEN':
            items.append(dict(id=c['token'],caseId=c['id'],line=0,reason=c['reason'],
                              due=c['stamp'],kind=c['scope'],job=c['latest'],order=c['po'],
                              ref=c['ref'],amount=c['amount']))
    return dict(tasks=tasks,items=items,cases=cases,daily=next(iter(db.execute('SELECT due FROM recurrence')),[None])[0],
                beat=next(iter(db.execute('SELECT beat FROM clock')),[None])[0],now=stamp(instant()))
