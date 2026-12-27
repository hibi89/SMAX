"""Exercise the real synthetic dashboard using loopback, temporary data and Edge.

Run this script with --baseline pointing to a clean checkout of PREVIOUS. All
records are aggregate timings, response counts or flags. No URL, capability,
request content or screenshot is written. No service or production database.
"""
from datetime import datetime, timezone
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlsplit
import argparse
import hashlib
import json
import subprocess
import sys

PREVIOUS='438470872c504b72b7cc40eaf111fd77376b27bd'
HERE=Path(__file__).resolve().parent
CLOCK='2026-12-28T10:30:00+09:00'
CLICK="""() => new Promise((resolve,reject) => {
 const button=document.querySelector('[data-do="refresh"]')
 if (!button) throw Error("home control missing")
 const app=document.getElementById('app')
 const watch=new MutationObserver(()=>{
  if (app.getAttribute('aria-busy')!=='false') return
  watch.disconnect()
  clearTimeout(timer)
  resolve(performance.now()-began)
 })
 watch.observe(app,{attributes:true,attributeFilter:['aria-busy']})
 const timer=setTimeout(()=>{watch.disconnect();reject(Error("render timeout"))},8000)
 const began=performance.now()
 button.click()
})"""


def check(condition, message):
    if not condition:
        raise ValueError(message)


def exercise(browser, broken, repeat):
    import studio
    import test_office
    with TemporaryDirectory(prefix='smax-desk-') as tmp:
        stage=Path(tmp)
        portal,http,url=studio.start(stage,lambda:datetime.fromisoformat(CLOCK))
        user=test_office.Client(portal,portal.initial)
        user.activate()
        for i in range(6):
            user.run(period='2026-%02d'%(i+1))
        reference=user.refresh()
        check(reference['counts']['pending']==6,'fixture must create six issues')
        lessons=portal.folders['north'].parent/'practice-demo.sqlite3'
        if broken:
            lessons.write_bytes(b'SYNTHETIC INVALID HEADER')
        handler=portal.invoke
        calls=[]
        def instrument(key,body):
            calls.append(body.get('action'))
            return handler(key,body)
        portal.invoke=instrument
        thread=Thread(target=http.serve_forever,daemon=True)
        thread.start()
        errors=[]
        external=[]
        page=browser.new_page(viewport=dict(width=1366,height=850),locale='ko-KR')
        page.set_default_timeout(10000)
        def restrict(route):
            if urlsplit(route.request.url).netloc!=urlsplit(url).netloc:
                external.append(route.request.resource_type)
                route.abort()
            else:
                route.continue_()
        page.on('pageerror',lambda e:errors.append(type(e).__name__))
        page.route('**/*',restrict)
        try:
            page.goto(url)
            page.wait_for_function("""()=>document.querySelector('#app h1') ||
                    document.getElementById('notice')?.classList.contains('error')""")
            available=page.locator('#app h1').count()>0
            check(available or broken,'healthy home failed')
            if available:
                check('6건' in page.locator('#app .stat').first.inner_text(),
                      'pending count not rendered')
            if broken:
                check(lessons.read_bytes()==b'SYNTHETIC INVALID HEADER','damaged file changed')
            yield dict(kind='start',broken=broken,available=available,
                       requests=len(calls),practice_requested='practice.list' in calls,
                       practice_exists=lessons.exists(),external=len(external),page_errors=len(errors))
            if broken:
                return
            for i in range(repeat+1):
                calls.clear()
                latency=page.evaluate(CLICK)
                body=page.locator('#app').inner_text()
                check('6건' in body and '120,000원' in body, 'dashboard evidence lost')
                check(not errors and not external and page.locator('#notice.error').count()==0, 'page error')
                yield dict(kind='refresh',index=i,warmup=i==0,requests=len(calls),
                           time_ms=round(latency,4),view=hashlib.sha256(body.encode()).hexdigest())
        finally:
            page.close()
            http.shutdown()
            http.server_close()
            thread.join(timeout=5)


