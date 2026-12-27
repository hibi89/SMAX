"""Search all months, preserve the latest user input and resolve late results."""
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlsplit
import argparse
import json
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

HERE=Path(__file__).resolve().parent
PRIOR='33d3525f7ed3f921a3c8c4085dba250fd9197da2'


def period(n):
    return f'{2024+n//12}-{1+n%12:02}'


def examine(p,route):
    from check_studio_ui import check_shape,navigate
    p.keyboard.press('Control+k')
    field=p.locator('#find')
    hits=p.locator('#hits [data-do^="case:"]')

    def submit(query,wait=True):
        field.fill(query)
        if not wait:
            field.press('Enter')
            return
        with p.expect_response(lambda response:response.request.method=='POST' and
                               response.request.post_data_json.get('action')=='search'):
            field.press('Enter')
        p.wait_for_function("()=>document.getElementById('hits').innerText.length>0")
        p.evaluate('()=>new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)))')

    def more():
        button=p.locator('[data-do="olderSearch"]')
        if button.count():
            button.click()
            expect(hits).to_have_count(34)
        check_shape(p)

    submit('P100')
    expect(hits.first).to_be_visible()
    more()
    result=dict(months=hits.count(),oldest=bool(p.locator('#hits [data-do="case:1"]').count()),
                period_in_row=period(33) in hits.first.inner_text())
    if result['oldest']:
        p.locator('#hits [data-do="case:1"]').click()
        expect(p.locator('#detail')).to_contain_text('RT1')
        expect(p.locator('#detail')).to_contain_text('I11')
        expect(p.locator('#detail')).to_contain_text(period(0))
        p.locator('#modal [data-action=close]').click()
        p.keyboard.press('Control+k')
    p.set_viewport_size(dict(width=360,height=800))
    submit('감액 증빙 필요')
    more()
    result['translated']=hits.count()
    p.set_viewport_size(dict(width=1366,height=850))
    route['delay']=True
    with p.expect_request(lambda q:q.method=='POST' and q.post_data_json.get('query')=='P100'):
        submit('P100',False)
    submit('no-match-2035')
    expect(p.locator('#hits')).to_contain_text('일치하는 사건이 없어요.')
    rt,response=route['pending']
    if not response.ok:
        raise ValueError('Delayed search failed')
    with p.expect_event('requestfinished',predicate=lambda r:r==rt.request):
        rt.fulfill(response=response)
    p.evaluate('()=>new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)))')
    result['stale_results']=hits.count()
    p.locator('#modal [data-action=close]').click()
    p.locator('[data-action=company]').click()
    p.locator('[data-do="switch:south"]').click()
    expect(p.locator('#context')).to_contain_text('여름 문구')
    p.keyboard.press('Control+k')
    submit('P100')
    result['foreign_results']=hits.count()
    p.locator('#modal [data-action=close]').click()
    navigate(p,'decisions')
    expect(p.locator('#decisionRows button')).to_have_count(0)
    return result


def run(tmp,sha):
    import studio,night
    from test_office import Client
    now=datetime(2026,12,28,9,tzinfo=night.KST)
    lab,http,url=studio.start(tmp/'lab',lambda:now)
    a=Client(lab,lab.initial)
    a.activate()
    for i in range(34):
        a.run(period=period(i))
    faults,external,route=[],[],{'delay':False}

    def guard(rt):
        if urlsplit(rt.request.url).netloc!=urlsplit(url).netloc:
            external.append(rt.request.resource_type)
            rt.abort()
            return
        if (route['delay'] and rt.request.method=='POST'
                and rt.request.post_data_json.get('query')=='P100'):
            route['delay']=False
            route['pending']=(rt,rt.fetch())
            return
        rt.continue_()

    t=Thread(target=http.serve_forever,daemon=True)
    t.start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='msedge',headless=True)
            try:
                page=browser.new_page(viewport=dict(width=1366,height=850),locale='ko-KR')
                page.route('**/*',guard)
                page.on('pageerror',lambda exc:faults.append(type(exc).__name__))
                page.set_default_timeout(8500)
                page.goto(url)
                page.locator('h1').wait_for()
                info=examine(page,route)
                expected=dict(months=34,oldest=True,period_in_row=True,translated=34,
                              stale_results=0,foreign_results=0)
                return dict(sha=sha,edge=browser.version,issues=len(faults),external=len(external),
                            actual=info,expected=expected,
                            passed=info==expected and not faults and not external)
            finally:
                browser.close()
    finally:
        http.shutdown()
        http.server_close()
        t.join(timeout=5)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--prior',action='store_true')
    args=cli.parse_args()
    with TemporaryDirectory() as directory:
        tmp=Path(directory).resolve()
        sys.path.insert(0,str(HERE))
        if args.prior:
            import check_native_zoom
            check_native_zoom.PREVIOUS=PRIOR
            sha,source=check_native_zoom.open_source(True,tmp/'source')
            sys.path.insert(0,str(source))
        else:
            sha=subprocess.check_output(['git','rev-parse','HEAD'],cwd=HERE,text=True).strip()
            if subprocess.check_output(['git','diff','--name-only','HEAD','--','.'],cwd=HERE):
                raise ValueError('Use a committed source tree')
        result=run(tmp,sha)
        print(json.dumps(result,sort_keys=True))
        return int(not result['passed'])


if __name__=='__main__':
    sys.exit(main())
