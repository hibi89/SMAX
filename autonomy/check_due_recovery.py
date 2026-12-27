"""Exercise a separate copy of the release with Edge closed.

    python -B -X utf8 autonomy/check_due_recovery.py
    python -B -X utf8 autonomy/check_due_recovery.py --real-lease

Optional real-lease mode kills a test worker immediately after its committed
claim, checks exclusion on restart, then waits out an actual lease. Only the
initial creation of past-due synthetic bookings uses a shifted clock.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from datetime import datetime, timedelta
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier, Event, Thread
from time import perf_counter
from urllib.parse import urlsplit
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright


def require(ok,reason):
    if not ok:
        raise AssertionError(reason)


@contextmanager
def browser_session(pw,root,problems,clock):
    import studio
    portal,http,url=studio.start(root,clock)
    thread=Thread(target=http.serve_forever,daemon=True)
    thread.start()
    try:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        try:
            p=browser.new_page(viewport=dict(width=1366,height=870),locale='ko-KR')
            p.set_default_timeout(6500)
            p.on('pageerror',lambda e:problems.append(type(e).__name__))

            def local_only(route):
                if urlsplit(route.request.url).netloc!=urlsplit(url).netloc:
                    problems.append(route.request.resource_type)
                    route.abort()
                else:
                    route.continue_()

            p.route('**/*',local_only)
            p.goto(url)
            p.locator('h1').wait_for()
            yield portal,p,browser.version
        finally:
            browser.close()
    finally:
        http.shutdown()
        http.server_close()
        thread.join(timeout=5)


def run_command(root,barrier=None):
    cmd=[sys.executable,'-E','-s','-S','-B','-X','utf8','settle_due.py',str(root),'north']
    if barrier is not None:
        barrier.wait(timeout=7)
    run=subprocess.run(cmd,capture_output=True,timeout=35)
    require(run.returncode in (0,2) and not run.stderr,'Unexpected CLI exit')
    return {**json.loads(run.stdout),'exit':run.returncode}


def kill_after_claim(root):
    # Interrupt our own disposable process, never an already running worker.
    child="""from pathlib import Path
import os,sys
sys.path.insert(0,str(Path.cwd()))
import runtime,settle_due
def interrupt(*args,**kwargs):
    os._exit(77)
