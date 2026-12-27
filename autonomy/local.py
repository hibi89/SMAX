"""Single-user loopback edition. No worker installation or outbound requests."""
from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import csv, io, json, os, re, secrets, sqlite3, sys, webbrowser
import moa, night, follow, runtime, policy, subprocess, time

HOME = Path(os.environ.get('LOCALAPPDATA',Path.home()))/'IL-LABS'/'SMAX-Square'
HEADERS = '구분,전표,발주번호,행,품목,단위,수량,단가,참조'.split(',')
SAMPLE = """구분,전표,발주번호,행,품목,단위,수량,단가,참조
발주,P100,P100,1,부품A,EA,100,24000,
입고,R11,P100,1,부품A,EA,60,24000,
입고,R12,P100,1,부품A,EA,40,24000,
반품,RT1,P100,1,부품A,EA,5,24000,R12
청구,I11,P100,1,부품A,EA,100,24000,
"""
POLICY='local.manual.v1:EA:KRW:read-selected-csv:save-local-review'
VERSION=moa.digest(POLICY.encode()+b''.join(Path(m.__file__).read_bytes()
        for m in (moa,sys.modules[__name__],night,follow,runtime,policy)))
STEPS={('NONE','hire'):'DRAFT',('DRAFT','test'):'TESTED',
       ('TESTED','request'):'PENDING_APPROVAL',('PENDING_APPROVAL','approve'):'ACTIVE',
       ('ACTIVE','pause'):'PAUSED',('PAUSED','resume'):'ACTIVE'}

def now():
    return datetime.now(timezone.utc).isoformat()

def parse(text):
    if not isinstance(text,str) or len(text.encode('utf8'))>250000:
        raise ValueError('UTF-8 CSV 한 개를 선택하세요.')
    reader=csv.reader(io.StringIO(text.lstrip(chr(65279))),strict=True)
    if next(reader,None)!=HEADERS:
        raise ValueError('열 제목이 양식과 달라요. 예제 CSV를 확인하세요.')
    batch=dict(id='FILE',revision=1,previous=None,orders=[],receipts=[],invoices=[])
    for i,fields in enumerate(reader,2):
        if not fields:
            continue
        if i>501 or len(fields)!=9:
            raise ValueError(f'{i}행 · 최대 500행, 9열을 확인하세요.')
        kind,doc,order,line,sku,unit,qty,price,target=[v.strip() for v in fields]
        if not all(re.fullmatch(r'[가-힣a-zA-Z0-9_][가-힣a-zA-Z0-9_ ./()-]{0,63}',v) for v in (doc,order,line,sku)):
            raise ValueError(f'{i}행 · 전표, 발주번호, 행, 품목을 확인하세요.')
        if unit!='EA' or not all(re.fullmatch('[1-9][0-9]{0,8}',v) for v in (qty,price)):
            raise ValueError(f'{i}행 · 단위 EA, 수량과 원화 단가는 양의 정수로 입력하세요.')
        if bool(target)!=(kind in ('반품','감액')):
            raise ValueError(f'{i}행 · 반품은 원입고, 감액은 원청구 번호를 참조해야 해요.')
        row=dict(id=doc,line=line,sku=sku,unit=unit,qty=int(qty),unit_price=int(price))
        if kind=='발주' and doc==order:
            batch['orders'].append(dict(row,currency='KRW'))
        elif kind in ('입고','반품','청구','감액'):
            row['order']=order
            if target:
                row['returns' if kind=='반품' else 'credits']=target
            batch['receipts' if kind in ('입고','반품') else 'invoices'].append(row)
        else:
            raise ValueError(f'{i}행 · 구분 또는 발주 전표 번호를 확인하세요.')
    if any(batch[k] for k in moa.SOURCES) and not all(batch[k] for k in moa.SOURCES):
        raise ValueError('발주·입고·청구가 모두 필요해요. 빠진 자료를 0원으로 처리하지 않아요.')
    return batch

def compute(text):
    batch=parse(text)
    # The exact header with no data rows is an explicitly supplied zero-row ledger.
    result=moa.calculate([batch])[0]['lines'] if batch['orders'] else []
    for line in result:
        if line['difference'] is None:
            raise ValueError('전표 중복 충돌, 수량 초과 또는 잘못된 연결이 있어요. 원장과 참조를 확인하세요.')
        if not all(any(row['source']==src for row in line['proof']) for src in ('receipts','invoices')):
            raise ValueError('각 발주행에 입고와 청구 전표가 모두 필요해요.')
        unique={(r['source'],r['id']):r for r in line['proof']}
        delta=sum(r['qty']*r['unit_price']*(1 if r['source']=='invoices' else -1)
                  *(-1 if 'credits' in r or 'returns' in r else 1) for r in unique.values())
        if delta!=line['difference']:
            raise ValueError('교차 검산 실패')
        line['proof']=list(unique.values())
    return batch,result