def child(repeat):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        try:
            for broken in (False,True):
                for row in exercise(browser,broken,repeat):
                    print(json.dumps(dict(edge=browser.version,**row)),flush=True)
        finally:
            browser.close()


def revision(root):
    def git(*args):
        return subprocess.check_output(['git','-C',str(root),*args]).decode().strip()
    check(not git('status','--porcelain','--','autonomy'),'uncommitted application code')
    return git('rev-parse','HEAD')


def compare(baseline, repeat):
    current=HERE.parent
    pre=revision(baseline)
    post=revision(current)
    check(pre==PREVIOUS and post!=pre,'unexpected baseline')
    script="""import sys,runpy
sys.path.insert(0,sys.argv[1])
runpy.run_path(sys.argv[2])['child'](int(sys.argv[3]))
"""
    for block,side in enumerate(('before','after','after','before')):
        root,ref=(baseline,pre) if side=='before' else (current,post)
        cmd=[sys.executable,'-I','-B','-X','utf8','-c',script,str((root/'autonomy').resolve()),
             str(Path(__file__).resolve()),str(repeat)]
        started=datetime.now(timezone.utc).isoformat()
        raw=subprocess.check_output(cmd,cwd=root,timeout=120)
        for line in raw.splitlines():
            yield dict(block=block,variant=side,sha=ref,at=started,**json.loads(line))
    check(pre==revision(baseline) and post==revision(current),'revision changed')


def summary(rows,repeat):
    response={}
    views={row['view'] for row in rows if row['kind']=='refresh'}
    check(len(views)==1 and len(rows)==4*(repeat+3),'coverage or rendered text mismatch')
    for block,side in enumerate(('before','after','after','before')):
        items=[row for row in rows if row['block']==block]
        check(all(r['variant']==side for r in items),'block order')
        starts=[x for x in items if x['kind']=='start']
        check(len(starts)==2 and {x['broken'] for x in starts}=={True,False},'missing fault trial')
        new=side=='after'
        for start in starts:
            check(start['available']==(new or not start['broken']) and
                  not start['external'] and not start['page_errors'] and
                  start['practice_requested']!=new and start['practice_exists']==(start['broken'] or not new),
                  'fault isolation result')
        entries=[x for x in items if x['kind']=='refresh']
        check([r['index'] for r in entries]==list(range(repeat+1)) and
              all(r['requests']==(1 if new else 10) and r['time_ms']>0 and
                  r['warmup'] is (r['index']==0) for r in entries),'request count or clock')
    for variant in ('before','after'):
        trials=[r for r in rows if r['variant']==variant and r['kind']=='refresh' and not r['warmup']]
        times=sorted(x['time_ms'] for x in trials)
        response[variant]=dict(n=len(times),requests=trials[0]['requests'],
                    p50_ms=times[ceil(.5*len(times))-1],p95_ms=times[ceil(.95*len(times))-1],
                    broken_practice_home=sum(x['available'] for x in rows if x['variant']==variant and
                                             x['kind']=='start' and x['broken']))
    return response


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    mode=cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--out', type=Path)
    mode.add_argument('--verify', type=Path)
    cli.add_argument('--baseline', type=Path)
    cli.add_argument('--repeat', type=int, choices=range(1,41),default=20)
    args=cli.parse_args()
    path=args.out or args.verify
    if args.out:
        if not args.baseline:
            cli.error('--baseline with --out')
        with path.open('x',encoding='utf-8',newline='\n') as dest:
            for row in compare(args.baseline,args.repeat):
                print(json.dumps(row,sort_keys=True),file=dest,flush=True)
    print(json.dumps(summary([json.loads(row) for row in path.read_bytes().splitlines()],
                             args.repeat),indent=2))


if __name__=='__main__':
    main()