runtime.execute=interrupt
settle_due.process(Path(sys.argv[1]),'north')
"""
    run=subprocess.run([sys.executable,'-I','-S','-B','-c',child,str(root)],capture_output=True,timeout=20)
    require(run.returncode==77,'Worker did not reach committed claim')


def recovered(artifact,real_lease):
    import local
    import night
    import runtime
    import studio
    # Only the browser harness comes from the working tree.
    sys.path.insert(1,str(Path(__file__).resolve().parent))
    from check_studio_ui import act,navigate

    for module in (local,night,runtime,studio):
        require(Path(module.__file__).resolve().parent==Path.cwd().resolve(),'Imported non-bundled module')
    root=Path.cwd().parent/'새 합성 회사'
    start=(night.instant()-timedelta(minutes=24)).replace(second=0)
    problems=[]
    due=6
    with sync_playwright() as pw:
        with browser_session(pw,root,problems,lambda:start) as (portal,p,version):
            navigate(p,'people')
            for key in ('draft','simulate:1','request:1','review:1','approve:1'):
                act(p,key).click()
            act(p,'sample:base').wait_for()
            navigate(p,'work')
            for n in range(1,due+2):
                when=start+timedelta(minutes=n if n<=due else 2880)
                act(p,'schedule').click()
                p.locator('#booking [name=due]').fill(when.strftime('%Y-%m-%dT%H:%M'))
                p.locator('#booking [name=consent]').check()
                p.locator('#booking button.primary').click()
                expect(p.locator('#taskRows button')).to_have_count(n)
            folder=portal.folders['north']
            initial=portal.invoke(portal.initial,dict(action='overview'))
            require(initial['counts']['outputs']==0,'Early execution')
        # Both the browser and the HTTP server are now stopped.
        record=dict(archive=artifact,edge=version,booked=due+1,outputs_before=0,
                    browser_and_server_closed=True,real_lease=real_lease)
        if real_lease:
            kill_after_claim(root)
            stopped=perf_counter()
            denied=run_command(root)
            require(denied['reason']=='IN_PROGRESS' and denied['exit']==2,'Stole an active lease')
            with closing(local.connect(folder)) as db:
                outstanding=db.execute('SELECT lease_until,started_at FROM run_attempt').fetchall()
                require(len(outstanding)==1 and not db.execute('SELECT 1 FROM jobs').fetchone(),'Partial output')
                end,begun=map(datetime.fromisoformat,outstanding[0])
                record.update(lease_s=(end-begun).total_seconds(),premature_attempt=denied['reason'])
            remaining=(end-runtime.utc()).total_seconds()
            require(0<remaining<=runtime.LEASE,'Unexpected machine clock')
            print('Claim recovered only after real lease expiry. Measuring.',file=sys.stderr,flush=True)
            Event().wait(remaining+.1)
            require(runtime.utc()>=end,'Lease has not expired')
            record['restart_after_exit_s']=round(perf_counter()-stopped,3)
        barrier=Barrier(2)
        begin=perf_counter()
        with ThreadPoolExecutor(2) as pool:
            peers=[pool.submit(run_command,root,barrier) for _ in range(2)]
            results=[f.result(40) for f in peers]
        record.update(workers=results,drain_s=round(perf_counter()-begin,4))
        require(all(r['status'] in ('DONE','IDLE') or r['reason']=='IN_PROGRESS' for r in results),
                'Invalid worker response')
        require(sum(r['confirmed'] for r in results)==due,'Unexpected number of confirmations')
        record['third_process']=run_command(root)['status']
        require(record['third_process']=='IDLE','Reprocessed an earlier booking')
        with browser_session(pw,root,problems,runtime.utc) as (again,p,_):
            navigate(p,'work')
            expect(p.locator('#taskRows button')).to_have_count(1)
            expect(p.locator('[data-do^="trace:"]')).to_have_count(due)
            snapshot=again.invoke(again.initial,dict(action='overview'))
            require(snapshot['counts']['queued']==1 and snapshot['counts']['in_progress']==0,'Wrong remainder')
            require(snapshot['counts']['pending']==1 and snapshot['counts']['outputs']==due,'Case duplication')
            require(snapshot['health']=='RECENT','Missing final heartbeat')
            with closing(local.connect(folder)) as db:
                counts=tuple(db.execute("""SELECT count(DISTINCT s.queue_id),count(DISTINCT o.job_id),
                    count(*),sum(s.generation) FROM run_slot s JOIN run_output o ON o.run_id=s.id""").fetchone())
                require(counts==(due,due,due,due+int(real_lease)),'Generation or job mismatch')
                require(db.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Integrity error')
                require(not db.execute('PRAGMA foreign_key_check').fetchall(),'Broken reference')
                for row in db.execute("SELECT job FROM queue WHERE status='done'"):
                    report=local.read_job(db,row[0])
                    require(report['payments']==0 and report['lines'][0]['difference']==120000,
                            'Unexpected amount')
                record.update(reopened_reports=due,unique_confirmations=counts[1],attempts=counts[-1],
                              cases=1,pending_future=1,amount_krw=120000,payments=0)
    require(not problems,'Unexpected browser event')
    print(json.dumps(dict(record,page_errors=0,external=0),sort_keys=True))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--real-lease',action='store_true')
    cli.add_argument('--child',help=argparse.SUPPRESS)
    args=cli.parse_args()
    if args.child:
        sys.path.insert(0,str(Path.cwd()))
        recovered(args.child,args.real_lease)
        return
    import bundle
    with TemporaryDirectory(prefix='smax-office-') as tmp:
        out=Path(tmp).resolve()/'release'
        receipt=bundle.build(out)
        with ZipFile(out/'SMAX-Studio.zip') as archive:
            archive.extractall(out/'검증')
        cmd=[sys.executable,'-I','-B','-X','utf8',str(Path(__file__).resolve()),'--child',
             receipt['local_digest']]
        if args.real_lease:
            cmd.append('--real-lease')
        subprocess.run(cmd,cwd=out/'검증'/'autonomy',check=True,timeout=180)


if __name__=='__main__':
    main()
