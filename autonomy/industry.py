"""Small typed workflows for generated fixtures. No live file, network or tool adapters."""
from datetime import date, datetime, timedelta
from itertools import combinations
import json

import moa
import policy
import runtime

ACTIONS={'industry.list':set(),'industry.check':{'scenario'},'industry.read':{'id'}}
SCHEMA="""
CREATE TABLE IF NOT EXISTS industry_report(
 id INTEGER PRIMARY KEY, scenario TEXT NOT NULL, workflow TEXT NOT NULL, source_digest TEXT NOT NULL,
 body TEXT NOT NULL, digest TEXT NOT NULL, at_utc TEXT NOT NULL,
 UNIQUE(workflow,source_digest));
CREATE TRIGGER IF NOT EXISTS industry_no_update BEFORE UPDATE ON industry_report
 BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS industry_no_delete BEFORE DELETE ON industry_report
 BEGIN SELECT RAISE(ABORT,'append only'); END;
"""
REVISION='fixture-1'
# All IDs and times below refer exclusively to artificial ledgers.
MENU={
 'short':('shop','buyer','품절 예상'), 'budget':('shop','buyer','예산 초과'),
 'no_stock':('shop','buyer','실사표 미도착'), 'price':('shop','buyer','단가 변경'),
 'item':('shop','promotion','검증 상품'), 'unproven':('shop','promotion','설명 근거 소실'),
 'double':('store','schedule','예약 충돌'), 'boundary':('store','schedule','이어지는 예약'),
 'no_zone':('store','schedule','시간대 미상'), 'missing':('store','branch','마감 누락'),
 'zero':('store','branch','정상 0건'), 'late':('store','branch','마감일 불일치'),
 'quote':('office','quotes','견적 미회신'), 'conflict':('office','quotes','거래처 불일치'),
 'expires':('office','document','만료 임박'), 'unknown':('office','document','기한 미상'),
 'field':('office','quality','필수 항목 누락'), 'complete':('office','quality','항목 충족')}
ROLES={'buyer':'루키','promotion':'두리','schedule':'토리','branch':'판다',
       'quotes':'쿠키','document':'올리','quality':'핀'}


def install(db):
    db.executescript('BEGIN IMMEDIATE;'+SCHEMA+'COMMIT;')


def fixture(key):
    if not isinstance(key,str) or key not in MENU:
        raise policy.Problem(422,'SYNTHETIC_ONLY')
    group,kind,title=MENU[key]
    if kind=='buyer':
        source=dict(id='W03',sku='DEMO-A',on_hand=None if key=='no_stock' else 12,
             reserved=4,confirmed_inbound=5 if key=='budget' else 6,demand=18,
             unit_price_krw=33000 if key=='price' else 24000,quoted_price_krw=24000,
             min_purchase=1,budget_krw=100000)
    elif kind=='promotion':
        source=dict(id='P01',sku='DEMO-A',claim='라벤더색 노트 3권 묶음',
             approval=None if key=='unproven' else 'P01.1',
             proof=dict(id='P01.1',sku='DEMO-A',fact='라벤더색 노트 3권 묶음',verified=True))
    elif kind=='schedule':
        source=dict(id='S07',bookings=[
           dict(id='R1',staff='T2',start='2026-12-26T11:00+09:00',end='2026-12-26T12:00+09:00'),
           dict(id='R2',staff='T2',start={'boundary':'2026-12-26T03:00Z',
                  'no_zone':'2026-12-26T11:30'}.get(key,'2026-12-26T02:30Z'),end='2026-12-26T04:00Z'),
           dict(id='R3',staff='T1',start='2026-12-26T11:00+09:00',end='2026-12-26T12:30+09:00')])
    elif kind=='branch':
        source=dict(id='D01',day='2026-12-26',expected=['A','B'],
               entries=[dict(id='Z01',branch='A',day='2026-12-26',sales=[4500,11000])]+
                   ([] if key=='missing' else [dict(id='Z02',branch='B',
                    day='2026-12-25' if key=='late' else '2026-12-26',sales=[])]))
    elif kind=='quotes':
        source=dict(id='Q00',quotes=[dict(id='Q1',buyer='B1'),dict(id='Q2',buyer='B2')],
             responses=[dict(id='T21',quote='Q1',buyer='B1' if key=='quote' else 'B2')])
    elif kind=='document':
        source=dict(id='F00',today='2026-12-26',items=[dict(id='F1',expires='2026-12-31'),
               dict(id='F2',expires='2027-02-08' if key=='expires' else None)])
    else:
        source=dict(id='I00',required=['sku','unit','weight_g'],
            items=[dict(id='I1',sku='DEMO-B',unit='ea',weight_g=15),
                   dict(id='I2',sku='DEMO-C',unit='' if key=='field' else 'ea',weight_g=20)])
    return dict(synthetic=True,group=group,workflow=kind,version=REVISION,source=source)