def fingerprint(mode,period,batch):
    # Only after successful validation. Reordering or repeating an identical
    # document does not change a review. Conflicting rows are never collapsed.
    ledger={k:sorted({moa.encode(r) for r in batch[k]}) for k in moa.SOURCES}
    return moa.digest(moa.encode([VERSION,mode,period,ledger]).encode())

CORE_SCHEMA="""
CREATE TABLE IF NOT EXISTS employee(id INTEGER PRIMARY KEY CHECK(id=1),state TEXT,rev INTEGER,version TEXT);
INSERT OR IGNORE INTO employee VALUES(1,'NONE',0,'');
CREATE TABLE IF NOT EXISTS events(rev INTEGER PRIMARY KEY, action TEXT, stamp TEXT, version TEXT);
CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,stamp TEXT,period TEXT,mode TEXT,version TEXT,
  approval INTEGER,result TEXT,checksum TEXT);
"""

def initialize(db):
    db.execute('PRAGMA journal_mode=WAL')
    db.executescript('BEGIN IMMEDIATE;'+CORE_SCHEMA+night.SCHEMA+follow.SCHEMA+runtime.SCHEMA+'COMMIT;')

def connect(folder):
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/'company.sqlite3'
    if path.is_symlink() or path.absolute()!=path.resolve() or (path.exists() and path.stat().st_nlink!=1):
        raise ValueError('연결된 저장 경로는 열 수 없습니다.')
    db=sqlite3.connect(path,timeout=8)
    db.row_factory=sqlite3.Row
    try:
        db.execute('PRAGMA foreign_keys=ON')
        names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'runtime_binding' not in names:
            if names:
                raise ValueError('이전 저장본입니다. 원본을 유지하고 별도 사본을 검증하세요.')
            initialize(db)
        return db
    except Exception:
        db.close()
        raise

def report(row):
    if not row or not isinstance(row['result'],str) or moa.digest(row['result'].encode())!=row['checksum']:
        raise ValueError('저장된 검토본이 달라졌어요. 내보내기를 차단했어요.')
    doc=json.loads(row['result'])
    if (not isinstance(doc,dict) or doc.get('id')!=row['id'] or doc.get('payments')!=0
            or not isinstance(doc.get('lines'),list)):
        raise ValueError('검토본 식별 정보가 일치하지 않습니다.')
    return doc

VERIFIED_JOBS="""SELECT j.*,coalesce(o.digest,m.digest) AS bound_digest FROM jobs j
        LEFT JOIN run_output o ON o.job_id=j.id LEFT JOIN legacy_job m ON m.job_id=j.id"""

def read_job(db,key):
    return checked_report(db.execute(VERIFIED_JOBS+' WHERE j.id=?',(key,)).fetchone())

def checked_report(row):
    if not row or row['bound_digest']!=row['checksum']:
        raise ValueError('검토본이 없거나 검증되지 않았어요.')
    doc=report(row)
    if any(doc.get(k)!=row[k] for k in ('period','mode','version','approval')) or doc.get('created')!=row['stamp']:
        raise ValueError('검토본 판본이 일치하지 않습니다.')
    return doc

def execution_scope(db,at,grant):
    binding=db.execute('SELECT workspace,space,delegation FROM runtime_binding').fetchone()
    if not binding:
        return None
    if binding['space']!='local':
        return policy.execution_scope(db,VERSION,at,grant)
    return moa.digest(moa.encode([*binding,grant,VERSION]).encode())

def selection(req):
    mode,period=req.get('mode'),req.get('period')
    if (mode not in ('sample','file') or not isinstance(period,str)
            or not re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])',period)):
        raise ValueError('업무 구분과 정산 월을 확인하세요.')
    samples={'base':SAMPLE,'credit':SAMPLE+'감액,C1,P100,1,부품A,EA,5,24000,I11',
             'lost':'\n'.join(r for r in SAMPLE.splitlines() if not r.startswith('반품,')),
             'rewrite':SAMPLE.replace('청구,I11,P100,1,부품A,EA,100','청구,I11,P100,1,부품A,EA,95')}
    text=samples.get(req.get('scenario','base')) if mode=='sample' else req.get('text')
    if not isinstance(text,str) or len(text.encode())>250000:
        raise ValueError('UTF-8 CSV 한 개를 선택하세요.')
    return text

