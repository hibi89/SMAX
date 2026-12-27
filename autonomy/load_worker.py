"""One disposable worker process for a SYS-07 batch, read via an isolated source tree.

The same probe and admission policy run for both implementations. No long-running
service, daemon, interactive prompts or pre-existing database is accepted.
"""
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from threading import local as thread_local, Thread, Event
from time import perf_counter_ns as timer, process_time_ns
from unittest.mock import patch
import json
import shutil
import sqlite3

import dispatch
import local

SEED=71007
MEMORY=1536*1024**2
DISK=2*1024**3
POLL=.025
TIMEOUT_NS=30_000_000_000
THREAD=thread_local()
CONNECT=sqlite3.connect
COMPUTE=local.compute


def guard(root):
    import psutil
    free_ram=psutil.virtual_memory().available
    disk=shutil.disk_usage(root).free
    if free_ram<MEMORY or disk<DISK:
        raise RuntimeError('RESOURCE_FLOOR')
    return free_ram,disk


def compute(*args,**kwargs):
    record=getattr(THREAD,'row',None)
    if record is None:
        return COMPUTE(*args,**kwargs)
    record['calls']+=1
    record['enter']=timer()
    try:
        return COMPUTE(*args,**kwargs)
    finally:
        record['leave']=timer()


class Traced(sqlite3.Connection):
    """Measure the context manager's transaction commit, not WAL bytes or fsync alone."""
    def __exit__(self,kind,value,traceback):
        r=getattr(THREAD,'row',None)
        publish=(r is not None and 'leave' in r and 'end' not in r and kind is None and
                 self.in_transaction and self.total_changes>0)
        if publish:
            r['before']=timer()
        result=super().__exit__(kind,value,traceback)
        if publish:
            r['end']=timer()
        return result


def connect(*args,**kwargs):
    return CONNECT(*args,factory=Traced,**kwargs)


class Samples:
    """Sample coordinator and its only measured child, plus any descendants."""
    def __init__(self,root):
        import psutil
        self.root=root
        self.child=psutil.Process()
        self.parent=self.child.parent()
        self.done=Event()
        self.problem=None
        self.samples=[]
        self.thread=Thread(target=self.watch)
        self.version=psutil.__version__

    def sample(self):
        ram,disk=guard(self.root)
        family=self.child.children(recursive=True)
        coordinator=self.parent.memory_info().rss
        worker=self.child.memory_info().rss
        below=sum(p.memory_info().rss for p in family)
        self.samples.append((timer(),coordinator,worker,below,len(family),ram,disk))

    def watch(self):
        try:
            while not self.done.wait(POLL):
                self.sample()
        except Exception as exc:
            self.problem=type(exc).__name__

    def __enter__(self):
        self.sample()
        self.io=self.child.io_counters()
        self.cpu=process_time_ns()
        self.thread.start()
        return self

    def __exit__(self,*failure):
        self.done.set()
        self.thread.join(timeout=3)
        self.cpu=process_time_ns()-self.cpu
        self.io_end=self.child.io_counters()
        self.sample()
        if self.problem or self.thread.is_alive():
            raise RuntimeError('INCOMPLETE_SAMPLES')

    def result(self):
        a=self.samples
        return dict(sample_n=len(a),sample_target_ms=int(1000*POLL),
            max_interval_ms=round(max(y[0]-x[0] for x,y in zip(a,a[1:]))/1e6,4),
            parent_peak=max(x[1] for x in a),worker_peak=max(x[2] for x in a),
            subtree_peak=max(x[2]+x[3] for x in a),combined_peak=max(sum(x[1:4]) for x in a),
            descendants=max(x[4] for x in a),min_free_ram=min(x[5] for x in a),
            min_free_disk=min(x[6] for x in a),cpu_ns=self.cpu,psutil=self.version,
            read_bytes=self.io_end.read_bytes-self.io.read_bytes,
            write_bytes=self.io_end.write_bytes-self.io.write_bytes)


def approve(folder):
    rev=0
    for action in ('hire','test','request','approve'):
        state=local.transact(folder,dict(action=action,version=local.VERSION,rev=rev))
        rev=state['rev']
    if state['state']!='ACTIVE':
        raise RuntimeError('APPROVAL_FAILED')
    return rev


