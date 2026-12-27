"""Offline synthetic reconciliation. No network or payment adapters."""
from pathlib import Path
from contextlib import closing
import sqlite3, json, hashlib, tempfile, os, webbrowser, sys
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
INPUT = HERE.parent / 'docs/autonomy/examples/input.json'
SOURCES = ('orders','receipts','invoices')
LIMIT = 2**53 - 1


def load():
    if INPUT.resolve() != INPUT or INPUT.is_symlink():
        raise ValueError('Unexpected example path')
    return json.loads(INPUT.read_text(encoding='utf8'))


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def key(row):
    return row.get('order', row.get('id')), row.get('line')


def number(x):
    return type(x) is int and 0 < x <= LIMIT


def index(source, rows):
    table, conflicts = {}, set()
    for row in rows or []:
        if not all(isinstance(i,str) and i.strip() for i in (*key(row),row.get('id'))):
            raise ValueError('Invalid document identity')
        ref = key(row) if source == 'orders' else row['id']
        if ref in table and encode(table[ref]) != encode(row):
            conflicts.add(ref)
        table[ref] = row
    return table, conflicts


def reconcile(snapshot, prior, tables, conflicts, order, previous):
    ref = key(order)
    case = dict(order=ref[0], line=ref[1], sku=order.get('sku'), price=order.get('unit_price'),
                ordered=order.get('qty'), net=None, due=None, bill=None, difference=None,
                proof=[], changed=[], remaining=None, history=previous['history'][:] if previous else [])
    def finish(status):
        case['status']=status
        case['history'].append(status)
        return case

    changes = set()
    for source in SOURCES:
        current = tables[source]
        if source != 'orders':
            case['proof'].extend(dict(r, source=source) for r in snapshot[source] or [] if key(r)==ref)
        if prior and snapshot[source] is not None:
            for i, old in prior[source].items():
                new = current.get(i)
                if ref in (key(old),key(new or {})) and encode(old)!=encode(new):
                    case['changed'].append(old['id'])
                    changes.add('rewrite' if new else 'cancel' if 'credits' in old else 'lost')
    if any(conflicts.values()):
        return finish('HOLD_CONFLICT')
    if any(key(r) not in tables['orders'] for name in SOURCES[1:] for r in tables[name].values()):
        return finish('HOLD_REFERENCE')
    if order.get('currency')!='KRW' or order.get('unit')!='EA':
        return finish('HOLD_UNIT')
    if not order.get('sku') or not number(case['price']) or not number(case['ordered']):
        return finish('INVALID')

    for name, link in [('receipts','returns'),('invoices','credits')]:
        if snapshot[name] is None:
            continue
        rows = tables[name]
        applied, qty = {}, 0
        for r in rows.values():
            if key(r)!=ref:
                continue
            if r.get('unit')!='EA' or r.get('currency','KRW')!='KRW':
                return finish('HOLD_UNIT')
            if not number(r.get('qty')) or not number(r.get('unit_price')):
                return finish('INVALID')
            if r.get('sku')!=order['sku'] or r['unit_price']!=case['price'] or ('credits' if link=='returns' else 'returns') in r:
                return finish('HOLD_REFERENCE')
            if link in r:
                target = r[link]
                parent = rows.get(target) if isinstance(target,str) else None
                if not parent or key(parent)!=ref or link in parent or not number(parent.get('qty')):
                    return finish('HOLD_REFERENCE')
                applied[target]=applied.get(target,0)+r['qty']
                if applied[target]>parent['qty']:
                    return finish('HOLD_REFERENCE')
                qty-=r['qty']
            else:
                qty+=r['qty']
        if qty*case['price']>LIMIT:
            return finish('INVALID')
        if name=='receipts':
            case.update(net=qty, remaining=case['ordered']-qty, due=qty*case['price'])
        else:
            case.update(bill=qty*case['price'])
    if None in (case['due'],case['bill']):
        return finish('WAITING_SOURCE')
    delta=case['bill']-case['due']
    case['difference']=delta
    if 'rewrite' in changes:
        return finish('HOLD_REVISION')
    if 'lost' in changes:
        return finish('HOLD_EVIDENCE')
    if 'cancel' in changes:
        return finish('REOPENED' if previous and previous['status']=='RECONCILED' else 'HOLD_EVIDENCE')
    if previous and previous['status'] in ('HOLD_REVISION','HOLD_EVIDENCE'):
        return finish(previous['status'])
    if case['remaining']<0:
        return finish('HOLD_QUANTITY')
    if delta:
        return finish('WAIT_CREDIT' if delta>0 else 'CHECK_SHORT')
    if not case['bill']:
        return finish('EMPTY')
    if previous:
        if previous['status']=='RECONCILED':
            return finish('RECONCILED')
        new = [r for i,r in tables['invoices'].items() if key(r)==ref and i not in prior['invoices']]
        if not (previous['status'] in ('WAIT_CREDIT','REOPENED') and new and
                all(r.get('credits') in prior['invoices'] for r in new) and
                previous['net']==case['net'] and
                sum(r['qty']*r['unit_price'] for r in new)==previous['difference']):
            return finish('HOLD_EVIDENCE')
    return finish('RECONCILED')


def review(data):
    if data.get('synthetic') is not True or data.get('workspace')!='DEMO':
        raise ValueError('DEMO only')
    return calculate(data['snapshots'])


