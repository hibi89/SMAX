"""Case tracking over verified, immutable job reports. One workspace per DB."""
from datetime import datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases(
 id INTEGER PRIMARY KEY, scope TEXT, period TEXT, po TEXT, ref TEXT,
 base TEXT, latest TEXT, seen REAL, phase TEXT, reason TEXT, amount INTEGER,
 watching INTEGER DEFAULT 0, revision INTEGER DEFAULT 0,
 UNIQUE(scope,period,po,ref));
CREATE TABLE IF NOT EXISTS case_log(
 id INTEGER PRIMARY KEY, cid INTEGER, revision INTEGER, stamp TEXT, actor TEXT,
 phase TEXT, reason TEXT, amount INTEGER, job TEXT, detail TEXT,
 UNIQUE(cid,revision));
CREATE TABLE IF NOT EXISTS manual_head(
 scope TEXT, period TEXT, fingerprint TEXT, job TEXT, PRIMARY KEY(scope,period));
"""
NORMAL = {'RECONCILED','EMPTY'}


def scope(mode):
    return 'demo' if mode in ('sample','demo') else 'file'


def keys(line):
    return {(r['source'],r['id']):r for r in line['proof']}


def classify(base, prior, new, was_closed):
    """Only additive, correctly linked credits against the original discrepancy can close."""
    original, before, after = map(keys,(base,prior,new))
    changed = [k[1] for k,r in original.items() if k in after and after[k]!=r]
    missing = [k[1] for k in original if k not in after]
    if changed or any(base[f]!=new[f] for f in ('sku','price','ordered')):
        return 'HOLD_REVISION', '원전표 변경 · '+', '.join(changed or [base['order']])
    if missing:
        return 'HOLD_EVIDENCE','근거 소실 · '+', '.join(missing)
    removed = [k[1] for k,r in before.items() if 'credits' in r and after.get(k)!=r]
    if removed:
        return 'REOPENED' if was_closed else 'CREDIT_CHANGED','감액 취소 또는 변경 · '+', '.join(removed)
    added = [r for k,r in after.items() if k not in original]
    if any('credits' not in r or ('invoices',r['credits']) not in original for r in added):
        return 'HOLD_REVISION','감액 이외의 전표 추가 · '+', '.join(r['id'] for r in added)
    detail=', '.join(r['id']+' → '+r['credits'] for r in added)
    if (base['status']=='WAIT_CREDIT' and added and new['status']=='RECONCILED'
            and new['net']==base['net'] and new['difference']==0
            and sum(r['qty']*r['unit_price'] for r in added)==base['difference']):
        return 'PROVEN',detail
    if was_closed:
        return 'REOPENED','해소 근거 변경 · '+detail
    if new['difference']==0:
        return 'HOLD_EVIDENCE','연결된 감액 증빙 부족'
    return new['status'],detail or '청구 차액 재확인'


def event(db,c,phase,reason,amount,job,stamp,detail,actor='모아',watching=None):
    rev=c['revision']+1
    db.execute("""UPDATE cases SET phase=?,reason=?,amount=?,latest=?,revision=?,
        watching=COALESCE(?,watching) WHERE id=?""",
        (phase,reason,amount,job,rev,watching,c['id']))
    db.execute("""INSERT INTO case_log(cid,revision,stamp,actor,phase,reason,amount,job,detail)
        VALUES(?,?,?,?,?,?,?,?,?)""",(c['id'],rev,stamp,actor,phase,reason,amount,job,detail))


def line_of(db,engine,job,c,cache):
    if job not in cache:
        cache[job]={(l['order'],l['line']):l for l in engine.read_job(db,job)['lines']}
    return cache[job][c['po'],c['ref']]


def observe(db,engine,report):
    job=report['id']
    stamp=report['created']
    seen=datetime.fromisoformat(report.get('due',stamp)).timestamp()
    cache={}
    if 'due' in report:
        identity=('sample' if scope(report['mode'])=='demo' else 'file',report['period'])
        # A catch-up booking is still recorded, but cannot undo the newer
        # cumulative snapshot or evict its verified deduplication head.
        manual=db.execute("""SELECT s.due_utc FROM manual_head h
            JOIN run_output o ON o.job_id=h.job JOIN run_slot s ON s.id=o.run_id
            WHERE h.scope=? AND h.period=?""",identity).fetchone()
        if manual and datetime.fromisoformat(manual[0]).timestamp()>seen:
            return
        db.execute('DELETE FROM manual_head WHERE scope=? AND period=?',identity)
    for line in report['lines']:
        ident=(scope(report['mode']),report['period'],line['order'],line['line'])
        c=db.execute('SELECT * FROM cases WHERE scope=? AND period=? AND po=? AND ref=?',ident).fetchone()
        if c is None:
            if line['status'] in NORMAL:
                continue
            cid=db.execute('INSERT INTO cases(scope,period,po,ref,base,seen) VALUES(?,?,?,?,?,?)',
                           (*ident,job,seen)).lastrowid
            event(db,dict(id=cid,revision=0),'OPEN',line['status'],line['difference'],job,stamp,
                  '최초 차액 · '+', '.join(r['id'] for r in line['proof']))
            continue
        if seen<c['seen']:
            continue  # late retries cannot undo a more recent submission
        db.execute('UPDATE cases SET seen=? WHERE id=?',(seen,c['id']))
        try:
            base=line_of(db,engine,c['base'],c,cache)
            prior=line_of(db,engine,c['latest'],c,cache)
        except (ValueError,KeyError,TypeError):
            if c['reason']!='DAMAGED':
                event(db,c,'OPEN','DAMAGED',None,c['latest'],stamp,'이전 검토본 검증 실패')
            continue
        if (keys(prior)==keys(line) and all(prior[x]==line[x] for x in ('ordered','price','sku'))):
            continue
        reason,detail=classify(base,prior,line,c['phase']=='CLOSED')
        if reason=='PROVEN' and c['watching']:
            phase='CLOSED'
        else:
            phase='OPEN'
            if c['phase']=='CLOSED':
                detail='사건 재개 · '+detail
        event(db,c,phase,reason,line['difference'],job,stamp,detail)


def decide(db,engine,req,stamp):
    c=db.execute("""SELECT c.* FROM cases c JOIN case_log l ON c.id=l.cid AND c.revision=l.revision
                    WHERE l.id=?""",(-req['id'],)).fetchone()
    if not c or c['phase'] not in ('OPEN','ACK'):
        raise ValueError('사건이 이미 바뀌었어요. 최신 근거를 확인하세요.')
    if req['action']=='ack':
        if c['phase']!='OPEN':
            raise ValueError('이미 확인한 사건이에요.')
        event(db,c,'ACK',c['reason'],c['amount'],c['latest'],stamp,'확인 완료 · 지급 및 해소 없음',req.get('actor','대표'))
        return
    cache={}
    for job in (c['base'],c['latest']):
        line_of(db,engine,job,c,cache)
    event(db,c,'TRACKING',c['reason'],c['amount'],c['latest'],stamp,'추가 증빙 확인 요청',req.get('actor','대표'),1)
    if c['reason']=='PROVEN':
        updated=db.execute('SELECT * FROM cases WHERE id=?',(c['id'],)).fetchone()
        event(db,updated,'CLOSED','PROVEN',0,c['latest'],stamp,'기존 감액 근거 재확인')


def summary(db):
    output=[]
    for row in db.execute("""SELECT c.*, -l.id AS token,l.stamp,l.detail FROM cases c JOIN case_log l
            ON c.id=l.cid AND c.revision=l.revision ORDER BY l.id DESC"""):
        item=dict(row)
        item['history']=[dict(r) for r in db.execute("""SELECT stamp,actor,phase,reason,amount,job,detail
            FROM case_log WHERE cid=? ORDER BY revision""",(row['id'],))]
        output.append(item)
    return output


def migrate(db,engine):
    # Only outstanding legacy alerts are eligible. Never infer approval from an old read receipt.
    for old in list(db.execute("""SELECT i.id AS alert_id,i.line,j.* FROM inbox i JOIN queue q ON i.slot=q.id
               JOIN jobs j ON j.id=q.job WHERE i.closed IS NULL AND i.line>=0 ORDER BY q.due""")):
        try:
            job=engine.read_job(db,old['id'])
            line=job['lines'][old['line']]
        except (ValueError,KeyError,IndexError):
            continue
        observe(db,engine,dict(job,lines=[line]))
        db.execute('UPDATE inbox SET closed=? WHERE id=?',(engine.now(),old['alert_id']))