def amount(value,minimum=0):
    if type(value) is not int or not minimum<=value<=999_999_999:
        raise ValueError('INVALID_NUMBER')
    return value


def inventory(source):
    values=[source.get(k) for k in ('on_hand','reserved','confirmed_inbound','demand')]
    if None in values:
        return None,None
    count,held,inbound,goal=map(amount,values)
    if held>count:
        raise ValueError('RESERVATIONS_EXCEED_STOCK')
    free=count-held+inbound
    return free,max(0,goal-free)


def estimate(n,price,budget):
    if type(n) is not int or not 0<=n<=999_999_999:
        raise ValueError('INVALID_QUANTITY')
    price=amount(price,1)
    cap=amount(budget)
    cost=n*price
    if cost>moa.LIMIT:
        raise ValueError('AMOUNT_LIMIT')
    possible=min(n,cap//price)
    return dict(requested=n,draft_krw=cost,within_budget=cost<=cap,alternative=possible,
                alternative_krw=possible*price,uncovered=n-possible)


def unique(rows):
    if not isinstance(rows,list) or len(rows)>100:
        raise ValueError('ROWS_LIMIT')
    names=[policy.identifier(r['id']) for r in rows]
    if len(names)!=len(set(names)):
        raise ValueError('DUPLICATE_ROW')
    return rows


def buyer(s):
    free,need=inventory(s)
    if free is None:
        return 'WAITING_SOURCE','STOCK_UNKNOWN',{}
    info=dict(available=free,shortage=need)
    if not need:
        return 'NO_DRAFT','SUFFICIENT',info
    if s['unit_price_krw']!=s['quoted_price_krw']:
        return 'HOLD','PRICE_CHANGED',info
    n=max(need,amount(s['min_purchase'],1))
    plan=estimate(n,s['unit_price_krw'],s['budget_krw'])
    if plan['alternative']<s['min_purchase']:
        plan.update(alternative=0,alternative_krw=0)
    plan['uncovered']=max(0,need-plan['alternative'])
    info.update(plan)
    if not plan['within_budget']:
        return 'HOLD','BUDGET_REVIEW',info
    return 'DRAFT_REVIEW','SUPPLY_UNCONFIRMED',info


def promotion(s):
    proof=s.get('proof')
    if (not proof or not s.get('approval') or s['approval']!=proof['id'] or
            proof['verified'] is not True or s['sku']!=proof['sku'] or
            not s['claim'] or s['claim']!=proof['fact']):
        return 'HOLD','PROOF_MISSING',{}
    return 'DRAFT_REVIEW','APPROVED_FACT',dict(draft=s['claim'],proof=s['approval'])


def schedule(s):
    periods=[]
    for r in unique(s['bookings']):
        start,end=(datetime.fromisoformat(r[k]) for k in ('start','end'))
        if not start.tzinfo or not end.tzinfo or not r.get('staff'):
            return 'HOLD','TIME_OR_PERSON_UNKNOWN',dict(row=r['id'])
        if end<=start:
            return 'HOLD','INVALID_PERIOD',dict(row=r['id'])
        periods.append((r['staff'],start,end,r['id']))
    conflicts=sorted([sorted([a[3],b[3]]) for a,b in combinations(periods,2)
                      if a[0]==b[0] and max(a[1],b[1])<min(a[2],b[2])])
    return (('HOLD','OVERLAP') if conflicts else ('CHECKED','NO_OVERLAP'))+(dict(conflicts=conflicts),)


def branch(s):
    day=date.fromisoformat(s['day'])
    expected=set(s['expected'])
    if not expected or len(expected)!=len(s['expected']):
        raise ValueError('BAD_SCOPE')
    totals={}
    seen=set()
    for r in unique(s['entries']):
        if r['branch'] not in expected or r['branch'] in seen or date.fromisoformat(r['day'])!=day:
            return 'HOLD','PERIOD_OR_BRANCH',dict(row=r['id'],total_krw=None)
        seen.add(r['branch'])
        if r['sales'] is not None:
            if not isinstance(r['sales'],list) or len(r['sales'])>100:
                raise ValueError('ROWS_LIMIT')
            totals[r['branch']]=sum(map(amount,r['sales']))
    missing=sorted(expected-set(totals))
    info=dict(partial_by_branch=totals,missing=missing,total_krw=None if missing else sum(totals.values()))
    return (('WAITING_SOURCE','MISSING_BRANCH') if missing else ('CHECKED','COMPLETE'))+(info,)


def quotes(s):
    by_id={r['id']:policy.identifier(r['buyer']) for r in unique(s['quotes'])}
    answered=set()
    for r in unique(s['responses']):
        if r['quote'] not in by_id or by_id[r['quote']]!=r['buyer']:
            return 'HOLD','BUYER_CONFLICT',dict(row=r['id'],quote=r['quote'])
        answered.add(r['quote'])
    return 'CHECKED','RESPONSES_CHECKED',dict(unanswered=sorted(set(by_id)-answered))


def document(s):
    day=date.fromisoformat(s['today'])
    upcoming=[]
    unknown=[]
    for r in unique(s['items']):
        try:
            end=date.fromisoformat(r['expires'])
            if end.isoformat()!=r['expires']:
                raise ValueError()
        except (ValueError,TypeError,KeyError):
            unknown.append(r['id'])
        else:
            if end<=day+timedelta(days=14):
                upcoming.append(dict(id=r['id'],days=(end-day).days))
    info=dict(upcoming=upcoming,unknown=unknown)
    return (('HOLD','EXPIRY_UNKNOWN') if unknown else ('CHECKED','NEXT_14_DAYS'))+(info,)


def quality(s):
    if s.get('required')!=['sku','unit','weight_g']:
        raise ValueError('WRONG_SCHEMA')
    items=unique(s['items'])
    skus=set()
    defects=[]
    for r in items:
        for field in s['required']:
            v=r.get(field)
            valid=(type(v) is int and v>0) if field=='weight_g' else (isinstance(v,str) and v.strip())
            if not valid:
                defects.append(dict(row=r['id'],field=field))
        if r.get('sku') in skus:
            defects.append(dict(row=r['id'],field='duplicate_sku'))
        skus.add(r.get('sku'))
    return (('HOLD','FIELD_DEFECT') if defects else ('CHECKED','COMPLETE'))+(dict(defects=defects),)


WORKFLOWS={fn.__name__:fn for fn in (buyer,promotion,schedule,branch,quotes,document,quality)}


def run(data):
    """No scenario name reaches the calculators. Use only the internal schema."""
    kind=data['workflow']
    if (data.get('synthetic') is not True or data.get('version')!=REVISION or
            kind not in WORKFLOWS or not isinstance(data.get('source'),dict)):
        raise policy.Problem(422,'SYNTHETIC_ONLY')
    try:
        state,reason,result=WORKFLOWS[kind](data['source'])
    except (KeyError,ValueError,TypeError,OverflowError):
        state,reason,result='HOLD','INVALID_EVIDENCE',{}
    return dict(workflow=kind,role=ROLES[kind],version=REVISION,source=data['source'],
                state=state,reason=reason,result=result,external_actions=0)


def decode(row):
    if not row:
        raise policy.Problem(403,'SCOPE_DENIED')
    try:
        doc=json.loads(row['body'])
        if (policy.digest(doc)!=row['digest'] or doc['workflow']!=row['workflow'] or
                doc['scenario']!=row['scenario'] or doc['at_utc']!=row['at_utc'] or
                doc['source_digest']!=row['source_digest']):
            raise ValueError()
    except (TypeError,ValueError,KeyError):
        raise policy.Problem(409,'CORRUPT_INDUSTRY') from None
    return dict(doc,id=row['id'],digest=row['digest'])


def query(db,cmd,at):
    if cmd.action=='industry.read':
        key=policy.strict_int(cmd.req.get('id'),1)
        return decode(db.execute('SELECT * FROM industry_report WHERE id=?',(key,)).fetchone())
    items=[dict(key=k,group=g,workflow=w,role=ROLES[w],title=t) for k,(g,w,t) in MENU.items()]
    history=[]
    for row in db.execute('SELECT * FROM industry_report ORDER BY id DESC LIMIT 25'):
        doc=decode(row)
        history.append({k:doc[k] for k in ('id','scenario','role','state','reason','at_utc')})
    return dict(items=items,history=history,version=REVISION)


def prepare(db,cmd,at):
    data=fixture(cmd.req.get('scenario'))
    return policy.digest([cmd.session.workspace,data]),run(data)


def action(db,cmd,engine,at,preparation):
    # A manual, bounded fixture run never grants a background capability.
    cmd.check_employee(db.execute('SELECT rev FROM employee').fetchone()[0])
    key=cmd.req['scenario']
    source_digest,doc=preparation
    data=fixture(key)
    if (source_digest!=policy.digest([cmd.session.workspace,data]) or doc['source']!=data['source']
            or doc['version']!=REVISION or doc['workflow']!=data['workflow']):
        raise policy.Problem(409,'SOURCE_CHANGED')
    row=db.execute('SELECT * FROM industry_report WHERE workflow=? AND source_digest=?',
                   (data['workflow'],source_digest)).fetchone()
    if row:
        return dict(id=decode(row)['id'],reused=True)
    report=dict(doc,source_digest=source_digest,scenario=key,at_utc=runtime.iso(at))
    rid=db.execute("""INSERT INTO industry_report(scenario,workflow,source_digest,body,digest,at_utc)
              VALUES(?,?,?,?,?,?)""",(key,doc['workflow'],source_digest,moa.encode(report),
                                      policy.digest(report),report['at_utc'])).lastrowid
    policy.log(db,cmd.session,cmd.action,rid,1,'SYNTHETIC_TEST',at)
    return dict(id=rid,reused=False)