def preflight():
    for suffix,expected in [('',120000),('감액,C1,P100,1,부품A,EA,5,24000,I11',0)]:
        if compute(SAMPLE+suffix)[1][0]['difference']!=expected:
            raise ValueError('합성 시험 실패')

def needs_update(db):
    return (db.execute("SELECT 1 FROM employee WHERE state!='NONE' AND version<>?",(VERSION,)).fetchone()
            or db.execute('SELECT 1 FROM inbox WHERE closed IS NULL AND line>=0').fetchone())

def reconcile_version(db):
    state,rev,version=db.execute('SELECT state,rev,version FROM employee').fetchone()
    if state!='NONE' and version!=VERSION:
        runtime.interrupt(db,'VERSION_RESET',runtime.utc())
        db.execute('DELETE FROM recurrence')
        db.execute("UPDATE queue SET status='cancelled',source=NULL WHERE status='pending'")
        db.execute('DELETE FROM manual_head')
        db.execute("UPDATE employee SET state='DRAFT',rev=?,version=?",(rev+1,VERSION))
        db.execute("INSERT INTO events VALUES(?,?,?,?)",(rev+1,'reset',now(),VERSION))
    follow.migrate(db,sys.modules[__name__])

def update(db,folder,req):
    action=req.get('action')
    state,rev,version=db.execute('SELECT state,rev,version FROM employee').fetchone()
    if type(req.get('rev'))!=int or req.get('rev')!=rev or req.get('version')!=VERSION:
        raise ValueError('권한 또는 버전이 바뀌었어요. 새로고침하세요.')
    engine=sys.modules[__name__]
    if action=='follow' or (action=='ack' and req['id']<0):
        if action=='follow' and state!='ACTIVE':
            raise ValueError('위임을 먼저 활성화하세요.')
        follow.decide(db,engine,dict(req,actor='대표'),now())
        return
    if action in night.COMMANDS:
        if state!='ACTIVE' and action not in ('cancel','stopdaily','ack'):
            raise ValueError('위임을 먼저 활성화하세요.')
        night.change(db,folder,req,rev,VERSION,night.instant())
        if action in ('cancel','stopdaily'):
            runtime.interrupt(db,'CANCELLED',runtime.utc(),cancelled_only=True)
    elif (state,action) in STEPS:
        state=STEPS[state,action]
        if action=='pause':
            runtime.interrupt(db,'PAUSED',runtime.utc())
        elif action=='resume':
            runtime.resume(db,runtime.utc())
    else:
        raise ValueError('허용되지 않은 업무예요.')
    rev+=1
    db.execute('UPDATE employee SET state=?,rev=?,version=?',(state,rev,VERSION))
    db.execute('INSERT INTO events VALUES(?,?,?,?)',(rev,action,now(),VERSION))

def snapshot(db,selected=None):
    state,rev=db.execute('SELECT state,rev FROM employee').fetchone()
    jobs=[]
    for row in db.execute(VERIFIED_JOBS+' ORDER BY j.rowid DESC'):
        try:
            lines=checked_report(row)['lines']
            jobs.append(dict(id=row['id'],period=row['period'],mode=row['mode'],stamp=row['stamp'],
                         count=len(lines),open=sum(l['status'] not in ('RECONCILED','EMPTY') for l in lines)))
        except ValueError:
            jobs.append(dict(id=row['id'],damaged=True))
    return dict(night=night.summary(db,sys.modules[__name__]),state=state,rev=rev,version=VERSION,jobs=jobs,
                selected=selected,events=[dict(e) for e in db.execute(
                'SELECT action,stamp FROM events ORDER BY rev DESC LIMIT 8')])

def transact(folder,req,*,session=None,clock=runtime.utc):
    if session is not None:
        import office
        return office.handle(sys.modules[__name__],folder,session,req,clock)
    action=req.get('action')
    engine=sys.modules[__name__]
    selected=None
    with closing(connect(folder)) as db:
        with db:
            db.execute('BEGIN')
            if db.execute('SELECT space FROM runtime_binding').fetchone()[0]!='local':
                raise policy.Problem(403,'SESSION_REQUIRED')
            if needs_update(db):
                db.rollback()
                db.execute('BEGIN IMMEDIATE')
                reconcile_version(db)
            if action=='read':
                return read_job(db,req.get('id'))
            if action in ('state','wake') and not db.total_changes:
                return snapshot(db)
        if action=='run':
            selected=runtime.manual(engine,folder,req,connection=db)
        elif action not in ('state','wake'):
            if action=='test':
                preflight()
            with db:
                db.execute('BEGIN IMMEDIATE')
                update(db,folder,req)
        with db:
            db.execute('BEGIN')
            return snapshot(db,selected)