def calculate(snapshots):
    results, seen = [], {}
    for batch in snapshots:
        name, parent = batch['id'],batch['previous']
        if name in seen:
            if seen[name][0]!=encode(batch):
                raise ValueError('Conflicting snapshot')
            continue
        old, cases = None, {}
        if parent is not None:
            if parent not in seen or batch['revision']!=seen[parent][1]+1:
                raise ValueError('Broken revision chain')
            _,_,old,cases=seen[parent]
        elif seen or batch['revision']!=1:
            raise ValueError('Invalid base')
        tables, conflicts = {}, {}
        for source in SOURCES:
            tables[source], conflicts[source]=index(source,batch[source])
        if not tables['orders'] or old and old['orders'].keys()-tables['orders'].keys():
            raise ValueError('Missing order lines')
        lines = {k:reconcile(batch,old,tables,conflicts,o,cases.get(k)) for k,o in tables['orders'].items()}
        seen[name]=(encode(batch),batch['revision'],tables,lines)
        results.append(dict(id=name,previous=parent,revision=batch['revision'],lines=list(lines.values())))
    return results


def atomic(folder,name,raw):
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as f:
        f.write(raw)
    tmp=Path(f.name)
    try:
        if tmp.read_bytes()!=raw:
            raise ValueError('Write mismatch')
        os.replace(tmp, folder/name)
    finally:
        tmp.unlink(missing_ok=True)


def artifacts(data, report):
    lines=[dict(snapshot=b['id'],**l) for b in report for l in b['lines']]
    return {'review.json':report,
            'open.json':[l for l in lines if l['status'] not in ('RECONCILED','EMPTY')],
            'proof.json':{b['id']:{k:b[k] for k in SOURCES} for b in data['snapshots']}}


def verify(folder):
    receipt=json.loads((folder/'receipt.json').read_bytes())
    if not isinstance(receipt,dict) or not isinstance(receipt.get('run'),str):
        raise ValueError('Missing review identity')
    with closing(sqlite3.connect((folder/'demo.db').absolute().as_uri()+'?mode=ro',uri=True)) as db:
        row=db.execute('SELECT input,result,created FROM runs WHERE id=?',(receipt['run'],)).fetchone()
    if not row:
        raise ValueError('Unknown review identity')
    data, result, stamp=row
    report=json.loads(result)
    if digest(data.encode())!=receipt['run']:
        raise ValueError('Input mismatch')
    source=json.loads(data)
    objects=artifacts(source,report)
    if (not isinstance(receipt.get('files'),dict) or set(receipt['files'])!=set(objects)
            or encode(receipt)!=encode(dict(run=receipt['run'],workspace=source['workspace'],
                period=source['period'],payments=0,created=stamp,files=receipt['files']))):
        raise ValueError('Receipt metadata mismatch')
    for name, obj in objects.items():
        raw=(folder/name).read_bytes()
        if digest(raw)!=receipt['files'][name] or raw!=encode(obj).encode():
            raise ValueError('Artifact mismatch: '+name)
    return report


def save(folder,data):
    report=review(data)
    raw=encode(data)
    run=digest(raw.encode())
    # Recalculate from the raw ledger, independent of the indexed totals.
    for b in report:
        for line in b['lines']:
            if line['difference'] is None:
                continue
            doc={ (r['source'],r['id']):r for r in line['proof'] }
            amount=sum(r['qty']*r['unit_price']*
                       (1 if r['source']=='invoices' else -1)*
                       (-1 if 'credits' in r or 'returns' in r else 1) for r in doc.values())
            if amount!=line['difference']:
                raise ValueError('Cross check failed')
    with closing(sqlite3.connect(folder/'demo.db')) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,input TEXT,result TEXT,created TEXT)')
        db.execute('INSERT OR IGNORE INTO runs VALUES(?,?,?,?)',(run,raw,encode(report),datetime.now(timezone.utc).isoformat()))
        result,stamp=db.execute('SELECT result,created FROM runs WHERE id=?',(run,)).fetchone()
        if result!=encode(report):
            raise ValueError('Stored result mismatch')
        files={}
        for name,obj in artifacts(data,report).items():
            content=encode(obj).encode()
            atomic(folder,name,content)
            files[name]=digest(content)
        receipt=dict(run=run,workspace=data['workspace'],period=data['period'],created=stamp,files=files,payments=0)
        atomic(folder,'receipt.json',encode(receipt).encode())
    return verify(folder)


if __name__=='__main__':
    folder=Path(tempfile.mkdtemp(prefix='SMAX-'))
    data=load()
    cases=save(folder,data)
    page=(HERE/'review.html').read_text(encoding='utf8')
    catalog=json.loads(INPUT.with_name('catalog.json').read_text(encoding='utf8'))
    page=page.replace('/*STYLE*/',(HERE/'square.css').read_text(encoding='utf8'))
    page=page.replace('/*APP*/',(HERE/'square.js').read_text(encoding='utf8'))
    embedded=encode(dict(period=data['period'],cases=cases,catalog=catalog)).replace('<',r'\u003c')
    atomic(folder,'index.html',page.replace('/*PAYLOAD*/',embedded).encode())
    url=(folder/'index.html').as_uri()
    print(url)
    if '--no-open' not in sys.argv:
        webbrowser.open(url)
