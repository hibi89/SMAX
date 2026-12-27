"""Check actual Studio paging under long-lived synthetic tenancy, before and after."""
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
PRIOR='0f2971067d80401a6d1be6be5203687595fa2d33'


def walk(page):
    from check_studio_ui import act,check_shape,navigate
    a=lambda name:act(page,name)
    def click_all(key):
        for index in range(5):
            button=a(key)
            if not button.count():
                return index
            button.click()
            page.wait_for_function("""()=>!document.querySelector('button[aria-busy=true]')""")
        raise AssertionError('List did not terminate')
    info={}
    navigate(page,'work')
    click_all('olderRuns')
    click_all('olderTasks')
    info['runs']=page.locator('#app [data-do^="trace:"]').count()
    info['bookings']=page.locator('#app [data-do^="cancel:"]').count()
    check_shape(page)
    navigate(page,'decisions')
    a('case:1').click()
    expect(page.locator('#detail')).to_contain_text('RT1')
    click_all('olderEvents:case:1')
    info['events']=page.locator('#detail ol>li').count()
    page.keyboard.press('Escape')
    navigate(page,'people')
    info['stop']=a('pause:1').count()
    click_all('olderGrants')
    info['drafts']=page.locator('#app [data-do^="simulate:"]').count()
    a('history').click()
    expect(page.locator('#modal')).to_be_visible()
    click_all('olderEvents:audit:0')
    info['audit']=page.locator('#detail li,#detail .datum').count()
    page.keyboard.press('Escape')
    if info['stop']:
        a('pause:1').click()
        expect(a('resume:1')).to_be_visible()
        expect(a('sample:base')).to_be_disabled()
        a('resume:1').click()
        expect(a('sample:base')).to_be_enabled()
    return info


def run(tmp,sha):
    import studio,night
    from test_office import Client
    from test_history_walk import populate
    now=datetime(2026,12,28,9,tzinfo=night.KST)
    lab,http,url=studio.start(tmp/'lab',lambda:now)
    a=Client(lab,lab.initial)
    populate(lab,a,now)
    faults=[]
    external=[]
    def guard(rt):
        if urlsplit(rt.request.url).netloc==urlsplit(url).netloc:
            rt.continue_()
        else:
            external.append(rt.request.resource_type)
            rt.abort()
    t=Thread(target=http.serve_forever,daemon=True)
    t.start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='msedge',headless=True)
            try:
                page=browser.new_page(viewport=dict(width=1366,height=850),locale='ko-KR')
                page.route('**/*',guard)
                page.on('pageerror',lambda exc:faults.append(type(exc).__name__))
                page.set_default_timeout(8000)
                page.goto(url)
                page.locator('h1').wait_for()
                info=walk(page)
                expected=dict(runs=34,bookings=18,events=34,stop=1,drafts=105,audit=127)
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