def start_worker(folder):
    if folder!=HOME:
        return
    with closing(connect(folder)) as db:
        if not db.execute("""SELECT 1 FROM employee WHERE state='ACTIVE' AND version=?
            AND (EXISTS(SELECT 1 FROM recurrence) OR EXISTS(SELECT 1 FROM queue WHERE status='pending'))""",(VERSION,)).fetchone():
            return
    subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--night'],
        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))


def worker():
    # Hold one byte in a separate file. Windows releases the lock on process exit.
    import msvcrt
    HOME.mkdir(parents=True,exist_ok=True)
    with (HOME/'worker.lock').open('a+b') as f:
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            return
        while True:
            try:
                if not night.tick(sys.modules[__name__],HOME):
                    return
            except sqlite3.OperationalError:
                time.sleep(5)
                continue
            time.sleep(5)


def server(folder=HOME,*,portal=None):
    template=(moa.HERE/'review.html').read_text(encoding='utf8')
    if portal is not None:
        page=portal.page(template)
        token=portal.initial
    else:
        token=secrets.token_urlsafe(32)
        catalog=json.loads(moa.INPUT.with_name('catalog.json').read_text(encoding='utf8'))
        data=moa.load()
        payload=moa.encode(dict(period=data['period'],cases=moa.review(data),catalog=catalog,
                                local=True,sample=SAMPLE)).replace('<',r'\u003c')
        page=template.replace('/*STYLE*/',(moa.HERE/'square.css').read_text(encoding='utf8'))
        scripts='\n'.join((moa.HERE/f).read_text(encoding='utf8') for f in ['square.js','morning.js','follow.js','local.js'])
        page=page.replace('/*PAYLOAD*/',payload).replace('/*APP*/',scripts).encode()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def reply(self,status,body=b'',mime='application/json'):
            self.send_response(status)
            self.send_header('Content-Type',mime)
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get('Host')!=host or self.path!='/':
                return self.reply(404)
            self.reply(200,page,'text/html; charset=utf-8')

        def do_POST(self):
            if (self.path!='/local' or self.headers.get('Host')!=host or
                self.headers.get('Origin')!='http://'+host or
                self.headers.get('Content-Type')!='application/json' or
                self.headers.get('Transfer-Encoding') or
                any(len(self.headers.get_all(k,[]))!=1 for k in
                    ('Host','Origin','Content-Type','Content-Length','X-Smax'))):
                return self.reply(403)
            presented=self.headers.get('X-Smax','')
            if ((portal is None and not secrets.compare_digest(presented.encode(),token.encode()))
                    or (portal is not None and not portal.accepts(presented))):
                return self.reply(403)
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=1000000:
                    return self.reply(413)
                def unique(pairs):
                    if len(dict(pairs))!=len(pairs):
                        raise policy.Problem(400,'DUPLICATE_FIELD')
                    return dict(pairs)
                def invalid(_):
                    raise policy.Problem(400,'INVALID_NUMBER')
                req=json.loads(self.rfile.read(size),object_pairs_hook=unique,parse_constant=invalid)
                if not isinstance(req,dict):
                    return self.reply(400)
                result=portal.invoke(presented,req) if portal else transact(folder,req)
                if portal is None and req.get('action') in ('schedule','resume','retry','wake'):
                    start_worker(folder)
            except policy.Problem as exc:
                return self.reply(exc.status,moa.encode(exc.public()).encode())
            except (TypeError,KeyError,csv.Error,UnicodeError,json.JSONDecodeError,RecursionError):
                return self.reply(400,moa.encode(dict(error='입력 형식을 확인하세요.')).encode())
            except ValueError as exc:
                if portal is not None:
                    return self.reply(409,moa.encode(policy.Problem(409,'RECHECK').public()).encode())
                return self.reply(409,moa.encode(dict(error=str(exc))).encode())
            except (OSError,sqlite3.Error):
                return self.reply(503,moa.encode(policy.Problem(503,'STORAGE').public()).encode())
            self.reply(200,moa.encode(result).encode())
    http=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    host='127.0.0.1:'+str(http.server_port)
    return http,'http://'+host+'/#key='+token


if __name__=='__main__':
    if '--night' in sys.argv:
        worker()
        sys.exit()
    start_worker(HOME)
    http,url=server()
    print('SMAX Square | Closing this window stops the UI only. Pause Moa to stop scheduled work. Data:', HOME)
    if not webbrowser.open(url):
        print('Open locally:',url)
    try:
        http.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        http.server_close()