def inputs(n,repeat,count):
    """Unique periods prevent a later same-month input from invalidating a prior report."""
    rng=Random(SEED+repeat)
    jobs=[]
    for index in range(count):
        role=index%n
        po='PO-%03d-%03d'%(role,index)
        period='%04d-%02d'%(2010+index//12,index%12+1)
        price=rng.randint(800,57000)
        text=local.SAMPLE.replace('P100',po).replace('24000',str(price))
        jobs.append(dict(key='j%03d'%index,workspace='w%02d'%role,
                         po=po,price=price,period=period,text=text,priority=rng.choice((1,2,2,2))))
    return jobs


def issue(job,folder,rev,claim,batch_start):
    start=timer()
    trace=dict(calls=0)
    THREAD.row=trace
    req=dict(action='run',version=local.VERSION,rev=rev,period=job['period'],mode='file',text=job['text'])
    try:
        result=local.transact(folder,req)
    finally:
        THREAD.row=None
    finish=timer()
    if trace['calls']!=1 or 'end' not in trace or not result.get('selected'):
        raise ValueError('MISSING_COMMIT_OBSERVATION')
    if not batch_start<=claim.taken<=start<=trace['enter']<=trace['leave']<=trace['before']<=trace['end']<=finish:
        raise ValueError('CLOCK_ORDER')
    return dict(key=job['key'],workspace=job['workspace'],priority=job['priority'],
                input_id=sha256(job['text'].encode('utf8')).hexdigest(),
                order=claim.generation,queue_ns=claim.taken-batch_start,
                startup_ns=start-claim.taken,claim_ns=trace['enter']-start,
                compute_ns=trace['leave']-trace['enter'],save_ns=trace['before']-trace['leave'],
                commit_ns=trace['end']-trace['before'],confirmed_ns=trace['end']-batch_start,
                elapsed_ns=finish-batch_start,worker_ns=finish-start,
                calls=trace['calls'],model_calls=0,selected=result['selected'],
                code='TIMEOUT' if finish-start>=TIMEOUT_NS else 'OK')


def validate(jobs,outputs,folders,new):
    if len(jobs)!=len(outputs) or len(set(x['selected'] for x in outputs))!=len(jobs):
        raise ValueError('DUPLICATED_OR_MISSING')
    seen=set()
    by_key={r['key']:r for r in outputs}
    for workspace,folder in folders.items():
        expected=[job for job in jobs if job['workspace']==workspace]
        with closing(CONNECT(folder/'company.sqlite3')) as db:
            if (db.execute('PRAGMA quick_check').fetchone()[0]!='ok' or
                    db.execute('SELECT count(*) FROM jobs').fetchone()[0]!=len(expected)):
                raise ValueError('INTEGRITY')
            if new and db.execute('SELECT count(*) FROM run_output').fetchone()[0]!=len(expected):
                raise ValueError('MISSING_BINDING')
            for job in expected:
                item=by_key[job['key']]
                found=db.execute('SELECT result,checksum FROM jobs WHERE id=?',(item.pop('selected'),)).fetchone()
                if not found or sha256(found[0].encode('utf-8')).hexdigest()!=found[1]:
                    raise ValueError('CHECKSUM')
                doc=json.loads(found[0])
                line,=doc['lines']
                price=job['price']
                if (doc['period']!=job['period'] or line['order']!=job['po'] or
                    (line['net'],line['price'],line['due'],line['bill'],line['difference'],doc['payments'])!=
                    (95,price,95*price,100*price,5*price,0) or
                    not {'RT1','I11'}<={p['id'] for p in line['proof']}):
                    raise ValueError('SCOPE_OR_ORACLE')
                item['verified']=True
                seen.add(job['key'])
    if len(seen)!=len(jobs):
        raise ValueError('COVERAGE')


def run_batch(root,n,slots,repeat,count,new):
    prepared=timer()
    guard(root)
    folders={'w%02d'%k:root/('desk%02d'%k) for k in range(n)}
    revisions={w:approve(folder) for w,folder in folders.items()}
    jobs=inputs(n,repeat,count)
    warm=inputs(1,repeat+10,1)[0]
    warm_folder=root/'warm'
    warm_rev=approve(warm_folder)
    lane=dispatch.Lane(slots=slots,capacity=count)
    indexed={j['key']:j for j in jobs}
    # Queue construction and synthetic company setup are reported separately.
    for job in jobs:
        w=dispatch.Work(job['key'],job['workspace'],'moa',0,job['priority']*10**18)
        if lane.submit(w)!='WAITING':
            raise ValueError('ADMISSION')
    setup_ns=timer()-prepared
    output=[]
    with patch.object(sqlite3,'connect',connect),patch.object(local,'compute',compute):
        now=timer()
        grant=dispatch.Claim(dispatch.Work(warm['key'],'w00','moa',0,10**18),1,now)
        probe=issue(warm,warm_folder,warm_rev,grant,now)
        validate([warm],[probe],{'w00':warm_folder},new)
        with ThreadPoolExecutor(max_workers=slots) as workers,Samples(root) as sampler:
            start=timer()
            active={}
            while len(output)<count:
                if sampler.problem:
                    raise RuntimeError('SAMPLES_OR_CAP')
                while (ticket:=lane.claim(timer())) is not None:
                    w=ticket.work.workspace
                    future=workers.submit(issue,indexed[ticket.work.key],folders[w],revisions[w],ticket,start)
                    active[future]=ticket
                if not active:
                    raise ValueError('SCHEDULER_STALLED')
                completed,_=wait(active,timeout=30,return_when=FIRST_COMPLETED)
                if not completed:
                    raise TimeoutError('JOB_TIMEOUT')
                for f in completed:
                    record=f.result()
                    status=lane.finish(active.pop(f),timer(),record['code'])
                    if status!='OK':
                        raise ValueError('JOB_NOT_READY')
                    output.append(record)
            wall=timer()-start
    # This post-batch readback is deliberately excluded from delivery latencies.
    validate(jobs,output,folders,new)
    record=dict(wall_ns=wall,setup_ns=setup_ns,peak_slots=lane.peak,counts=len(output),
                rejected=lane.rejections,**sampler.result())
    return dict(group=record,warmup=probe,rows=sorted(output,key=lambda r:r['key']))


def run(config):
    with TemporaryDirectory(prefix='smax-measure-') as tmp:
        root=Path(tmp)
        return run_batch(root,config['employees'],config['slots'],config['repeat'],
                         config['count'],config['variant']=='new')
