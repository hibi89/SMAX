"""A36. Seven virtual business days and a browser-only network transition.

The browser is offline. Explicit loopback forwarding keeps the local Python
server reachable. The OS adapter is untouched. External requests always fail.
"""
from collections import Counter
from contextlib import closing, contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlsplit
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from playwright.sync_api import expect, sync_playwright
import local
import night
import studio
from check_studio_ui import act, navigate


def require(ok,label):
    if not ok:
        raise AssertionError(label)


@contextmanager
def workday(browser,root,at,counts):
    portal,http,url=studio.start(root,lambda:at)
    server=Thread(target=http.serve_forever,daemon=True)
    server.start()
    ctx=browser.new_context(viewport=dict(width=1366,height=840),locale='ko-KR',
                            offline=True,service_workers='block')
    try:
        def restrict(route):
            req=route.request
            parsed=urlsplit(req.url)
            if (parsed.netloc!=urlsplit(url).netloc or parsed.scheme!='http'
                    or (req.method,parsed.path) not in [('GET','/'),('POST','/local')]):
                counts['external']+=1
                route.abort()
                return
            if req.method=='POST':
                body=req.post_data_json
                counts['calls']+=1
                if str(body.get('action','')).startswith('market.'):
                    counts['market']+=1
            # Offline context would also block localhost. Limit this exception
            # to the two exact local routes above, without following redirects.
            route.fulfill(response=route.fetch(max_redirects=0))
        ctx.route('**/*',restrict)
        p=ctx.new_page()
        p.on('pageerror',lambda e:counts.update(['page_errors']))
        p.set_default_timeout(7000)
        p.goto(url)
        p.locator('h1').wait_for()
        require(not p.evaluate('navigator.onLine'),'Not offline')
        yield portal,p,ctx
    finally:
        ctx.close()
        http.shutdown()
        http.server_close()
        server.join(timeout=5)


def approve(p,key):
    for cmd in ('simulate','request','review','approve'):
        act(p,f'{cmd}:{key}').click()
    expect(act(p,'sample:base')).to_be_enabled()


def activity(p,i):
    navigate(p,'people')
    if i==0:
        act(p,'draft').click()
        approve(p,1)
    elif i==3:
        act(p,'revokeView:1').click()
        act(p,'revoke:1').click()
        expect(act(p,'draft')).to_be_visible()
        p.locator('#create [name=title]').fill('주간 경리')
        p.locator('#create [name=confirmation]').check()
        p.locator('#create button').click()
        approve(p,2)
    act(p,'sample:credit' if i%2 else 'sample:base').click()
    expect(p.locator('#modal h2')).to_have_text('0원' if i%2 else '+120,000원')
    p.keyboard.press('Escape')
    if not i:
        navigate(p,'decisions')
        act(p,'case:1').click()
        act(p,'follow:1:1').click()
        expect(p.locator('#decisionRows button')).to_have_count(0)
    if i==3:
        navigate(p,'home')
        expect(p.locator('#app')).to_contain_text('이전 마감에 미수신 자료가 1건')
    navigate(p,'reports')
    if i in (1,2):
        act(p,'source:empty' if i==1 else 'source:missing').click()
        expect(p.locator('#notice')).to_be_visible()
        p.wait_for_function("()=>!document.querySelector('button[aria-busy=true]')")
    act(p,'closeView').click()
    act(p,'makeClose').click()
    expect(p.locator('#heading')).to_contain_text('마감 · 1판')
    expect(p.locator('#detail')).to_contain_text('일부 누락' if i==2 else '마감 기록')
    p.keyboard.press('Escape')
    expect(p.locator('#app')).to_contain_text(f'{i+1} / 7일')
    navigate(p,'lab/practice')
    act(p,'submitLesson').click()
    expect(p.locator('#detail')).to_contain_text('감액 C1')
    p.keyboard.press('Escape')
    navigate(p,'home')


def reconnect(ctx,p,counts):
    p.evaluate("""() => {
      window.observedOnline=0
      window.addEventListener('online',()=>window.observedOnline++)
    }""")
    before=counts['calls']
    ctx.set_offline(False)
    p.wait_for_function('()=>navigator.onLine&&window.observedOnline===1')
    # A bounded observation window for unsolicited activity. Deliberately
    # trigger a separate manual read of the same report afterwards.
    p.wait_for_timeout(1000)
    unsolicited=counts['calls']-before
    navigate(p,'reports')
    expect(p.locator('#app')).to_contain_text('7 / 7일')
    require(p.locator('[data-do^="closing:"]').count()==7,'History after reconnect')
    stores=p.evaluate("""async()=>({
        localKeys:localStorage.length,
        appKeys:Object.keys(sessionStorage).filter(k=>!k.startsWith('square.studio.')).length,
        databases:(await indexedDB.databases()).length,
        caches:(await caches.keys()).length
    })""")
    require(not unsolicited and not any(stores.values()),'Unexpected browser state')
    return dict(online_events=1,observation_ms=1000,unsolicited_calls=unsolicited,**stores)


def main():
    counts=Counter()
    days=[]
    first=datetime(2026,12,22,10,tzinfo=night.KST)
    with TemporaryDirectory() as tmp,sync_playwright() as pw:
        folder=Path(tmp).resolve()/'studio'
        browser=pw.chromium.launch(channel='msedge',headless=True)
        try:
            for i in range(7):
                at=first+timedelta(days=i)
                with workday(browser,folder,at,counts) as (portal,page,ctx):
                    activity(page,i)
                    if i==6:
                        change=reconnect(ctx,page,counts)
                    snap=portal.invoke(portal.initial,dict(action='overview'))
                    def read(action):
                        return portal.invoke(portal.initial,dict(action=action,scope_ref=snap['scope_ref']))
                    week=read('weekly')
                    closed=read('close.list')['items']
                    trials=read('practice.list')
                    with closing(local.connect(portal.folders['north'])) as db:
                        require(not db.execute('SELECT 1 FROM market_snapshot').fetchone(),'Market dependency')
                        grant=db.execute("SELECT source FROM delegation WHERE state='ACTIVE'").fetchone()[0]
                    summary=dict(day=at.date().isoformat(),grant=grant,
                        reviews=snap['counts']['outputs'],closed=week['closed_days'],
                        sessions=len(trials['attempts']),partial=len(week['partial_days']),
                        service_fee_krw=snap['service_fee_krw'])
                    require(summary['reviews']==summary['closed']==len(closed)==summary['sessions']==i+1,
                            'Missing work on day '+str(i+1))
                    require(summary['partial']==int(i>=2) and summary['service_fee_krw']==0
                            and grant==('built_in' if i<3 else 'custom'),'Unexpected day outcome')
                    days.append(summary)
            require(not any('upload' in p.name.lower() for p in folder.rglob('*')),'Unexpected file queue')
            require(not counts['external'] and not counts['market'] and not counts['page_errors'],'Transport')
            print(json.dumps(dict(edge=browser.version,days=days,reconnect=change,
                                  loopback_calls=counts['calls'],external=0,page_errors=0,
                                  browser_offline=True,market=0,physical_network_change=False),
                             sort_keys=True))
        finally:
            browser.close()


if __name__=='__main__':
    main()
