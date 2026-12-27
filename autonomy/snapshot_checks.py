"""Semantic checks of synthetic Studio evidence. Does not repair source data."""
from datetime import date, timedelta

import bora
import closings
import follow
import industry
import local
import policy


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def cases_and_jobs(db):
    """Match every amount to a verified original and every head to its history."""
    jobs,proofs={},{}
    for key, in db.execute('SELECT id FROM jobs ORDER BY id'):
        doc=local.read_job(db,key)
        jobs[key]=policy.digest(doc)
        for line in doc['lines']:
            reference=key,doc['period'],follow.scope(doc['mode']),line['order'],line['line']
            require(reference not in proofs,'Duplicate review line')
            proofs[reference]=line['difference']
    cases={r['id']:dict(r) for r in db.execute('SELECT * FROM cases ORDER BY id')}
    events=[]
    heads={}
    watching=set()
    for row in db.execute('SELECT * FROM case_log ORDER BY id'):
        cid=row['cid']
        require(cid in cases,'Missing case')
        case=cases[cid]
        prior=heads.get(cid)
        require(row['revision']==(prior['revision']+1 if prior else 1),'Case history gap')
        require(prior is not None or row['job']==case['base'],'Wrong opening review')
        proof=row['job'],case['period'],case['scope'],case['po'],case['ref']
        require(proof in proofs and row['amount']==proofs[proof],'Case amount mismatch')
        require(row['phase'] in ('OPEN','ACK','TRACKING','CLOSED'),'Unknown case phase')
        if row['phase']=='TRACKING':
            watching.add(cid)
        if row['phase']=='CLOSED':
            require(cid in watching and row['amount']==0 and row['reason']=='PROVEN',
                    'Unconfirmed closing')
        heads[cid]=row
        events.append(row)
    require(set(cases)==set(heads),'Missing case history')
    for cid,case in cases.items():
        last=heads[cid]
        require(last['job']==case['latest'] and case['watching']==int(cid in watching)
                and all(last[k]==case[k] for k in ('phase','reason','amount','revision')),
                'Case summary mismatch')
    return jobs,cases,events


def counts(rows):
    return dict(total=len(rows),pending=sum(r['phase']=='OPEN' for r in rows),
                closed=sum(r['phase']=='CLOSED' for r in rows),
                tracking=sum(r['phase'] in ('TRACKING','ACK') for r in rows))


def closings_and_carry(db,events):
    """Reconstruct each original or amendment as of its own high-water mark."""
    outputs={i:(job,stamp) for i,job,stamp in db.execute(
             'SELECT run_id,job_id,digest FROM run_output')}
    heads={}
    prior={}
    seals={}
    carry={}
    gaps={}
    index=0
    for row in db.execute('SELECT * FROM day_close ORDER BY id'):
        doc=closings.decode(row)
        day=doc['day']
        seq,parent=prior.get(day,(0,None))
        require(doc['revision']==seq+1 and doc['prior_close']==parent and
                doc['kind']==('AMENDMENT' if parent else 'ORIGINAL'),'Closing sequence')
        while index<len(events) and events[index]['id']<=doc['cutoff']:
            event=events[index]
            heads[event['cid']]=dict(id=event['cid'],revision=event['revision'],latest=event['job'],
                          phase=event['phase'],reason=event['reason'],amount=event['amount'])
            index+=1
        require(doc['cutoff']==(events[index-1]['id'] if index else 0),'Closing cutoff')
        rows=[heads[key] for key in sorted(heads)]
        require(doc['cases']==rows and all(doc['counts'][k]==n for k,n in counts(rows).items()),
                'Closing summary mismatch')
        for run in doc['runs']:
            if run['job_id'] is not None:
                require(outputs.get(run['id'])==(run['job_id'],run['digest']),'Closing review mismatch')
        require(policy.digest([rows,doc['runs'],doc['gaps'],doc['branch'],doc['minutes'],
                               doc['counts']])==row['basis'],'Closing basis mismatch')
        expected=[r['id'] for r in rows if r['phase']!='CLOSED']
        require(doc['carry_ids']==expected and doc['partial']==bool(doc['gaps']),'Closing carry error')
        due=(date.fromisoformat(day)+timedelta(days=1)).isoformat()
        carry[due]=[(due,key,row['id']) for key in expected]
        gaps[due]=[(due,key,row['id']) for key in doc['gaps']]
        prior[day]=seq+1,row['id']
        seals[str(row['id'])]=row['digest']
    for sql,expected in (('SELECT day,case_id,close_id FROM carry WHERE active=1',carry),
                         ('SELECT day,subject,close_id FROM carry_gap WHERE active=1',gaps)):
        require(sorted(tuple(r) for r in db.execute(sql))==
                sorted(item for values in expected.values() for item in values),'Carry mismatch')
    return seals


def history(db):
    try:
        jobs,cases,events=cases_and_jobs(db)
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        seals=closings_and_carry(db,events) if 'day_close' in tables else {}
        reports={}
        if 'industry_report' in tables:
            for row in db.execute('SELECT * FROM industry_report ORDER BY id'):
                reports[str(row['id'])]=industry.decode(row)['digest']
        originals={}
        for cohort in ('observed','Q00'):
            originals[cohort]=policy.digest(bora.originals(db,cohort))
        return dict(format=2,jobs=jobs,case_events=len(events),cases=policy.digest([list(r) for r in events]),
                    counts=counts(list(cases.values())),case_heads=policy.digest(list(cases.values())),
                    closes=seals,industry=reports,originals=originals)
    except (KeyError,TypeError,AttributeError,OverflowError,RecursionError):
        raise ValueError('Invalid synthetic history') from None
